"""Shared utility functions for Pinterest scrapers.

This module contains common functionality used by the API and Playwright scrapers.
Functions are module-level to avoid unnecessary inheritance hierarchies.
"""

import json
from pathlib import Path
from typing import List, Literal, Optional, Tuple, Union

import tqdm

from pinterest_dl.common import ensure_executable
from pinterest_dl.common.logging import get_logger
from pinterest_dl.common.progress_bar import TqdmProgressBarCallback
from pinterest_dl.domain.media import PinterestMedia
from pinterest_dl.download import USER_AGENT
from pinterest_dl.download.downloader import MediaDownloader, find_existing_file
from pinterest_dl.exceptions import ExecutableNotFoundError, UnsupportedMediaTypeError
from pinterest_dl.storage import media as media_storage

logger = get_logger(__name__)


def download_media(
    media: List[PinterestMedia],
    output_dir: Union[str, Path],
    download_streams: bool,
    skip_remux: bool = False,
    overwrite: bool = False,
) -> List[PinterestMedia]:
    """Download media from Pinterest, skipping files already in the output directory.

    Args:
        media: List of PinterestMedia objects to download.
        output_dir: Directory to store downloaded media.
        download_streams: Whether to download video streams.
        skip_remux: If True, output raw .ts file without ffmpeg remux.
        overwrite: If True, download again and replace existing files.

    Returns:
        List of PinterestMedia objects with local paths set. Items whose file already
        existed have `was_skipped` set.
    """
    if not isinstance(output_dir, Path):
        output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if download_streams and not skip_remux:
        try:
            ensure_executable.ensure_executable("ffmpeg")
        except ExecutableNotFoundError as e:
            logger.warning(f"ffmpeg not found: {e}. Falling back to images.")
            logger.info(
                "Hint: Use --skip-remux to download videos as raw .ts files without ffmpeg."
            )
            download_streams = False

    missing: List[PinterestMedia] = []
    for item in media:
        existing_path = None
        if not overwrite:
            existing_path = find_existing_file(item, output_dir, download_streams, skip_remux)

        item.was_skipped = existing_path is not None
        if existing_path is None:
            missing.append(item)
            continue
        item.set_local_path(existing_path)
        logger.debug(f"Skipped pin {item.id}, '{existing_path}' already exists")

    if missing:
        dl = MediaDownloader(
            user_agent=USER_AGENT,
            timeout=10,
            max_retries=3,
            progress_callback=TqdmProgressBarCallback(description="Downloading Media"),
        )
        try:
            local_paths = dl.download_concurrent(missing, output_dir, download_streams, skip_remux)
        except Exception as e:
            # Log the error and re-raise for CLI to handle
            logger.error(f"Download operation failed: {type(e).__name__}: {e}")
            raise
        for item, path in zip(missing, local_paths):
            item.set_local_path(path)
    logger.info(f"Downloaded {len(missing)} media items, skipped {len(media) - len(missing)}")

    for item in media:
        path = item.local_path
        if path is None:
            continue
        if item.resolution is None or item.resolution == (0, 0):
            try:
                media_storage.set_local_resolution(item, path)
            except FileNotFoundError:
                logger.warning(f"Local path '{path}' does not exist. Skipping resolution set.")
            except UnsupportedMediaTypeError as ve:
                logger.warning(f"{ve}. Skipping resolution set for '{path}'.")

    return media


def add_captions_to_file(
    images: List[PinterestMedia],
    output_dir: Union[str, Path],
    extension: Literal["txt", "json"] = "txt",
    verbose: bool = False,
    overwrite: bool = False,
) -> None:
    """Save captions of downloaded images to files, keeping caption files that already exist.

    Args:
        images: List of PinterestMedia objects to add captions to.
        output_dir: Directory to save image captions.
        extension: File extension for the captions.
            'txt' for alt text in separate files,
            'json' for full image data.
        verbose: Enable verbose logging.
        overwrite: If True, replace existing caption files.
    """
    if not isinstance(output_dir, Path):
        output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if verbose:
        logger.debug(f"Saving captions to {output_dir}...")

    for img in tqdm.tqdm(images, desc="Captioning to file", disable=verbose):
        if not img.local_path:
            continue

        caption_path = output_dir / f"{img.local_path.stem}.{extension}"
        # empty file, failed write
        has_caption = caption_path.is_file() and caption_path.stat().st_size > 0
        if has_caption and not overwrite:
            logger.debug(f"Kept existing caption '{caption_path}'")
            continue

        if extension == "json":
            with open(caption_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(img.to_dict(), indent=4))
        elif extension == "txt":
            if img.alt:
                with open(caption_path, "w", encoding="utf-8") as f:
                    f.write(img.alt)
            else:
                if verbose:
                    logger.debug(f"No alt text for {img.local_path}")
        else:
            raise ValueError("Invalid file extension. Use 'txt' or 'json'.")

        if verbose:
            logger.debug(f"Caption saved for {img.local_path}: '{img.alt}'")


def add_captions_to_meta(
    images: List[PinterestMedia],
    verbose: bool = False,
) -> None:
    """Add captions and origin information to image metadata.

    Args:
        images: List of PinterestMedia objects to add captions to.
        verbose: Enable verbose logging.
    """
    for index in tqdm.tqdm(
        range(len(images)),
        desc="Captioning to metadata",
        disable=verbose,
    ):
        img: Optional[PinterestMedia] = None
        try:
            img = images[index]

            if img.video_stream:
                continue  # Skip streams for metadata captioning

            if not img.local_path:
                continue

            if img.local_path.suffix == ".gif":
                if verbose:
                    logger.debug(f"Skipping captioning for {img.local_path} (GIF)")
                continue

            if img.origin:
                media_storage.write_exif_comment(img, img.origin)
                if verbose:
                    logger.debug(f"Origin added to {img.local_path}: '{img.origin}'")

            if img.alt:
                media_storage.write_exif_subject(img, img.alt)
                if verbose:
                    logger.debug(f"Caption added to {img.local_path}: '{img.alt}'")

        except Exception as e:
            # Log metadata errors but continue processing other images
            if img and img.local_path:
                logger.warning(
                    f"Failed to add metadata to {img.local_path}: {e}",
                    exc_info=verbose,
                )
            else:
                logger.warning(
                    f"Failed to add metadata to image at index {index}: {e}",
                    exc_info=verbose,
                )


def prune_images(
    images: List[PinterestMedia],
    min_resolution: Tuple[int, int],
    verbose: bool = False,
) -> List[PinterestMedia]:
    """Return images that meet the resolution requirement.

    Args:
        images: Original list of PinterestMedia.
        min_resolution: Minimum (width, height).
        verbose: If True, logs how many were pruned.

    Returns:
        List of PinterestMedia that passed the resolution check.
    """
    kept: List[PinterestMedia] = []
    for img in images:
        if not media_storage.prune_local(img, min_resolution, verbose):
            kept.append(img)

    pruned_count = len(images) - len(kept)
    if verbose:
        logger.debug(f"Pruned ({pruned_count}) images")

    return kept

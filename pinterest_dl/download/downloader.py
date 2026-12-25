from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Dict, List, Optional, TypeVar

from pinterest_dl.common.logging import get_logger
from pinterest_dl.domain.media import PinterestMedia
from pinterest_dl.download.http_client import HttpClient
from pinterest_dl.exceptions import DownloadError

logger = get_logger(__name__)

ProgressCallback = Callable[[int, int], None]  # downloaded_segments, total_segments

Item = TypeVar("Item")  # work item type
T = TypeVar("T")  # result type


def _image_path(pin_media: PinterestMedia, output_dir: Path) -> Path:
    """Build the path a pin's image is saved to."""
    suffix = Path(pin_media.src).suffix.lower()
    if not suffix:
        suffix = ".jpg"  # reasonable default if extension is missing
    return output_dir / f"{pin_media.id}{suffix}"


def find_existing_file(
    pin_media: PinterestMedia,
    output_dir: Path,
    download_streams: bool = False,
    skip_remux: bool = False,
) -> Path | None:
    """Find the file an earlier run saved for a pin with the same options.

    Args:
        pin_media (PinterestMedia): Media descriptor.
        output_dir (Path): Directory to look in.
        download_streams (bool): If True and a video stream exists, look for the video.
        skip_remux (bool): If True, also accept a raw .ts video.

    Returns:
        Path | None: Path to the existing file, or None if the pin must be downloaded.
    """
    candidates = [_image_path(pin_media, output_dir)]
    if download_streams and pin_media.video_stream:
        candidates = [output_dir / f"{pin_media.id}.mp4"]
        if skip_remux:
            candidates.append(output_dir / f"{pin_media.id}.ts")

    for path in candidates:
        if path.is_file() and path.stat().st_size > 0:  # empty file, interrupted download
            return path
    return None


class _ConcurrentCoordinator:
    def __init__(
        self,
        progress_callback: Optional[ProgressCallback] = None,
    ):
        self.progress_callback = progress_callback

    def report(self, done: int, total: int) -> None:
        if self.progress_callback:
            self.progress_callback(done, total)

    def run(
        self,
        items: List[Item],
        output_dir: Path,
        worker: Callable[[Item, Path], Optional[T]],
        max_workers: int,
        fail_fast: bool = False,
    ) -> List[T]:
        output_dir.mkdir(parents=True, exist_ok=True)
        total = len(items)
        done = 0
        results: List[Optional[T]] = [None] * total
        errors: Dict[str, tuple] = {}

        def submit_tasks(executor: ThreadPoolExecutor):
            futures = {}
            for idx, item in enumerate(items):
                fut = executor.submit(worker, item, output_dir)
                futures[fut] = (idx, item)
            return futures

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_meta = submit_tasks(executor)
            for future in as_completed(future_to_meta):
                idx, item = future_to_meta[future]
                try:
                    result = future.result()
                    results[idx] = result
                except Exception as e:
                    # Store error with item identifier for better error reporting
                    item_id = getattr(item, "id", None) or getattr(item, "url", str(item)[:50])
                    logger.warning(f"Failed to download item {item_id}: {type(e).__name__}: {e}")
                    errors[str(item_id)] = (item_id, e)
                    if fail_fast:
                        # cancel others
                        for f in future_to_meta:
                            if not f.done():
                                f.cancel()
                        raise
                finally:
                    done += 1
                    self.report(done, total)

        if errors:
            error_lines = [f"  - {item_id}: {str(e)}" for item_id, e in errors.values()]
            summary = "\n".join(error_lines)
            raise DownloadError(
                f"Failed to download {len(errors)} out of {total} items:\n{summary}"
            )

        # type: ignore  # we've ensured no None if no exception
        return [r for r in results if r is not None]


class MediaDownloader:
    """Handles downloading media files from Pinterest"""

    def __init__(
        self,
        user_agent: str,
        timeout: float = 10.0,
        max_retries: int = 3,
        progress_callback: Optional[ProgressCallback] = None,
    ):
        """Initialize the MediaDownloader with user agent and optional parameters."""
        self.http_client = HttpClient(user_agent, timeout, max_retries)
        self.progress_callback = progress_callback

    def download(
        self,
        pin_media: PinterestMedia,
        output_dir: Path,
        download_streams: bool = False,
        skip_remux: bool = False,
    ) -> Path:
        """Download a media file (video stream or image) to the given directory.

        Args:
            pin_media (PinterestMedia): Media descriptor.
            output_dir (Path): Destination directory.
            download_streams (bool): If True and a video stream exists, prefer that over the image.
            skip_remux (bool): If True, output raw .ts file without ffmpeg remux.

        Returns:
            Path: Path to the downloaded file.
        """
        output_dir.mkdir(parents=True, exist_ok=True)

        if download_streams and pin_media.video_stream:
            stream_url = pin_media.video_stream.url
            target_path = output_dir / f"{pin_media.id}.mp4"
            logger.debug(f"Downloading video stream for pin {pin_media.id}: {stream_url[:60]}...")

            if Path(stream_url).suffix.lower() == ".mp4":
                # Direct MP4 download
                self.http_client.download_blob(stream_url, target_path, chunk_size=2048)
                return target_path
            else:
                # HLS stream: download and optionally remux to MP4
                return self.http_client.download_streams(stream_url, target_path, skip_remux)

        # Fallback to image
        image_url = pin_media.src
        logger.debug(f"Downloading image for pin {pin_media.id}: {image_url[:60]}...")
        image_path = _image_path(pin_media, output_dir)
        self.http_client.download_blob(image_url, image_path, chunk_size=2048)
        return image_path

    def download_concurrent(
        self,
        media_list: List[PinterestMedia],
        output_dir: Path,
        download_streams: bool = False,
        skip_remux: bool = False,
        max_workers: int = 8,
        fail_fast: bool = False,
    ) -> List[Path]:
        """Download a list of PinterestMedia objects concurrently.

        Args:
            media_list (List[PinterestMedia]): List of PinterestMedia objects to download.
            output_dir (Path): Directory to save downloaded media.
            download_streams (bool): If True, prefer video streams over images.
            skip_remux (bool): If True, output raw .ts file without ffmpeg remux.
            max_workers (int): Maximum number of worker threads.
            fail_fast (bool): If True, stop on first download failure.

        Returns:
            List[Path]: List of paths to the downloaded media files.
        """

        def worker(media: PinterestMedia, outdir: Path) -> Path:
            return self.download(media, outdir, download_streams, skip_remux)

        stream_coordinator = _ConcurrentCoordinator(progress_callback=self.progress_callback)
        return stream_coordinator.run(
            items=media_list,
            output_dir=output_dir,
            worker=worker,
            max_workers=max_workers,
            fail_fast=fail_fast,
        )

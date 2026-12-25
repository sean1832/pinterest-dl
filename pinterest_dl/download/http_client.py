import tempfile
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import List, Union

import m3u8
import requests
import requests.adapters
from urllib3.util.retry import Retry

from pinterest_dl.common.logging import get_logger
from pinterest_dl.download.video.hls_processor import HlsProcessor

logger = get_logger(__name__)


@contextmanager
def _partial_file(output_path: Path) -> Generator[Path]:
    """Yield a temporary file that replaces the output path once writing is completed."""
    # suffix last, ffmpeg picks the format from it
    partial_name = f"{output_path.stem}.{uuid.uuid4().hex}.part{output_path.suffix}"
    partial_path = output_path.with_name(partial_name)
    try:
        yield partial_path
        partial_path.replace(output_path)  # only reached when the write succeeded
    finally:
        partial_path.unlink(missing_ok=True)  # cleanup if the write failed


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        timeout: float = 10,
        max_retries: int = 3,
        backoff_factor: float = 0.3,
    ):
        """Initializes the HttpClient with the given parameters.

        Args:
            user_agent (str): User-Agent string to be used in HTTP requests.
            timeout (float, optional): Timeout duration for HTTP requests in seconds. Defaults to 10.
            max_retries (int, optional): Maximum number of retry attempts for failed requests. Defaults to 3.
            backoff_factor (float, optional): Backoff factor for retrying requests. Defaults to 0.3.
        """
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        retries = Retry(
            total=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = requests.adapters.HTTPAdapter(max_retries=retries)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.timeout = timeout
        self.hls_processor = HlsProcessor(self.session, user_agent)

    def get(self, url: str, **kwargs) -> requests.Response:
        """Sends a GET request to the specified URL.

        Args:
            url (str): The URL to send the GET request to.
            **kwargs: Additional keyword arguments to be passed to the request.

        Returns:
            requests.Response: The response object from the GET request.
        """
        resp = self.session.get(url, timeout=self.timeout, **kwargs)
        resp.raise_for_status()
        return resp

    def download_blob(
        self, url: str, output_path: Union[str, Path], chunk_size: int = 8192, **kwargs
    ) -> None:
        """Downloads the blob content from the specified URL and saves it to the output path.

        Args:
            url (str): The URL to download content from.
            output_path (Union[str, Path]): The file path where the content will be saved.
            chunk_size (int): Size of each chunk to read from the response. Defaults to 8192.
            **kwargs: Additional keyword arguments to be passed to the request.
        """
        with self.get(url, stream=True, **kwargs) as response:
            with _partial_file(Path(output_path)) as partial_path:
                with open(partial_path, "wb") as file:
                    for chunk in response.iter_content(chunk_size=chunk_size):
                        file.write(chunk)

    def download_streams(
        self, url: str, output_path: Union[str, Path], skip_remux: bool = False
    ) -> Path:
        """Downloads a stream from the specified URL and saves it to the output path.

        Args:
            url (str): The URL to download the stream from.
            output_path (Union[str, Path]): The file path where the stream will be saved.
            skip_remux (bool): If True, output the raw stream without ffmpeg remux. A separate
                audio track is saved next to the video as '<name>_audio'.

        Returns:
            Path: The actual output path of the video (may differ from input if skip_remux changes extension).
        """
        output_path = Path(output_path)

        # fetch and resolve playlists
        video_url = url
        audio_url = None
        playlist = self.hls_processor.fetch_playlist(url)
        if playlist.is_variant:
            base_uri = self._resolve_base_uri(playlist, url)
            video_url = self.hls_processor.resolve_variant(playlist, base_uri)
            audio_url = self.hls_processor.resolve_audio(playlist, base_uri)
            playlist = self.hls_processor.fetch_playlist(video_url)

        if skip_remux:
            # audio first, so an existing video means both tracks are saved
            if audio_url is not None:
                audio_path = output_path.with_name(f"{output_path.stem}_audio")
                audio_playlist = self.hls_processor.fetch_playlist(audio_url)
                self._download_track(audio_playlist, audio_url, audio_path)
            return self._download_track(playlist, video_url, output_path)

        with tempfile.TemporaryDirectory() as td:
            temp_dir = Path(td)
            video_file = self._download_track(playlist, video_url, temp_dir / "video")
            audio_file = None
            if audio_url is not None:
                audio_playlist = self.hls_processor.fetch_playlist(audio_url)
                audio_file = self._download_track(audio_playlist, audio_url, temp_dir / "audio")

            output_mp4 = output_path.with_suffix(".mp4")
            with _partial_file(output_mp4) as partial_mp4:
                try:
                    self.hls_processor.remux_to_mp4(video_file, partial_mp4, audio_file=audio_file)
                except Exception:
                    logger.warning("Remux failed, re-encoding video (this may take longer)...")
                    self.hls_processor.reencode_to_mp4(
                        video_file, partial_mp4, audio_file=audio_file
                    )
            return output_mp4

    def _download_track(self, playlist: m3u8.M3U8, playlist_url: str, output_path: Path) -> Path:
        """Download every segment of a media playlist into one file.

        Args:
            playlist (m3u8.M3U8): The media playlist of a single track.
            playlist_url (str): The URL the playlist was fetched from.
            output_path (Path): The output path, the suffix is set from the stream format.

        Returns:
            Path: The path of the written file.
        """
        base_uri = self._resolve_base_uri(playlist, playlist_url)
        init = self.hls_processor.get_init_section(playlist, base_uri)
        segments = self.hls_processor.enumerate_segments(playlist, base_uri)

        with tempfile.TemporaryDirectory() as td:
            temp_dir = Path(td)
            segment_paths: List[Path] = []

            # download init section if present
            if init is not None:
                init_bytes = self.hls_processor.download_segment(
                    init.uri, init.byte_offset, init.byte_length
                )
                init_path = temp_dir / "init.mp4"
                self.hls_processor.write_segment_file(init_path, init_bytes)
                segment_paths.append(init_path)

            for index, segment in enumerate(segments):
                raw = self.hls_processor.download_segment(
                    segment.uri, segment.byte_offset, segment.byte_length
                )
                data = self.hls_processor.decrypt(segment, raw)
                segment_path = temp_dir / f"segment_{index:05d}.ts"
                self.hls_processor.write_segment_file(segment_path, data)
                segment_paths.append(segment_path)

            # fMP4 (has init) -> .mp4. Plain TS (no init) -> .ts
            suffix = ".mp4" if init is not None else ".ts"
            track_path = output_path.with_suffix(suffix)
            with _partial_file(track_path) as partial_path:
                self.hls_processor.concat_to_ts(segment_paths, partial_path)
            return track_path

    @staticmethod
    def _resolve_base_uri(playlist: m3u8.M3U8, playlist_url: str) -> str:
        """Resolve the base URI for relative URLs in a playlist."""
        return playlist.base_uri or playlist_url.rsplit("/", 1)[0] + "/"

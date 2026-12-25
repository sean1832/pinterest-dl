import pytest
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, patch
from pinterest_dl.download.http_client import HttpClient
from pinterest_dl.download.video.hls_processor import HlsProcessor
from pinterest_dl.download.video.segment_info import SegmentInfo
from pinterest_dl.exceptions import HlsDownloadError

class TestHttpClientVideo:
    @pytest.fixture
    def mock_processor(self) -> MagicMock:
        """HLS processor whose output steps write a small file."""

        def write_track(_segment_paths: list[Path], output_path: Path) -> None:
            output_path.write_bytes(b"track")

        def write_mp4(_video_file: Path, output_mp4: Path, audio_file: Path | None = None) -> None:
            output_mp4.write_bytes(b"mp4")

        processor = MagicMock()
        processor.concat_to_ts.side_effect = write_track
        processor.remux_to_mp4.side_effect = write_mp4
        processor.reencode_to_mp4.side_effect = write_mp4
        return processor

    @pytest.fixture
    def client(self, mock_processor):
        with patch("pinterest_dl.download.http_client.HlsProcessor", return_value=mock_processor):
            client = HttpClient(user_agent="test-agent")
            return client

    def test_download_streams_flow(self, client, mock_processor, tmp_path):
        """Test the full flow of HLS stream download."""
        output_mp4 = tmp_path / "video.mp4"
        url = "http://example.com/master.m3u8"
        
        # 1. Playlist Setup
        mock_playlist = MagicMock()
        mock_playlist.is_variant = False # Simulate leaf playlist
        mock_playlist.base_uri = "http://example.com/"
        mock_processor.fetch_playlist.return_value = mock_playlist

        # Plain .ts stream: no EXT-X-MAP init section
        mock_processor.get_init_section.return_value = None

        # 2. Segments Setup
        seg1 = SegmentInfo(0, "seg1.ts", None, None, None, 0)
        seg2 = SegmentInfo(1, "seg2.ts", None, None, None, 1)
        mock_processor.enumerate_segments.return_value = [seg1, seg2]

        # 3. Download/Decrypt Setup
        mock_processor.download_segment.return_value = b"encrypted"
        mock_processor.decrypt.return_value = b"decrypted"

        client.download_streams(url, output_mp4, skip_remux=False)

        # Verifications
        mock_processor.fetch_playlist.assert_called_with(url)
        mock_processor.enumerate_segments.assert_called()

        # Should download and decrypt every segment
        assert mock_processor.download_segment.call_count == 2
        assert mock_processor.decrypt.call_count == 2
        assert mock_processor.write_segment_file.call_count == 2

        # Should binary-concat the segments into one file
        mock_processor.concat_to_ts.assert_called_once()

        # Should remux (stream copy), not re-encode
        mock_processor.remux_to_mp4.assert_called_once()
        mock_processor.reencode_to_mp4.assert_not_called()

    def test_remux_fallback_to_reencode(self, client, mock_processor, tmp_path):
        """Test fallback to re-encode if remux fails."""
        output_mp4 = tmp_path / "video.mp4"
        
        # Setup minimal flow
        mock_playlist = MagicMock()
        mock_playlist.is_variant = False
        mock_processor.fetch_playlist.return_value = mock_playlist
        mock_processor.get_init_section.return_value = None
        mock_processor.enumerate_segments.return_value = [] # Empty just to skip loop

        # Simulate remux failure
        mock_processor.remux_to_mp4.side_effect = Exception("Remux failed")
        
        client.download_streams("url", output_mp4, skip_remux=False)
        
        mock_processor.remux_to_mp4.assert_called_once()
        mock_processor.reencode_to_mp4.assert_called_once()

    def test_skip_remux_flow(self, client, mock_processor, tmp_path):
        """Test flow when skip_remux is True."""
        output_path = tmp_path / "video.mp4"
        
        mock_playlist = MagicMock()
        mock_playlist.is_variant = False
        mock_processor.fetch_playlist.return_value = mock_playlist
        mock_processor.get_init_section.return_value = None
        mock_processor.enumerate_segments.return_value = []

        result = client.download_streams("url", output_path, skip_remux=True)

        # Expectation: plain .ts stream keeps the .ts extension
        expected_output = output_path.with_suffix(".ts")
        assert result == expected_output

        # Should call concat_to_ts, NOT remux/reencode
        mock_processor.concat_to_ts.assert_called_once()
        mock_processor.remux_to_mp4.assert_not_called()

    def test_download_streams_fmp4_with_init(self, client, mock_processor, tmp_path):
        """Fragmented-MP4 byte-range stream: init fetched first, output is .mp4."""
        output_path = tmp_path / "video"

        mock_playlist = MagicMock()
        mock_playlist.is_variant = False
        mock_playlist.base_uri = "http://example.com/"
        mock_processor.fetch_playlist.return_value = mock_playlist

        # EXT-X-MAP init section (ftyp+moov) and two byte-range fragments of one file
        init = SegmentInfo(-1, "http://example.com/v.cmfv", None, None, None, 0, 0, 899)
        mock_processor.get_init_section.return_value = init
        seg1 = SegmentInfo(0, "http://example.com/v.cmfv", None, None, None, 0, 899, 500)
        seg2 = SegmentInfo(1, "http://example.com/v.cmfv", None, None, None, 0, 1399, 600)
        mock_processor.enumerate_segments.return_value = [seg1, seg2]
        mock_processor.download_segment.return_value = b"x"
        mock_processor.decrypt.side_effect = lambda segment, data: data

        result = client.download_streams(
            "http://example.com/master.m3u8", output_path, skip_remux=False
        )

        # init + both fragments fetched, each with its own byte range
        assert mock_processor.download_segment.call_count == 3
        mock_processor.download_segment.assert_any_call("http://example.com/v.cmfv", 0, 899)
        mock_processor.download_segment.assert_any_call("http://example.com/v.cmfv", 899, 500)

        # fMP4 -> .mp4 output, assembled by binary concat then remux (stream copy)
        assert result.suffix == ".mp4"
        mock_processor.concat_to_ts.assert_called_once()
        mock_processor.remux_to_mp4.assert_called_once()
        mock_processor.reencode_to_mp4.assert_not_called()

    @pytest.fixture
    def separate_audio(self, mock_processor):
        """Master playlist whose audio is a separate track."""
        master = MagicMock(is_variant=True, base_uri="http://example.com/")
        video = MagicMock(is_variant=False, base_uri="http://example.com/")
        audio = MagicMock(is_variant=False, base_uri="http://example.com/")
        playlists = {
            "http://example.com/master.m3u8": master,
            "http://example.com/video.m3u8": video,
            "http://example.com/audio.m3u8": audio,
        }
        segments = {
            id(video): [SegmentInfo(0, "video.cmfv", None, None, None, 0)],
            id(audio): [SegmentInfo(0, "audio.cmfa", None, None, None, 0)],
        }
        mock_processor.fetch_playlist.side_effect = lambda url: playlists[url]
        mock_processor.resolve_variant.return_value = "http://example.com/video.m3u8"
        mock_processor.resolve_audio.return_value = "http://example.com/audio.m3u8"
        mock_processor.get_init_section.return_value = SegmentInfo(-1, "init", None, None, None, 0)
        mock_processor.enumerate_segments.side_effect = lambda playlist, _: segments[id(playlist)]
        mock_processor.download_segment.side_effect = lambda uri, *_: f"[{uri}]".encode()
        mock_processor.decrypt.side_effect = lambda segment, data: data
        mock_processor.write_segment_file.side_effect = HlsProcessor.write_segment_file
        mock_processor.concat_to_ts.side_effect = HlsProcessor.concat_to_ts

    def test_separate_audio_is_merged_into_mp4(
        self, client, mock_processor, separate_audio, tmp_path
    ):
        """Regression for issue 92: the audio track reaches ffmpeg, also on re-encode."""
        merged = []

        def record(video_file: Path, output_mp4: Path, audio_file: Path) -> None:
            merged.append((video_file.read_bytes(), audio_file.read_bytes()))
            if len(merged) == 1:
                raise HlsDownloadError("remux")
            output_mp4.write_bytes(b"merged")

        mock_processor.remux_to_mp4.side_effect = record
        mock_processor.reencode_to_mp4.side_effect = record

        client.download_streams("http://example.com/master.m3u8", tmp_path / "pin.mp4")

        assert merged == [(b"[init][video.cmfv]", b"[init][audio.cmfa]")] * 2

    def test_skip_remux_saves_separate_audio_next_to_video(
        self, client, mock_processor, separate_audio, tmp_path
    ):
        """Without ffmpeg the audio track is kept as its own file."""
        result = client.download_streams(
            "http://example.com/master.m3u8", tmp_path / "pin.mp4", skip_remux=True
        )

        assert result == tmp_path / "pin.mp4"
        assert result.read_bytes() == b"[init][video.cmfv]"
        assert (tmp_path / "pin_audio.mp4").read_bytes() == b"[init][audio.cmfa]"
        mock_processor.remux_to_mp4.assert_not_called()

    def test_skip_remux_saves_no_video_when_audio_is_lost(
        self,
        client: HttpClient,
        mock_processor: MagicMock,
        separate_audio: None,
        tmp_path: Path,
    ) -> None:
        """An existing video means its separate audio track was saved too."""

        def download_segment(uri: str, *_byte_range: int) -> bytes:
            if uri == "audio.cmfa":
                raise HlsDownloadError("connection lost")
            return b"segment"

        mock_processor.download_segment.side_effect = download_segment

        with pytest.raises(HlsDownloadError):
            client.download_streams(
                "http://example.com/master.m3u8", tmp_path / "pin.mp4", skip_remux=True
            )

        assert list(tmp_path.iterdir()) == []

    def test_failed_video_conversion_leaves_no_file(
        self, client: HttpClient, mock_processor: MagicMock, tmp_path: Path
    ) -> None:
        """A half-written MP4 is removed when remux and re-encode both fail."""

        def write_half_then_fail(
            _video_file: Path, output_mp4: Path, audio_file: Path | None = None
        ) -> None:
            output_mp4.write_bytes(b"half")
            raise HlsDownloadError("ffmpeg")

        mock_processor.fetch_playlist.return_value = MagicMock(is_variant=False)
        mock_processor.get_init_section.return_value = None
        mock_processor.enumerate_segments.return_value = []
        mock_processor.remux_to_mp4.side_effect = write_half_then_fail
        mock_processor.reencode_to_mp4.side_effect = write_half_then_fail

        with pytest.raises(HlsDownloadError):
            client.download_streams("http://example.com/video.m3u8", tmp_path / "pin.mp4")

        assert list(tmp_path.iterdir()) == []

    def test_interrupted_download_keeps_existing_file(
        self, client: HttpClient, tmp_path: Path
    ) -> None:
        """A connection lost halfway leaves the previous file and no partial file."""
        image_path = tmp_path / "123.jpg"
        image_path.write_bytes(b"complete")

        def interrupted_chunks(chunk_size: int) -> Generator[bytes]:
            yield b"half"
            raise ConnectionError("connection lost")

        with patch.object(client, "get") as get:
            get.return_value.__enter__.return_value.iter_content = interrupted_chunks
            with pytest.raises(ConnectionError):
                client.download_blob("http://example.com/123.jpg", image_path)

        assert image_path.read_bytes() == b"complete"
        assert list(tmp_path.iterdir()) == [image_path]

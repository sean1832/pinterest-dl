"""Tests for the shared scraper operations."""

from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest

from pinterest_dl.domain.media import PinterestMedia
from pinterest_dl.download.http_client import HttpClient
from pinterest_dl.scrapers import operations


def _image_pin(pin_id: int) -> PinterestMedia:
    return PinterestMedia(
        id=pin_id,
        src=f"https://i.pinimg.com/originals/{pin_id}.jpg",
        alt=None,
        origin=None,
        resolution=(800, 1200),
    )


class TestDownloadMedia:
    """download_media fetches only the files missing from the output directory."""

    @pytest.fixture
    def downloaded_names(self) -> Generator[list[str]]:
        """File names fetched from the network, in completion order."""
        names: list[str] = []

        def download_blob(url: str, output_path: Path, chunk_size: int) -> None:
            names.append(output_path.name)
            output_path.write_bytes(b"new")

        with patch.object(HttpClient, "download_blob", side_effect=download_blob):
            yield names

    def test_skips_existing_file(self, downloaded_names: list[str], tmp_path: Path) -> None:
        (tmp_path / "1.jpg").write_bytes(b"old")
        pins = [_image_pin(1), _image_pin(2)]

        result = operations.download_media(pins, tmp_path, download_streams=False)

        assert downloaded_names == ["2.jpg"]
        assert (tmp_path / "1.jpg").read_bytes() == b"old"
        assert [pin.local_path for pin in result] == [tmp_path / "1.jpg", tmp_path / "2.jpg"]
        assert [pin.was_skipped for pin in result] == [True, False]

    def test_downloads_nothing_when_every_file_exists(
        self, downloaded_names: list[str], tmp_path: Path
    ) -> None:
        (tmp_path / "1.jpg").write_bytes(b"old")

        result = operations.download_media([_image_pin(1)], tmp_path, download_streams=False)

        assert downloaded_names == []
        assert [pin.id for pin in result] == [1]

    def test_overwrite_replaces_existing_file(
        self, downloaded_names: list[str], tmp_path: Path
    ) -> None:
        (tmp_path / "1.jpg").write_bytes(b"old")

        result = operations.download_media(
            [_image_pin(1)], tmp_path, download_streams=False, overwrite=True
        )

        assert downloaded_names == ["1.jpg"]
        assert (tmp_path / "1.jpg").read_bytes() == b"new"
        assert result[0].was_skipped is False

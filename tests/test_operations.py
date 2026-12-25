"""Tests for the shared scraper operations."""

from collections.abc import Generator
from pathlib import Path
from typing import Literal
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


class TestAddCaptions:
    """Captions fill gaps from earlier runs without replacing caption files."""

    @pytest.fixture
    def skipped_pin(self, tmp_path: Path) -> PinterestMedia:
        """Pin whose image was saved by an earlier run."""
        pin = _image_pin(1)
        pin.alt = "a red chair"
        pin.set_local_path(tmp_path / "1.jpg")
        pin.was_skipped = True
        return pin

    @pytest.mark.parametrize("extension", ["txt", "json"])
    def test_keeps_existing_caption_file(
        self, skipped_pin: PinterestMedia, tmp_path: Path, extension: Literal["txt", "json"]
    ) -> None:
        caption_path = tmp_path / f"1.{extension}"
        caption_path.write_text("edited by hand")

        operations.add_captions_to_file([skipped_pin], tmp_path, extension)

        assert caption_path.read_text() == "edited by hand"

    def test_writes_missing_caption_for_skipped_pin(
        self, skipped_pin: PinterestMedia, tmp_path: Path
    ) -> None:
        operations.add_captions_to_file([skipped_pin], tmp_path)

        assert (tmp_path / "1.txt").read_text() == "a red chair"

    def test_replaces_empty_caption_file(self, skipped_pin: PinterestMedia, tmp_path: Path) -> None:
        (tmp_path / "1.txt").touch()

        operations.add_captions_to_file([skipped_pin], tmp_path)

        assert (tmp_path / "1.txt").read_text() == "a red chair"

    def test_overwrite_replaces_existing_caption_file(
        self, skipped_pin: PinterestMedia, tmp_path: Path
    ) -> None:
        (tmp_path / "1.txt").write_text("edited by hand")

        operations.add_captions_to_file([skipped_pin], tmp_path, overwrite=True)

        assert (tmp_path / "1.txt").read_text() == "a red chair"

    def test_writes_metadata_for_skipped_pin(self, skipped_pin: PinterestMedia) -> None:
        with patch.object(operations.media_storage, "write_exif_subject") as write_exif_subject:
            operations.add_captions_to_meta([skipped_pin])

        write_exif_subject.assert_called_once_with(skipped_pin, "a red chair")

    def test_writes_caption_with_emoji_and_chinese(
        self, skipped_pin: PinterestMedia, tmp_path: Path
    ) -> None:
        # cat emoji, Chinese for cat
        skipped_pin.alt = "\U0001f431 \u732b"

        operations.add_captions_to_file([skipped_pin], tmp_path)

        assert (tmp_path / "1.txt").read_text(encoding="utf-8") == "\U0001f431 \u732b"

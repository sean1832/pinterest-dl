"""Tests for CLI utility functions."""

import io
import json
from collections.abc import Generator
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pytest

from pinterest_dl.cli import combine_inputs, get_parser, main, parse_resolution, sanitize_url
from pinterest_dl.domain.media import PinterestMedia
from pinterest_dl.download.http_client import HttpClient
from pinterest_dl.scrapers.api_scraper import ApiScraper


class TestParseResolution:
    """Test resolution parsing function."""

    def test_parse_valid_resolution(self):
        """Test parsing valid resolution string."""
        assert parse_resolution("1920x1080") == (1920, 1080)
        assert parse_resolution("512x512") == (512, 512)
        assert parse_resolution("3840x2160") == (3840, 2160)

    def test_parse_resolution_with_spaces(self):
        """Test parsing resolution with extra spaces."""
        assert parse_resolution("1920 x 1080") == (1920, 1080)

    def test_parse_invalid_resolution_format(self):
        """Test that invalid format raises ValueError."""
        with pytest.raises(ValueError, match="Invalid resolution format"):
            parse_resolution("1920-1080")

        with pytest.raises(ValueError, match="Invalid resolution format"):
            parse_resolution("invalid")

        with pytest.raises(ValueError, match="Invalid resolution format"):
            parse_resolution("1920")


class TestSanitizeUrl:
    """Test URL sanitization function."""

    def test_add_trailing_slash(self):
        """Test that trailing slash is added when missing."""
        assert sanitize_url("https://pinterest.com/pin/123") == "https://pinterest.com/pin/123/"
        assert sanitize_url("https://pinterest.com") == "https://pinterest.com/"

    def test_keep_existing_slash(self):
        """Test that existing trailing slash is preserved."""
        assert sanitize_url("https://pinterest.com/pin/123/") == "https://pinterest.com/pin/123/"
        assert sanitize_url("https://pinterest.com/") == "https://pinterest.com/"

    def test_empty_string(self):
        """Test empty string gets trailing slash."""
        assert sanitize_url("") == "/"


class TestCombineInputs:
    """Test combining inputs from different sources."""

    def test_combine_positionals_only(self):
        """Test combining only positional arguments."""
        result = combine_inputs(["url1", "url2", "url3"], None)
        assert result == ["url1", "url2", "url3"]

    def test_combine_empty_lists(self):
        """Test combining empty lists."""
        result = combine_inputs([], None)
        assert result == []

    def test_combine_with_file(self, tmp_path):
        """Test combining with file input."""
        # Create a test file with URLs
        test_file = tmp_path / "urls.txt"
        test_file.write_text("https://pinterest.com/pin/1/\nhttps://pinterest.com/pin/2/\n")

        result = combine_inputs(["url3"], [str(test_file)])
        assert "https://pinterest.com/pin/1/" in result
        assert "https://pinterest.com/pin/2/" in result
        assert "url3" in result

    def test_combine_skip_empty_lines(self, tmp_path):
        """Test that empty lines in file are skipped."""
        test_file = tmp_path / "urls.txt"
        test_file.write_text("url1\n\nurl2\n  \nurl3")

        result = combine_inputs([], [str(test_file)])
        assert result == ["url1", "url2", "url3"]


class TestJsonMode:
    def test_parser_accepts_json_flag(self):
        parser = get_parser()

        assert parser.parse_args(["scrape", "--json", "url"]).json is True
        assert parser.parse_args(["search", "--json", "cats"]).json is True
        assert parser.parse_args(["download", "--json", "cache.json"]).json is True

    def test_scrape_json_mode_prints_structured_json(self):
        media = PinterestMedia(
            id=123,
            src="https://i.pinimg.com/test.jpg",
            alt="caption",
            origin="https://www.pinterest.com/pin/123/",
            resolution=(1200, 1800),
        )
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch("sys.argv", ["pinterest-dl", "scrape", "--json", "https://www.pinterest.com/pin/123/"]),
            patch("pinterest_dl.cli.PinterestDL") as dl,
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            dl.with_api.return_value.with_cookies_path.return_value.scrape.return_value = [media]
            main()

        payload = json.loads(stdout.getvalue())
        assert payload["command"] == "scrape"
        assert payload["results"][0]["input"] == "https://www.pinterest.com/pin/123/"
        assert payload["results"][0]["items"][0]["id"] == 123
        assert stderr.getvalue() == ""

    def test_search_json_mode_sends_errors_to_stderr(self):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with (
            patch("sys.argv", ["pinterest-dl", "search", "--json", "cats"]),
            patch("pinterest_dl.cli.PinterestDL") as dl,
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            dl.with_api.return_value.with_cookies_path.return_value.search.side_effect = RuntimeError("boom")
            with pytest.raises(SystemExit) as exc:
                main()

        assert exc.value.code == 1
        assert stdout.getvalue() == ""
        assert json.loads(stderr.getvalue()) == {"error": "boom"}


class TestDownloadCommand:
    """The `download` subcommand re-downloads media from a cached JSON file."""

    @staticmethod
    def _write_cache(tmp_path, resolutions):
        items = [
            {
                "id": i,
                "src": f"https://i.pinimg.com/originals/{i}.jpg",
                "alt": f"pin {i}",
                "origin": f"https://www.pinterest.com/pin/{i}/",
                "resolution": {"x": x, "y": y},
            }
            for i, (x, y) in enumerate(resolutions, start=1)
        ]
        cache = tmp_path / "cache.json"
        cache.write_text(json.dumps(items))
        return cache

    @staticmethod
    def _fake_download(media, output_dir, *args, **kwargs):
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        for item in media:
            item.local_path = out / f"{item.id}.jpg"
            item.local_path.write_bytes(b"jpg")
        return media

    def _run(self, argv):
        stdout = io.StringIO()
        with (
            patch("sys.argv", ["pinterest-dl", *argv]),
            patch("pinterest_dl.cli.operations.download_media", side_effect=self._fake_download),
            redirect_stdout(stdout),
            redirect_stderr(io.StringIO()),
        ):
            main()
        return json.loads(stdout.getvalue())

    def test_download_without_resolution_keeps_everything(self, tmp_path):
        cache = self._write_cache(tmp_path, [(800, 1200), (300, 300)])
        out = tmp_path / "out"

        payload = self._run(["download", str(cache), "-o", str(out), "--json"])

        assert payload["command"] == "download"
        assert [item["id"] for item in payload["items"]] == [1, 2]
        assert sorted(p.name for p in out.iterdir()) == ["1.jpg", "2.jpg"]

    def test_download_with_resolution_prunes_smaller_media(self, tmp_path):
        cache = self._write_cache(tmp_path, [(800, 1200), (300, 300)])
        out = tmp_path / "out"

        payload = self._run(["download", str(cache), "-o", str(out), "-r", "512x512", "--json"])

        assert [item["id"] for item in payload["items"]] == [1]
        assert [p.name for p in out.iterdir()] == ["1.jpg"]


PIN_URL = "https://www.pinterest.com/pin/1/"


class TestExistingFiles:
    """Every download command skips existing files unless --overwrite is set."""

    @pytest.fixture(autouse=True)
    def offline_pinterest(self) -> Generator[None]:
        """Pinterest that always returns pins 1 and 2."""

        def two_pins(*_args: object, **_kwargs: object) -> list[PinterestMedia]:
            pins = []
            for pin_id in (1, 2):
                pins.append(
                    PinterestMedia(
                        id=pin_id,
                        src=f"https://i.pinimg.com/originals/{pin_id}.jpg",
                        alt="new caption",
                        origin=None,
                        resolution=(800, 1200),
                    )
                )
            return pins

        def download_blob(url: str, output_path: Path, chunk_size: int) -> None:
            output_path.write_text("new")

        with (
            patch.object(ApiScraper, "scrape", side_effect=two_pins),
            patch.object(ApiScraper, "related", side_effect=two_pins),
            patch.object(ApiScraper, "search", side_effect=two_pins),
            patch.object(HttpClient, "download_blob", side_effect=download_blob),
        ):
            yield

    @pytest.fixture
    def output_dir(self, tmp_path: Path) -> Path:
        """Directory where an earlier run saved pin 1 and its caption."""
        output_dir = tmp_path / "out"
        output_dir.mkdir()
        (output_dir / "1.jpg").write_text("old")
        (output_dir / "1.txt").write_text("old caption")
        return output_dir

    @staticmethod
    def _run(command: list[str], output_dir: Path, *flags: str) -> tuple[str, str]:
        """Run a command and return its stdout and stderr."""
        if command == ["download"]:
            cache_path = output_dir.parent / "cache.json"
            pins = ApiScraper.scrape(None, PIN_URL, 2)
            cache_path.write_text(json.dumps([pin.to_dict() for pin in pins]))
            command = ["download", str(cache_path)]

        argv = ["pinterest-dl", *command, "-o", str(output_dir), "--caption", "txt", *flags]
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
            main()
        return stdout.getvalue(), stderr.getvalue()

    COMMANDS = [
        ["scrape", PIN_URL, "-n", "2"],
        ["scrape", PIN_URL, "-n", "2", "--related-only"],
        ["search", "cats", "-n", "2"],
        ["download"],
    ]

    @pytest.mark.parametrize("command", COMMANDS)
    def test_skips_existing_files_by_default(self, command: list[str], output_dir: Path) -> None:
        stdout, _ = self._run(command, output_dir)

        assert "downloaded=1 skipped=1 (use --overwrite to replace)\n" in stdout
        assert (output_dir / "1.jpg").read_text() == "old"
        assert (output_dir / "1.txt").read_text() == "old caption"
        assert (output_dir / "2.jpg").read_text() == "new"
        assert (output_dir / "2.txt").read_text() == "new caption"

    @pytest.mark.parametrize("command", COMMANDS)
    def test_overwrite_replaces_files_and_captions(
        self, command: list[str], output_dir: Path
    ) -> None:
        stdout, _ = self._run(command, output_dir, "--overwrite")

        assert "downloaded=2 skipped=0\n" in stdout
        assert (output_dir / "1.jpg").read_text() == "new"
        assert (output_dir / "1.txt").read_text() == "new caption"

    @pytest.mark.parametrize("command", COMMANDS)
    def test_json_mode_keeps_summary_out_of_stdout(
        self, command: list[str], output_dir: Path
    ) -> None:
        stdout, stderr = self._run(command, output_dir, "--json")

        assert json.loads(stdout)["command"] == command[0]
        assert "downloaded=1 skipped=1" in stderr

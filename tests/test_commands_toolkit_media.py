from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.toolkit.media import (
    MediaInfo,
    download_media,
    inspect_media,
)


class FakeYoutubeDL:
    instances: list["FakeYoutubeDL"] = []
    metadata = {
        "title": "Example title",
        "extractor_key": "Youtube",
        "duration": 123,
        "thumbnail": "https://img.example/thumb.jpg",
        "formats": [{"height": 360}, {"height": 720}, {"height": None}],
        "_filename": "/tmp/example.mp4",
    }

    def __init__(self, options: dict[str, object]) -> None:
        self.options = options
        self.instances.append(self)

    def __enter__(self) -> "FakeYoutubeDL":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def extract_info(self, _url: str, download: bool = False) -> dict[str, object]:
        self.download = download
        return self.metadata


class TestToolkitMedia(unittest.TestCase):
    def setUp(self) -> None:
        FakeYoutubeDL.instances.clear()

    @patch("system_logic.commands.toolkit.media._youtube_dl", return_value=FakeYoutubeDL)
    def test_inspect_reads_metadata_and_formats(self, _mock_loader: object) -> None:
        info = inspect_media("https://www.youtube.com/watch?v=abc", youtube_only=True)
        self.assertEqual(
            info,
            MediaInfo(
                "Example title",
                "Youtube",
                123,
                "https://img.example/thumb.jpg",
                (360, 720),
            ),
        )

    @patch("system_logic.commands.toolkit.media._youtube_dl", return_value=FakeYoutubeDL)
    def test_video_download_uses_custom_name_and_quality_cap(self, _mock_loader: object) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = download_media(
                "https://youtu.be/abc",
                action="video",
                output_dir=temp_dir,
                output_name="My video",
                quality=720,
                youtube_only=True,
            )
        options = FakeYoutubeDL.instances[-1].options
        self.assertTrue(str(options["outtmpl"]).endswith("My video.%(ext)s"))
        self.assertIn("height<=720", str(options["format"]))
        self.assertEqual(result["status"], "ok")

    @patch("system_logic.commands.toolkit.media._youtube_dl", return_value=FakeYoutubeDL)
    def test_audio_and_thumbnail_are_explicit_youtube_actions(self, _mock_loader: object) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            download_media("https://youtube.com/watch?v=abc", action="audio", output_dir=temp_dir)
            options = FakeYoutubeDL.instances[-1].options
            self.assertEqual(options["format"], "bestaudio/best")
            self.assertEqual(options["postprocessors"][0]["preferredcodec"], "mp3")
            with self.assertRaises(ValueError):
                download_media("https://youtube.com/watch?v=abc", action="thumbnail")
            download_media(
                "https://youtube.com/watch?v=abc",
                action="thumbnail",
                output_dir=temp_dir,
                youtube_only=True,
            )
            self.assertTrue(FakeYoutubeDL.instances[-1].options["writethumbnail"])

    def test_rejects_private_and_non_youtube_urls_without_network(self) -> None:
        for url, youtube_only in (
            ("http://127.0.0.1/video", False),
            ("https://example.com/video", True),
            ("file:///etc/passwd", False),
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                inspect_media(url, youtube_only=youtube_only)

    def test_rejects_invalid_action_and_quality_without_network(self) -> None:
        with patch("system_logic.commands.toolkit.media._youtube_dl", return_value=FakeYoutubeDL):
            with tempfile.TemporaryDirectory() as temp_dir:
                with self.assertRaises(ValueError):
                    download_media("https://youtube.com/watch?v=abc", action="unknown", output_dir=temp_dir)
                with self.assertRaises(ValueError):
                    download_media("https://youtube.com/watch?v=abc", action="video", quality=100, output_dir=temp_dir)

    @patch("system_logic.commands.toolkit.media._youtube_dl")
    def test_unsupported_extractor_error_becomes_friendly_runtime_error(self, loader: object) -> None:
        class BrokenYoutubeDL(FakeYoutubeDL):
            def extract_info(self, _url: str, download: bool = False) -> dict[str, object]:
                raise RuntimeError("ERROR: Unsupported URL: https://unsupported.example/watch")

        loader.return_value = BrokenYoutubeDL
        with self.assertRaisesRegex(RuntimeError, "Situs ini belum didukung"):
            inspect_media("https://unsupported.example/watch")


if __name__ == "__main__":
    unittest.main()

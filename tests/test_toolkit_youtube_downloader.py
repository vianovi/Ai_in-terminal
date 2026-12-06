from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.toolkit.youtube_downloader import (
    YouTubeVideo,
    download_youtube,
)
from system_logic.commands.toolkit.progress import download_progress, ytdlp_progress_hook


class FakeYoutubeDL:
    instances: list["FakeYoutubeDL"] = []

    def __init__(self, options: dict[str, object]) -> None:
        self.options = options
        self.instances.append(self)

    def __enter__(self) -> "FakeYoutubeDL":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def extract_info(self, _url: str, download: bool = False) -> dict[str, object]:
        self.assert_download = download
        hooks = self.options.get("progress_hooks", [])
        if hooks:
            hooks[0]({
                "status": "downloading",
                "filename": "/tmp/Video.mp4",
                "total_bytes": 1024,
                "downloaded_bytes": 512,
            })
        template = str(self.options["outtmpl"])
        extension = "mp3" if "postprocessors" in self.options else "mp4"
        output = Path(template.replace("%(ext)s", extension))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"local-test")
        return {"title": "Test video", "id": "video-id", "filepath": str(output)}

    def prepare_filename(self, info: dict[str, object]) -> str:
        return str(info["filepath"])


class TestToolkitYoutubeDownloader(unittest.TestCase):
    def setUp(self) -> None:
        FakeYoutubeDL.instances.clear()

    def test_download_bar_tracks_total_bytes_and_transfer_speed_columns(self) -> None:
        progress = download_progress()
        task_id = progress.add_task("Video MP4", total=None)
        hook = ytdlp_progress_hook(progress, task_id, "Video MP4")
        hook({
            "status": "downloading",
            "filename": "/tmp/video.mp4",
            "total_bytes": 2048,
            "downloaded_bytes": 512,
        })
        task = progress.tasks[0]
        self.assertEqual((task.total, task.completed), (2048, 512))
        self.assertIsNone(progress.columns[1].bar_width)
        self.assertTrue(any(column.__class__.__name__ == "TransferSpeedColumn" for column in progress.columns))

    @patch("system_logic.commands.toolkit.youtube_downloader._youtube_dl", return_value=FakeYoutubeDL)
    def test_quality_mp4_uses_yt_dlp_progress_hook_and_source_name(self, _loader: object) -> None:
        video = YouTubeVideo("https://youtu.be/id", "Test video", "id", 100, (360, 720))
        with self.subTest("quality mode"), patch("tempfile.gettempdir", return_value="/tmp"):
            import tempfile

            with tempfile.TemporaryDirectory() as directory:
                result = download_youtube(
                    video,
                    media_type="video",
                    output_name="Test video",
                    output_dir=directory,
                    quality=720,
                    video_mode="quality",
                )
                self.assertEqual(result.name, "Test video.mp4")
                options = FakeYoutubeDL.instances[-1].options
                self.assertIn("height<=720", str(options["format"]))
                self.assertIn("progress_hooks", options)
                self.assertTrue(FakeYoutubeDL.instances[-1].assert_download)

    @patch("system_logic.commands.toolkit.youtube_downloader._youtube_dl", return_value=FakeYoutubeDL)
    def test_audio_mode_produces_mp3_with_prototype_postprocessor(self, _loader: object) -> None:
        import tempfile

        video = YouTubeVideo("https://youtu.be/id", "Test video", "id", 100, (360,))
        with tempfile.TemporaryDirectory() as directory:
            result = download_youtube(
                video,
                media_type="audio",
                output_name="Test video",
                output_dir=directory,
            )
            options = FakeYoutubeDL.instances[-1].options
            self.assertEqual(result.suffix, ".mp3")
            self.assertEqual(options["format"], "bestaudio/best")
            self.assertEqual(options["postprocessors"][0]["preferredcodec"], "mp3")


if __name__ == "__main__":
    unittest.main()

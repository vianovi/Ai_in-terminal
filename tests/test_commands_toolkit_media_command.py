from __future__ import annotations

import unittest
from unittest.mock import patch

from system_logic.commands.toolkit.media import MediaInfo
from system_logic.commands.toolkit.media_command import handle


class TestToolkitMediaCommand(unittest.TestCase):
    @patch("system_logic.commands.toolkit.media_command.print_success")
    @patch("system_logic.commands.toolkit.media_command.download_media")
    @patch("system_logic.commands.toolkit.media_command.inspect_media")
    @patch("system_logic.commands.toolkit.media_command.prompt_text", side_effect=["3", "", ""])
    def test_youtube_thumbnail_flow_asks_after_url_is_read(
        self, mock_prompt, mock_inspect, mock_download, _mock_success
    ) -> None:
        mock_inspect.return_value = MediaInfo("Source title", "Youtube", 60, "", (360, 720))
        mock_download.return_value = {"status": "ok", "output": "/tmp/thumb.webp", "output_dir": "/tmp"}

        result = handle(["--yt", "https://youtu.be/video"], {})

        self.assertEqual(result, 0)
        mock_inspect.assert_called_once_with("https://youtu.be/video", youtube_only=True)
        mock_download.assert_called_once()
        self.assertEqual(mock_download.call_args.kwargs["action"], "thumbnail")
        self.assertIsNone(mock_download.call_args.kwargs["output_name"])
        self.assertEqual(mock_prompt.call_count, 3)

    @patch("system_logic.commands.toolkit.media_command.print_brief_error")
    def test_unknown_option_stops_before_network(self, mock_error) -> None:
        with patch("system_logic.commands.toolkit.media_command.inspect_media") as inspect:
            result = handle(["--mystery", "https://example.com/video"], {})
        self.assertEqual(result, 2)
        mock_error.assert_called_once()
        inspect.assert_not_called()


if __name__ == "__main__":
    unittest.main()

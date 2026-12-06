from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.toolkit.engine_router import (
    _concise_error,
    download_with_gallery_dl,
    select_engine,
)


class TestToolkitEngineRouter(unittest.TestCase):
    def test_known_file_hosts_select_gallery_dl(self) -> None:
        self.assertEqual(
            select_engine("https://mixdrop.top/f/dkrxex4vbnlj19"),
            "gallery-dl",
        )
        self.assertEqual(
            select_engine("https://cold-eu-par-3.gofile.io/download/web/id/file.rar"),
            "gallery-dl",
        )

    def test_unrecognized_or_lookalike_hosts_keep_auto_routing(self) -> None:
        self.assertEqual(select_engine("https://youtube.com/watch?v=abc"), "auto")
        self.assertEqual(select_engine("https://mixdrop.top.attacker.test/f/id"), "auto")

    @patch("system_logic.commands.toolkit.engine_router._run_gallery_dl")
    @patch("system_logic.commands.toolkit.engine_router.shutil.which", return_value="/usr/bin/gallery-dl")
    def test_gallery_dl_receives_url_and_user_selected_folder_as_argv(
        self, _which: object, run: object
    ) -> None:
        run.return_value = type("Completed", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        result = download_with_gallery_dl("https://mixdrop.top/f/id", "/tmp/target folder")
        self.assertEqual(result, {"status": "ok", "output_dir": "/tmp/target folder"})
        run.assert_called_once_with(
            ["/usr/bin/gallery-dl", "--directory", "/tmp/target folder", "https://mixdrop.top/f/id"],
            Path("/tmp/target folder"),
        )

    @patch("system_logic.commands.toolkit.engine_router._run_gallery_dl")
    @patch("system_logic.commands.toolkit.engine_router.shutil.which", return_value="/usr/bin/gallery-dl")
    def test_gofile_shard_link_is_normalized_to_extractor_supported_share_url(
        self, _which: object, run: object
    ) -> None:
        run.return_value = type("Completed", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        download_with_gallery_dl(
            "https://cold-eu-par-3.gofile.io/download/web/a8b49820-be9d-46e9-abc3-ec8f8bbc5725/file.rar",
            "/tmp/target",
        )
        self.assertEqual(
            run.call_args.args[0][-1],
            "https://gofile.io/d/a8b49820-be9d-46e9-abc3-ec8f8bbc5725",
        )

    def test_error_renderer_removes_traceback_noise(self) -> None:
        diagnostic = _concise_error(
            'Traceback (most recent call last):\n  File "module.py", line 1\nERROR: HTTP 403 Forbidden'
        )
        self.assertEqual(diagnostic, "HTTP 403 Forbidden")


if __name__ == "__main__":
    unittest.main()

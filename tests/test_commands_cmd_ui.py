"""
Unit tests untuk system_logic.commands.cmd.ui
"""
import io
import unittest
from unittest.mock import patch

import system_logic.commands.cmd.ui as cmd_ui


class TestCmdUI(unittest.TestCase):
    def test_persona(self):
        name_api, emo_api = cmd_ui._persona("api")
        self.assertEqual(name_api, "Sili Pinter")
        self.assertEqual(emo_api, "💍")

        name_loc, emo_loc = cmd_ui._persona("local")
        self.assertEqual(name_loc, "Sili AI")
        self.assertEqual(emo_loc, "🌿")

        name_def, emo_def = cmd_ui._persona("unknown")
        self.assertEqual(name_def, "Sili AI")
        self.assertEqual(emo_def, "🌿")

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_help(self, mock_stdout):
        cmd_ui.print_help()
        out = mock_stdout.getvalue()
        self.assertIn("Cara pakai", out)
        self.assertIn("cmd", out)
        self.assertIn("run", out)
        self.assertIn("copy", out)
        self.assertIn("edit", out)
        self.assertIn("cancel", out)

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_render_blocks_api_full(self, mock_stdout):
        cmd_ui.render_blocks(
            purpose="Menampilkan daftar file",
            command="ls -la",
            risk="Aman, read-only",
            backend="api"
        )
        out = mock_stdout.getvalue()
        self.assertIn("Sili Pinter", out)
        self.assertIn("Menampilkan daftar file", out)
        self.assertIn("ls -la", out)
        self.assertIn("Aman, read-only", out)

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_render_blocks_local_empty_command_and_risk(self, mock_stdout):
        cmd_ui.render_blocks(
            purpose="",
            command="",
            risk="",
            backend="local"
        )
        out = mock_stdout.getvalue()
        self.assertIn("Sili AI", out)
        self.assertIn("(kosong — lihat pesan error di atas)", out)
        self.assertIn("Risiko tidak dijelaskan.", out)


if __name__ == '__main__':
    unittest.main()

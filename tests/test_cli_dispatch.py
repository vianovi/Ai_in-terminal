from __future__ import annotations

import io
import sys
import unittest
from unittest.mock import patch

import system_logic.app.bridge as bridge


class TestCLIDispatch(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "backend_mode": "auto",
            "ollama": {"host": "http://localhost:11434", "active_model_ask": "llama3:8b"},
            "api": {"provider": "gemini", "active_model": "gemini-2.5-flash"},
        }

    def test_dispatch_empty_or_help(self) -> None:
        """Empty argv or help flags should return status 2 and print help message."""
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            res_empty = bridge.dispatch([], self.cfg)
            self.assertEqual(res_empty, 2)
            self.assertIn("Format penggunaan:", mock_out.getvalue())

        with patch("sys.stdout", new_callable=io.StringIO) as mock_out:
            res_help = bridge.dispatch(["--help"], self.cfg)
            self.assertEqual(res_help, 2)
            self.assertIn("Format penggunaan:", mock_out.getvalue())

    @patch("system_logic.commands.ask.command.handle")
    def test_dispatch_ask(self, mock_handle) -> None:
        mock_handle.return_value = 0
        res = bridge.dispatch(["ask", "siapa namamu?"], self.cfg)
        self.assertEqual(res, 0)
        mock_handle.assert_called_once_with(["siapa namamu?"], self.cfg)

    @patch("system_logic.commands.cmd.command.handle")
    def test_dispatch_cmd(self, mock_handle) -> None:
        mock_handle.return_value = 0
        res = bridge.dispatch(["cmd", "cek disk space"], self.cfg)
        self.assertEqual(res, 0)
        mock_handle.assert_called_once_with(["cek disk space"], self.cfg)

    @patch("system_logic.commands.ai.command.handle")
    def test_dispatch_ai(self, mock_handle) -> None:
        mock_handle.return_value = 0
        res = bridge.dispatch(["ai", "status"], self.cfg)
        self.assertEqual(res, 0)
        mock_handle.assert_called_once_with(["status"], self.cfg)

    @patch("system_logic.commands.xray.command.handle")
    def test_dispatch_xray(self, mock_handle) -> None:
        mock_handle.return_value = 0
        res = bridge.dispatch(["xray", "osint", "ip", "8.8.8.8"], self.cfg)
        self.assertEqual(res, 0)
        mock_handle.assert_called_once_with(["osint", "ip", "8.8.8.8"], self.cfg)

    def test_dispatch_unknown_command(self) -> None:
        with patch("sys.stdout", new_callable=io.StringIO) as mock_out, \
             patch("sys.stderr", new_callable=io.StringIO) as mock_err:
            res = bridge.dispatch(["nonexistent_cmd"], self.cfg)
            self.assertEqual(res, 2)
            self.assertIn("tidak dikenal", mock_err.getvalue())


if __name__ == "__main__":
    unittest.main()

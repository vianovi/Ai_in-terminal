import unittest
from unittest.mock import MagicMock, patch

import system_logic.commands.ai.command as target_module


class TestCommandsAiCommand(unittest.TestCase):
    def setUp(self):
        self.cfg = {"mock": True}

    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    @patch("system_logic.commands.ai.subcommands.registry.dispatch")
    def test_handle_empty_argv_dispatches_help(self, mock_dispatch):
        mock_dispatch.return_value = 0
        rc = target_module.handle([], self.cfg)
        self.assertEqual(rc, 0)
        mock_dispatch.assert_called_once_with("help", [], self.cfg)

    @patch("system_logic.commands.ai.subcommands.registry.dispatch")
    @patch("system_logic.commands.ai.subcommands.registry.exists")
    def test_handle_aliases(self, mock_exists, mock_dispatch):
        mock_exists.return_value = True
        mock_dispatch.return_value = 0

        # Test -h -> help
        rc = target_module.handle(["-h"], self.cfg)
        self.assertEqual(rc, 0)
        mock_dispatch.assert_called_with("help", [], self.cfg)

        # Test --help -> help
        rc = target_module.handle(["--help"], self.cfg)
        self.assertEqual(rc, 0)
        mock_dispatch.assert_called_with("help", [], self.cfg)

        # Test --status -> status
        rc = target_module.handle(["--status"], self.cfg)
        self.assertEqual(rc, 0)
        mock_dispatch.assert_called_with("status", [], self.cfg)

    @patch("system_logic.commands.ai.subcommands.registry.dispatch")
    @patch("system_logic.commands.ai.subcommands.registry.exists")
    def test_handle_known_subcommand(self, mock_exists, mock_dispatch):
        mock_exists.return_value = True
        mock_dispatch.return_value = 0

        rc = target_module.handle(["run", "list"], self.cfg)
        self.assertEqual(rc, 0)
        mock_dispatch.assert_called_once_with("run", ["list"], self.cfg)

    @patch("system_logic.commands.ai.ui.unknown_subcommand")
    @patch("system_logic.commands.ai.subcommands.registry.exists")
    def test_handle_unknown_subcommand(self, mock_exists, mock_unknown):
        mock_exists.return_value = False

        rc = target_module.handle(["nonexistent_subcmd"], self.cfg)
        self.assertEqual(rc, 2)
        mock_unknown.assert_called_once_with("nonexistent_subcmd")


if __name__ == "__main__":
    unittest.main()

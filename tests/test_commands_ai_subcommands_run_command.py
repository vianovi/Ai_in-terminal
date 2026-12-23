import inspect
import typing
import unittest
from unittest.mock import MagicMock, patch

import system_logic.commands.ai.command as ai_command
import system_logic.commands.ai.subcommands.run.command as target_module


class TestCommandsAiSubcommandsRunCommand(unittest.TestCase):
    def setUp(self):
        self.sample_profiles = [
            {"name": "daily_start", "description": "Daily startup routines", "steps": []},
            {"name": "dev", "description": "Development environment", "steps": [{"cmd": "echo dev"}]},
        ]
        self.sample_data = {"version": 1, "profiles": self.sample_profiles}
        self.cfg = {"verbose": False}

    def test_basic_import(self):
        """Verifikasi bahwa modul dapat diimpor dengan benar."""
        self.assertIsNotNone(target_module)

    def test_type_annotations_stage2_fix(self):
        """
        Verifikasi type annotations dari handle(argv, cfg) -> int.
        Memverifikasi perbaikan Stage 2 di mana argv bertipe list[str] (bukan list[Any]).
        """
        type_hints = typing.get_type_hints(target_module.handle)
        self.assertIn("argv", type_hints)
        self.assertIn("cfg", type_hints)
        self.assertIn("return", type_hints)

        self.assertEqual(type_hints["argv"], list[str])
        self.assertEqual(type_hints["cfg"], dict[str, typing.Any])
        self.assertIs(type_hints["return"], int)

        sig = inspect.signature(target_module.handle)
        params = list(sig.parameters.keys())
        self.assertEqual(params, ["argv", "cfg"])

    def test_find_profile(self):
        """Verifikasi fungsi find_profile dengan profil ada, tidak ada, dan data kosong."""
        p = target_module.find_profile(self.sample_data, "dev")
        self.assertIsNotNone(p)
        self.assertEqual(p["name"], "dev")

        p_not_found = target_module.find_profile(self.sample_data, "non_existent")
        self.assertIsNone(p_not_found)

        p_empty = target_module.find_profile({}, "dev")
        self.assertIsNone(p_empty)

        p_none_profiles = target_module.find_profile({"profiles": []}, "dev")
        self.assertIsNone(p_none_profiles)

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_storage_load_error(self, mock_load, mock_err):
        """Verifikasi jika storage.load_profiles gagal memuat profil."""
        mock_load.return_value = ({}, "Permission denied loading config")

        rc = target_module.handle(["list"], self.cfg)

        self.assertEqual(rc, 2)
        mock_err.assert_called_once_with("Permission denied loading config")

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_help")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_empty_argv_prints_help(self, mock_load, mock_help):
        """Verifikasi pemanggilan tanpa argv menampilkan help dan return 0."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle([], self.cfg)

        self.assertEqual(rc, 0)
        mock_help.assert_called_once()

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_help")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_help_arguments(self, mock_load, mock_help):
        """Verifikasi opsi bantuan: help, --help, -h (termasuk case dan spasi)."""
        mock_load.return_value = (self.sample_data, "")

        for flag in ["help", "--help", "-h", "  HELP  ", "-H"]:
            mock_help.reset_mock()
            rc = target_module.handle([flag], self.cfg)
            self.assertEqual(rc, 0)
            mock_help.assert_called_once()

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_list")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_list(self, mock_load, mock_print_list):
        """Verifikasi aksi list menampilkan profil yang tersedia."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["list"], self.cfg)

        self.assertEqual(rc, 0)
        mock_print_list.assert_called_once_with(self.sample_profiles)

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_list")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_list_empty_profiles(self, mock_load, mock_print_list):
        """Verifikasi aksi list ketika tidak ada profile."""
        mock_load.return_value = ({}, "")

        rc = target_module.handle(["list"], self.cfg)

        self.assertEqual(rc, 0)
        mock_print_list.assert_called_once_with([])

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_history")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.read_history")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_history(self, mock_load, mock_read_hist, mock_print_hist):
        """Verifikasi aksi history membaca riwayat dan menampilkannya."""
        mock_load.return_value = (self.sample_data, "")
        fake_hist = [{"time": "2026-09-27T00:00:00", "profile": "dev", "result": "success", "code": 0}]
        mock_read_hist.return_value = fake_hist

        rc = target_module.handle(["history"], self.cfg)

        self.assertEqual(rc, 0)
        mock_read_hist.assert_called_once()
        mock_print_hist.assert_called_once_with(fake_hist)

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_show_missing_name(self, mock_load, mock_err):
        """Verifikasi show tanpa argumen nama profil mengembalikan error code 2."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["show"], self.cfg)

        self.assertEqual(rc, 2)
        mock_err.assert_called_once_with("Usage: ai run show <name>")

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_show")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_show_existing_profile(self, mock_load, mock_print_show):
        """Verifikasi show dengan nama profil yang ada menampilkan detail profil."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["show", "dev"], self.cfg)

        self.assertEqual(rc, 0)
        mock_print_show.assert_called_once_with(self.sample_profiles[1])

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_show_non_existent_profile(self, mock_load, mock_err):
        """Verifikasi show dengan nama profil tidak ditemukan mencetak pesan error."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["show", "ghost"], self.cfg)

        self.assertEqual(rc, 0)
        mock_err.assert_called_once_with("Profile not found.")

    @patch("system_logic.commands.ai.subcommands.run.command.session.execute_session_control")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_with_target(self, mock_load, mock_exec_session):
        """Verifikasi kill_all dengan target nama profil eksplisit."""
        mock_load.return_value = (self.sample_data, "")
        mock_exec_session.return_value = 0

        rc = target_module.handle(["kill_all", "dev"], self.cfg)

        self.assertEqual(rc, 0)
        mock_exec_session.assert_called_once_with(self.sample_profiles[1], wait_mode=False, force=False)

    @patch("system_logic.commands.ai.subcommands.run.command.session.execute_session_control")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_closed_app_with_wait_and_force(self, mock_load, mock_exec_session):
        """Verifikasi closed_app mengaktifkan wait_mode=True dan --yes mengaktifkan force=True."""
        mock_load.return_value = (self.sample_data, "")
        mock_exec_session.return_value = 0

        rc = target_module.handle(["closed_app", "dev", "--yes"], self.cfg)

        self.assertEqual(rc, 0)
        mock_exec_session.assert_called_once_with(self.sample_profiles[1], wait_mode=True, force=True)

    @patch("system_logic.commands.ai.subcommands.run.command.session.execute_session_control")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_fallback_to_daily_start(self, mock_load, mock_exec_session):
        """Verifikasi kill_all tanpa target jatuh kembali ke daily_start jika tersedia."""
        mock_load.return_value = (self.sample_data, "")
        mock_exec_session.return_value = 0

        rc = target_module.handle(["kill_all"], self.cfg)

        self.assertEqual(rc, 0)
        mock_exec_session.assert_called_once_with(self.sample_profiles[0], wait_mode=False, force=False)

    @patch("system_logic.commands.ai.subcommands.run.command.session.execute_session_control")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_fallback_first_profile(self, mock_load, mock_exec_session):
        """Verifikasi kill_all tanpa target jatuh kembali ke profil pertama jika daily_start tidak ada."""
        profs = [{"name": "backend", "steps": []}]
        mock_load.return_value = ({"profiles": profs}, "")
        mock_exec_session.return_value = 0

        rc = target_module.handle(["kill_all"], self.cfg)

        self.assertEqual(rc, 0)
        mock_exec_session.assert_called_once_with(profs[0], wait_mode=False, force=False)

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_not_found(self, mock_load, mock_err):
        """Verifikasi kill_all mengembalikan error jika target tidak ditemukan."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["kill_all", "unknown_profile"], self.cfg)

        self.assertEqual(rc, 2)
        mock_err.assert_called_once_with("Target profile not found.")

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_no_profiles_at_all(self, mock_load, mock_err):
        """Verifikasi kill_all mengembalikan error jika tidak ada profile sama sekali."""
        mock_load.return_value = ({"profiles": []}, "")

        rc = target_module.handle(["kill_all"], self.cfg)

        self.assertEqual(rc, 2)
        mock_err.assert_called_once_with("Target profile not found.")

    @patch("system_logic.commands.ai.subcommands.run.command.session.execute_session_control")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_kill_all_with_flag_only(self, mock_load, mock_exec_session):
        """Verifikasi argumen flag (--yes) di posisi kedua tidak dianggap sebagai nama target."""
        mock_load.return_value = (self.sample_data, "")
        mock_exec_session.return_value = 0

        rc = target_module.handle(["kill_all", "--yes"], self.cfg)

        self.assertEqual(rc, 0)
        mock_exec_session.assert_called_once_with(self.sample_profiles[0], wait_mode=False, force=True)

    @patch("system_logic.commands.ai.subcommands.run.command.executor.run_profile")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_run_profile_normal(self, mock_load, mock_run_prof):
        """Verifikasi eksekusi profil langsung dengan is_dry=False."""
        mock_load.return_value = (self.sample_data, "")
        mock_run_prof.return_value = 0

        rc = target_module.handle(["dev"], self.cfg)

        self.assertEqual(rc, 0)
        mock_run_prof.assert_called_once_with(self.sample_profiles[1], is_dry=False)

    @patch("system_logic.commands.ai.subcommands.run.command.executor.run_profile")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_run_profile_dry_run(self, mock_load, mock_run_prof):
        """Verifikasi flag --dry mengaktifkan is_dry=True saat menjalankan profil."""
        mock_load.return_value = (self.sample_data, "")
        mock_run_prof.return_value = 0

        rc = target_module.handle(["dev", "--dry"], self.cfg)

        self.assertEqual(rc, 0)
        mock_run_prof.assert_called_once_with(self.sample_profiles[1], is_dry=True)

    @patch("system_logic.commands.ai.subcommands.run.command.ansi.print_brief_error")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_handle_unknown_action(self, mock_load, mock_err):
        """Verifikasi aksi / profil yang tidak diketahui menghasilkan pesan error dan rc=2."""
        mock_load.return_value = (self.sample_data, "")

        rc = target_module.handle(["unrecognized_action"], self.cfg)

        self.assertEqual(rc, 2)
        mock_err.assert_called_once_with("Unknown action/profile: 'unrecognized_action'")

    @patch("system_logic.commands.ai.subcommands.run.command.ui.print_list")
    @patch("system_logic.commands.ai.subcommands.run.command.storage.load_profiles")
    def test_dispatch_from_ai_command(self, mock_load, mock_print_list):
        """Verifikasi integrasi dispatching dari command utama ai ke subcommand run."""
        mock_load.return_value = (self.sample_data, "")

        rc = ai_command.handle(["run", "list"], self.cfg)

        self.assertEqual(rc, 0)
        mock_print_list.assert_called_once_with(self.sample_profiles)


if __name__ == "__main__":
    unittest.main()

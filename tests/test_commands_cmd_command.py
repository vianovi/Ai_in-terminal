"""
Unit tests untuk system_logic.commands.cmd.command
Menguji:
1. JSON parsing edge cases (null values di purpose, command, risk)
2. Safety check return value (decision object, menghindari double evaluation)
3. Fallback payload construction (rebuild system prompt & messages untuk local backend)
4. Sanitization, fence stripping, & regex/first-line fallbacks
5. Action loop (run, copy, edit, cancel) dan error/cancel handling (KeyboardInterrupt)
"""
from __future__ import annotations

import json
import subprocess
import unittest
from unittest.mock import MagicMock, call, patch

import system_logic.commands.cmd.command as cmd_module
from system_logic.commands.cmd.command import (
    CmdResult,
    _build_messages,
    _check_safety,
    _confirm_risky,
    _generate_api,
    _generate_local,
    _parse_model_output,
    _sanitize_text,
    _strip_md_fence,
    handle,
)
from system_logic.commands.cmd.prompts import prompt_cmd_api, prompt_cmd_local
from system_logic.core.routing import RouteInfo
from system_logic.core.safety import SafetyDecision, SafetyPolicy


class TestCmdHelpers(unittest.TestCase):
    """Pengujian fungsi pembantu internal cmd."""

    def test_sanitize_text_normal(self):
        text = "  Ini baris satu.\n  Ini baris dua.   "
        self.assertEqual(_sanitize_text(text), "Ini baris satu. Ini baris dua.")

    def test_sanitize_text_empty_and_none(self):
        self.assertEqual(_sanitize_text(""), "")
        self.assertEqual(_sanitize_text(None), "")

    def test_strip_md_fence(self):
        fenced_json = "```json\n{\"command\": \"ls -la\"}\n```"
        self.assertEqual(_strip_md_fence(fenced_json), "{\"command\": \"ls -la\"}")

        fenced_generic = "```\nls -la\n```"
        self.assertEqual(_strip_md_fence(fenced_generic), "ls -la")

        unfenced = "echo hello"
        self.assertEqual(_strip_md_fence(unfenced), "echo hello")

    def test_build_messages_without_memory(self):
        messages = _build_messages("SYS PROMPT", "", "user query")
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0], {"role": "system", "content": "SYS PROMPT"})
        self.assertEqual(messages[1], {"role": "user", "content": "user query"})

    def test_build_messages_with_memory(self):
        messages = _build_messages("SYS PROMPT", "past memory", "user query")
        self.assertEqual(len(messages), 2)
        self.assertIn("SYS PROMPT", messages[0]["content"])
        self.assertIn("MEMORY CONTEXT:\npast memory", messages[0]["content"])
        self.assertEqual(messages[1], {"role": "user", "content": "user query"})


class TestJsonParsingEdgeCases(unittest.TestCase):
    """
    Verifikasi Fix Stage 2: JSON Parsing Edge Case (Null Values).
    Memastikan dict.get(...) or "" menangani None/null dengan benar tanpa menjadi string "None".
    """

    def test_parse_model_output_null_values(self):
        raw_json = json.dumps({
            "purpose": None,
            "command": "ls -lh",
            "risk": None,
        })
        res = _parse_model_output(raw_json)
        self.assertEqual(res.purpose, "")
        self.assertNotEqual(res.purpose, "None")
        self.assertEqual(res.command, "ls -lh")
        self.assertEqual(res.risk, "")
        self.assertNotEqual(res.risk, "None")

    def test_parse_model_output_missing_keys(self):
        raw_json = json.dumps({"command": "pwd"})
        res = _parse_model_output(raw_json)
        self.assertEqual(res.purpose, "")
        self.assertEqual(res.command, "pwd")
        self.assertEqual(res.risk, "")

    def test_parse_model_output_empty_dict(self):
        raw_json = json.dumps({})
        res = _parse_model_output(raw_json)
        self.assertEqual(res.purpose, "")
        self.assertEqual(res.command, "")
        self.assertEqual(res.risk, "")

    def test_parse_model_output_markdown_wrapped_json(self):
        raw = "```json\n{\"purpose\": \"List files\", \"command\": \"ls\", \"risk\": null}\n```"
        res = _parse_model_output(raw)
        self.assertEqual(res.purpose, "List files")
        self.assertEqual(res.command, "ls")
        self.assertEqual(res.risk, "")

    def test_parse_model_output_regex_heading_fallback(self):
        raw = "Tujuan: Cari file dokumen\nCommand: find . -name '*.doc'\nRisiko: Aman dibaca"
        res = _parse_model_output(raw)
        self.assertEqual(res.purpose, "Cari file dokumen")
        self.assertEqual(res.command, "find . -name '*.doc'")
        self.assertEqual(res.risk, "Aman dibaca")

    def test_parse_model_output_first_line_fallback(self):
        raw = "cat /etc/os-release\nBaris tambahan yang diabaikan"
        res = _parse_model_output(raw)
        self.assertEqual(res.purpose, "")
        self.assertEqual(res.command, "cat /etc/os-release")
        self.assertEqual(res.risk, "")

    def test_parse_model_output_empty_raw(self):
        res = _parse_model_output("")
        self.assertEqual(res, CmdResult(purpose="", command="", risk=""))


class TestSafetyCheck(unittest.TestCase):
    """
    Verifikasi Fix Stage 2: Double Evaluation pada Safety Check.
    _check_safety() harus mengembalikan objek decision (SafetyDecision) langsung.
    """

    def test_check_safety_safe_command(self):
        decision = _check_safety("echo 'safe command'")
        self.assertIsInstance(decision, SafetyDecision)
        self.assertFalse(decision.blocked)
        self.assertFalse(decision.needs_confirm)

    def test_check_safety_blocked_command(self):
        decision = _check_safety("rm -rf /")
        self.assertIsInstance(decision, SafetyDecision)
        self.assertTrue(decision.blocked)

    def test_confirm_risky_accept(self):
        with patch("system_logic.commands.cmd.command.prompt_text", return_value="y"), \
             patch("system_logic.commands.cmd.command.print_system"):
            result = _confirm_risky("sudo reboot", ("reboot",))
            self.assertTrue(result)

    def test_confirm_risky_decline(self):
        with patch("system_logic.commands.cmd.command.prompt_text", return_value="n"), \
             patch("system_logic.commands.cmd.command.print_system"):
            result = _confirm_risky("sudo reboot", ("reboot",))
            self.assertFalse(result)

    def test_confirm_risky_keyboard_interrupt(self):
        with patch("system_logic.commands.cmd.command.prompt_text", side_effect=KeyboardInterrupt), \
             patch("system_logic.commands.cmd.command.print_system"):
            result = _confirm_risky("sudo reboot", ("reboot",))
            self.assertFalse(result)


class TestGenerateWrappers(unittest.TestCase):
    """Pengujian wrapper API dan Ollama lokal."""

    @patch("system_logic.commands.cmd.command.gemini_generate")
    def test_generate_api_success(self, mock_gemini):
        mock_gemini.return_value = json.dumps({
            "mode": "command",
            "purpose": "Test",
            "command": "ls",
            "risk": "None"
        })
        res = _generate_api({}, [{"role": "user", "content": "test"}])
        self.assertIn("command", res)

    @patch("system_logic.commands.cmd.command.gemini_generate")
    def test_generate_api_invalid_json(self, mock_gemini):
        mock_gemini.return_value = "not a valid json"
        with self.assertRaises(json.JSONDecodeError):
            _generate_api({}, [{"role": "user", "content": "test"}])

    @patch("system_logic.commands.cmd.command.gemini_generate")
    def test_generate_api_missing_command(self, mock_gemini):
        mock_gemini.return_value = json.dumps({"purpose": "Test"})
        with self.assertRaises(ValueError):
            _generate_api({}, [{"role": "user", "content": "test"}])

    @patch("system_logic.commands.cmd.command.ollama_chat")
    @patch("system_logic.commands.cmd.command.ollama_host", return_value="http://localhost:11434")
    @patch("system_logic.commands.cmd.command.local_model_for", return_value="llama3.1:8b")
    def test_generate_local_success(self, mock_model, mock_host, mock_chat):
        mock_chat.return_value = "ls -la"
        res = _generate_local({}, [{"role": "user", "content": "test"}])
        self.assertEqual(res, "ls -la")
        mock_chat.assert_called_once_with(
            "http://localhost:11434",
            "llama3.1:8b",
            [{"role": "user", "content": "test"}],
            timeout=260,
            num_predict=420,
        )


class TestHandleExecutionFlow(unittest.TestCase):
    """
    Pengujian alur handle(), termasuk:
    - Fallback API ke LOCAL dengan message payload reconstruction
    - Eliminasi double evaluation pada safety check
    - Penanganan JSON null output pada backend API
    - Action loop (run, copy, edit, cancel)
    """

    def setUp(self):
        self.cfg = {"ai": {"backend": "api"}}

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command.run_agent_session", return_value=0)
    def test_api_can_route_into_agent_session(
        self, mock_agent, mock_generate, mock_validate, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="api", provider="gemini")
        mock_validate.return_value = (True, "OK", "")
        mock_generate.return_value = json.dumps(
            {"mode": "agent", "purpose": "Multi-step", "command": "", "risk": ""}
        )

        result = handle(["konversi", "folder", "foto", "ke", "PDF"], self.cfg)

        self.assertEqual(result, 0)
        mock_agent.assert_called_once()
        initial_messages = mock_generate.call_args.args[1]
        self.assertIn("toolkit.download_media", initial_messages[0]["content"])
        initial_prompt, system_prompt, registry = mock_agent.call_args.args[:3]
        self.assertIn("konversi folder foto ke PDF", initial_prompt)
        self.assertIn("CAPABILITY REGISTRY", system_prompt)
        self.assertEqual(
            [item["name"] for item in registry.catalog()],
            [
                "toolkit.download_media",
                "toolkit.images_to_pdf",
                "toolkit.merge_pdfs",
                "toolkit.ocr_pdf",
                "toolkit.pdf_to_docx",
                "toolkit.split_pdf",
                "xray.file.entropy",
                "xray.file.hash",
            ],
        )

    @patch("system_logic.commands.cmd.command.cmd_ui.print_help")
    def test_handle_empty_and_help(self, mock_help):
        self.assertEqual(handle([], self.cfg), 0)
        self.assertEqual(handle(["-h"], self.cfg), 0)
        self.assertEqual(handle(["--help"], self.cfg), 0)
        self.assertEqual(handle(["   "], self.cfg), 0)
        self.assertEqual(mock_help.call_count, 4)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_local")
    @patch("system_logic.commands.cmd.command.cmd_ui.render_blocks")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="cancel")
    @patch("system_logic.commands.cmd.command.print_system")
    def test_handle_fallback_when_api_config_invalid(
        self, mock_print, mock_prompt, mock_render, mock_gen_local, mock_val_api, mock_route
    ):
        """
        Verifikasi Fix Stage 2: Fallback saat validate_api_config gagal.
        Memastikan payload messages dibangun ulang menggunakan prompt_cmd_local.
        """
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (False, "API key tidak ditemukan", "Detail info")
        mock_gen_local.return_value = json.dumps({
            "purpose": "Local fallback test",
            "command": "uname -a",
            "risk": "Aman",
        })

        ret = handle(["cek", "kernel"], self.cfg)
        self.assertEqual(ret, 0)
        mock_gen_local.assert_called_once()
        # Periksa argumen messages yang dikirim ke _generate_local
        called_messages = mock_gen_local.call_args[0][1]
        system_content = called_messages[0]["content"]
        # Harus memuat persona Sili AI (local), BUKAN Sili Pinter (api)
        self.assertIn("Sili AI 🌿", system_content)
        self.assertNotIn("Sili Pinter 💍", system_content)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command._generate_local")
    @patch("system_logic.commands.cmd.command.cmd_ui.render_blocks")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="cancel")
    @patch("system_logic.commands.cmd.command.print_system")
    def test_handle_fallback_when_api_call_raises_exception(
        self, mock_print, mock_prompt, mock_render, mock_gen_local, mock_gen_api, mock_val_api, mock_route
    ):
        """
        Verifikasi Fix Stage 2: Fallback saat pemanggilan _generate_api melempar exception.
        Memastikan payload messages direkonstruksi dengan prompt_cmd_local.
        """
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.side_effect = RuntimeError("503 Service Unavailable")
        mock_gen_local.return_value = json.dumps({
            "purpose": "Fallback from error",
            "command": "df -h",
            "risk": "Aman",
        })

        ret = handle(["cek", "disk"], self.cfg)
        self.assertEqual(ret, 0)
        mock_gen_api.assert_called_once()
        mock_gen_local.assert_called_once()
        # Periksa bahwa pesan di-rebuild dengan prompt lokal
        called_messages = mock_gen_local.call_args[0][1]
        system_content = called_messages[0]["content"]
        self.assertIn("Sili AI 🌿", system_content)
        self.assertNotIn("Sili Pinter 💍", system_content)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command.cmd_ui.render_blocks")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="cancel")
    def test_handle_api_null_fields_parsing(
        self, mock_prompt, mock_render, mock_gen_api, mock_val_api, mock_route
    ):
        """
        Verifikasi Fix Stage 2: JSON parsing pada backend API yang mereturn null fields.
        Memastikan purpose dan risk tidak bernilai 'None'.
        """
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": None,
            "command": "git status",
            "risk": None,
        })

        ret = handle(["git", "status"], self.cfg)
        self.assertEqual(ret, 0)
        # Cek render_blocks dipanggil dengan string kosong, bukan 'None'
        mock_render.assert_called_once_with("", "git status", "", backend="api")

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command._check_safety")
    @patch("system_logic.commands.cmd.command.evaluate_command")
    @patch("system_logic.commands.cmd.command.print_brief_error")
    def test_handle_blocked_command_no_double_eval(
        self, mock_print_err, mock_eval_cmd, mock_check_safety, mock_gen_api, mock_val_api, mock_route
    ):
        """
        Verifikasi Fix Stage 2: Single safety evaluation saat command di-block.
        _check_safety() mengembalikan decision_obj langsung, evaluate_command tidak boleh dipanggil ulang di handle.
        """
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Hapus root",
            "command": "rm -rf /",
            "risk": "Sangat berbahaya",
        })
        mock_decision = SafetyDecision(
            blocked=True,
            needs_confirm=False,
            flags=("danger_rm_root",),
            reasons=("Blocked by policy",),
        )
        mock_check_safety.return_value = mock_decision

        ret = handle(["hapus", "semua"], self.cfg)
        self.assertEqual(ret, 2)
        mock_check_safety.assert_called_once_with("rm -rf /")
        mock_eval_cmd.assert_not_called()
        mock_print_err.assert_called_once()

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command._check_safety")
    @patch("system_logic.commands.cmd.command.evaluate_command")
    @patch("system_logic.commands.cmd.command._confirm_risky")
    @patch("system_logic.commands.cmd.command.cmd_ui.render_blocks")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="cancel")
    def test_handle_needs_confirm_no_double_eval(
        self, mock_prompt, mock_render, mock_confirm, mock_eval_cmd, mock_check_safety,
        mock_gen_api, mock_val_api, mock_route
    ):
        """
        Verifikasi Fix Stage 2: Single safety evaluation saat command butuh konfirmasi.
        decision_obj.flags langsung diteruskan ke _confirm_risky tanpa memanggil ulang evaluate_command().
        """
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Reboot sistem",
            "command": "sudo reboot",
            "risk": "Sistem restart",
        })
        mock_decision = SafetyDecision(
            blocked=False,
            needs_confirm=True,
            flags=("reboot_warning",),
            reasons=("Needs user confirmation",),
        )
        mock_check_safety.return_value = mock_decision
        mock_confirm.return_value = True

        ret = handle(["restart", "os"], self.cfg)
        self.assertEqual(ret, 0)
        mock_check_safety.assert_called_once_with("sudo reboot")
        mock_confirm.assert_called_once_with("sudo reboot", ("reboot_warning",))
        # Pastikan evaluate_command tidak dipanggil kembali (double evaluation eliminated)
        mock_eval_cmd.assert_not_called()

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command._check_safety")
    @patch("system_logic.commands.cmd.command._confirm_risky", return_value=False)
    @patch("system_logic.commands.cmd.command.cmd_ui.render_blocks")
    @patch("system_logic.commands.cmd.command.print_system")
    def test_handle_needs_confirm_user_declines(
        self, mock_print, mock_render, mock_confirm, mock_check_safety,
        mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Reboot",
            "command": "reboot",
            "risk": "Restart",
        })
        mock_decision = SafetyDecision(
            blocked=False,
            needs_confirm=True,
            flags=("reboot",),
            reasons=("Risk",),
        )
        mock_check_safety.return_value = mock_decision

        ret = handle(["restart"], self.cfg)
        self.assertEqual(ret, 0)
        mock_print.assert_called_with("Dibatalkan oleh user.")

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command.run_shell_command")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="run")
    def test_handle_action_run(
        self, mock_prompt, mock_exec, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Echo test",
            "command": "echo test",
            "risk": "",
        })
        mock_exec.return_value = subprocess.CompletedProcess(args=["echo test"], returncode=0)

        ret = handle(["echo"], self.cfg)
        self.assertEqual(ret, 0)
        mock_exec.assert_called_once_with("echo test", cfg=self.cfg)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("builtins.print")
    @patch("system_logic.commands.cmd.command.prompt_text", return_value="copy")
    def test_handle_action_copy(
        self, mock_prompt, mock_print, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Echo test",
            "command": "echo 'copy me'",
            "risk": "",
        })

        ret = handle(["echo"], self.cfg)
        self.assertEqual(ret, 0)
        mock_print.assert_any_call("echo 'copy me'")

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command.prompt_text", side_effect=["edit", "ls -l /tmp", "cancel"])
    def test_handle_action_edit_flow(
        self, mock_prompt, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "List",
            "command": "ls",
            "risk": "",
        })

        ret = handle(["list"], self.cfg)
        self.assertEqual(ret, 0)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    @patch("system_logic.commands.cmd.command.prompt_text", side_effect=["edit", "rm -rf /"])
    def test_handle_action_edit_blocked_safety(
        self, mock_prompt, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "List",
            "command": "ls",
            "risk": "",
        })

        ret = handle(["list"], self.cfg)
        self.assertEqual(ret, 2)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    def test_handle_keyboard_interrupt_during_api_generate(
        self, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.side_effect = KeyboardInterrupt()

        ret = handle(["test"], self.cfg)
        self.assertEqual(ret, 130)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command._generate_local")
    def test_handle_keyboard_interrupt_during_local_generate(
        self, mock_gen_local, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="local", mode="auto", provider="ollama")
        mock_gen_local.side_effect = KeyboardInterrupt()

        ret = handle(["test"], self.cfg)
        self.assertEqual(ret, 130)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command._generate_local")
    def test_handle_local_generate_error(
        self, mock_gen_local, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="local", mode="auto", provider="ollama")
        mock_gen_local.side_effect = RuntimeError("Ollama connection refused")

        ret = handle(["test"], self.cfg)
        self.assertEqual(ret, 2)

    @patch("system_logic.commands.cmd.command.route_info")
    @patch("system_logic.commands.cmd.command.validate_api_config")
    @patch("system_logic.commands.cmd.command._generate_api")
    def test_handle_empty_command_after_parse(
        self, mock_gen_api, mock_val_api, mock_route
    ):
        mock_route.return_value = RouteInfo(backend="api", mode="auto", provider="gemini")
        mock_val_api.return_value = (True, "OK", "")
        mock_gen_api.return_value = json.dumps({
            "mode": "command",
            "purpose": "Kosong",
            "command": "   ",
            "risk": "",
        })

        ret = handle(["test"], self.cfg)
        self.assertEqual(ret, 2)


if __name__ == '__main__':
    unittest.main()

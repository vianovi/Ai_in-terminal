import io
import os
import unittest
from unittest.mock import MagicMock, patch

from system_logic.commands.ask import command
from system_logic.core.routing import RouteInfo


class TestAskInternalHelpers(unittest.TestCase):
    def test_sanitize_paragraph(self):
        # Multi-lines and extra whitespace converted into single line
        raw = "Baris satu.\n\nBaris dua.   Banyak spasi.\nBaris tiga."
        sanitized = command._sanitize_paragraph(raw)
        self.assertEqual(sanitized, "Baris satu. Baris dua. Banyak spasi. Baris tiga.")

        # Edge cases: None and empty string
        self.assertEqual(command._sanitize_paragraph(""), "")
        self.assertEqual(command._sanitize_paragraph(None), "")

    def test_full_system(self):
        sys_p = "Kamu asisten AI."
        # Tanpa memory context (empty string)
        self.assertEqual(command._full_system(sys_p, ""), sys_p)

        # Dengan memory context
        result = command._full_system(sys_p, "User suka bahasa Python.")
        self.assertIn("Kamu asisten AI.", result)
        self.assertIn("MEMORY CONTEXT:", result)
        self.assertIn("User suka bahasa Python.", result)

    def test_build_messages(self):
        msgs = command._build_messages("Prompt sistem", "Konteks", "Pertanyaan user")
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("Prompt sistem", msgs[0]["content"])
        self.assertIn("Konteks", msgs[0]["content"])
        self.assertEqual(msgs[1]["role"], "user")
        self.assertEqual(msgs[1]["content"], "Pertanyaan user")

    def test_build_history(self):
        hist = command._build_history("Prompt sistem", "Konteks")
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["role"], "system")
        self.assertIn("Prompt sistem", hist[0]["content"])
        self.assertIn("Konteks", hist[0]["content"])


class TestAskCompactApiAnswer(unittest.TestCase):
    def setUp(self):
        self.cfg = {"backend_mode": "api"}

    def test_empty_or_none_answer(self):
        self.assertEqual(command._compact_api_answer(self.cfg, "q", ""), "")
        self.assertIsNone(command._compact_api_answer(self.cfg, "q", None))

    @patch("system_logic.commands.ask.command.gemini_generate")
    @patch("system_logic.commands.ask.command.prompt_api_compact")
    def test_short_answer_not_compacted(self, mock_prompt_compact, mock_gemini):
        short_ans = "Ini jawaban pendek.\nHanya dua baris."
        result = command._compact_api_answer(self.cfg, "pertanyaan", short_ans)
        self.assertEqual(result, short_ans)
        mock_prompt_compact.assert_not_called()
        mock_gemini.assert_not_called()

    @patch("system_logic.commands.ask.command.gemini_generate", return_value="Jawaban diringkas.")
    @patch("system_logic.commands.ask.command.prompt_api_compact", return_value="Prompt compact")
    def test_long_answer_lines_trigger_compact(self, mock_prompt_compact, mock_gemini):
        # Lebih dari 8 baris
        long_ans = "\n".join([f"Baris {i}" for i in range(10)])
        result = command._compact_api_answer(self.cfg, "pertanyaan user", long_ans)

        self.assertEqual(result, "Jawaban diringkas.")
        mock_prompt_compact.assert_called_once()
        mock_gemini.assert_called_once()

        # Verifikasi struktur messages yang dikirim ke gemini_generate
        args, kwargs = mock_gemini.call_args
        messages = args[1]
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[0]["content"], "Prompt compact")
        self.assertEqual(messages[1]["role"], "user")
        self.assertIn("pertanyaan user", messages[1]["content"])
        self.assertIn(long_ans, messages[1]["content"])

    @patch("system_logic.commands.ask.command.gemini_generate", return_value="Jawaban diringkas.")
    @patch("system_logic.commands.ask.command.prompt_api_compact", return_value="Prompt compact")
    def test_long_answer_chars_trigger_compact(self, mock_prompt_compact, mock_gemini):
        # 1 baris tapi lebih dari 900 karakter
        long_ans = "A" * 950
        result = command._compact_api_answer(self.cfg, "pertanyaan user", long_ans)

        self.assertEqual(result, "Jawaban diringkas.")
        mock_prompt_compact.assert_called_once()
        mock_gemini.assert_called_once()

    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=RuntimeError("API error"))
    @patch("system_logic.commands.ask.command.prompt_api_compact", return_value="Prompt compact")
    def test_compact_exception_falls_back_to_original(self, mock_prompt_compact, mock_gemini):
        long_ans = "B" * 950
        result = command._compact_api_answer(self.cfg, "pertanyaan user", long_ans)
        self.assertEqual(result, long_ans)


class TestAskTrySaveMemory(unittest.TestCase):
    def setUp(self):
        self.cfg = {"backend_mode": "auto"}

    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.gemini_generate")
    def test_used_api_false_does_nothing(self, mock_gemini, mock_save):
        history = [{"role": "user", "content": "halo"}]
        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=False)
        mock_gemini.assert_not_called()
        mock_save.assert_not_called()

    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.gemini_generate")
    def test_mode_local_does_nothing(self, mock_gemini, mock_save):
        history = [{"role": "user", "content": "halo"}]
        command._try_save_memory(self.cfg, mode="local", history=history, used_api=True)
        mock_gemini.assert_not_called()
        mock_save.assert_not_called()

    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(False, "no key", ""))
    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.gemini_generate")
    def test_api_config_invalid_does_nothing(self, mock_gemini, mock_save, mock_validate):
        history = [{"role": "user", "content": "halo"}]
        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=True)
        mock_gemini.assert_not_called()
        mock_save.assert_not_called()

    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.gemini_generate")
    def test_short_conversation_skips_summary(self, mock_gemini, mock_save, mock_validate):
        # Kurang dari 4 turns dan < 200 karakter
        history = [
            {"role": "user", "content": "Hai"},
            {"role": "assistant", "content": "Halo juga!"},
        ]
        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=True)
        mock_gemini.assert_not_called()
        mock_save.assert_not_called()

    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.prompt_api_summarize", return_value="Prompt summarize")
    @patch("system_logic.commands.ask.command.gemini_generate")
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    def test_successful_save_memory_with_redaction_and_period(
        self, mock_validate, mock_gemini, mock_prompt_sum, mock_save
    ):
        mock_gemini.return_value = (
            "User sedang mengerjakan proyek rahasia dengan token AIzaSyD12345678 "
            "dan secret sk-abcdef1234567890 di Fedora Linux"
        )
        history = [
            {"role": "user", "content": "Pertanyaan panjang pertama tentang sistem Fedora Linux untuk testing " * 2},
            {"role": "assistant", "content": "Jawaban panjang pertama asisten tentang Fedora Linux dan fish shell " * 2},
            {"role": "user", "content": "Pertanyaan kedua mengenai dnf package manager dan dependency " * 2},
            {"role": "assistant", "content": "Jawaban kedua mengenai dnf package manager dan cara penggunaannya " * 2},
        ]

        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=True)

        mock_prompt_sum.assert_called_once()
        mock_gemini.assert_called_once()
        mock_save.assert_called_once()

        saved_text, saved_cfg = mock_save.call_args[0]
        self.assertEqual(saved_cfg, self.cfg)
        # Redaction check
        self.assertNotIn("AIzaSyD12345678", saved_text)
        self.assertNotIn("sk-abcdef1234567890", saved_text)
        self.assertIn("[REDACTED]", saved_text)
        # Trailing punctuation check
        self.assertTrue(saved_text.endswith("."))

    @patch("system_logic.commands.ask.command.save_memory")
    @patch("system_logic.commands.ask.command.gemini_generate", return_value="Ringkasan sangat pendek")
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    def test_summary_under_ten_words_not_saved(self, mock_validate, mock_gemini, mock_save):
        history = [
            {"role": "user", "content": "A" * 60},
            {"role": "assistant", "content": "B" * 60},
            {"role": "user", "content": "C" * 60},
            {"role": "assistant", "content": "D" * 60},
        ]
        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=True)
        mock_save.assert_not_called()

    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=Exception("API fail"))
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    def test_exception_in_try_save_memory_recorded(self, mock_validate, mock_gemini, mock_record):
        history = [
            {"role": "user", "content": "A" * 60},
            {"role": "assistant", "content": "B" * 60},
            {"role": "user", "content": "C" * 60},
            {"role": "assistant", "content": "D" * 60},
        ]
        # Should not raise exception
        command._try_save_memory(self.cfg, mode="auto", history=history, used_api=True)
        mock_record.assert_called_once_with("memory_summary", "api", "API fail")


class TestAskChatLoopKeyboardInterrupt(unittest.TestCase):
    """
    Verifikasi krusial bugfix Stage 2:
    KeyboardInterrupt saat chat loop (di prompt user, di API wait, atau di LOCAL wait)
    HARUS mengatur interrupted=True dan TIDAK memanggil _try_save_memory!
    """
    def setUp(self):
        self.cfg = {"backend_mode": "auto"}
        self._stdout_patch = patch("sys.stdout", new_callable=io.StringIO)
        self._stdout_mock = self._stdout_patch.start()

    def tearDown(self):
        self._stdout_patch.stop()

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.prompt_text", side_effect=KeyboardInterrupt)
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    def test_interrupt_at_prompt_text_skips_save_memory(
        self,
        mock_header,
        mock_route,
        mock_prompt,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        # Krusial: _try_save_memory tidak boleh dipanggil!
        mock_save_mem.assert_not_called()
        # Alt screen dan cursor harus tetap dipulihkan
        mock_show.assert_called_once()
        mock_exit.assert_called_once()
        # print_goodbye dipanggil dengan interrupted=True
        mock_goodbye.assert_called_once_with("api", True)

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=KeyboardInterrupt)
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.prompt_text", return_value="Pertanyaan ke API")
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    @patch("system_logic.commands.ask.command.ChatSpinner")
    def test_interrupt_during_api_generation_skips_save_memory(
        self,
        mock_spinner,
        mock_header,
        mock_route,
        mock_prompt,
        mock_validate,
        mock_gemini,
        mock_record,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        mock_record.assert_called_once_with(
            "ask_chat", "api", "KeyboardInterrupt saat menunggu API (chat)."
        )
        # Krusial: _try_save_memory tidak boleh dipanggil!
        mock_save_mem.assert_not_called()
        mock_show.assert_called_once()
        mock_exit.assert_called_once()
        mock_goodbye.assert_called_once_with("api", True)

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.ollama_chat", side_effect=KeyboardInterrupt)
    @patch("system_logic.commands.ask.command.prompt_text", return_value="Pertanyaan ke LOCAL")
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="local", mode="local"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    @patch("system_logic.commands.ask.command.ChatSpinner")
    def test_interrupt_during_local_generation_skips_save_memory(
        self,
        mock_spinner,
        mock_header,
        mock_route,
        mock_prompt,
        mock_ollama,
        mock_record,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        mock_record.assert_called_once_with(
            "ask_chat", "local", "KeyboardInterrupt saat menunggu LOCAL (chat)."
        )
        # Krusial: _try_save_memory tidak boleh dipanggil!
        mock_save_mem.assert_not_called()
        mock_show.assert_called_once()
        mock_exit.assert_called_once()
        mock_goodbye.assert_called_once_with("local", True)

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.prompt_text", side_effect=["exit"])
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    def test_normal_exit_calls_try_save_memory(
        self,
        mock_header,
        mock_route,
        mock_prompt,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        # Normal exit HARUS memanggil _try_save_memory
        mock_save_mem.assert_called_once()
        mock_goodbye.assert_called_once_with("api", False)


class TestAskChatLoopFlows(unittest.TestCase):
    def setUp(self):
        self.cfg = {"backend_mode": "auto"}
        self._stdout_patch = patch("sys.stdout", new_callable=io.StringIO)
        self._stdout_mock = self._stdout_patch.start()

    def tearDown(self):
        self._stdout_patch.stop()

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.ollama_chat", return_value="Jawaban local")
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(False, "api not configured", ""))
    @patch("system_logic.commands.ask.command.prompt_text", side_effect=["Halo", "keluar"])
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_turn")
    @patch("system_logic.commands.ask.command.ChatSpinner")
    def test_api_not_ready_falls_back_to_local_in_chat(
        self,
        mock_spinner,
        mock_turn,
        mock_header,
        mock_route,
        mock_prompt,
        mock_validate,
        mock_ollama,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        mock_ollama.assert_called_once()
        mock_turn.assert_called_once()
        self.assertEqual(mock_turn.call_args[1]["backend"], "local")

    @patch("system_logic.terminal.ansi.print_goodbye")
    @patch("system_logic.commands.ask.command.alt_screen_exit")
    @patch("system_logic.commands.ask.command.cursor_show")
    @patch("system_logic.commands.ask.command.alt_screen_enter")
    @patch("system_logic.commands.ask.command.cursor_hide")
    @patch("system_logic.commands.ask.command._try_save_memory")
    @patch("system_logic.commands.ask.command.ollama_chat", return_value="Jawaban fallback local")
    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=Exception("API network error"))
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.prompt_text", side_effect=["Halo", "quit"])
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_header")
    @patch("system_logic.commands.ask.command.ask_ui.print_chat_turn")
    @patch("system_logic.commands.ask.command.ChatSpinner")
    def test_api_exception_falls_back_to_local_in_chat(
        self,
        mock_spinner,
        mock_turn,
        mock_header,
        mock_route,
        mock_prompt,
        mock_validate,
        mock_gemini,
        mock_ollama,
        mock_save_mem,
        mock_hide,
        mock_enter,
        mock_show,
        mock_exit,
        mock_goodbye,
    ):
        exit_code = command._chat_loop(self.cfg, plain=False)
        self.assertEqual(exit_code, 0)
        mock_gemini.assert_called_once()
        mock_ollama.assert_called_once()
        self.assertEqual(mock_turn.call_args[1]["backend"], "local")


class TestAskOneshot(unittest.TestCase):
    def setUp(self):
        self.cfg = {"backend_mode": "auto"}
        self._stdout_patch = patch("sys.stdout", new_callable=io.StringIO)
        self._stdout_mock = self._stdout_patch.start()

    def tearDown(self):
        self._stdout_patch.stop()

    @patch("system_logic.commands.ask.command._render_oneshot")
    @patch("system_logic.commands.ask.command.gemini_generate", return_value="Jawaban Gemini API")
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_api_success(self, mock_spinner, mock_route, mock_validate, mock_gemini, mock_render):
        ret = command._oneshot(self.cfg, "siapa kamu?", plain=False)
        self.assertEqual(ret, 0)
        mock_gemini.assert_called_once()
        mock_render.assert_called_once_with(
            self.cfg, user_text="siapa kamu?", backend="api", answer="Jawaban Gemini API", plain=False
        )

    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.print_brief_error")
    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=KeyboardInterrupt)
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_api_keyboard_interrupt(
        self, mock_spinner, mock_route, mock_validate, mock_gemini, mock_brief, mock_record
    ):
        ret = command._oneshot(self.cfg, "pertanyaan user", plain=False)
        self.assertEqual(ret, 130)
        mock_record.assert_called_once_with(
            "ask_oneshot", "api", "KeyboardInterrupt saat menunggu API."
        )
        mock_brief.assert_called_once_with("Dibatalkan")

    @patch("system_logic.commands.ask.command._render_oneshot")
    @patch("system_logic.commands.ask.command.ollama_chat", return_value="Jawaban Ollama Fallback")
    @patch("system_logic.commands.ask.command.gemini_generate", side_effect=Exception("API down"))
    @patch("system_logic.commands.ask.command.validate_api_config", return_value=(True, "ok", ""))
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="api", mode="auto"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_api_error_falls_back_to_local(
        self, mock_spinner, mock_route, mock_validate, mock_gemini, mock_ollama, mock_render
    ):
        ret = command._oneshot(self.cfg, "pertanyaan user", plain=False)
        self.assertEqual(ret, 0)
        mock_gemini.assert_called_once()
        mock_ollama.assert_called_once()
        mock_render.assert_called_once_with(
            self.cfg, user_text="pertanyaan user", backend="local", answer="Jawaban Ollama Fallback", plain=False
        )

    @patch("system_logic.commands.ask.command._render_oneshot")
    @patch("system_logic.commands.ask.command.ollama_chat", return_value="Jawaban Ollama Local")
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="local", mode="local"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_local_success(self, mock_spinner, mock_route, mock_ollama, mock_render):
        ret = command._oneshot(self.cfg, "halo local", plain=True)
        self.assertEqual(ret, 0)
        mock_ollama.assert_called_once()
        mock_render.assert_called_once_with(
            self.cfg, user_text="halo local", backend="local", answer="Jawaban Ollama Local", plain=True
        )

    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.print_brief_error")
    @patch("system_logic.commands.ask.command.ollama_chat", side_effect=KeyboardInterrupt)
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="local", mode="local"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_local_keyboard_interrupt(
        self, mock_spinner, mock_route, mock_ollama, mock_brief, mock_record
    ):
        ret = command._oneshot(self.cfg, "halo local", plain=False)
        self.assertEqual(ret, 130)
        mock_record.assert_called_once_with(
            "ask_oneshot", "local", "KeyboardInterrupt saat menunggu LOCAL."
        )
        mock_brief.assert_called_once_with("Dibatalkan")

    @patch("system_logic.commands.ask.command.record_last_error")
    @patch("system_logic.commands.ask.command.print_brief_error")
    @patch("system_logic.commands.ask.command.ollama_chat", side_effect=Exception("Ollama down"))
    @patch("system_logic.commands.ask.command.route_info", return_value=RouteInfo(backend="local", mode="local"))
    @patch("system_logic.commands.ask.command.Spinner")
    def test_oneshot_local_error(
        self, mock_spinner, mock_route, mock_ollama, mock_brief, mock_record
    ):
        ret = command._oneshot(self.cfg, "halo local", plain=False)
        self.assertEqual(ret, 2)
        mock_record.assert_called_once_with("ask_oneshot", "local", "Ollama down")
        mock_brief.assert_called_once_with("Mode lokal juga gagal. Cek Ollama service.")


class TestAskHandleEntryPoint(unittest.TestCase):
    def setUp(self):
        self.cfg = {"backend_mode": "auto"}

    @patch("system_logic.commands.ask.command.ask_ui.print_help")
    def test_handle_empty_or_help_flags(self, mock_help):
        self.assertEqual(command.handle([], self.cfg), 0)
        mock_help.assert_called_once()
        mock_help.reset_mock()

        self.assertEqual(command.handle(["--help"], self.cfg), 0)
        mock_help.assert_called_once()
        mock_help.reset_mock()

        self.assertEqual(command.handle(["-h"], self.cfg), 0)
        mock_help.assert_called_once()
        mock_help.reset_mock()

        self.assertEqual(command.handle(["   "], self.cfg), 0)
        mock_help.assert_called_once()

    @patch("system_logic.commands.ask.command._chat_loop", return_value=0)
    def test_handle_chat_flag(self, mock_chat):
        ret = command.handle(["--chat"], self.cfg)
        self.assertEqual(ret, 0)
        mock_chat.assert_called_once_with(self.cfg, plain=False)

    @patch("system_logic.commands.ask.command._chat_loop", return_value=0)
    def test_handle_chat_plain(self, mock_chat):
        ret = command.handle(["-c", "--plain"], self.cfg)
        self.assertEqual(ret, 0)
        mock_chat.assert_called_once_with(self.cfg, plain=True)

    @patch.dict(os.environ, {"ASK_MAGIC_HELLO": "1"})
    @patch("system_logic.commands.ask.command._chat_loop", return_value=0)
    def test_handle_magic_hello_enabled(self, mock_chat):
        ret = command.handle(["halo"], self.cfg)
        self.assertEqual(ret, 0)
        mock_chat.assert_called_once_with(self.cfg, plain=False)

    @patch.dict(os.environ, {"ASK_MAGIC_HELLO": "0"})
    @patch("system_logic.commands.ask.command._oneshot", return_value=0)
    def test_handle_magic_hello_disabled(self, mock_oneshot):
        ret = command.handle(["halo"], self.cfg)
        self.assertEqual(ret, 0)
        mock_oneshot.assert_called_once_with(self.cfg, "halo", plain=False)

    @patch("system_logic.commands.ask.command._oneshot", return_value=0)
    def test_handle_normal_question(self, mock_oneshot):
        ret = command.handle(["siapa", "kamu", "?"], self.cfg)
        self.assertEqual(ret, 0)
        mock_oneshot.assert_called_once_with(self.cfg, "siapa kamu ?", plain=False)


if __name__ == "__main__":
    unittest.main()

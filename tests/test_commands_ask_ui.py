import io
import unittest
from unittest.mock import patch

from system_logic.commands.ask import ui


class TestAskUI(unittest.TestCase):
    def test_persona_label(self):
        self.assertEqual(ui.persona_label("api"), ("Sili Pinter", "💍"))
        self.assertEqual(ui.persona_label("local"), ("Sili AI", "🌿"))
        self.assertEqual(ui.persona_label("unknown"), ("Sili AI", "🌿"))
        self.assertEqual(ui.persona_label(""), ("Sili AI", "🌿"))

    @patch("system_logic.commands.ask.ui.term_size", return_value=(80, 24))
    def test_format_answer_block(self, mock_term_size):
        block_api = ui.format_answer_block("api", "Halo dunia")
        self.assertIn("Sili Pinter", block_api)
        self.assertIn("💍", block_api)
        self.assertIn("Halo dunia", block_api)

        block_local = ui.format_answer_block("local", "Halo dari lokal")
        self.assertIn("Sili AI", block_local)
        self.assertIn("🌿", block_local)
        self.assertIn("Halo dari lokal", block_local)

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_help(self, mock_stdout):
        ui.print_help()
        output = mock_stdout.getvalue()
        self.assertIn("Cara pakai:", output)
        self.assertIn("--chat", output)
        self.assertIn("--plain", output)

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_chat_turn_plain(self, mock_stdout):
        ui.print_chat_turn("Sili Pinter", "api", "Jawaban plain", plain=True)
        self.assertEqual(mock_stdout.getvalue().strip(), "Sili Pinter: Jawaban plain")

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_chat_turn_styled(self, mock_stdout):
        ui.print_chat_turn("Sili Pinter", "api", "Jawaban bergaya", plain=False)
        out = mock_stdout.getvalue()
        self.assertIn("Sili Pinter", out)
        self.assertIn("💍", out)
        self.assertIn("Jawaban bergaya", out)

    @patch("system_logic.commands.ask.ui.clear_screen")
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_chat_header_non_plain_calls_clear_screen(self, mock_stdout, mock_clear_screen):
        """Verifikasi bahwa clear_screen dipanggil di print_chat_header saat non-plain."""
        ui.print_chat_header("auto", "AUTO • gemini-1.5-flash", plain=False)
        mock_clear_screen.assert_called_once()
        out = mock_stdout.getvalue()
        self.assertIn("CHAT", out)
        self.assertIn("gemini-1.5-flash", out)

    @patch("system_logic.commands.ask.ui.clear_screen")
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_chat_header_plain(self, mock_stdout, mock_clear_screen):
        """Saat plain=True, header ringkas dicetak dan clear_screen tetap dipanggil."""
        ui.print_chat_header("auto", "AUTO • gemini-1.5-flash", plain=True)
        mock_clear_screen.assert_called_once()
        self.assertIn("SILI CHAT • AUTO • gemini-1.5-flash", mock_stdout.getvalue())

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_generated_block_header(self, mock_stdout):
        ui.print_generated_block_header("api")
        out = mock_stdout.getvalue()
        self.assertIn("Sili Pinter", out)

    @patch("sys.stdout", new_callable=io.StringIO)
    def test_print_root_help_hint(self, mock_stdout):
        ui.print_root_help_hint()
        out = mock_stdout.getvalue()
        self.assertIn("ask --help", out)


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import patch

from system_logic.commands.ask import prompts


class TestAskPrompts(unittest.TestCase):
    def test_prompt_local_oneshot(self):
        prompt = prompts.prompt_local_oneshot()
        self.assertIsInstance(prompt, str)
        self.assertIn("Sili AI 🌿", prompt)
        self.assertIn("Fedora Linux", prompt)
        self.assertIn("SATU paragraf", prompt)

    def test_prompt_api_oneshot(self):
        prompt = prompts.prompt_api_oneshot()
        self.assertIsInstance(prompt, str)
        self.assertIn("Sili Pinter 💍", prompt)
        self.assertIn("Fedora Linux", prompt)
        self.assertIn("5 baris terminal", prompt)

    def test_prompt_local_chat(self):
        prompt = prompts.prompt_local_chat()
        self.assertIsInstance(prompt, str)
        self.assertIn("Sili AI 🌿", prompt)
        self.assertIn("Ollama", prompt)

    def test_prompt_api_chat(self):
        prompt = prompts.prompt_api_chat()
        self.assertIsInstance(prompt, str)
        self.assertIn("Sili Pinter 💍", prompt)
        self.assertIn("Mode chat", prompt)

    def test_prompt_api_compact(self):
        """Verifikasi prompt_api_compact yang dimodularisasi di Stage 2."""
        prompt = prompts.prompt_api_compact()
        self.assertIsInstance(prompt, str)
        self.assertIn("Sili Pinter 💍", prompt)
        self.assertIn("ringkas", prompt.lower())
        self.assertIn("5 baris terminal", prompt)
        self.assertIn("Jangan menambah fakta baru", prompt)

    def test_prompt_api_summarize(self):
        """Verifikasi prompt_api_summarize yang dimodularisasi di Stage 2."""
        prompt = prompts.prompt_api_summarize()
        self.assertIsInstance(prompt, str)
        self.assertIn("Ringkas percakapan", prompt)
        self.assertIn("Bahasa Indonesia", prompt)
        self.assertIn("credential", prompt.lower())

    def test_local_tokens_for_ask_thresholds(self):
        # Edge cases: None, empty, whitespace
        self.assertEqual(prompts.local_tokens_for_ask(""), 24)
        self.assertEqual(prompts.local_tokens_for_ask(None), 24)
        self.assertEqual(prompts.local_tokens_for_ask("   "), 24)

        # <= 4 words
        self.assertEqual(prompts.local_tokens_for_ask("satu dua tiga empat"), 24)

        # 5 .. 14 words
        self.assertEqual(prompts.local_tokens_for_ask("satu dua tiga empat lima"), 36)
        self.assertEqual(prompts.local_tokens_for_ask(" ".join(["w"] * 14)), 36)

        # > 14 words
        self.assertEqual(prompts.local_tokens_for_ask(" ".join(["w"] * 15)), 48)

    def test_local_tokens_for_chat_thresholds(self):
        # Edge cases: None, empty, whitespace
        self.assertEqual(prompts.local_tokens_for_chat(""), 40)
        self.assertEqual(prompts.local_tokens_for_chat(None), 40)
        self.assertEqual(prompts.local_tokens_for_chat("   "), 40)

        # <= 4 words
        self.assertEqual(prompts.local_tokens_for_chat("satu dua tiga empat"), 40)

        # 5 .. 18 words
        self.assertEqual(prompts.local_tokens_for_chat("satu dua tiga empat lima"), 78)
        self.assertEqual(prompts.local_tokens_for_chat(" ".join(["w"] * 18)), 78)

        # > 18 words
        self.assertEqual(prompts.local_tokens_for_chat(" ".join(["w"] * 19)), 120)

    @patch("system_logic.commands.ask.prompts.term_size")
    def test_api_tokens_oneshot(self, mock_term_size):
        mock_term_size.return_value = (80, 24)
        self.assertEqual(prompts.api_tokens_oneshot(), 480)

        mock_term_size.return_value = (100, 24)
        self.assertEqual(prompts.api_tokens_oneshot(), 560)

        mock_term_size.return_value = (120, 30)
        self.assertEqual(prompts.api_tokens_oneshot(), 560)

    @patch("system_logic.commands.ask.prompts.term_size")
    def test_api_tokens_chat(self, mock_term_size):
        mock_term_size.return_value = (80, 24)
        self.assertEqual(prompts.api_tokens_chat(), 1200)

        mock_term_size.return_value = (100, 24)
        self.assertEqual(prompts.api_tokens_chat(), 1600)

        mock_term_size.return_value = (140, 40)
        self.assertEqual(prompts.api_tokens_chat(), 1600)


if __name__ == "__main__":
    unittest.main()

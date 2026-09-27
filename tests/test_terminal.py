import unittest
from system_logic.terminal import ansi

class TestTerminalAnsi(unittest.TestCase):
    def test_colors_and_styles(self):
        self.assertIsInstance(ansi.c_bold(), str)
        self.assertIsInstance(ansi.c_dim(), str)
        self.assertIsInstance(ansi.c_italic(), str)
        self.assertIsInstance(ansi.c_underline(), str)

        self.assertIsInstance(ansi.c_red(), str)
        self.assertIsInstance(ansi.c_green(), str)
        self.assertIsInstance(ansi.c_blue(), str)
        self.assertIsInstance(ansi.c_cyan(), str)
        
    def test_strip_ansi(self):
        colored = ansi.c_red() + "hello" + ansi.c_reset()
        stripped = ansi.strip_ansi(colored)
        self.assertEqual(stripped, "hello")

    def test_visible_len(self):
        self.assertEqual(ansi.visible_len(ansi.c_red() + "hello" + ansi.c_reset()), 5)

if __name__ == "__main__":
    unittest.main()

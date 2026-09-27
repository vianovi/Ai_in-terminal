import unittest
from unittest.mock import patch, MagicMock

import system_logic.commands.ask.prompts as target_module

class Test_commands_ask_prompts(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

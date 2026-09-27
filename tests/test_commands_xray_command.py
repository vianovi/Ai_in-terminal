import unittest
from unittest.mock import patch, MagicMock

import system_logic.commands.xray.command as target_module

class Test_commands_xray_command(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

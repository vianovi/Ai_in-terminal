import unittest
from unittest.mock import patch, MagicMock

import system_logic.commands.ai.subcommands.mon.collectors.hardware as target_module

class Test_commands_ai_subcommands_mon_collectors_hardware(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

import unittest
from unittest.mock import patch, MagicMock

import system_logic.commands.xray.modules.osint as target_module

class Test_commands_xray_modules_osint(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

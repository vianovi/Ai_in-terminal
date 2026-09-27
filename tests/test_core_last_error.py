import unittest
from unittest.mock import patch, MagicMock

import system_logic.core.last_error as target_module

class Test_core_last_error(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

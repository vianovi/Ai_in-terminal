import unittest
from unittest.mock import patch, MagicMock

import system_logic.core.memory as target_module

class Test_core_memory(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

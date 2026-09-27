import unittest
from unittest.mock import patch, MagicMock

import system_logic.core.storage as target_module

class Test_core_storage(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

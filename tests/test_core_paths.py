import unittest
from unittest.mock import patch, MagicMock

import system_logic.core.paths as target_module

class Test_core_paths(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()

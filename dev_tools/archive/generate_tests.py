import os
import glob
import ast

def generate_test_for_module(module_path):
    module_rel_path = os.path.relpath(module_path, "system_logic")
    if module_rel_path.endswith("__init__.py"):
        return
    module_name = module_rel_path.replace(os.sep, ".")[:-3]
    test_file_name = f"test_{module_rel_path.replace(os.sep, '_')}"
    test_file_path = os.path.join("tests", test_file_name)
    
    if os.path.exists(test_file_path):
        return

    # Basic template
    content = f"""import unittest
from unittest.mock import patch, MagicMock

import system_logic.{module_name} as target_module

class Test_{module_name.replace('.', '_')}(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

if __name__ == '__main__':
    unittest.main()
"""
    with open(test_file_path, "w") as f:
        f.write(content)

for root, _, files in os.walk("system_logic"):
    for file in files:
        if file.endswith(".py"):
            generate_test_for_module(os.path.join(root, file))

print("Done")

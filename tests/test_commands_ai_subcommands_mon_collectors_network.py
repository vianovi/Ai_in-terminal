import unittest
from unittest.mock import patch, MagicMock

import system_logic.commands.ai.subcommands.mon.collectors.network as target_module

class Test_commands_ai_subcommands_mon_collectors_network(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    @patch.object(target_module, "run_cmd", return_value=(0, "default via 192.168.0.1 dev wlo1 proto dhcp"))
    def test_detect_primary_interface_uses_default_route(self, _run_cmd):
        self.assertEqual(target_module.detect_primary_interface(), "wlo1")

    @patch.object(target_module, "run_cmd", return_value=(0, "default via 10.0.0.1 dev enp1s0"))
    def test_detect_primary_interface_does_not_pick_virtual_counter(self, _run_cmd):
        self.assertNotIn(target_module.detect_primary_interface(), {"virbr0", "vnet1", "docker0"})

if __name__ == '__main__':
    unittest.main()

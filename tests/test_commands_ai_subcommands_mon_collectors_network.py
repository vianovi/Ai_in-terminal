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

    @patch.object(target_module, "run_cmd", return_value=(0, "64 bytes from 1.1.1.1: time=12.34 ms"))
    def test_ping_monitor_parses_icmp_rtt(self, _run_cmd):
        monitor = target_module.PingMonitor("1.1.1.1", probe="icmp")
        self.assertEqual(monitor._single_ping(), 12.34)

    @patch.object(target_module, "run_cmd")
    def test_ping_monitor_skips_icmp_without_resolved_target(self, run_cmd):
        monitor = target_module.PingMonitor("1.1.1.1", probe="icmp")
        monitor.resolved_ip = None
        self.assertIsNone(monitor._single_ping())
        run_cmd.assert_not_called()

    def test_ping_stats_separate_window_and_session_loss(self):
        monitor = target_module.PingMonitor("1.1.1.1", window=4)
        monitor.history.extend([10.0, None, 20.0, None])
        monitor.total_count = 10
        monitor.loss_count = 3

        stats = monitor.get_stats()

        self.assertEqual(stats["window_loss_pct"], 50.0)
        self.assertEqual(stats["loss_pct"], 30.0)

if __name__ == '__main__':
    unittest.main()

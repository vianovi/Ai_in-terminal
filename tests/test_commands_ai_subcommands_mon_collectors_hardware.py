import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import system_logic.commands.ai.subcommands.mon.collectors.hardware as target_module

class Test_commands_ai_subcommands_mon_collectors_hardware(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_rapl_power_uses_energy_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            (package / "energy_uj").write_text("1000000")
            (package / "max_energy_range_uj").write_text("100000000")
            reader = target_module.RaplPowerReader(package)

            with patch.object(target_module.time, "monotonic", side_effect=[10.0, 11.0]):
                self.assertIsNone(reader.read())
                (package / "energy_uj").write_text("3000000")
                self.assertEqual(reader.read(), 2.0)

    def test_rapl_power_handles_counter_wrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp)
            (package / "energy_uj").write_text("95000000")
            (package / "max_energy_range_uj").write_text("100000000")
            reader = target_module.RaplPowerReader(package)

            with patch.object(target_module.time, "monotonic", side_effect=[20.0, 21.0]):
                self.assertIsNone(reader.read())
                (package / "energy_uj").write_text("5000000")
                self.assertEqual(reader.read(), 10.0)

    def test_battery_direction_is_discharge_aware(self):
        with tempfile.TemporaryDirectory() as tmp:
            battery = Path(tmp)
            (battery / "status").write_text("Discharging")
            (battery / "voltage_now").write_text("12000000")
            (battery / "power_now").write_text("6000000")
            reader = target_module.PowerReader()
            reader._batt_path = battery
            reader._ac_path = None

            result = reader.read()

            self.assertEqual(result["battery_direction"], "out")
            self.assertEqual(result["battery_direction_w"], 6.0)
            self.assertEqual(result["battery_direction_str"], "6.00 W")

if __name__ == '__main__':
    unittest.main()

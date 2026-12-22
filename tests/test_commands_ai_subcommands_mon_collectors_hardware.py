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

    def test_rapl_sudo_batch_reads_pkg_core_uncore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = root / "pkg"
            core = root / "core"
            uncore = root / "uncore"
            for d in (pkg, core, uncore):
                d.mkdir()
                (d / "energy_uj").write_text("0")

            reader = target_module.PowerReader(use_sudo=True)
            reader._batt_path = None
            reader._rapl = target_module.RaplPowerReader(pkg)
            reader._rapl_core = target_module.RaplPowerReader(core)
            reader._rapl_uncore = target_module.RaplPowerReader(uncore)
            reader._rapl_psys = None
            reader._rapl.status = "permission_denied_or_unreadable"

            fake_proc_1 = MagicMock(returncode=0, stdout="10000000\n6000000\n2000000\n")
            fake_proc_2 = MagicMock(returncode=0, stdout="22000000\n13000000\n4000000\n")
            with (
                patch.object(target_module.os, "geteuid", return_value=1000),
                patch.object(target_module.shutil, "which", return_value="/usr/bin/sudo"),
                patch.object(target_module.RaplPowerReader, "_read_float", return_value=None),
                patch.object(target_module.time, "monotonic", side_effect=[10.0, 10.0, 11.0, 11.0]),
                patch.object(target_module.subprocess, "run", side_effect=[fake_proc_1, fake_proc_2]),
            ):
                first = reader.read()
                self.assertIsNone(first["package_power_w"])
                second = reader.read()

            self.assertEqual(second["package_power_w"], 12.0)
            self.assertEqual(second["core_power_w"], 7.0)
            self.assertEqual(second["uncore_power_w"], 2.0)


if __name__ == '__main__':
    unittest.main()

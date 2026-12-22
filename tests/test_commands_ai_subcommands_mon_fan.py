import io
import json
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import system_logic.commands.ai.subcommands.mon.fan as target_module


class Test_commands_ai_subcommands_mon_fan(unittest.TestCase):
    def test_parse_boost_duration_defaults_to_1m_and_caps_at_35m(self):
        self.assertEqual(target_module.parse_boost_duration(None), (60, False))
        self.assertEqual(target_module.parse_boost_duration(""), (60, False))
        self.assertEqual(target_module.parse_boost_duration("5m"), (300, False))
        self.assertEqual(target_module.parse_boost_duration("10"), (600, False))
        self.assertEqual(target_module.parse_boost_duration("30s"), (30, False))
        self.assertEqual(target_module.parse_boost_duration("35m"), (2100, False))
        self.assertEqual(target_module.parse_boost_duration("45m"), (2100, True))
        self.assertEqual(target_module.parse_boost_duration("999"), (2100, True))
        with self.assertRaises(ValueError):
            target_module.parse_boost_duration("invalid")
        with self.assertRaises(ValueError):
            target_module.parse_boost_duration("0m")

    def test_dynamic_hwmon_discovery_and_live_state_readout(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            prof_p = tmp / "platform_profile"
            choices_p = tmp / "platform_profile_choices"
            asus_dir = tmp / "asus-nb-wmi"
            hm = asus_dir / "hwmon" / "hwmon9"
            hm.mkdir(parents=True)
            (hm / "pwm1_enable").write_text("0")
            (hm / "fan1_input").write_text("6800")
            prof_p.write_text("performance")
            choices_p.write_text("quiet balanced performance")

            state_p = tmp / "fan_boost.json"
            now_ts = time.time()
            state_p.write_text(json.dumps({"active": True, "expires_at": now_ts + 45}))

            st = target_module.read_fan_control_state(
                profile_path=prof_p,
                choices_path=choices_p,
                asus_dir=asus_dir,
                state_path=state_p,
                now_epoch=now_ts,
            )
            self.assertEqual(st["profile"], "performance")
            self.assertEqual(st["pwm_mode"], "full")
            self.assertEqual(st["fan_rpm"], 6800)
            self.assertEqual(st["boost_rem_sec"], 45)
            self.assertTrue(state_p.exists())

            # When EC returns to Auto (2), stale state file is cleaned up
            (hm / "pwm1_enable").write_text("2")
            st2 = target_module.read_fan_control_state(
                profile_path=prof_p,
                choices_path=choices_p,
                asus_dir=asus_dir,
                state_path=state_p,
                now_epoch=now_ts,
            )
            self.assertEqual(st2["pwm_mode"], "auto")
            self.assertIsNone(st2["boost_rem_sec"])
            self.assertFalse(state_p.exists())

    def test_boost_and_auto_commands_use_max_35m_and_clean_revert(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pwm = tmp / "pwm1_enable"
            pwm.write_text("2")
            state_p = tmp / "fan_boost.json"
            captured = []

            def fake_root(script: str):
                captured.append(script)
                return True, ""

            buf = io.StringIO()
            with (
                patch.object(target_module, "find_pwm_enable_path", return_value=pwm),
                patch.object(target_module, "MON_FAN_BOOST_STATE", state_p),
                patch.object(target_module, "_run_root_shell", side_effect=fake_root),
                patch.object(target_module.shutil, "which", return_value="/usr/bin/systemd-run"),
                redirect_stdout(buf),
            ):
                rc = target_module.handle_fan_command(["boost", "60m"])
                self.assertEqual(rc, 0)
                self.assertEqual(len(captured), 1)
                self.assertIn("--watchdog", captured[0])
                self.assertIn(" 2100 68 ", captured[0])
                self.assertTrue(state_p.exists())

                rc2 = target_module.handle_fan_command(["auto"])
                self.assertEqual(rc2, 0)
                self.assertFalse(state_p.exists())
                self.assertIn("printf '2\\n'", captured[1])

    def test_profile_button_commands(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            prof_p = tmp / "platform_profile"
            choices_p = tmp / "platform_profile_choices"
            prof_p.write_text("balanced")
            choices_p.write_text("quiet balanced performance")
            captured = []

            with (
                patch.object(target_module, "PLATFORM_PROFILE_PATH", prof_p),
                patch.object(target_module, "PLATFORM_CHOICES_PATH", choices_p),
                patch.object(target_module, "_run_root_shell", side_effect=lambda s: (captured.append(s) or (True, ""))),
            ):
                self.assertEqual(target_module.handle_fan_command(["quiet"]), 0)
                self.assertIn("quiet", captured[0])
                self.assertEqual(target_module.handle_fan_command(["unknown_btn"]), 2)

    def test_boost_watchdog_stops_early_when_cpu_cools_to_68c(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pwm = tmp / "pwm1_enable"
            pwm.write_text("0")
            state_p = tmp / "fan_boost.json"
            state_p.write_text('{"active": true}')
            hwmon_root = tmp / "hwmon"
            hm0 = hwmon_root / "hwmon0"
            hm0.mkdir(parents=True)
            (hm0 / "name").write_text("coretemp")
            (hm0 / "temp1_label").write_text("Package id 0")
            (hm0 / "temp1_input").write_text("67000")

            rc = target_module.run_boost_watchdog(
                pwm,
                duration_sec=300,
                target_temp_c=68.0,
                state_path=state_p,
                min_hold_sec=0.0,
                poll_interval_sec=0.05,
                hwmon_root=hwmon_root,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(pwm.read_text().strip(), "2")
            self.assertFalse(state_p.exists())

    def test_bypass_temp_command_and_flag_disable_cooldown_cutoff(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pwm = tmp / "pwm1_enable"
            pwm.write_text("2")
            state_p = tmp / "fan_boost.json"
            captured = []

            def fake_root(script: str):
                captured.append(script)
                return True, ""

            buf = io.StringIO()
            with (
                patch.object(target_module, "find_pwm_enable_path", return_value=pwm),
                patch.object(target_module, "MON_FAN_BOOST_STATE", state_p),
                patch.object(target_module, "_run_root_shell", side_effect=fake_root),
                patch.object(target_module.shutil, "which", return_value="/usr/bin/systemd-run"),
                redirect_stdout(buf),
            ):
                self.assertEqual(target_module.handle_fan_command(["boost", "5m", "--no-temp"]), 0)
                self.assertIn(" 300 0 ", captured[-1])
                self.assertIsNone(json.loads(state_p.read_text())["cool_target_c"])

                self.assertEqual(target_module.handle_fan_command(["bypass", "10m"]), 0)
                self.assertIn(" 600 0 ", captured[-1])
                self.assertIsNone(json.loads(state_p.read_text())["cool_target_c"])

            # Watchdog with target_temp_c=None ignores cool CPU temp and only stops at deadline
            hwmon_root = tmp / "hwmon"
            hm0 = hwmon_root / "hwmon0"
            hm0.mkdir(parents=True)
            (hm0 / "name").write_text("coretemp")
            (hm0 / "temp1_label").write_text("Package id 0")
            (hm0 / "temp1_input").write_text("50000")
            pwm.write_text("0")

            with patch.object(target_module, "_read_sysfs_cpu_temp", side_effect=AssertionError("should not read temp")):
                rc = target_module.run_boost_watchdog(
                    pwm,
                    duration_sec=1,
                    target_temp_c=None,
                    state_path=state_p,
                    min_hold_sec=0.0,
                    poll_interval_sec=0.05,
                    hwmon_root=hwmon_root,
                )
            self.assertEqual(rc, 0)
            self.assertEqual(pwm.read_text().strip(), "2")


if __name__ == "__main__":
    unittest.main()

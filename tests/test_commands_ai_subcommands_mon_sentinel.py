from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import system_logic.commands.ai.subcommands.mon.sentinel as target_module


def _test_config(tmp_path: Path, max_file_mb: float = 5.0) -> dict:
    return {
        "sentinel": {
            "enabled": True,
            "log_path": str(tmp_path / "mon_logs" / "sentinel.log"),
            "archive_path": str(tmp_path / "mon_log-archive"),
            "thresholds": {
                "phase1_watch": {"ram_pct": 75.0},
                "phase2_warn": {"ram_pct": 80.0},
                "phase3_swap_active": {"ram_total_pct": 85.0},
                "phase4_danger": {"swap_file_pct": 95.0},
            },
            "logging": {
                "max_file_mb": max_file_mb,
                "phase2_interval_sec": 2.0,
                "phase3_interval_sec": 1.0,
                "phase4_interval_sec": 0.0,
            },
            "whitelist": ["systemd", "ai-term"],
        }
    }


def _fake_vm(used_gb: float = 8.0, total_gb: float = 16.0):
    gb = 1024 ** 3
    return SimpleNamespace(used=int(used_gb * gb), total=int(total_gb * gb))


class Test_commands_ai_subcommands_mon_sentinel(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_phase0_and_phase1_do_not_write_log(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = _test_config(tmp)
            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(12.2, 16.0)),
            ):
                eng = target_module.SentinelEngine()
                res0 = eng.tick(50.0, 0.0, [])
                res1 = eng.tick(76.5, 0.0, [])
                self.assertEqual(res0["alert_level"], 0)
                self.assertEqual(res1["alert_level"], 1)
                self.assertFalse(eng.log_path.exists())

    def test_phase2_and_phase3_log_only_highest_phase_without_duplicates(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = _test_config(tmp)
            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(12.8, 16.0)),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("brave", 900.0, 111)]),
            ):
                eng = target_module.SentinelEngine()
                res2 = eng.tick(81.0, 0.0, [])
                self.assertEqual(res2["alert_level"], 2)

            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(14.5, 16.0)),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("brave", 1200.0, 111)]),
            ):
                res3 = eng.tick(90.0, 10.0, [{"name": "SWAP", "pct": 10.0, "total": 1000, "used": 100}])
                self.assertEqual(res3["alert_level"], 3)

            lines = eng.log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("[PHASE_2]", lines[0])
            self.assertIn("[PHASE_3]", lines[1])
            self.assertFalse(any("[PHASE_1]" in ln for ln in lines))

    def test_log_rotates_to_dated_archive_files_at_size_limit(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = _test_config(tmp, max_file_mb=0.001)  # 1024 bytes max
            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("brave", 500.0, 111)]),
            ):
                eng = target_module.SentinelEngine()
                for idx in range(25):
                    eng._log_forensic("PHASE_2", 82.0, 5.0, f"Warning burst #{idx:02d} padding text for rotation")

                archives = sorted(eng.archive_dir.glob("sentinel-*.log"))
                self.assertGreaterEqual(len(archives), 2)
                for arch in archives:
                    self.assertLessEqual(arch.stat().st_size, eng.max_log_bytes)
                self.assertTrue(eng.log_path.exists())
                self.assertLessEqual(eng.log_path.stat().st_size, eng.max_log_bytes)


if __name__ == '__main__':
    unittest.main()

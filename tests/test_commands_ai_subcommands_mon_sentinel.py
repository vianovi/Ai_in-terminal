import os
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
                "phase1_watch": {"ram_pct": 78.0},
                "phase2_warn": {"ram_pct": 84.0},
                "phase3_swap_active": {
                    "ram_avail_pct": 12.0,
                    "zram_pct": 85.0,
                    "swap_file_pct": 25.0,
                },
                "phase4_danger": {
                    "ram_avail_pct": 6.0,
                    "zram_pct": 92.0,
                    "swap_file_pct": 40.0,
                    "zram_only_avail_pct": 5.5,
                    "critical_ram_avail_pct": 2.5,
                    "critical_swap_file_pct": 80.0,
                    "confirm_ticks": 3,
                    "emergency_confirm_ticks": 2,
                    "min_victim_mb": 120.0,
                    "post_kill_cooldown_sec": 3.0,
                },
            },
            "logging": {
                "max_file_mb": max_file_mb,
                "phase2_interval_sec": 2.0,
                "phase3_interval_sec": 1.0,
                "phase4_interval_sec": 0.0,
            },
            "never_kill": ["systemd", "kwin_wayland", "fish", "ai-term"],
            "priority_apps": ["code", "dockerd"],
            "kill_strategy": "tiered_anti_freeze",
        }
    }


def _fake_vm(used_gb: float = 8.0, total_gb: float = 16.0, avail_gb: float | None = None):
    gb = 1024 ** 3
    avail = (total_gb - used_gb) if avail_gb is None else avail_gb
    return SimpleNamespace(
        used=int(used_gb * gb),
        total=int(total_gb * gb),
        available=int(max(0.0, avail) * gb),
    )


def _fake_proc(pid: int, name: str, rss_mb: float, cmdline=None):
    return SimpleNamespace(
        pid=pid,
        info={
            "pid": pid,
            "name": name,
            "memory_info": SimpleNamespace(rss=int(rss_mb * 1024 * 1024)),
            "cmdline": cmdline or [name],
        },
        name=lambda: name,
    )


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
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(12.2, 16.0, avail_gb=3.8)),
            ):
                eng = target_module.SentinelEngine()
                res0 = eng.tick(50.0, 0.0, [])
                res1 = eng.tick(79.0, 0.0, [])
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
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(13.6, 16.0, avail_gb=2.4)),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("brave", 900.0, 111)]),
            ):
                eng = target_module.SentinelEngine()
                res2 = eng.tick(85.0, 5.0, [])
                self.assertEqual(res2["alert_level"], 2)

            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(14.5, 16.0, avail_gb=1.6)),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("brave", 1200.0, 111)]),
            ):
                res3 = eng.tick(
                    90.0,
                    60.0,
                    [
                        {"name": "zRAM", "pct": 90.0, "total": 1000, "used": 900},
                        {"name": "SWAP", "pct": 30.0, "total": 1000, "used": 300},
                    ],
                )
                self.assertEqual(res3["alert_level"], 3)

            lines = eng.log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("[PHASE_2]", lines[0])
            self.assertIn("[PHASE_3]", lines[1])
            self.assertFalse(any("[PHASE_1]" in ln for ln in lines))

    def test_tiered_victim_selection_spares_never_kill_and_prefers_tab_then_app_then_priority(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = _test_config(tmp)
            with patch.object(target_module.config, "load_config", return_value=cfg):
                eng = target_module.SentinelEngine()

            procs_all = [
                _fake_proc(os.getpid(), "python3", 9000.0),
                _fake_proc(999999, "python3", 2500.0),
                _fake_proc(100, "kwin_wayland", 8000.0),
                _fake_proc(200, "code", 10240.0, ["code", "--type=renderer"]),
                _fake_proc(300, "Discord", 3072.0),
                _fake_proc(400, "brave", 7168.0, ["brave"]),
                _fake_proc(500, "brave", 450.0, ["brave", "--type=renderer"]),
                _fake_proc(600, "Isolated Web Co", 790.0),
            ]
            with patch.object(target_module.psutil, "process_iter", return_value=procs_all):
                proc, tier, mb = eng._select_victim(allow_priority=True)
                self.assertIsNotNone(proc)
                assert proc is not None
                self.assertEqual(proc.pid, 600)
                self.assertEqual(tier, "TAB")
                self.assertEqual(mb, 790.0)

            procs_no_tabs = [p for p in procs_all if p.pid not in (500, 600)]
            with patch.object(target_module.psutil, "process_iter", return_value=procs_no_tabs):
                proc, tier, _ = eng._select_victim(allow_priority=True)
                self.assertIsNotNone(proc)
                assert proc is not None
                self.assertEqual(proc.pid, 400)  # non-priority brave 7GB before priority code 10GB
                self.assertEqual(tier, "APP")

            procs_no_browser_apps = [p for p in procs_no_tabs if p.pid not in (300, 400)]
            with patch.object(target_module.psutil, "process_iter", return_value=procs_no_browser_apps):
                proc_py, tier_py, _ = eng._select_victim(allow_priority=False)
                self.assertIsNotNone(proc_py)
                assert proc_py is not None
                self.assertEqual(proc_py.pid, 999999)  # rogue python3 killable, self PID spared
                self.assertEqual(tier_py, "APP")

            procs_only_priority = [p for p in procs_no_browser_apps if p.pid != 999999]
            with patch.object(target_module.psutil, "process_iter", return_value=procs_only_priority):
                proc_no, _, _ = eng._select_victim(allow_priority=False)
                self.assertIsNone(proc_no)

                proc_yes, tier_yes, _ = eng._select_victim(allow_priority=True)
                self.assertIsNotNone(proc_yes)
                assert proc_yes is not None
                self.assertEqual(proc_yes.pid, 200)  # last-resort sacrifices code, never kwin/self
                self.assertEqual(tier_yes, "PRIO")

    def test_phase4_confirm_ticks_prevents_single_spike_kill(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = _test_config(tmp)
            victim = _fake_proc(600, "Isolated Web Co", 800.0)
            with (
                patch.object(target_module.config, "load_config", return_value=cfg),
                patch.object(target_module.psutil, "virtual_memory", return_value=_fake_vm(15.3, 16.0, avail_gb=0.67)),
                patch.object(target_module.SentinelEngine, "_get_top_hogs", return_value=[("Isolated Web Co", 800.0, 600)]),
                patch.object(target_module.SentinelEngine, "_select_victim", return_value=(victim, "TAB", 800.0)),
                patch.object(target_module.SentinelEngine, "_execute_kill") as mock_kill,
            ):
                eng = target_module.SentinelEngine()
                # Exact user screenshot scenario: Avail 4.2% while zRAM 70.6% & Swap 0% -> do NOT kill!
                res_wait = eng.tick(95.8, 40.0, [
                    {"name": "zRAM", "pct": 70.6, "total": 8000, "used": 5648},
                    {"name": "SWAP", "pct": 0.0, "total": 2000, "used": 0},
                ])
                self.assertEqual(res_wait["alert_level"], 3)
                mock_kill.assert_not_called()

                # Now RAM, zRAM (>=92%), AND Swap (>=40%) are maximized -> 3 consecutive ticks before kill
                sw_full = [
                    {"name": "zRAM", "pct": 93.0, "total": 8000, "used": 7440},
                    {"name": "SWAP", "pct": 45.0, "total": 2000, "used": 900},
                ]
                res1 = eng.tick(94.5, 75.0, sw_full)
                self.assertEqual(res1["alert_level"], 4)
                self.assertIn("CRITICAL (1/3)", res1["status"])
                mock_kill.assert_not_called()

                res2 = eng.tick(94.5, 76.0, sw_full)
                self.assertIn("CRITICAL (2/3)", res2["status"])
                mock_kill.assert_not_called()

                res3 = eng.tick(94.5, 77.0, sw_full)
                self.assertEqual(res3["alert_level"], 4)
                self.assertIn("KILLING TAB", res3["status"])
                self.assertIn("TAB Isolated Web Co (800MB)", res3["last_action"])
                self.assertIn("Avail≤6% & zRAM≥92% & Swap≥40%", res3["rule_summary"])
                mock_kill.assert_called_once()

                # Verify zRAM-only fallback (no swapfile) also spares tabs until zRAM >= 92%
                eng2 = target_module.SentinelEngine()
                res_z_low = eng2.tick(95.0, 75.0, [{"name": "zRAM", "pct": 80.0, "total": 8000, "used": 6400}])
                self.assertEqual(res_z_low["alert_level"], 3)
                res_z_hi = eng2.tick(95.0, 93.0, [{"name": "zRAM", "pct": 93.0, "total": 8000, "used": 7440}])
                self.assertEqual(res_z_hi["alert_level"], 4)
                self.assertNotIn("Swap≥", res_z_hi["rule_summary"])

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

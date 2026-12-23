from types import SimpleNamespace
import unittest
from unittest.mock import patch

import system_logic.commands.ai.subcommands.mon.collectors.process as target_module


def _proc(pid: int, name: str, rss_mb: float, cpu_pct: float):
    return SimpleNamespace(
        info={
            "pid": pid,
            "name": name,
            "memory_info": SimpleNamespace(rss=int(rss_mb * 1024 * 1024)),
            "cpu_percent": cpu_pct,
            "username": "silinux",
        }
    )


class Test_commands_ai_subcommands_mon_collectors_process(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_collect_top_processes_catches_low_ram_high_cpu_process(self):
        procs = [_proc(i, f"idle{i}", 500.0 + i, 0.2) for i in range(25)]
        procs.append(_proc(999, "ffmpeg", 45.0, 240.0))

        with patch.object(target_module.psutil, "process_iter", return_value=procs):
            res = target_module.collect_top_processes(limit=3)
            self.assertTrue(res["ok"])
            self.assertEqual(res["top_cpu"][0]["name"], "ffmpeg")
            self.assertEqual(res["top_cpu"][0]["cpu_pct"], 240.0)
            self.assertEqual(res["top_mem"][0]["name"], "idle24")

    def test_collect_process_stats_sort_by_cpu(self):
        procs = [
            _proc(1, "heavy_mem", 2000.0, 1.0),
            _proc(2, "heavy_cpu", 20.0, 140.0),
        ]
        with patch.object(target_module.psutil, "process_iter", return_value=procs):
            res = target_module.collect_process_stats(limit=1, sort_by="cpu")
            self.assertTrue(res["ok"])
            self.assertEqual(res["processes"][0]["name"], "heavy_cpu")


if __name__ == '__main__':
    unittest.main()

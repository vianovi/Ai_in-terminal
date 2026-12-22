import re
import time
import unittest
from unittest.mock import patch

import system_logic.commands.ai.subcommands.mon.ui.dashboard as target_module

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(lines):
    return [_ANSI_RE.sub("", ln) for ln in lines]


def _sample_ctx(usable: int = 120):
    peaks = target_module.SessionPeaks()
    peaks.update(
        cpu_pct=64.0,
        cpu_top_ghz=4.48,
        ram_used_gib=12.4,
        swap_ssd_gib=0.1,
        io_read_bps=420 * 1024 * 1024,
        io_write_bps=95 * 1024 * 1024,
        temp_cpu=71.0,
        temp_nvme=39.0,
        temp_hdd=32.0,
        temp_wifi=48.0,
        pkg_watt=38.2,
        net_rx_bps=8 * 1024 * 1024,
        net_tx_bps=1024 * 1024,
        ping_ms=48.0,
    )
    return {
        "usable": usable,
        "limits": {"cpu_warn": 70, "cpu_crit": 90, "ram_warn": 80, "ram_crit": 90, "temp_warn": 70, "temp_crit": 85, "ping_warn": 50, "ping_crit": 150},
        "peaks": peaks,
        "interval": 1.0,
        "target": "google.com",
        "host": "fedora",
        "distro": "Fedora Linux",
        "kernel": "6.14",
        "uptime": "1d 2h 3m",
        "loadavg": (1.45, 1.30, 1.15),
        "cpu_caps": {"phys": 6, "log": 8, "spec_max_ghz": 4.5, "epp": "performance"},
        "cpu_pct": 18.4,
        "active_threads": 5,
        "freq_info": {"ok": True, "ghz": 3.61, "top_ghz": 4.33, "cores_sampled": 8, "gov": "performance"},
        "ram_pct": 72.1,
        "ram_used_gib": 11.0,
        "ram_total_gib": 15.2,
        "ram_avail_gib": 4.2,
        "ram_avail_pct": 27.6,
        "zram_entry": {"name": "zRAM", "pct": 71.2, "used": int(5.7 * 1024**3), "total": 8 * 1024**3},
        "swap_ssd_entry": {"name": "SWAP", "pct": 0.0, "used": 0, "total": 2 * 1024**3},
        "swap_ssd_pct": 0.0,
        "io_info": {"dev": "nvme0n1", "active_pct": 1.2, "read_bps": 0.0, "write_bps": 124 * 1024},
        "top_cpu_rows": target_module._fmt_top_cpu_rows(
            [{"name": "code", "cpu_pct": 140.0}, {"name": "brave", "cpu_pct": 33.6}],
            cpu_threads=8,
        ),
        "top_mem_rows": target_module._fmt_top_mem_rows(
            [{"name": "code", "rss_bytes": int(1.52 * 1024**3)}],
            ram_total_bytes=15.2 * 1024**3,
        ),
        "temps": {"cpu": 52.0, "ssd": 35.0, "hdd": 29.0, "wifi": 41.0},
        "fan_rpm": 2100,
        "fan_state": {"profile": "performance", "pwm_mode": "auto", "boost_rem_sec": None},
        "throttle": {"ok": True, "active": False},
        "sentinel_result": {
            "active": True,
            "alert_level": 0,
            "status": "SLEEP",
            "phase": "SLEEP",
            "rule_summary": "Tab/App: Avail≤6% & zRAM≥92% & Swap≥40% · Emergency: Swap≥80% or (Avail≤2.5% & zRAM≥92%)",
            "last_action": "[18:52:10] TAB Isolated Web Co (790MB) @ Avail 6.4%, Swap 8.2%",
        },
        "power": {
            "package_power_w": 11.4,
            "core_power_w": 7.2,
            "uncore_power_w": 2.1,
            "pl1_w": 50.0,
            "mmio_pl1_w": 28.0,
            "pl2_w": 55.0,
            "battery_direction": "in",
            "battery_direction_str": "14.20 W",
            "volt_str": "12.10 V",
            "amp_str": "1.173 A",
        },
        "use_sudo": True,
        "bat_col": "",
        "bat_pct": 68,
        "bat_st_txt": "AC Charging",
        "bat_eta_pair": ("To 80%", "⏳ ~1h 12m"),
        "battery_health": {"ok": True, "health_pct": 76.5, "cycle": "728", "charge_limit_pct": 80},
        "net_rx": 120 * 1024,
        "net_tx": 18 * 1024,
        "net_iface": "wlp0s20f3",
        "ping_ms": 24.0,
        "ping_avg": 25.0,
        "ping_jit": 3.0,
        "wifi": {"ok": True, "ssid": "MyWiFi", "signal_dbm": -54.0},
        "show_disks": True,
        "show_hdd_temp": True,
        "disk_cache": [
            {"label": "root", "mount": "/", "used": 30 * 1024**3, "total": 40 * 1024**3, "free": 10 * 1024**3, "pct": 76.0},
            {"label": "Penyimpanan_NTFS", "mount": "/run/media/silinux/Penyimpanan_NTFS", "used": 296.9 * 1024**3, "total": 410.2 * 1024**3, "free": 113.4 * 1024**3, "pct": 72.0},
        ],
    }


class Test_commands_ai_subcommands_mon_ui_dashboard(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_top_cpu_normalizes_multicore_percentage(self):
        rows = _strip_ansi(
            target_module._fmt_top_cpu_rows([{"name": "code", "cpu_pct": 140.0}], cpu_threads=8)
        )
        self.assertIn("17.5%", rows[0])
        self.assertIn("(1.40 core)", rows[0])
        self.assertNotIn("140.0%", rows[0])

    def test_non_blocking_uptime_and_loadavg_do_not_call_collect_system_stats(self):
        with (
            patch.object(target_module.psutil, "boot_time", return_value=time.time() - 3720),
            patch.object(target_module.os, "getloadavg", return_value=(1.2, 0.9, 0.7)),
        ):
            self.assertEqual(target_module.get_uptime_str(), "1h 2m")
            self.assertEqual(target_module.get_loadavg(), (1.2, 0.9, 0.7))

    def test_grouped_layout_shows_sections_peaks_avail_hdd_cutoff_and_english_labels(self):
        ctx = _sample_ctx(usable=120)
        lines = _strip_ansi(target_module._build_dashboard_lines(ctx))
        text = "\n".join(lines)
        self.assertIn("✅ HEALTHY", text)
        self.assertIn("Relaxed", text)
        self.assertIn("[ COMPUTE & MEMORY ]", text)
        self.assertIn("[ TOP PROCESSES ]", text)
        self.assertIn("[ THERMAL & GUARD ]", text)
        self.assertIn("[ POWER & INTEL TDP ]", text)
        self.assertIn("[ NETWORK ]", text)
        self.assertIn("[ MOUNTED DISKS ]", text)
        self.assertIn("Active 5/8T", text)
        self.assertIn("▲Peak 64%", text)
        self.assertIn("▲Peak 4.48/4.50 GHz", text)
        self.assertIn("Avail 4.2 GiB (😌 Plenty)", text)
        self.assertIn("HDD ❄️ 29°C ▲Peak 32°C", text)
        self.assertIn("WiFi ❄️ 41°C ▲Peak 48°C", text)
        self.assertNotIn("Tot.", text)
        self.assertIn("PKG 11.4W", text)
        self.assertIn("CORE 7.2W", text)
        self.assertIn("Uncore 2.1W", text)
        self.assertIn("Cut-off 80%", text)
        self.assertIn("To 80%", text)
        self.assertIn("PERF · Auto", text)
        self.assertIn("Kill Rule", text)
        self.assertIn("Avail≤6% & zRAM≥92% & Swap≥40%", text)
        self.assertIn("Last Kill", text)
        self.assertIn("Isolated Web Co (790MB)", text)
        self.assertNotIn("Ctrl+C quit", text)
        self.assertTrue(lines[-1].startswith("────"))
        # No line should overflow the 120-char separator
        for ln in lines:
            self.assertLessEqual(len(ln), 120, f"Line overflowed 120 cols: {ln!r}")
        # Separator appears below every category block
        self.assertGreaterEqual(sum(1 for ln in lines if ln.startswith("────")), 7)

        # Narrower terminal automatically wraps TEMP so it never overflows
        narrow_lines = _strip_ansi(target_module._build_dashboard_lines(_sample_ctx(usable=96)))
        self.assertIn("Storage/WiFi", "\n".join(narrow_lines))
        for ln in narrow_lines:
            self.assertLessEqual(len(ln), 96, f"Line overflowed 96 cols: {ln!r}")

        # show_hdd_temp=False hides HDD temperature cleanly, and missing swap_ssd_entry hides SWAP (SSD)
        ctx["show_hdd_temp"] = False
        ctx["swap_ssd_entry"] = None
        text_no_hdd = "\n".join(_strip_ansi(target_module._build_dashboard_lines(ctx)))
        self.assertNotIn("HDD ", text_no_hdd)
        self.assertNotIn("SWAP (SSD)", text_no_hdd)

    def test_fan_over_6000_is_racing_and_zram_over_90_is_red(self):
        fan_txt = _strip_ansi([target_module._fan_label(6400)])[0]
        self.assertIn("Racing", fan_txt)
        self.assertIn("6400 RPM", fan_txt)

        boost_badge = _strip_ansi([
            target_module._format_fan_mode_badge({"profile": "performance", "pwm_mode": "full", "boost_rem_sec": 48})
        ])[0]
        self.assertIn("[FULL BOOST 00:48]", boost_badge)

        # Header shows blinking red dot + BOOST ON next to the day on the right, without timer
        ctx_boost = _sample_ctx(usable=120)
        ctx_boost["fan_state"] = {"profile": "performance", "pwm_mode": "full", "boost_rem_sec": 48}
        with patch.object(target_module, "now_ts", return_value="Tuesday | 22:45:00"):
            boost_lines = _strip_ansi(target_module._build_dashboard_lines(ctx_boost))
        self.assertIn("BOOST ON · Tuesday | 22:45:00", boost_lines[0])
        self.assertNotIn("00:48", boost_lines[0])
        self.assertTrue("🔴" in boost_lines[0] or "⭕" in boost_lines[0])
        self.assertIn("[FULL BOOST 00:48]", "\n".join(boost_lines))

        from system_logic.commands.ai.subcommands.mon.ui import render as mon_render
        with (
            patch.object(mon_render.ansi, "c_green", return_value="<G>"),
            patch.object(mon_render.ansi, "c_yellow", return_value="<Y>"),
            patch.object(mon_render.ansi, "c_red", return_value="<R>"),
            patch.object(mon_render.ansi, "c_dim", return_value="<D>"),
            patch.object(mon_render.ansi, "c_reset", return_value="<0>"),
        ):
            warn_bar = target_module.draw_bar(85.0, width=10, limits={"warn": 75, "crit": 90})
            crit_bar = target_module.draw_bar(91.0, width=10, limits={"warn": 75, "crit": 90})
        self.assertIn("<Y>", warn_bar)
        self.assertIn("<R>", crit_bar)

    def test_battery_bar_uses_green_for_healthy_and_red_for_low(self):
        with (
            patch.object(target_module.ansi, "c_green", return_value="<G>"),
            patch.object(target_module.ansi, "c_red", return_value="<R>"),
            patch.object(target_module.ansi, "c_yellow", return_value="<Y>"),
            patch.object(target_module.ansi, "c_cyan", return_value="<C>"),
            patch.object(target_module.ansi, "c_dim", return_value="<D>"),
            patch.object(target_module.ansi, "c_reset", return_value="<0>"),
        ):
            healthy_bar = target_module._draw_battery_bar(79.0, width=10)
            low_bar = target_module._draw_battery_bar(12.0, width=10)
        self.assertIn("<G>", healthy_bar)
        self.assertNotIn("<R>", healthy_bar)
        self.assertIn("<R>", low_bar)


if __name__ == '__main__':
    unittest.main()

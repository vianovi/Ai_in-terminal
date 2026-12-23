"""
MON Live Dashboard.

Cockpit live HUD dengan pendekatan "data yang berbicara":
- Header ringkas + status kesehatan sistem & load rata-rata per thread
- Detail CPU multi-core (active threads, avg/top/peak GHz, EPP/governor)
- RAM + Avail (ruang napas), pemisahan tegas zRAM vs SWAP SSD, & Disk I/O + session Peak
- Top CPU & Top MEM akurat (1x scan semua proses, CPU% dinormalisasi 0–100% total)
- Thermal + Fan + Throttle + Sentinel GUARD (3-Tier anti-freeze)
- Battery & Power Intel RAPL (PKG / CORE / Uncore / PL1-PL2 via --sudo + Cas ke 80%)
- Network/Ping + Mounted Partitions selaras gaya mon disk & bebas flicker
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

from system_logic.terminal import ansi
from system_logic.core.paths import MON_HISTORY_DB, MON_HISTORY_LOCK
from system_logic.core.storage import ensure_dir, snapshot_metric_sql

from ..collectors.hardware import PowerReader
from ..collectors.network import WiFiReader
from ..collectors.process import collect_process_stats, collect_top_processes
from ..collectors.system import collect_swap_breakdown
from ..config import load_config
from ..fan import read_fan_control_state
from ..sentinel import SentinelEngine
from ..utils import (
    align_lr,
    clamp,
    col_by_dbm,
    col_by_ping,
    human_bytes,
    human_rate_bps,
    now_ts,
    trim_name,
    trim_tail,
    vis_len,
)
from .render import NetSpeedTracker, draw_bar
from .report_common import estimate_battery_time


# ==========================================================
# SYSTEM & PROCESS WRAPPERS (Non-blocking, zero extra sleep)
# ==========================================================

def get_cpu_percent() -> float:
    """Get instantaneous CPU percentage without blocking."""
    if psutil is None:
        return 0.0
    try:
        return float(psutil.cpu_percent(interval=None))
    except Exception:
        return 0.0


def get_memory_info() -> Tuple[float, float, float]:
    """Get memory info: (pct, used_bytes, total_bytes)."""
    if psutil is None:
        return 0.0, 0.0, 1.0
    try:
        vm = psutil.virtual_memory()
        return float(vm.percent), float(vm.used), float(vm.total)
    except Exception:
        return 0.0, 0.0, 1.0


def get_swap_info() -> Dict[str, Any]:
    """Get swap aggregate info (untuk Sentinel)."""
    return _swap_read_total()


def get_loadavg() -> Tuple[float, float, float]:
    """Get load average: (1m, 5m, 15m) langsung tanpa blocking."""
    try:
        la1, la5, la15 = os.getloadavg()
        return float(la1), float(la5), float(la15)
    except Exception:
        return 0.0, 0.0, 0.0


def get_uptime_str() -> str:
    """Get formatted uptime string langsung dari psutil.boot_time()."""
    if psutil is None:
        return "?"
    try:
        secs = max(0, int(time.time() - float(psutil.boot_time())))
    except Exception:
        return "?"
    d = secs // 86400
    secs %= 86400
    h = secs // 3600
    m = (secs % 3600) // 60
    return f"{d}d {h}h {m}m" if d > 0 else f"{h}h {m}m"


def read_temperatures() -> Dict[str, Optional[float]]:
    """Get key temperature readings (CPU, SSD, WiFi)."""
    return _read_key_temps()


def read_fan_rpm() -> Optional[int]:
    """Get fan RPM."""
    return _read_fan_rpm()


def read_power(use_sudo: bool = False) -> Dict[str, Any]:
    """Get live power data via sysfs (delegasi ke PowerReader)."""
    return PowerReader(use_sudo=use_sudo).read()


def read_power_capacity() -> Dict[str, Any]:
    """Get battery capacity/health lengkap via PowerReader."""
    cap = PowerReader().read_capacity_health()
    if not cap.get("ok"):
        return {"ok": False}
    return cap


def get_top_cpu_processes(total_cpu: float, n: int = 3) -> List[Tuple[str, float, float]]:
    """
    Get top N processes by CPU across ALL processes (normalized 0–100% total).
    Returns [(name, total_cpu_pct, cores_used)].
    """
    procs = collect_process_stats(limit=n, sort_by="cpu")
    if not procs.get("ok"):
        return []
    cpu_threads = max(1, os.cpu_count() or 1)
    result: List[Tuple[str, float, float]] = []
    for p in procs.get("processes", []):
        raw_pct = float(p.get("cpu_pct", 0.0))
        norm_pct = clamp(raw_pct / cpu_threads, 0.0, 100.0)
        cores_used = raw_pct / 100.0
        result.append((str(p.get("name") or "?"), norm_pct, cores_used))
    return result


def get_top_mem_processes(n: int = 3) -> List[Tuple[str, float]]:
    """Get top N processes by RAM. Returns [(name, rss_gib)]."""
    procs = collect_process_stats(limit=n, sort_by="rss")
    if not procs.get("ok"):
        return []
    return [
        (str(p.get("name") or "?"), float(p.get("rss_mb", 0.0)) / 1024.0)
        for p in procs.get("processes", [])
    ]


# ==========================================================
# NETWORK — NetSpeedometer & PingSampler
# ==========================================================

class NetSpeedometer(NetSpeedTracker):
    """Alias backwards-compatible ke render.NetSpeedTracker."""
    pass


class PingSampler:
    """Background ping sampler menggunakan system ping binary."""

    def __init__(self, target: str, interval: float = 5.0) -> None:
        self.target   = target
        self.interval = float(clamp(interval, 1.0, 30.0))
        self.last_ms: Optional[float] = None
        self.max_ms: Optional[float] = None
        self.window: deque[float] = deque(maxlen=20)
        self._stop    = threading.Event()
        self._thr     = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        if not self._thr.is_alive():
            self._thr.start()

    def stop(self) -> None:
        self._stop.set()

    def avg(self) -> Optional[float]:
        if not self.window:
            return None
        return sum(self.window) / float(len(self.window))

    def jitter(self) -> Optional[float]:
        """Mean consecutive absolute delta (RFC-style jitter, tahan spike tunggal)."""
        if len(self.window) < 2:
            return None
        vals = list(self.window)
        diffs = [abs(vals[i] - vals[i - 1]) for i in range(1, len(vals))]
        return sum(diffs) / float(len(diffs))

    def _ping_once(self) -> Optional[float]:
        if not shutil.which("ping"):
            return None
        try:
            out = subprocess.check_output(
                ["ping", "-c", "1", "-W", "1", self.target],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2,
            )
            if "time=" in out:
                return float(out.split("time=", 1)[1].split()[0])
        except Exception:
            pass
        return None

    def _run(self) -> None:
        while not self._stop.is_set():
            t0 = time.time()
            ms = self._ping_once()
            if ms is not None:
                self.last_ms = ms
                self.window.append(ms)
                if self.max_ms is None or ms > self.max_ms:
                    self.max_ms = ms
            else:
                self.last_ms = None
            wait = self.interval - (time.time() - t0)
            if wait > 0:
                self._stop.wait(wait)


# ==========================================================
# DISK I/O SAMPLER
# ==========================================================

class DiskIOSampler:
    """Sampling /sys/block/<dev>/stat untuk active% dan R/W speed."""

    def __init__(self, dev: str) -> None:
        self.dev         = dev
        self.t0          = time.time()
        self.prev        = self._read_stat()
        self.sector_size = self._read_sector_size()
        self.active_pct  = 0.0
        self.read_bps    = 0.0
        self.write_bps   = 0.0

    def _read_sector_size(self) -> int:
        p = Path(f"/sys/block/{self.dev}/queue/hw_sector_size")
        try:
            v = int(p.read_text().strip())
            return v if v > 0 else 512
        except Exception:
            return 512

    def _read_stat(self) -> Optional[List[int]]:
        p = Path(f"/sys/block/{self.dev}/stat")
        try:
            return [int(x) for x in p.read_text().strip().split()]
        except Exception:
            return None

    def update(self) -> None:
        cur = self._read_stat()
        t1  = time.time()
        dt  = t1 - self.t0

        if cur is None or self.prev is None or dt <= 0:
            self.t0 = t1
            self.prev = cur
            self.active_pct = self.read_bps = self.write_bps = 0.0
            return

        try:
            d_read  = cur[2] - self.prev[2]
            d_write = cur[6] - self.prev[6]
            d_ioms  = cur[9] - self.prev[9]
            self.read_bps   = max(0.0, (d_read  * self.sector_size) / dt)
            self.write_bps  = max(0.0, (d_write * self.sector_size) / dt)
            self.active_pct = clamp((d_ioms / (dt * 1000.0)) * 100.0, 0.0, 100.0)
        except Exception:
            self.active_pct = self.read_bps = self.write_bps = 0.0

        self.t0 = t1
        self.prev = cur


# ==========================================================
# SESSION PEAKS TRACKER
# ==========================================================

@dataclass
class SessionPeaks:
    """Menyimpan nilai tertinggi (peak) selama sesi dashboard berlangsung."""

    cpu_pct: float = 0.0
    cpu_ghz: float = 0.0
    ram_used_gib: float = 0.0
    swap_ssd_gib: float = 0.0
    io_read_bps: float = 0.0
    io_write_bps: float = 0.0
    temp_cpu: Optional[float] = None
    temp_nvme: Optional[float] = None
    temp_hdd: Optional[float] = None
    temp_wifi: Optional[float] = None
    pkg_watt: Optional[float] = None
    net_rx_bps: float = 0.0
    net_tx_bps: float = 0.0
    ping_max_ms: Optional[float] = None

    @staticmethod
    def _max_opt(cur: Optional[float], val: Any) -> Optional[float]:
        if not isinstance(val, (int, float)):
            return cur
        fval = float(val)
        return fval if cur is None or fval > cur else cur

    def update(
        self,
        *,
        cpu_pct: float,
        cpu_top_ghz: Optional[float],
        ram_used_gib: float,
        swap_ssd_gib: float,
        io_read_bps: float,
        io_write_bps: float,
        temp_cpu: Optional[float],
        temp_nvme: Optional[float],
        temp_hdd: Optional[float] = None,
        temp_wifi: Optional[float] = None,
        pkg_watt: Optional[float],
        net_rx_bps: float,
        net_tx_bps: float,
        ping_ms: Optional[float],
    ) -> None:
        self.cpu_pct = max(self.cpu_pct, float(cpu_pct))
        if isinstance(cpu_top_ghz, (int, float)):
            self.cpu_ghz = max(self.cpu_ghz, float(cpu_top_ghz))
        self.ram_used_gib = max(self.ram_used_gib, float(ram_used_gib))
        self.swap_ssd_gib = max(self.swap_ssd_gib, float(swap_ssd_gib))
        self.io_read_bps = max(self.io_read_bps, float(io_read_bps))
        self.io_write_bps = max(self.io_write_bps, float(io_write_bps))
        self.temp_cpu = self._max_opt(self.temp_cpu, temp_cpu)
        self.temp_nvme = self._max_opt(self.temp_nvme, temp_nvme)
        self.temp_hdd = self._max_opt(self.temp_hdd, temp_hdd)
        self.temp_wifi = self._max_opt(self.temp_wifi, temp_wifi)
        self.pkg_watt = self._max_opt(self.pkg_watt, pkg_watt)
        self.net_rx_bps = max(self.net_rx_bps, float(net_rx_bps))
        self.net_tx_bps = max(self.net_tx_bps, float(net_tx_bps))
        self.ping_max_ms = self._max_opt(self.ping_max_ms, ping_ms)


# ==========================================================
# INTERNAL SENSOR & SYSFS HELPERS
# ==========================================================

def _swap_read_breakdown() -> List[Dict[str, Any]]:
    try:
        return collect_swap_breakdown()
    except Exception:
        return []


def _swap_read_total() -> Dict[str, Any]:
    out: Dict[str, Any] = {"ok": False, "pct": 0.0, "used": 0, "total": 0}
    if psutil is None:
        return out
    try:
        sw = psutil.swap_memory()
        out.update({
            "ok":    True,
            "pct":   float(sw.percent),
            "used":  int(sw.used),
            "total": int(sw.total),
        })
    except Exception:
        pass
    return out


def _read_hdd_sysfs_or_smart_temp(*, allow_sudo: bool = False) -> Optional[float]:
    """Read rotational SATA/HDD temperature from hwmon/drivetemp or standby-safe smartctl."""
    for sd in sorted(Path("/sys/block").glob("sd[a-z]*")):
        rot = sd / "queue" / "rotational"
        try:
            if rot.exists() and rot.read_text().strip() != "1":
                continue
        except OSError:
            pass
        for tfile in sorted((sd / "device").glob("hwmon*/temp*_input")):
            try:
                val = float(tfile.read_text().strip()) / 1000.0
                if 0.0 < val < 120.0:
                    return round(val, 1)
            except (OSError, ValueError):
                continue

    if allow_sudo and os.geteuid() != 0 and shutil.which("sudo") and shutil.which("smartctl"):
        for sd in sorted(Path("/sys/block").glob("sd[a-z]*")):
            rot = sd / "queue" / "rotational"
            try:
                if rot.exists() and rot.read_text().strip() != "1":
                    continue
            except OSError:
                continue
            try:
                proc = subprocess.run(
                    ["sudo", "-n", "smartctl", "-n", "standby", "-A", f"/dev/{sd.name}"],
                    capture_output=True,
                    text=True,
                    timeout=2.0,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout:
                    for ln in proc.stdout.splitlines():
                        if "Temperature_Celsius" in ln or "Airflow_Temperature_Cel" in ln:
                            parts = ln.split()
                            if len(parts) >= 10:
                                raw_t = parts[9].split()[0]
                                val = float(raw_t)
                                if 0.0 < val < 120.0:
                                    return round(val, 1)
            except Exception:
                continue
    return None


def _read_key_temps(*, include_hdd: bool = False, cached_hdd: Optional[float] = None) -> Dict[str, Optional[float]]:
    res: Dict[str, Optional[float]] = {"cpu": None, "ssd": None, "hdd": None, "wifi": None}
    if psutil is None:
        return res
    try:
        temps = psutil.sensors_temperatures(fahrenheit=False) or {}
    except Exception:
        return res

    for key in ("coretemp", "k10temp"):
        entries = temps.get(key) or []
        best = None
        for e in entries:
            lab = (getattr(e, "label", "") or "").lower()
            if "package" in lab or "tctl" in lab:
                best = getattr(e, "current", None)
                break
        if best is None and entries:
            best = getattr(entries[0], "current", None)
        if best is not None:
            res["cpu"] = float(best)
            break

    for k, entries in temps.items():
        lk = k.lower()
        if "nvme" in lk or "composite" in lk:
            for e in entries:
                lab = (getattr(e, "label", "") or "").lower()
                if "composite" in lab or lab == "":
                    cur = getattr(e, "current", None)
                    if cur is not None:
                        res["ssd"] = float(cur)
                        break
            if res["ssd"] is not None:
                break

    if include_hdd:
        drivetemps = temps.get("drivetemp") or []
        if drivetemps:
            cur = getattr(drivetemps[0], "current", None)
            if isinstance(cur, (int, float)):
                res["hdd"] = float(cur)
        if res["hdd"] is None:
            res["hdd"] = cached_hdd

    for k, entries in temps.items():
        lk = k.lower()
        if "iwl" in lk or "wifi" in lk or "ath" in lk:
            cur = getattr(entries[0], "current", None) if entries else None
            if cur is not None:
                res["wifi"] = float(cur)
                break

    return res


def _read_fan_rpm() -> Optional[int]:
    if psutil is None:
        return None
    try:
        fans = psutil.sensors_fans() or {}
    except Exception:
        return None
    best: Optional[int] = None
    for _k, entries in fans.items():
        for e in entries:
            lab = (getattr(e, "label", "") or "").lower()
            cur = getattr(e, "current", None)
            if cur is None:
                continue
            if "cpu" in lab:
                return int(cur)
            if best is None or int(cur) > best:
                best = int(cur)
    return best


def _read_power(reader: Optional[PowerReader] = None) -> Dict[str, Any]:
    return (reader or PowerReader()).read()


def _read_cpu_caps() -> Dict[str, Any]:
    """Read static CPU core/thread topology, EPP, and spec max frequency."""
    phys = psutil.cpu_count(logical=False) if psutil else None
    log = (psutil.cpu_count(logical=True) if psutil else None) or (os.cpu_count() or 1)

    spec_max_ghz: Optional[float] = None
    max_freqs: List[float] = []
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/cpuinfo_max_freq")):
        try:
            v = int(p.read_text().strip())
            if v > 0:
                max_freqs.append(float(v) / 1e6)
        except Exception:
            continue
    if max_freqs:
        spec_max_ghz = max(max_freqs)

    epp = None
    epp_p = Path("/sys/devices/system/cpu/cpu0/cpufreq/energy_performance_preference")
    if epp_p.exists():
        try:
            epp = epp_p.read_text().strip() or None
        except Exception:
            pass

    return {
        "phys": phys,
        "log": int(log or 1),
        "spec_max_ghz": spec_max_ghz,
        "epp": epp,
    }


def _cpu_freq_info() -> Dict[str, Any]:
    """Baca governor, rata-rata seluruh core, dan frekuensi tertinggi saat ini."""
    gov = None
    gov_p = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    if gov_p.exists():
        try:
            gov = gov_p.read_text().strip() or None
        except Exception:
            pass

    vals: List[float] = []
    try:
        for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")):
            try:
                v = int(p.read_text().strip())
                if v > 0:
                    vals.append(float(v) / 1e6)
            except Exception:
                continue
    except Exception:
        pass

    if vals:
        return {
            "ok": True,
            "ghz": sum(vals) / len(vals),
            "top_ghz": max(vals),
            "cores_sampled": len(vals),
            "gov": gov,
        }

    if psutil is not None:
        try:
            fr = psutil.cpu_freq()
            if fr and getattr(fr, "current", None):
                ghz = float(fr.current) / 1000.0
                return {"ok": True, "ghz": ghz, "top_ghz": ghz, "cores_sampled": 1, "gov": gov}
        except Exception:
            pass

    return {"ok": False, "ghz": None, "top_ghz": None, "cores_sampled": 0, "gov": gov}


# ==========================================================
# LAYOUT & STATUS HELPERS ("DATA YANG BERBICARA")
# ==========================================================

_IGNORED_FS_TYPES = {
    "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2",
    "pstore", "securityfs", "debugfs", "tracefs", "configfs", "efivarfs",
    "mqueue", "hugetlbfs", "fusectl", "autofs", "overlay", "squashfs",
}


def _mounted_partitions() -> List[Dict[str, str]]:
    if psutil is None:
        return []
    items: List[Dict[str, str]] = []
    try:
        parts = psutil.disk_partitions(all=False)
    except Exception:
        return []

    for p in parts:
        mp     = (getattr(p, "mountpoint", "") or "").strip()
        dev    = (getattr(p, "device",     "") or "").strip()
        fstype = (getattr(p, "fstype",     "") or "").strip().lower()

        if not mp or not dev:
            continue
        if fstype in _IGNORED_FS_TYPES:
            continue
        if mp.startswith(("/proc", "/sys", "/dev")):
            continue
        if mp.startswith("/run") and not mp.startswith("/run/media"):
            continue
        bdev = os.path.basename(dev)
        if bdev.startswith(("loop", "zram", "ram", "sr")):
            continue

        items.append({"mount": mp, "device": dev, "fstype": fstype})

    def _key(x: Dict[str, str]) -> Tuple[int, str]:
        mp = x.get("mount", "")
        if mp == "/":
            return (0, mp)
        if mp == "/home":
            return (1, mp)
        return (2, mp)

    return sorted(items, key=_key)


def _default_disk_label(mountpoint: str, device: str) -> str:
    if mountpoint == "/":
        return "root"
    if mountpoint == "/home":
        return "home"
    base = os.path.basename(mountpoint.rstrip("/"))
    return base if base else (os.path.basename(device) or "disk")


def _pick_root_disk_dev() -> Optional[str]:
    try:
        p = subprocess.run(
            ["findmnt", "-n", "-o", "SOURCE", "/"],
            capture_output=True, text=True, timeout=2,
        )
        if p.returncode == 0 and p.stdout:
            src = p.stdout.strip()
            if src.startswith("/dev/"):
                base = os.path.basename(src)
                p2   = subprocess.run(
                    ["lsblk", "-no", "PKNAME", f"/dev/{base}"],
                    capture_output=True, text=True, timeout=2,
                )
                if p2.returncode == 0 and p2.stdout.strip():
                    return p2.stdout.strip()
                if Path(f"/sys/block/{base}").exists():
                    return base
    except Exception:
        pass
    if Path("/sys/block/nvme0n1").exists():
        return "nvme0n1"
    if shutil.which("lsblk"):
        try:
            p = subprocess.run(
                ["lsblk", "-d", "-n", "-o", "NAME,TYPE"],
                capture_output=True, text=True, timeout=2,
            )
            if p.returncode == 0 and p.stdout:
                for ln in p.stdout.splitlines():
                    parts = ln.split()
                    if len(parts) >= 2 and parts[1] == "disk":
                        return parts[0].strip()
        except Exception:
            pass
    return None


def _net_quality(
    ping_avg_ms: Optional[float],
    jitter_ms:   Optional[float],
    wifi_dbm:    Optional[float],
    ping_warn:   float = 50.0,
    ping_crit:   float = 150.0,
) -> Tuple[str, str]:
    score = 0
    if isinstance(ping_avg_ms, (int, float)):
        score += 2 if ping_avg_ms <= ping_warn else (1 if ping_avg_ms <= ping_crit else 0)
    if isinstance(jitter_ms, (int, float)):
        score += 2 if jitter_ms <= 15 else (1 if jitter_ms <= 40 else 0)
    if isinstance(wifi_dbm, (int, float)):
        score += 2 if wifi_dbm >= -60 else (1 if wifi_dbm >= -70 else 0)
    else:
        score += 1

    if score >= 5:
        return "FAST", ansi.c_green()
    if score >= 3:
        return "OK", ansi.c_yellow()
    return "SLOW", ansi.c_red()


def _fan_label(rpm: Optional[int]) -> str:
    if rpm is None or not isinstance(rpm, int) or rpm < 0:
        return f"{ansi.c_dim()}N/A{ansi.c_reset()}"
    if rpm == 0:
        return f"{ansi.c_dim()}0 RPM (OFF){ansi.c_reset()}"
    if rpm > 6000:
        lvl = f"🏎️ {ansi.c_red()}{ansi.c_bold()}Racing{ansi.c_reset()}"
    elif rpm <= 1500:
        lvl = f"{ansi.c_green()}Low{ansi.c_reset()}"
    elif rpm <= 3200:
        lvl = f"{ansi.c_green()}Normal{ansi.c_reset()}"
    elif rpm <= 4500:
        lvl = f"{ansi.c_yellow()}Fast{ansi.c_reset()}"
    else:
        lvl = f"{ansi.c_red()}Max{ansi.c_reset()}"
    return f"{lvl} {ansi.c_dim()}({rpm} RPM){ansi.c_reset()}"


def _format_fan_mode_badge(fan_state: Optional[Dict[str, Any]]) -> str:
    """Format badge live profil BIOS + mode PWM/Boost tanpa butuh restart dashboard."""
    if not isinstance(fan_state, dict):
        return ""
    prof = str(fan_state.get("profile") or "").strip().lower()
    pwm_mode = str(fan_state.get("pwm_mode") or "").strip().lower()
    rem = fan_state.get("boost_rem_sec")

    prof_map = {
        "quiet": ("QUIET", ansi.c_cyan()),
        "balanced": ("BAL", ansi.c_green()),
        "performance": ("PERF", ansi.c_yellow()),
    }
    p_lbl, p_col = prof_map.get(prof, (prof.upper(), ansi.c_dim()))

    if pwm_mode == "full":
        if isinstance(rem, int) and rem > 0:
            timer_s = f"{rem // 60:02d}:{rem % 60:02d}"
            tag = f"{ansi.c_red()}{ansi.c_bold()}[FULL BOOST {timer_s}]{ansi.c_reset()}"
        else:
            tag = f"{ansi.c_red()}{ansi.c_bold()}[FULL Manual]{ansi.c_reset()}"
        return f" {tag}"

    bits: List[str] = []
    if p_lbl:
        bits.append(f"{p_col}{p_lbl}{ansi.c_reset()}")
    if pwm_mode == "auto":
        bits.append(f"{ansi.c_dim()}Auto{ansi.c_reset()}")
    if not bits:
        return ""
    return " [" + f"{ansi.c_dim()} · {ansi.c_reset()}".join(bits) + "]"


def _usage_emoji(pct: float, warn: float = 70.0, crit: float = 90.0) -> str:
    if pct >= crit:
        return "🥵"
    if pct >= warn:
        return "😬"
    if pct >= max(35.0, warn * 0.65):
        return "🙂"
    return "😌"


def _avail_ram_badge(avail_pct: float) -> Tuple[str, str, str]:
    if avail_pct <= 7.0:
        return "🚨", ansi.c_red(), "Critical"
    if avail_pct <= 12.0:
        return "⚠️", ansi.c_yellow(), "Tight"
    if avail_pct <= 22.0:
        return "🙂", ansi.c_cyan(), "OK"
    return "😌", ansi.c_green(), "Plenty"


def _temp_badge(temp_c: Optional[float], warn: float = 70.0, crit: float = 85.0) -> Tuple[str, str]:
    if temp_c is None:
        return "", ansi.c_dim()
    if temp_c >= crit:
        return "🔥", ansi.c_red()
    if temp_c >= warn:
        return "🌡️", ansi.c_yellow()
    if temp_c >= 52.0:
        return "🟢", ansi.c_green()
    return "❄️", ansi.c_green()


def _load_story(la1: float, la5: float, la15: float, threads: int) -> Tuple[str, str]:
    ratio = (la1 / max(1, threads))
    pct = ratio * 100.0
    if ratio >= 1.0:
        emo, col, lbl = "🚨", ansi.c_red(), "High Load"
    elif ratio >= 0.70:
        emo, col, lbl = "⚠️", ansi.c_yellow(), "Busy"
    else:
        emo, col, lbl = "😌", ansi.c_green(), "Relaxed"
    txt = (
        f"{la1:.2f}/{threads}T ({emo} {col}{lbl} ~{pct:.0f}%{ansi.c_reset()} "
        f"{ansi.c_dim()}· 5m {la5:.2f} · 15m {la15:.2f}{ansi.c_reset()})"
    )
    return txt, col


def _overall_health_badge(
    *,
    sentinel_level: int,
    ram_avail_pct: float,
    cpu_temp: Optional[float],
    temp_warn: float,
    temp_crit: float,
    throttled: bool,
    cpu_pct: float,
    cpu_warn: float,
    swap_ssd_pct: float,
) -> str:
    if sentinel_level >= 4 or (isinstance(cpu_temp, (int, float)) and cpu_temp >= temp_crit):
        return f"[{ansi.c_red()}{ansi.c_bold()}🚨 CRITICAL{ansi.c_reset()}]"
    if (
        sentinel_level in (2, 3)
        or throttled
        or ram_avail_pct <= 12.0
        or swap_ssd_pct >= 25.0
        or cpu_pct >= cpu_warn
        or (isinstance(cpu_temp, (int, float)) and cpu_temp >= temp_warn)
    ):
        return f"[{ansi.c_yellow()}{ansi.c_bold()}⚠️ BUSY{ansi.c_reset()}]"
    return f"[{ansi.c_green()}{ansi.c_bold()}✅ HEALTHY{ansi.c_reset()}]"


def _fmt_peak(val_txt: str) -> str:
    """Highlight session peaks cleanly so they stand out at a glance."""
    return f"{ansi.c_magenta()}{ansi.c_bold()}▲Peak {val_txt}{ansi.c_reset()}"


def _distro_pretty() -> str:
    p = Path("/etc/os-release")
    if not p.exists():
        return ""
    try:
        for ln in p.read_text().splitlines():
            if ln.startswith("PRETTY_NAME="):
                raw = ln.split("=", 1)[1].strip().strip('"')
                if " (" in raw:
                    raw = raw.split(" (", 1)[0].strip()
                return raw
    except Exception:
        pass
    return ""


def _uname_kernel() -> str:
    try:
        return os.uname().release
    except Exception:
        try:
            return Path("/proc/sys/kernel/osrelease").read_text().strip()
        except Exception:
            return "-"


def _fmt_top_cpu_rows(
    rows: List[Dict[str, Any]],
    *,
    cpu_threads: int,
    name_w: int = 16,
) -> List[str]:
    out: List[str] = []
    for i, p in enumerate(rows, start=1):
        nm = trim_name(str(p.get("name") or "?"), name_w)
        raw_pct = float(p.get("cpu_pct", 0.0))
        norm_pct = clamp(raw_pct / max(1, cpu_threads), 0.0, 100.0)
        cores = raw_pct / 100.0
        out.append(
            f"  {i}) {nm:<{name_w}} {norm_pct:>5.1f}%  "
            f"{ansi.c_dim()}({cores:.2f} core){ansi.c_reset()}"
        )
    return out


def _fmt_top_mem_rows(
    rows: List[Dict[str, Any]],
    *,
    ram_total_bytes: float,
    name_w: int = 16,
) -> List[str]:
    out: List[str] = []
    denom = max(1.0, ram_total_bytes)
    for i, p in enumerate(rows, start=1):
        nm = trim_name(str(p.get("name") or "?"), name_w)
        rss_b = float(p.get("rss_bytes", 0.0))
        gib = rss_b / (1024 ** 3)
        share = (rss_b / denom) * 100.0
        out.append(
            f"  {i}) {nm:<{name_w}} {gib:>5.2f} GiB "
            f"{ansi.c_dim()}({share:>4.1f}%){ansi.c_reset()}"
        )
    return out


def _fmt_peak_bps(bps: float) -> str:
    return human_rate_bps(bps)


# ==========================================================
# THROTTLE READER
# ==========================================================

class ThrottleReader:
    """Best-effort thermal throttling indicator (Intel-friendly)."""

    def __init__(self) -> None:
        self.prev_core: Optional[int] = None
        self.prev_pkg:  Optional[int] = None

    def read(self) -> Dict[str, Any]:
        base   = Path("/sys/devices/system/cpu/cpu0/thermal_throttle")
        core_p = base / "core_throttle_count"
        pkg_p  = base / "package_throttle_count"

        if not core_p.exists() and not pkg_p.exists():
            return {"ok": False}

        def _ri(p: Path) -> Optional[int]:
            try:
                return int(p.read_text().strip())
            except Exception:
                return None

        core = _ri(core_p) if core_p.exists() else None
        pkg  = _ri(pkg_p)  if pkg_p.exists()  else None

        delta_core = (core - self.prev_core) if isinstance(core, int) and isinstance(self.prev_core, int) else None
        delta_pkg  = (pkg  - self.prev_pkg)  if isinstance(pkg,  int) and isinstance(self.prev_pkg,  int) else None

        if isinstance(core, int):
            self.prev_core = core
        if isinstance(pkg, int):
            self.prev_pkg = pkg

        active = (isinstance(delta_core, int) and delta_core > 0) or (isinstance(delta_pkg, int) and delta_pkg > 0)

        return {
            "ok": True,
            "core": core,
            "pkg": pkg,
            "delta_core": delta_core,
            "delta_pkg": delta_pkg,
            "active": active,
        }


# ==========================================================
# DASHBOARD FRAME RENDERER (Testable, pure layout builder)
# ==========================================================

def _format_guard_line(sentinel_result: Dict[str, Any], ram_avail_gib: float) -> str:
    s_level  = int(sentinel_result.get("alert_level", 0) or 0)
    s_status = str(sentinel_result.get("status") or "SLEEP")
    s_phase  = str(sentinel_result.get("phase") or "SLEEP")
    s_active = bool(sentinel_result.get("active", False))

    lbl = f"{ansi.c_bold()}{'GUARD':<12}{ansi.c_reset()}:"
    if not s_active:
        return f"  {lbl} {ansi.c_dim()}DISABLED{ansi.c_reset()}"
    if s_level == 0:
        return (
            f"  {lbl} 😴 {ansi.c_green()}SLEEP{ansi.c_reset()} "
            f"{ansi.c_dim()}— Sentinel standby (Avail {ram_avail_gib:.1f} GiB){ansi.c_reset()}"
        )
    if s_level == 1:
        return (
            f"  {lbl} 👀 {ansi.c_cyan()}{s_phase}{ansi.c_reset()} "
            f"{ansi.c_dim()}— {s_status}{ansi.c_reset()}"
        )
    if s_level == 2:
        return (
            f"  {lbl} ⚠️ {ansi.c_yellow()}{s_phase}{ansi.c_reset()} "
            f"{ansi.c_yellow()}— {s_status}{ansi.c_reset()}"
        )
    if s_level == 3:
        return (
            f"  {lbl} 🔥 {ansi.c_red()}{s_phase}{ansi.c_reset()} "
            f"{ansi.c_red()}— {s_status}{ansi.c_reset()}"
        )
    return (
        f"  {lbl} 🚨 {ansi.c_red()}{ansi.c_bold()}{s_phase}{ansi.c_reset()} "
        f"{ansi.c_red()}{ansi.c_bold()}— {s_status}{ansi.c_reset()}"
    )


def _format_tdp_line(power: Dict[str, Any], peaks: SessionPeaks, *, use_sudo: bool) -> str:
    pl1_disp = power.get("mmio_pl1_w") or power.get("pl1_w")
    pl1_cap = power.get("pl1_w")
    pl2_w = power.get("pl2_w")

    lim_bits: List[str] = []
    if isinstance(pl1_disp, (int, float)) and isinstance(pl1_cap, (int, float)) and pl1_disp != pl1_cap:
        lim_bits.append(f"PL1 {pl1_disp:.0f}W/{pl1_cap:.0f}W")
    elif isinstance(pl1_disp, (int, float)):
        lim_bits.append(f"PL1 {pl1_disp:.0f}W")
    if isinstance(pl2_w, (int, float)):
        lim_bits.append(f"PL2 {pl2_w:.0f}W")
    lim_txt = " · ".join(lim_bits) if lim_bits else "TDP -"

    lbl = f"{ansi.c_bold()}{'Intel TDP':<12}{ansi.c_reset()}:"
    pkg_w = power.get("package_power_w")
    core_w = power.get("core_power_w")
    uncore_w = power.get("uncore_power_w")
    psys_w = power.get("psys_power_w")

    if isinstance(pkg_w, (int, float)):
        pkg_txt = f"{ansi.c_cyan()}{ansi.c_bold()}PKG {pkg_w:.1f}W{ansi.c_reset()}"
        if isinstance(peaks.pkg_watt, (int, float)):
            pkg_txt += f" {_fmt_peak(f'{peaks.pkg_watt:.1f}W')}"
        parts = [pkg_txt]
        if isinstance(core_w, (int, float)):
            parts.append(f"CORE {ansi.c_green()}{core_w:.1f}W{ansi.c_reset()}")
        if isinstance(uncore_w, (int, float)):
            parts.append(f"Uncore {ansi.c_yellow()}{uncore_w:.1f}W{ansi.c_reset()}")
        if isinstance(psys_w, (int, float)) and psys_w > 0.05:
            parts.append(f"PSYS {psys_w:.1f}W")
        parts.append(f"{ansi.c_dim()}[{lim_txt}]{ansi.c_reset()}")
        return f"  {lbl} " + " · ".join(parts)

    st = str(power.get("package_power_status") or "")
    if st == "sampling":
        return f"  {lbl} {ansi.c_dim()}sampling RAPL... [{lim_txt}]{ansi.c_reset()}"
    hint = "use 'ai mon --sudo' for PKG/CORE/Uncore watts" if not use_sudo else "RAPL requires sudo"
    return f"  {lbl} {ansi.c_dim()}{lim_txt} · {hint}{ansi.c_reset()}"


def _draw_battery_bar(pct: float, width: int = 10) -> str:
    """Battery bar where higher percentage is healthy (green/cyan) and low is red."""
    val = clamp(float(pct), 0.0, 100.0)
    fill = int(width * val / 100.0)
    if val <= 15.0:
        col = ansi.c_red()
    elif val <= 30.0:
        col = ansi.c_yellow()
    elif val >= 90.0:
        col = ansi.c_cyan()
    else:
        col = ansi.c_green()
    return f"{col}{'█' * fill}{ansi.c_dim()}{'░' * (width - fill)}{ansi.c_reset()}"


def _sec(title: str) -> str:
    return f"  {ansi.c_bold()}{ansi.c_cyan()}[ {title} ]{ansi.c_reset()}"


def _kv(label: str, value: str, *, bold: bool = False) -> str:
    prefix = ansi.c_bold() if bold else ""
    suffix = ansi.c_reset() if bold else ""
    return f"  {prefix}{label:<12}{suffix}: {value}"


def _build_dashboard_lines(ctx: Dict[str, Any]) -> List[str]:
    """Assemble clean grouped dashboard lines inspired by mon disk & mon batt."""
    usable = int(ctx["usable"])
    limits = ctx.get("limits") or {}
    cpu_warn = float(limits.get("cpu_warn", 70))
    cpu_crit = float(limits.get("cpu_crit", 90))
    ram_warn = float(limits.get("ram_warn", 80))
    ram_crit = float(limits.get("ram_crit", 90))
    temp_warn = float(limits.get("temp_warn", 70))
    temp_crit = float(limits.get("temp_crit", 85))
    ping_warn = float(limits.get("ping_warn", 50))
    ping_crit = float(limits.get("ping_crit", 150))

    peaks: SessionPeaks = ctx["peaks"]
    sep = f"{ansi.c_dim()}{ansi.hr(usable)}{ansi.c_reset()}"
    _out: List[str] = []
    _ap = _out.append

    cpu = float(ctx["cpu_pct"])
    ram_pct = float(ctx["ram_pct"])
    ram_used_gib = float(ctx["ram_used_gib"])
    ram_total_gib = float(ctx["ram_total_gib"])
    ram_avail_gib = float(ctx["ram_avail_gib"])
    ram_avail_pct = float(ctx["ram_avail_pct"])
    sentinel_res = ctx["sentinel_result"]
    s_level = int(sentinel_res.get("alert_level", 0) or 0)
    temps = ctx["temps"]
    th = ctx["throttle"]
    cpu_t = temps.get("cpu")
    ssd_t = temps.get("ssd")
    wifi_t = temps.get("wifi")
    swap_ssd_pct = float(ctx["swap_ssd_pct"])

    # --- Header ---
    badge = _overall_health_badge(
        sentinel_level=s_level,
        ram_avail_pct=ram_avail_pct,
        cpu_temp=cpu_t,
        temp_warn=temp_warn,
        temp_crit=temp_crit,
        throttled=bool(th.get("active")),
        cpu_pct=cpu,
        cpu_warn=cpu_warn,
        swap_ssd_pct=swap_ssd_pct,
    )
    fan_st = ctx.get("fan_state") or {}
    boost_badge = ""
    if str(fan_st.get("pwm_mode") or "").lower() == "full":
        blink_dot = "🔴" if int(time.time()) % 2 == 0 else "⭕"
        if ansi.c_red():
            blink_dot = f"\x1b[5m{blink_dot}\x1b[25m"
        boost_badge = f"{blink_dot} {ansi.c_red()}{ansi.c_bold()}BOOST ON{ansi.c_reset()} {ansi.c_dim()}·{ansi.c_reset()} "

    _ap(align_lr(
        f"{ansi.c_cyan()}{ansi.c_bold()}AI MON{ansi.c_reset()} {ansi.c_dim()}• Live Cockpit{ansi.c_reset()}  {badge}",
        f"{boost_badge}{ansi.c_dim()}{now_ts()} · {ctx['interval']:.1f}s{ansi.c_reset()}",
        usable,
    ))

    caps = ctx["cpu_caps"]
    phys_c = caps.get("phys")
    log_t = int(caps.get("log") or 1)
    core_spec = f"{phys_c}C/{log_t}T" if phys_c else f"{log_t}T"
    spec_ghz = caps.get("spec_max_ghz")
    spec_txt = f" (max {spec_ghz:.1f}GHz)" if isinstance(spec_ghz, float) else ""
    _ap(align_lr(
        f"{ansi.c_dim()}Host:{ansi.c_reset()} {ctx['host']} · {ctx['distro'] or '-'} · {core_spec}{spec_txt}",
        f"{ansi.c_dim()}Up:{ansi.c_reset()} {ctx['uptime']} · {ansi.c_dim()}Kernel:{ansi.c_reset()} {ctx['kernel']}",
        usable,
    ))

    la1, la5, la15 = ctx["loadavg"]
    load_str, _ = _load_story(la1, la5, la15, log_t)
    _ap(f"{ansi.c_dim()}Load:{ansi.c_reset()} {load_str}")
    _ap(sep)

    # --- [ COMPUTE & MEMORY ] ---
    _ap(_sec("COMPUTE & MEMORY"))
    fi = ctx["freq_info"]
    active_t = int(ctx["active_threads"])
    cpu_emo = _usage_emoji(cpu, cpu_warn, cpu_crit)
    cpu_bar = draw_bar(cpu, width=10, limits={"warn": int(cpu_warn), "crit": int(cpu_crit)})
    _ap(_kv(
        "CPU",
        f"{cpu_emo} [{cpu_bar}] {cpu:>5.1f}% {_fmt_peak(f'{peaks.cpu_pct:.0f}%')} · "
        f"Active {active_t}/{log_t}T",
        bold=True,
    ))
    if fi.get("ok") and isinstance(fi.get("ghz"), (int, float)):
        avg_g = float(fi["ghz"])
        top_g = float(fi.get("top_ghz") or avg_g)
        peak_g = peaks.cpu_ghz if peaks.cpu_ghz > 0 else top_g
        max_lim = f"/{spec_ghz:.2f}" if isinstance(spec_ghz, float) else ""
        gov = fi.get("gov") or ""
        gov_s = f" {ansi.c_dim()}({gov}){ansi.c_reset()}" if gov else ""
        _ap(_kv(
            "Core Freq",
            f"Avg {avg_g:.2f} GHz · Top {top_g:.2f} GHz · "
            f"{_fmt_peak(f'{peak_g:.2f}{max_lim} GHz')}{gov_s}",
        ))

    ram_emo = _usage_emoji(ram_pct, ram_warn, ram_crit)
    ram_bar = draw_bar(ram_pct, width=10, limits={"warn": int(ram_warn), "crit": int(ram_crit)})
    av_emo, av_col, av_lbl = _avail_ram_badge(ram_avail_pct)
    _ap(_kv(
        "RAM",
        f"{ram_emo} [{ram_bar}] {ram_pct:>5.1f}%  {ram_used_gib:.1f}/{ram_total_gib:.1f} GiB · "
        f"Avail {av_col}{ram_avail_gib:.1f} GiB ({av_emo} {av_lbl}){ansi.c_reset()} · "
        f"{_fmt_peak(f'{peaks.ram_used_gib:.1f}G')}",
        bold=True,
    ))

    zram_entry = ctx.get("zram_entry")
    if zram_entry:
        zp = float(zram_entry["pct"])
        _ap(_kv(
            "zRAM",
            f"{_usage_emoji(zp, 75, 90.01)} [{draw_bar(zp, width=10, limits={'warn': 75, 'crit': 90})}] "
            f"{zp:>5.1f}%  {human_bytes(zram_entry['used'])}/{human_bytes(zram_entry['total'])} "
            f"{ansi.c_dim()}(RAM compressed){ansi.c_reset()}",
        ))
    else:
        _ap(_kv("zRAM", f"{ansi.c_dim()}(inactive){ansi.c_reset()}"))

    swap_ssd_entry = ctx.get("swap_ssd_entry")
    if swap_ssd_entry:
        sp = float(swap_ssd_entry["pct"])
        _ap(_kv(
            "SWAP (SSD)",
            f"{_usage_emoji(sp, 30, 65)} [{draw_bar(sp, width=10, limits={'warn': 30, 'crit': 65})}] "
            f"{sp:>5.1f}%  {human_bytes(swap_ssd_entry['used'])}/{human_bytes(swap_ssd_entry['total'])} · "
            f"{_fmt_peak(f'{peaks.swap_ssd_gib:.1f}G')}",
        ))

    io_info = ctx.get("io_info")
    if io_info:
        util = float(io_info["active_pct"])
        r_bps = float(io_info["read_bps"])
        w_bps = float(io_info["write_bps"])
        io_emo = _usage_emoji(util, 60, 85)
        u_col = ansi.c_green() if util <= 60 else (ansi.c_yellow() if util <= 85 else ansi.c_red())
        _ap(_kv(
            "Disk I/O",
            f"{io_emo} {u_col}{util:>5.1f}%{ansi.c_reset()} ({io_info['dev']}) · "
            f"R {human_rate_bps(r_bps)} {_fmt_peak(_fmt_peak_bps(peaks.io_read_bps))} · "
            f"W {human_rate_bps(w_bps)} {_fmt_peak(_fmt_peak_bps(peaks.io_write_bps))}",
        ))

    _ap(sep)

    # --- [ TOP PROCESSES ] ---
    _ap(_sec("TOP PROCESSES"))
    top_cpu_rows = ctx["top_cpu_rows"]
    top_mem_rows = ctx["top_mem_rows"]
    _ap(f"  {ansi.c_bold()}Top CPU{ansi.c_reset()} {ansi.c_dim()}(total {log_t}T, 0–100%){ansi.c_reset()}")
    for ln in top_cpu_rows:
        _ap("  " + ln)
    _ap(f"  {ansi.c_bold()}Top MEM{ansi.c_reset()} {ansi.c_dim()}({ram_total_gib:.1f} GiB total){ansi.c_reset()}")
    for ln in top_mem_rows:
        _ap("  " + ln)

    _ap(sep)

    # --- [ THERMAL & GUARD ] ---
    _ap(_sec("THERMAL & GUARD"))
    hdd_t = temps.get("hdd")
    ce, ccol = _temp_badge(cpu_t, temp_warn, temp_crit)
    se, scol = _temp_badge(ssd_t, 60, 75)
    we, wcol = _temp_badge(wifi_t, temp_warn, temp_crit)
    cpu_t_txt = f"{ce} {ccol}{cpu_t:.0f}°C{ansi.c_reset()}" if isinstance(cpu_t, (int, float)) else "-"
    if isinstance(peaks.temp_cpu, float):
        cpu_t_txt += f" {_fmt_peak(f'{peaks.temp_cpu:.0f}°C')}"
    ssd_t_txt = f"{se} {scol}{ssd_t:.0f}°C{ansi.c_reset()}" if isinstance(ssd_t, (int, float)) else "-"
    if isinstance(peaks.temp_nvme, float):
        ssd_t_txt += f" {_fmt_peak(f'{peaks.temp_nvme:.0f}°C')}"
    hdd_bit = ""
    hdd_val = ""
    if ctx.get("show_hdd_temp"):
        he, hcol = _temp_badge(hdd_t, 50, 60)
        if isinstance(hdd_t, (int, float)):
            hdd_val = f"{he} {hcol}{hdd_t:.0f}°C{ansi.c_reset()}"
            if isinstance(peaks.temp_hdd, float):
                hdd_val += f" {_fmt_peak(f'{peaks.temp_hdd:.0f}°C')}"
        else:
            hdd_val = f"{ansi.c_dim()}-{ansi.c_reset()}"
        hdd_bit = f" · HDD {hdd_val}"
    wifi_t_txt = f"{we} {wcol}{wifi_t:.0f}°C{ansi.c_reset()}" if isinstance(wifi_t, (int, float)) else "-"
    if isinstance(peaks.temp_wifi, float):
        wifi_t_txt += f" {_fmt_peak(f'{peaks.temp_wifi:.0f}°C')}"

    if th.get("ok"):
        if th.get("active"):
            parts = []
            dc, dp = th.get("delta_core"), th.get("delta_pkg")
            if isinstance(dc, int) and dc > 0:
                parts.append(f"+core {dc}")
            if isinstance(dp, int) and dp > 0:
                parts.append(f"+pkg {dp}")
            extra = f" ({', '.join(parts)})" if parts else ""
            th_txt = f"🔥 {ansi.c_red()}THROT{extra}{ansi.c_reset()}"
        else:
            th_txt = f"✅ {ansi.c_green()}OK{ansi.c_reset()}"
    else:
        th_txt = f"{ansi.c_dim()}N/A{ansi.c_reset()}"

    temp_full = _kv("TEMP", f"CPU {cpu_t_txt} · NVMe {ssd_t_txt}{hdd_bit} · WiFi {wifi_t_txt}", bold=True)
    if vis_len(temp_full) <= usable:
        _ap(temp_full)
    else:
        _ap(_kv("TEMP", f"CPU {cpu_t_txt} · NVMe {ssd_t_txt}", bold=True))
        sub_bits = ([f"HDD {hdd_val}"] if ctx.get("show_hdd_temp") else []) + [f"WiFi {wifi_t_txt}"]
        _ap(_kv("Storage/WiFi", " · ".join(sub_bits)))
    _ap(_kv("Fan/Throt", f"{_fan_label(ctx['fan_rpm'])}{_format_fan_mode_badge(ctx.get('fan_state'))} · Throttle {th_txt}"))
    _ap(_format_guard_line(sentinel_res, ram_avail_gib))

    rule_txt = str(sentinel_res.get("rule_summary") or "").strip()
    if rule_txt:
        rule_line = _kv("Kill Rule", f"{ansi.c_dim()}{rule_txt}{ansi.c_reset()}")
        if vis_len(rule_line) <= usable or " · " not in rule_txt:
            _ap(rule_line)
        else:
            part_a, part_b = rule_txt.split(" · ", 1)
            _ap(_kv("Kill Rule", f"{ansi.c_dim()}{part_a}{ansi.c_reset()}"))
            if "Emergency:" in part_b:
                _ap(_kv("Emergency", f"{ansi.c_dim()}{part_b.replace('Emergency:', '', 1).strip()}{ansi.c_reset()}"))
            else:
                _ap(_kv("Emergency", f"{ansi.c_dim()}{part_b}{ansi.c_reset()}"))

    last_act = str(sentinel_res.get("last_action") or "").strip()
    if last_act:
        _ap(_kv("Last Kill", f"{ansi.c_yellow()}{last_act}{ansi.c_reset()}"))
    elif sentinel_res.get("active"):
        _ap(_kv("Last Kill", f"{ansi.c_dim()}None this session{ansi.c_reset()}"))

    _ap(sep)

    # --- [ POWER & INTEL TDP ] ---
    _ap(_sec("POWER & INTEL TDP"))
    power = ctx["power"]
    _ap(_format_tdp_line(power, peaks, use_sudo=bool(ctx.get("use_sudo"))))

    bat_col = ctx["bat_col"]
    lvl_i = ctx["bat_pct"]
    lvl_txt = f"{lvl_i}%" if isinstance(lvl_i, int) else "?"
    b_bar = _draw_battery_bar(float(lvl_i or 0), width=10)
    direction = str(power.get("battery_direction") or "unknown")
    bat_emo = "⚡" if direction == "in" else ("🔋" if direction == "out" else "🔌")
    dir_lbl = {"in": "In", "out": "Out", "hold": "Hold"}.get(direction, "Flow")
    dir_w = power.get("battery_direction_str") or "N/A"
    flow_txt = f"{dir_lbl} {ansi.c_yellow()}{dir_w}{ansi.c_reset()} @ {power.get('volt_str', 'N/A')} | {power.get('amp_str', 'N/A')}"
    eta_pair = ctx.get("bat_eta_pair")
    batt_health = ctx["battery_health"]
    health_bits = ""
    if batt_health.get("ok"):
        cyc_s = f" · {batt_health['cycle']}x" if batt_health.get("cycle") else ""
        lim_s = f" · Cut-off {batt_health['charge_limit_pct']}%" if batt_health.get("charge_limit_pct") else ""
        health_bits = f" · {ansi.c_dim()}Health {batt_health['health_pct']:.1f}%{cyc_s}{lim_s}{ansi.c_reset()}"

    _ap(_kv("Battery", f"{bat_emo} {bat_col}{lvl_txt}{ansi.c_reset()} [{b_bar}] [{ctx['bat_st_txt']}]{health_bits}", bold=True))
    _ap(_kv("Batt Flow", flow_txt))
    if eta_pair:
        _ap(_kv(eta_pair[0], eta_pair[1]))

    _ap(sep)

    # --- [ NETWORK ] ---
    _ap(_sec("NETWORK"))
    rx = human_rate_bps(ctx["net_rx"])
    tx = human_rate_bps(ctx["net_tx"])
    ping_ms = ctx["ping_ms"]
    ping_avg = ctx["ping_avg"]
    jit = ctx["ping_jit"]
    ping_txt = "TO" if ping_ms is None else f"{ping_ms:.0f}ms"
    avg_txt = "-" if ping_avg is None else f"{ping_avg:.0f}ms"
    jit_txt = "-" if jit is None else f"{jit:.0f}ms"
    peak_ping_txt = f" · {_fmt_peak(f'{peaks.ping_max_ms:.0f}ms')}" if isinstance(peaks.ping_max_ms, float) else ""
    pcol = col_by_ping(ping_ms)

    wifi = ctx["wifi"]
    wifi_sig = wifi.get("signal_dbm") if wifi.get("ok") else None
    q_lbl, q_col = _net_quality(
        ping_avg,
        jit,
        wifi_sig if isinstance(wifi_sig, (int, float)) else None,
        ping_warn=ping_warn,
        ping_crit=ping_crit,
    )
    _ap(_kv(
        f"NET [{ctx['net_iface'] or 'all'}]",
        f"{q_col}{q_lbl}{ansi.c_reset()} · "
        f"↓{rx} {_fmt_peak(_fmt_peak_bps(peaks.net_rx_bps))} · "
        f"↑{tx} {_fmt_peak(_fmt_peak_bps(peaks.net_tx_bps))}",
        bold=True,
    ))
    wifi_txt = ""
    if wifi.get("ok"):
        ssid = wifi.get("ssid") or "-"
        sig_txt = f"{wifi_sig:.0f} dBm" if isinstance(wifi_sig, (int, float)) else "-"
        wifi_txt = f" · WiFi {trim_name(ssid, 14)} ({col_by_dbm(wifi_sig)}{sig_txt}{ansi.c_reset()})"
    _ap(_kv(
        "Ping / WiFi",
        f"{ctx['target']} {pcol}{ping_txt}{ansi.c_reset()} "
        f"{ansi.c_dim()}(avg {avg_txt} · jit {jit_txt}){ansi.c_reset()}{peak_ping_txt}{wifi_txt}",
    ))
    _ap(sep)

    # --- [ DISKS ] ---
    if ctx["show_disks"]:
        disk_cache = ctx["disk_cache"]
        _ap(_sec("MOUNTED DISKS"))
        if not disk_cache:
            _ap(f"  {ansi.c_dim()}(no mounted partitions){ansi.c_reset()}")
        else:
            name_w, free_w, bar_w, used_w = 8, 8, 10, 16
            mount_w = max(12, usable - 71)
            for d in disk_cache:
                pct = float(d.get("pct", 0.0))
                used = float(d.get("used", 0.0))
                total = float(d.get("total", 0.0))
                free = float(d.get("free", 0.0))
                label = str(d.get("label") or "disk")
                mp = str(d.get("mount") or "-")
                d_emo = _usage_emoji(pct, 75, 90)
                used_total = f"{human_bytes(used)}/{human_bytes(total)}"
                _ap(
                    f"  {d_emo} {ansi.c_bold()}{trim_name(label, name_w):<{name_w}}{ansi.c_reset()} | "
                    f"Free {human_bytes(free):<{free_w}} | "
                    f"[{draw_bar(pct, width=bar_w, limits={'warn': 75, 'crit': 90})}] {pct:>3.0f}% | "
                    f"{used_total:<{used_w}} | "
                    f"{ansi.c_dim()}{trim_tail(mp, mount_w)}{ansi.c_reset()}"
                )
        _ap(sep)

    return _out


# ==========================================================
# MAIN DASHBOARD RUNNER
# ==========================================================

def _prime_sudo_session() -> bool:
    """Ask sudo password once BEFORE entering alt-screen when --sudo is requested."""
    if os.geteuid() == 0:
        return True
    if not shutil.which("sudo"):
        return False
    if subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=3, check=False).returncode == 0:
        return True
    if not sys.stdin.isatty():
        return False
    ansi.print_info("Meminta akses sudo untuk membaca sensor Intel RAPL (Package/Core/Uncore)...")
    return subprocess.run(["sudo", "-v"], timeout=30, check=False).returncode == 0


def run_live_dashboard(argv: List[str]) -> int:
    """
    Live HUD Cockpit.

    Options:
      --interval N
      --compact
      --target HOST
      --no-disks
      --maxwidth N
      --sudo
    """
    if psutil is None:
        ansi.print_brief_error("Monitoring requires 'psutil' library.")
        print("Install (Fedora): sudo dnf install python3-psutil")
        return 1

    mon_cfg = load_config()
    ui_cfg = mon_cfg.get("ui", {}) if isinstance(mon_cfg.get("ui"), dict) else {}
    col_cfg = mon_cfg.get("collectors", {}) if isinstance(mon_cfg.get("collectors"), dict) else {}
    limits = ui_cfg.get("limits", {}) if isinstance(ui_cfg.get("limits"), dict) else {}

    interval      = float(ui_cfg.get("refresh_rate", 1.0))
    compact       = bool(ui_cfg.get("compact_mode", False))
    target        = str(col_cfg.get("ping_target", "google.com") or "google.com")
    ping_int      = float(col_cfg.get("ping_interval", 2.0))
    show_disks    = bool(ui_cfg.get("show_disks", True))
    show_hdd_temp = bool(ui_cfg.get("show_hdd_temp", True))
    maxwidth: Optional[int] = None
    use_sudo      = False

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--compact", "compact"):
            compact = True
        elif a == "--no-disks":
            show_disks = False
        elif a == "--sudo":
            use_sudo = True
        elif a == "--interval" and i + 1 < len(argv):
            try:
                interval = float(argv[i + 1])
            except Exception:
                pass
            i += 1
        elif a == "--target" and i + 1 < len(argv):
            target = argv[i + 1].strip() or target
            i += 1
        elif a == "--maxwidth" and i + 1 < len(argv):
            try:
                maxwidth = int(float(argv[i + 1]))
            except Exception:
                maxwidth = None
            i += 1
        i += 1

    interval = float(clamp(interval, 0.2, 5.0))
    if use_sudo:
        use_sudo = _prime_sudo_session()

    ns = NetSpeedometer()
    ns.update()
    disk_dev = _pick_root_disk_dev()
    disk_io = DiskIOSampler(disk_dev) if disk_dev else None
    ping = PingSampler(target=target, interval=max(ping_int, interval * 2.0))
    thr = ThrottleReader()
    power_reader = PowerReader(use_sudo=use_sudo)
    ping.start()

    sentinel = SentinelEngine()
    peaks = SessionPeaks()
    cpu_caps = _read_cpu_caps()

    last_snap = 0.0
    SNAP_EVERY = 600.0
    last_hw = 0.0
    HW_EVERY = 30.0
    last_top = 0.0
    TOP_EVERY = 4.0
    last_disks = 0.0
    DISK_EVERY = 10.0
    last_freq = 0.0
    FREQ_EVERY = 1.0

    distro = _distro_pretty()
    kernel = _uname_kernel()
    host = socket.gethostname()

    top_cpu_rows: List[str] = []
    top_mem_rows: List[str] = []
    disk_cache: List[Dict[str, Any]] = []
    freq_info: Dict[str, Any] = {"ok": False}
    battery_health: Dict[str, Any] = read_power_capacity()
    cached_hdd_temp: Optional[float] = None

    input_muter = ansi.MuteInputDuringWait()
    ansi.alt_screen_enter()
    ansi.cursor_hide()

    try:
        # Prime per-CPU & per-process counters so the first tick has meaningful deltas
        try:
            psutil.cpu_percent(interval=None, percpu=True)
        except Exception:
            pass
        try:
            for p in psutil.process_iter():
                try:
                    p.cpu_percent(interval=None)
                except Exception:
                    continue
        except Exception:
            pass

        with input_muter:
            while True:
                cols, _rows = ansi.term_size()
                usable = min(cols, 120)
                if isinstance(maxwidth, int) and maxwidth > 40:
                    usable = min(usable, int(maxwidth))

                try:
                    per_cpu = [float(x) for x in psutil.cpu_percent(interval=None, percpu=True)]
                except Exception:
                    per_cpu = []
                if per_cpu:
                    cpu = sum(per_cpu) / len(per_cpu)
                    active_threads = sum(1 for x in per_cpu if x >= 5.0)
                else:
                    cpu = get_cpu_percent()
                    active_threads = 0

                try:
                    vm = psutil.virtual_memory()
                    ram_pct = float(vm.percent)
                    ram_used = float(vm.used)
                    ram_total = float(vm.total)
                    ram_avail = float(getattr(vm, "available", max(0.0, ram_total - ram_used)))
                except Exception:
                    ram_pct = ram_used = ram_avail = 0.0
                    ram_total = 1.0

                ram_used_gib = ram_used / (1024 ** 3)
                ram_total_gib = ram_total / (1024 ** 3)
                ram_avail_gib = ram_avail / (1024 ** 3)
                ram_avail_pct = (ram_avail / ram_total * 100.0) if ram_total > 0 else 0.0

                swap_breakdown = _swap_read_breakdown()
                swap_total = _swap_read_total()
                zram_entry = next((e for e in swap_breakdown if e.get("name") == "zRAM"), None)
                swap_ssd_entry = next((e for e in swap_breakdown if e.get("name") == "SWAP"), None)
                swap_ssd_gib = (float(swap_ssd_entry["used"]) / (1024 ** 3)) if swap_ssd_entry else 0.0
                swap_ssd_pct = float(swap_ssd_entry["pct"]) if swap_ssd_entry else 0.0

                now_m = time.time()
                if now_m - last_hw >= HW_EVERY:
                    if show_hdd_temp:
                        cached_hdd_temp = _read_hdd_sysfs_or_smart_temp(allow_sudo=use_sudo)
                    last_hw = now_m

                temps = _read_key_temps(include_hdd=show_hdd_temp, cached_hdd=cached_hdd_temp)
                fan_state = read_fan_control_state()
                fan_rpm = _read_fan_rpm()
                if fan_rpm is None and isinstance(fan_state.get("fan_rpm"), int):
                    fan_rpm = int(fan_state["fan_rpm"])
                power = _read_power(power_reader)
                wifi = WiFiReader.read()
                th = thr.read()

                swap_pct_f = float(swap_total.get("pct", 0.0))
                sentinel_result = sentinel.tick(ram_pct, swap_pct_f, swap_breakdown)

                ns.update()
                if disk_io:
                    disk_io.update()

                if now_m - last_freq >= FREQ_EVERY:
                    freq_info = _cpu_freq_info()
                    last_freq = now_m

                if now_m - last_top >= TOP_EVERY:
                    top_data = collect_top_processes(limit=3)
                    log_t = int(cpu_caps.get("log") or 1)
                    if top_data.get("ok"):
                        top_cpu_rows = _fmt_top_cpu_rows(top_data.get("top_cpu", []), cpu_threads=log_t)
                        top_mem_rows = _fmt_top_mem_rows(top_data.get("top_mem", []), ram_total_bytes=ram_total)
                    if not top_cpu_rows:
                        top_cpu_rows = [f"  {ansi.c_dim()}(no data){ansi.c_reset()}"]
                    if not top_mem_rows:
                        top_mem_rows = [f"  {ansi.c_dim()}(no data){ansi.c_reset()}"]
                    last_top = now_m

                if show_disks and (now_m - last_disks >= DISK_EVERY):
                    mounts = _mounted_partitions()
                    disk_cache = []
                    for m in mounts:
                        mp, dev = m["mount"], m["device"]
                        label = _default_disk_label(mp, dev)
                        try:
                            du = shutil.disk_usage(mp)
                            used_pct = (du.used / du.total) * 100.0 if du.total else 0.0
                            disk_cache.append({
                                "label": label,
                                "mount": mp,
                                "device": dev,
                                "used": du.used,
                                "total": du.total,
                                "free": du.free,
                                "pct": used_pct,
                            })
                        except Exception:
                            continue
                    last_disks = now_m

                lvl = power.get("percent")
                lvl_i = int(lvl) if isinstance(lvl, int) else None
                st_raw = str(power.get("status_raw") or "Unknown")
                plugged = power.get("ac_online")
                if not isinstance(plugged, bool):
                    plugged = power.get("plugged")
                plugged_b = bool(plugged) if isinstance(plugged, bool) else False

                bat_col = ansi.c_green()
                if plugged_b:
                    if st_raw.lower() == "full" or lvl_i == 100:
                        st_txt = "AC Full"
                        bat_col = ansi.c_cyan()
                    elif st_raw.lower() == "not charging":
                        st_txt = "AC Hold (Cut-off)"
                        bat_col = ansi.c_cyan()
                    elif "charg" in st_raw.lower():
                        st_txt = "AC Charging"
                    else:
                        st_txt = f"AC ({st_raw})"
                else:
                    st_txt = "On Battery"
                    if lvl_i is not None and lvl_i < 20:
                        bat_col = ansi.c_red()
                    elif lvl_i is not None and lvl_i < 35:
                        bat_col = ansi.c_yellow()

                if now_m - last_snap >= SNAP_EVERY:
                    cap = read_power_capacity()
                    if cap.get("ok"):
                        battery_health = cap
                        model = str(cap.get("model") or "BAT")
                        health = round(float(cap["health_pct"]), 2)
                        full = round(float(cap["full"]), 2)
                        ensure_dir(MON_HISTORY_DB.parent)
                        snapshot_metric_sql(MON_HISTORY_DB, MON_HISTORY_LOCK, "battery", model, "health_pct", health)
                        snapshot_metric_sql(MON_HISTORY_DB, MON_HISTORY_LOCK, "battery", model, "capacity_full", full)
                        if isinstance(cap.get("cycle_int"), int):
                            snapshot_metric_sql(
                                MON_HISTORY_DB,
                                MON_HISTORY_LOCK,
                                "battery",
                                model,
                                "cycle_count",
                                float(cap["cycle_int"]),
                            )
                    last_snap = now_m

                peaks.update(
                    cpu_pct=cpu,
                    cpu_top_ghz=freq_info.get("top_ghz"),
                    ram_used_gib=ram_used_gib,
                    swap_ssd_gib=swap_ssd_gib,
                    io_read_bps=disk_io.read_bps if disk_io else 0.0,
                    io_write_bps=disk_io.write_bps if disk_io else 0.0,
                    temp_cpu=temps.get("cpu"),
                    temp_nvme=temps.get("ssd"),
                    temp_hdd=temps.get("hdd"),
                    temp_wifi=temps.get("wifi"),
                    pkg_watt=power.get("package_power_w"),
                    net_rx_bps=ns.rx,
                    net_tx_bps=ns.tx,
                    ping_ms=ping.max_ms if ping.max_ms is not None else ping.last_ms,
                )

                io_info = (
                    {
                        "dev": disk_dev,
                        "active_pct": disk_io.active_pct,
                        "read_bps": disk_io.read_bps,
                        "write_bps": disk_io.write_bps,
                    }
                    if disk_io and disk_dev
                    else None
                )

                lines = _build_dashboard_lines({
                    "usable": usable,
                    "limits": limits,
                    "peaks": peaks,
                    "interval": interval,
                    "target": target,
                    "host": host,
                    "distro": distro,
                    "kernel": kernel,
                    "uptime": get_uptime_str(),
                    "loadavg": get_loadavg(),
                    "cpu_caps": cpu_caps,
                    "cpu_pct": cpu,
                    "active_threads": active_threads,
                    "freq_info": freq_info,
                    "ram_pct": ram_pct,
                    "ram_used_gib": ram_used_gib,
                    "ram_total_gib": ram_total_gib,
                    "ram_avail_gib": ram_avail_gib,
                    "ram_avail_pct": ram_avail_pct,
                    "zram_entry": zram_entry,
                    "swap_ssd_entry": swap_ssd_entry,
                    "swap_ssd_pct": swap_ssd_pct,
                    "io_info": io_info,
                    "top_cpu_rows": top_cpu_rows,
                    "top_mem_rows": top_mem_rows,
                    "temps": temps,
                    "fan_rpm": fan_rpm,
                    "fan_state": fan_state,
                    "throttle": th,
                    "sentinel_result": sentinel_result,
                    "power": power,
                    "use_sudo": use_sudo,
                    "bat_col": bat_col,
                    "bat_pct": lvl_i,
                    "bat_st_txt": st_txt,
                    "bat_eta_pair": estimate_battery_time(battery_health, power, lang="en"),
                    "battery_health": battery_health,
                    "net_rx": ns.rx,
                    "net_tx": ns.tx,
                    "net_iface": ns.iface,
                    "ping_ms": ping.last_ms,
                    "ping_avg": ping.avg(),
                    "ping_jit": ping.jitter(),
                    "wifi": wifi,
                    "show_disks": show_disks,
                    "show_hdd_temp": show_hdd_temp,
                    "disk_cache": disk_cache,
                })

                # Flicker-free render: home cursor + clear-to-EOL per line + clear remainder
                rendered = "\x1b[H" + "\n".join(f"{ln}\x1b[K" for ln in lines) + "\n\x1b[J"
                sys.stdout.write(rendered)
                sys.stdout.flush()

                time.sleep(interval)

    except KeyboardInterrupt:
        pass
    except Exception as ex:
        try:
            ansi.cursor_show()
            ansi.alt_screen_exit()
        except Exception:
            pass
        ansi.print_brief_error(f"Dashboard crash: {type(ex).__name__}")
        print(str(ex))
        return 1
    finally:
        try:
            ping.stop()
        except Exception:
            pass
        try:
            ansi.cursor_show()
            ansi.alt_screen_exit()
        except Exception:
            pass

    return 0

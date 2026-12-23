"""
MON System Collector.
Membaca: CPU, RAM, Swap, Load Average, Uptime.

UPDATED: Tambah collect_swap_breakdown() untuk parse /proc/swaps per-device.
"""

import time
from pathlib import Path
from typing import Dict, Any, Optional, List

import psutil


# ==========================================================
# SWAP BREAKDOWN
# ==========================================================

def collect_swap_breakdown() -> List[Dict[str, Any]]:
    """
    Parse /proc/swaps dan return list swap device TERPISAH.

    Return list of dict:
        name     (str)   - display name: "zRAM" atau "SWAP"
        filename (str)   - path dari /proc/swaps
        type     (str)   - "partition" atau "file"
        total    (int)   - bytes
        used     (int)   - bytes
        pct      (float) - persentase pemakaian

    Urutan: zRAM selalu duluan, lalu SWAP.
    Jika error atau tidak ada entry: return [].
    """
    proc_swaps = Path("/proc/swaps")
    if not proc_swaps.exists():
        return []

    try:
        lines = proc_swaps.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []

    entries: List[Dict[str, Any]] = []

    # Baris pertama header, skip
    for line in lines[1:]:
        parts = line.split()
        # Format: Filename  Type  Size(KB)  Used(KB)  Priority
        if len(parts) < 4:
            continue

        filename  = parts[0].strip()
        swap_type = parts[1].strip()

        try:
            size_kb = int(parts[2])
            used_kb = int(parts[3])
        except (ValueError, IndexError):
            continue

        total_bytes = size_kb * 1024
        used_bytes  = used_kb * 1024
        pct         = (used_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0

        # Nama display dinamis berdasarkan device name
        basename = Path(filename).name.lower()
        if "zram" in basename:
            display_name = "zRAM"
        else:
            display_name = "SWAP"

        entries.append({
            "name":     display_name,
            "filename": filename,
            "type":     swap_type,
            "total":    total_bytes,
            "used":     used_bytes,
            "pct":      round(pct, 2),
        })

    # zRAM duluan, lalu urut berdasarkan filename
    entries.sort(key=lambda e: (0 if e["name"] == "zRAM" else 1, e["filename"]))
    return entries


# ==========================================================
# SYSTEM STATS
# ==========================================================

def collect_system_stats() -> Dict[str, Any]:
    """
    Membaca statistik sistem dasar.

    Returns dict:
        ok, cpu_pct, cpu_count,
        load_1m, load_5m, load_15m,
        ram_total, ram_used, ram_free, ram_pct,
        swap_total, swap_used, swap_free, swap_pct,
        swap_breakdown (List[Dict]),
        uptime_sec
    """
    if not psutil:
        return {"ok": False, "error": "psutil not available"}

    try:
        # CPU
        cpu_pct   = psutil.cpu_percent(interval=0.1)
        cpu_count = psutil.cpu_count(logical=True) or 1

        # Load Average
        load_1m: Optional[float] = None
        load_5m: Optional[float] = None
        load_15m: Optional[float] = None
        try:
            load = psutil.getloadavg()
            load_1m, load_5m, load_15m = load
        except (AttributeError, OSError):
            pass

        # RAM
        vm        = psutil.virtual_memory()
        ram_total = vm.total
        ram_used  = vm.used
        ram_free  = vm.available
        ram_pct   = vm.percent

        # Swap aggregate (untuk Sentinel)
        sw         = psutil.swap_memory()
        swap_total = sw.total
        swap_used  = sw.used
        swap_free  = sw.free
        swap_pct   = sw.percent

        # Swap breakdown per device (untuk UI render)
        swap_breakdown = collect_swap_breakdown()

        # Uptime
        uptime_sec: Optional[int] = None
        try:
            uptime_sec = int(time.time() - psutil.boot_time())
        except (AttributeError, OSError):
            pass

        return {
            "ok":             True,
            "cpu_pct":        cpu_pct,
            "cpu_count":      cpu_count,
            "load_1m":        load_1m,
            "load_5m":        load_5m,
            "load_15m":       load_15m,
            "ram_total":      ram_total,
            "ram_used":       ram_used,
            "ram_free":       ram_free,
            "ram_pct":        ram_pct,
            "swap_total":     swap_total,
            "swap_used":      swap_used,
            "swap_free":      swap_free,
            "swap_pct":       swap_pct,
            "swap_breakdown": swap_breakdown,
            "uptime_sec":     uptime_sec,
        }

    except Exception as e:
        return {"ok": False, "error": str(e)}
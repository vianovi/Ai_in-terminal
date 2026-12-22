"""
MON Process Collector.
Membaca: Top processes by RAM/CPU, Process monster detection.
"""

from typing import Dict, Any, List, Optional, Set

import psutil


def _scan_processes() -> List[Dict[str, Any]]:
    """Collect snapshot of active user/system processes in a single pass."""
    procs: List[Dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent", "username"]):
        try:
            info = p.info
            mem_info = info.get("memory_info")
            rss = mem_info.rss if mem_info is not None else 0
            procs.append({
                "pid": info.get("pid"),
                "name": info.get("name", "unknown"),
                "rss_bytes": rss,
                "rss_mb": rss / (1024 * 1024),
                "cpu_pct": float(info.get("cpu_percent") or 0.0),
                "username": info.get("username", "unknown"),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError, ValueError):
            continue
    return procs


def collect_top_processes(limit: int = 3) -> Dict[str, Any]:
    """Return top CPU and top MEM lists from a single process scan across all processes."""
    if not psutil:
        return {"ok": False, "error": "psutil not available"}

    try:
        procs = [p for p in _scan_processes() if p["rss_bytes"] > 0 or p["cpu_pct"] > 0.0]
        top_cpu = sorted(procs, key=lambda x: (x["cpu_pct"], x["rss_bytes"]), reverse=True)[:limit]
        top_mem = sorted(procs, key=lambda x: x["rss_bytes"], reverse=True)[:limit]
        return {
            "ok": True,
            "top_cpu": top_cpu,
            "top_mem": top_mem,
            "count": len(procs),
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def collect_process_stats(limit: int = 10, sort_by: str = "rss") -> Dict[str, Any]:
    """
    Mengambil daftar proses dengan penggunaan RAM/CPU tertinggi.

    Args:
        limit: Jumlah proses yang dikembalikan
        sort_by: 'rss' (default) atau 'cpu'

    Returns:
        Dict berisi: ok, processes (list of dict), count
    """
    if not psutil:
        return {
            "ok": False,
            "error": "psutil not available"
        }

    try:
        procs = _scan_processes()
        key_fn = (lambda x: x["cpu_pct"]) if sort_by == "cpu" else (lambda x: x["rss_bytes"])
        procs.sort(key=key_fn, reverse=True)

        return {
            "ok": True,
            "processes": procs[:limit],
            "count": len(procs),
        }

    except Exception as e:
        return {
            "ok": False,
            "error": str(e)
        }


def find_process_monster(whitelist: Optional[Set[str]] = None) -> Optional[Dict[str, Any]]:
    """
    Mencari proses dengan RAM usage terbesar (untuk OOM killer).

    Args:
        whitelist: Set nama proses yang tidak boleh dikill

    Returns:
        Dict info proses atau None jika tidak ada kandidat
    """
    if not psutil:
        return None

    if whitelist is None:
        whitelist = set()

    try:
        candidates = []
        for p in psutil.process_iter(['pid', 'name', 'memory_info']):
            try:
                name = p.info.get('name', '')
                if name in whitelist:
                    continue

                mem_info = p.info.get('memory_info')
                if mem_info:
                    rss = mem_info.rss
                    candidates.append({
                        "pid": p.info.get('pid'),
                        "name": name,
                        "rss_bytes": rss,
                        "rss_mb": rss / (1024 * 1024),
                        "process": p
                    })
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue

        if not candidates:
            return None

        # Sort by RSS
        candidates.sort(key=lambda x: x['rss_bytes'], reverse=True)
        return candidates[0]

    except Exception:
        return None
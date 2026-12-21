"""
MON Disk Intelligence Report (`ai mon disk`).

Menyediakan diagnostik storage komprehensif:
- Inventaris disk fisik & partisi terpasang via `lsblk` (NVMe, SATA/AHCI, USB, HDD/SSD)
- Telemetri sysfs/hwmon tanpa sudo (firmware, PCIe link speed/width, scheduler, suhu, I/O boot)
- Pembacaan SMART via `smartctl` (JSON-first dengan fallback parser teks) untuk NVMe & SATA/ATA
- Penilaian kesehatan & peringatan dini (wear, suhu, spare, critical warning, bad sectors)
- Pencatatan & perbandingan riwayat harian (TBW, TBR, health %, power-on hours) ke SQLite MON
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

from system_logic.terminal import ansi

from ..config import get_nested, load_config, register_known_disk
from ..storage import (
    get_category_metrics,
    get_comparison_text,
    get_metric_value,
    list_metric_dates,
    snapshot_metric,
)
from ..utils import human_bytes, read_int, read_text
from .render import draw_bar


_VIRTUAL_DISK_PREFIXES = ("loop", "zram", "ram", "sr", "dm-", "md")
_NVME_DATA_UNIT_BYTES = 512_000  # NVMe spec: 1 Data Unit = 1000 * 512 bytes
_GB_DIVISOR = 1_000_000_000.0  # Decimal GB (konsisten dengan spesifikasi TBW pabrikan)


@dataclass
class DiskReportOptions:
    """Parsed CLI options untuk `ai mon disk`."""

    use_sudo: bool = False
    deep: bool = False
    only: Optional[str] = None
    show_history: bool = False
    full_history: bool = False
    compare_date: Optional[str] = None
    compare_end_date: Optional[str] = None
    compare_days: Optional[int] = None
    as_json: bool = False
    show_help: bool = False
    error: Optional[str] = None


@dataclass
class DiskDiagnostic:
    """Ringkasan penilaian kesehatan dan temuan risiko per disk."""

    status: str  # HEALTHY | ATTENTION | CRITICAL | LIMITED
    color: str
    alerts: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


# ==========================================================
# CLI Argument Parsing & Help
# ==========================================================

def _is_valid_iso_date(val: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val or ""):
        return False
    try:
        from datetime import date as _date
        _date.fromisoformat(val)
        return True
    except ValueError:
        return False


def _parse_compare_token(raw_val: str, opts: DiskReportOptions) -> Optional[str]:
    """Parse --compare value: N / Nd (hari), YYYY-MM-DD, atau DATE1..DATE2 / DATE1:DATE2 / DATE1,DATE2."""
    val = (raw_val or "").strip()
    if not val:
        return "Opsi --compare membutuhkan jumlah hari (mis. 5 / 30d) atau tanggal YYYY-MM-DD."

    m_days = re.fullmatch(r"(\d+)\s*[dDhH]?", val)
    if m_days:
        days = int(m_days.group(1))
        if days <= 0:
            return "Jumlah hari pada --compare harus lebih dari 0."
        opts.compare_days = days
        return None

    for sep in ("..", ":", ","):
        if sep in val:
            parts = [p.strip() for p in val.split(sep)]
            if len(parts) != 2 or not _is_valid_iso_date(parts[0]) or not _is_valid_iso_date(parts[1]):
                return f"Rentang tanggal --compare tidak valid: '{val}' (gunakan YYYY-MM-DD{sep}YYYY-MM-DD)."
            opts.compare_date, opts.compare_end_date = sorted(parts)
            return None

    if _is_valid_iso_date(val):
        opts.compare_date = val
        return None

    return f"Format --compare tidak dikenal: '{val}' (contoh: 5, 30d, 2026-01-06, atau 2025-12-28..2026-01-07)."


def parse_disk_args(args: List[str]) -> DiskReportOptions:
    """Parse argumen CLI untuk `ai mon disk`."""
    opts = DiskReportOptions()
    i = 0
    while i < len(args):
        raw = str(args[i] or "").strip()
        if not raw:
            i += 1
            continue
        if raw in ("-h", "--help", "help"):
            opts.show_help = True
            return opts
        if raw == "--sudo":
            opts.use_sudo = True
            i += 1
            continue
        if raw == "--deep":
            opts.use_sudo = True
            opts.deep = True
            i += 1
            continue
        if raw == "--history":
            opts.show_history = True
            if i + 1 < len(args) and _is_valid_iso_date(str(args[i + 1] or "").strip()):
                opts.compare_date = str(args[i + 1]).strip()
                i += 2
            else:
                i += 1
            continue
        if raw.startswith("--history="):
            val = raw.split("=", 1)[1].strip()
            if not _is_valid_iso_date(val):
                opts.error = f"Format tanggal --history tidak valid: '{val}' (gunakan YYYY-MM-DD)."
                return opts
            opts.show_history = True
            opts.compare_date = val
            i += 1
            continue
        if raw == "--full":
            opts.show_history = True
            opts.full_history = True
            i += 1
            continue
        if raw == "--compare":
            if i + 1 >= len(args):
                opts.error = "Opsi --compare membutuhkan jumlah hari atau tanggal (YYYY-MM-DD)."
                return opts
            opts.show_history = True
            err = _parse_compare_token(str(args[i + 1] or ""), opts)
            if err:
                opts.error = err
                return opts
            if (
                opts.compare_date
                and opts.compare_end_date is None
                and i + 2 < len(args)
                and _is_valid_iso_date(str(args[i + 2] or "").strip())
            ):
                d1, d2 = sorted([opts.compare_date, str(args[i + 2]).strip()])
                opts.compare_date, opts.compare_end_date = d1, d2
                i += 3
            else:
                i += 2
            continue
        if raw.startswith("--compare="):
            opts.show_history = True
            err = _parse_compare_token(raw.split("=", 1)[1], opts)
            if err:
                opts.error = err
                return opts
            i += 1
            continue
        if raw == "--json":
            opts.as_json = True
            i += 1
            continue
        if raw == "--only":
            if i + 1 >= len(args) or not args[i + 1].strip():
                opts.error = "Opsi --only membutuhkan nama device (contoh: --only nvme0n1)."
                return opts
            opts.only = args[i + 1].strip()
            i += 2
            continue
        if raw.startswith("--only="):
            val = raw.split("=", 1)[1].strip()
            if not val:
                opts.error = "Opsi --only=DEV tidak boleh kosong."
                return opts
            opts.only = val
            i += 1
            continue
        if raw.startswith("-"):
            opts.error = f"Opsi tidak dikenal: {raw}. Lihat 'ai mon disk --help'."
            return opts
        if opts.only is None:
            opts.only = raw
            i += 1
            continue
        opts.error = f"Argumen berlebih: '{raw}'. Gunakan --only DEV untuk memilih satu disk."
        return opts

    if opts.full_history and (opts.compare_date or opts.compare_end_date or opts.compare_days is not None):
        opts.error = "Opsi --full menampilkan semua data tanpa compare; jangan digabung dengan --compare."
    return opts


def print_disk_help() -> None:
    """Tampilkan bantuan khusus untuk `ai mon disk`."""
    ansi.print_info("AI Monitor — Storage Health & SMART Intelligence (`ai mon disk`)")
    print()
    print(f"{ansi.c_bold()}PENGGUNAAN{ansi.c_reset()}")
    print("  ai mon disk [DEV] [--only DEV] [--sudo|--deep] [--json]")
    print("  ai mon disk --history [--only DEV] [--compare TARGET] [--full] [--json]")
    print()
    print(f"{ansi.c_bold()}OPSI{ansi.c_reset()}")
    print("  --only DEV                 Filter satu disk (device, mount '/', model, atau serial)")
    print("  --sudo                     Gunakan sudo untuk membaca atribut SMART/TBW lengkap")
    print("  --deep                     Mode lengkap (--sudo + cek error log & self-test SMART)")
    print("  --history                  Mode riwayat & perbandingan historis (tanpa sudo, default 30 hari)")
    print("  --compare N | TGL [TGL2]   Compare N hari terakhir (mis. 5 / 30d), vs TGL, atau TGL1..TGL2")
    print("  --full                     Tampilkan seluruh riwayat snapshot tanpa compare")
    print("  --json                     Keluarkan hasil terstruktur dalam format JSON")
    print("  -h, --help                 Tampilkan bantuan ini")
    print()
    print(f"{ansi.c_bold()}CONTOH{ansi.c_reset()}")
    print("  ai mon disk")
    print("  sudo ai mon disk --deep")
    print("  ai mon disk --history")
    print("  ai mon disk --history --compare 5 --only nvme0n1")
    print("  ai mon disk --history --compare 2025-12-28 2026-01-07")
    print("  ai mon disk --history --full --only /")
    print()


# ==========================================================
# Discovery: lsblk + Partitions
# ==========================================================

def _safe_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    try:
        s = str(val).strip().rstrip("%")
        if not s:
            return None
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _collect_partitions_recursive(node: dict[str, Any], out: List[dict[str, Any]]) -> None:
    """Kumpulkan partisi / child block devices (termasuk LVM/crypt di bawah disk)."""
    for child in node.get("children") or []:
        if not isinstance(child, dict):
            continue
        name = str(child.get("name") or "").strip()
        mount = str(child.get("mountpoint") or "").strip()
        mountpoints = child.get("mountpoints")
        if not mount and isinstance(mountpoints, list):
            valid_mps = [str(m) for m in mountpoints if m]
            mount = ", ".join(valid_mps)
        fstype = str(child.get("fstype") or "").strip()
        size_b = _safe_int(child.get("size"))
        fssize_b = _safe_int(child.get("fssize"))
        fsused_b = _safe_int(child.get("fsused"))
        fsavail_b = _safe_int(child.get("fsavail"))
        fsuse_pct = _safe_float(str(child.get("fsuse%") or "").rstrip("%"))
        if fsuse_pct is None and fssize_b and fsused_b is not None and fssize_b > 0:
            fsuse_pct = round((fsused_b / fssize_b) * 100.0, 1)

        if name:
            out.append({
                "name": name,
                "type": str(child.get("type") or "").strip(),
                "size_bytes": size_b,
                "fstype": fstype,
                "mountpoint": mount,
                "fssize_bytes": fssize_b,
                "fsused_bytes": fsused_b,
                "fsavail_bytes": fsavail_b,
                "fsuse_pct": fsuse_pct,
            })
        if child.get("children"):
            _collect_partitions_recursive(child, out)


def lsblk_disks() -> List[dict[str, Any]]:
    """Ambil daftar disk fisik beserta partisi/filesystem via `lsblk -J`."""
    if not shutil.which("lsblk"):
        return []

    cmds = [
        [
            "lsblk", "-J", "-b",
            "-o", "NAME,MODEL,SIZE,TYPE,TRAN,ROTA,MOUNTPOINT,FSTYPE,FSSIZE,FSUSED,FSAVAIL,FSUSE%,SERIAL,REV,RM",
        ],
        ["lsblk", "-J", "-d", "-o", "NAME,MODEL,SIZE,TYPE,TRAN,ROTA"],
    ]

    devs: List[dict[str, Any]] = []
    for cmd in cmds:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=4, check=False)
            if p.returncode == 0 and p.stdout:
                parsed = json.loads(p.stdout).get("blockdevices", [])
                if isinstance(parsed, list):
                    devs = parsed
                    break
        except Exception:
            continue

    res: List[dict[str, Any]] = []
    for x in devs:
        if not isinstance(x, dict):
            continue
        if x.get("type") != "disk":
            continue
        name = str(x.get("name") or "").strip()
        if not name or name.startswith(_VIRTUAL_DISK_PREFIXES):
            continue

        size_bytes = _safe_int(x.get("size"))
        size_str = human_bytes(float(size_bytes)) if size_bytes is not None else str(x.get("size") or "").strip()
        rota_val = x.get("rota")
        if isinstance(rota_val, bool):
            rota = "1" if rota_val else "0"
        else:
            rota = str(rota_val or "").strip()

        parts: List[dict[str, Any]] = []
        _collect_partitions_recursive(x, parts)

        res.append({
            "name": name,
            "dev": f"/dev/{name}",
            "model": str(x.get("model") or "").strip(),
            "serial": str(x.get("serial") or "").strip(),
            "rev": str(x.get("rev") or "").strip(),
            "size": size_str or "-",
            "size_bytes": size_bytes,
            "tran": str(x.get("tran") or "").strip().lower(),
            "rota": rota,
            "removable": bool(x.get("rm")) if isinstance(x.get("rm"), bool) else str(x.get("rm") or "") == "1",
            "partitions": parts,
        })
    return res


def _clean_id_token(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip())
    return cleaned.strip("_")


def build_disk_item_id(
    disk: dict[str, Any],
    sysfs: Optional[dict[str, Any]] = None,
    smart: Optional[dict[str, Any]] = None,
    *,
    use_serial_id: bool = True,
) -> str:
    """Bentuk identitas unik disk dari model + serial agar tidak tertukar saat nama device berubah."""
    sysfs = sysfs or {}
    smart = smart or {}
    dev_name = str(disk.get("name") or "disk").strip() or "disk"
    if not use_serial_id:
        return dev_name
    model = _clean_id_token(str(smart.get("model") or disk.get("model") or sysfs.get("model") or ""))
    serial = _clean_id_token(str(smart.get("serial") or disk.get("serial") or sysfs.get("serial") or ""))
    if model and serial:
        return f"{model}#{serial}"
    if serial:
        return f"{_clean_id_token(dev_name)}#{serial}"
    return dev_name


def _disk_matches_filter(disk: dict[str, Any], target: str, *, item_id: str = "") -> bool:
    norm_dev = target.removeprefix("/dev/").lower()
    tlow = target.lower()
    dname = str(disk.get("name") or "").lower()
    ddev = str(disk.get("dev") or "").lower()
    serial = str(disk.get("serial") or "").lower()
    model = str(disk.get("model") or "").lower()
    if norm_dev == dname or tlow == ddev:
        return True
    if serial and tlow == serial:
        return True
    if item_id and tlow == item_id.lower():
        return True
    if model and (tlow == model or (len(tlow) >= 3 and tlow in model)):
        return True
    parts = disk.get("partitions") or []
    return any(
        str(p.get("name") or "").lower() == norm_dev
        or target == str(p.get("mountpoint") or "")
        or target in [m.strip() for m in str(p.get("mountpoint") or "").split(",") if m.strip()]
        for p in parts
    )


def filter_disks(disks: List[dict[str, Any]], only: Optional[str]) -> tuple[List[dict[str, Any]], Optional[str]]:
    """Filter daftar disk berdasarkan device, `/dev/...`, partisi, mountpoint, model, atau serial."""
    if not only:
        return disks, None

    target = only.strip()
    matched = [d for d in disks if _disk_matches_filter(d, target)]
    if not matched:
        avail = ", ".join(str(d.get("name")) for d in disks) or "-"
        return [], f"Disk '{only}' tidak ditemukan. Disk terdeteksi: {avail}."
    return matched, None


# ==========================================================
# Sysfs / Hwmon Telemetry (Zero-sudo)
# ==========================================================

def _parse_active_scheduler(raw: str) -> str:
    match = re.search(r"\[([^\]]+)\]", raw or "")
    if match:
        return match.group(1).strip()
    return (raw or "").strip()


def _read_hwmon_temps(dev_dir: Path) -> List[dict[str, Any]]:
    """Baca sensor suhu dari `/sys/block/<dev>/device/hwmon*`."""
    temps: List[dict[str, Any]] = []
    if not dev_dir.exists():
        return temps

    try:
        hwmons = sorted(dev_dir.glob("hwmon*"))
    except OSError:
        return temps

    for hm in hwmons:
        try:
            inputs = sorted(hm.glob("temp*_input"))
        except OSError:
            continue
        for inp in inputs:
            val_mc = read_int(inp)
            if val_mc is None:
                continue
            prefix = inp.name.removesuffix("_input")
            label = read_text(hm / f"{prefix}_label") or prefix
            max_mc = read_int(hm / f"{prefix}_max")
            crit_mc = read_int(hm / f"{prefix}_crit")
            temps.append({
                "label": label,
                "temp_c": round(val_mc / 1000.0, 1),
                "max_c": round(max_mc / 1000.0, 1) if max_mc is not None else None,
                "crit_c": round(crit_mc / 1000.0, 1) if crit_mc is not None else None,
            })
    return temps


def collect_sysfs_disk_info(name: str, sys_block_root: Path = Path("/sys/block"), sys_pci_root: Path = Path("/sys/bus/pci/devices")) -> dict[str, Any]:
    """Kumpulkan telemetri kernel sysfs & hwmon tanpa membutuhkan hak root."""
    blk = sys_block_root / name
    info: dict[str, Any] = {
        "model": "",
        "firmware": "",
        "serial": "",
        "transport": "",
        "state": "",
        "pci_address": "",
        "pcie_link": "",
        "pcie_max_link": "",
        "pcie_downgraded": False,
        "rotational": None,
        "logical_bs": None,
        "physical_bs": None,
        "scheduler": "",
        "temps": [],
        "boot_read_bytes": None,
        "boot_write_bytes": None,
        "in_flight_io": None,
    }
    if not blk.exists():
        return info

    dev_dir = blk / "device"
    info["model"] = read_text(dev_dir / "model")
    info["firmware"] = read_text(dev_dir / "firmware_rev") or read_text(dev_dir / "rev")
    info["serial"] = read_text(dev_dir / "serial")
    info["transport"] = read_text(dev_dir / "transport")
    info["state"] = read_text(dev_dir / "state")
    info["pci_address"] = read_text(dev_dir / "address")

    rota = read_int(blk / "queue" / "rotational")
    if rota in (0, 1):
        info["rotational"] = bool(rota)
    info["logical_bs"] = read_int(blk / "queue" / "logical_block_size")
    info["physical_bs"] = read_int(blk / "queue" / "physical_block_size")
    info["scheduler"] = _parse_active_scheduler(read_text(blk / "queue" / "scheduler"))
    info["temps"] = _read_hwmon_temps(dev_dir)

    # PCIe link telemetry
    addr = info["pci_address"]
    if addr and (sys_pci_root / addr).exists():
        pci = sys_pci_root / addr
        cur_spd = read_text(pci / "current_link_speed").replace(" PCIe", "")
        cur_wid = read_text(pci / "current_link_width")
        max_spd = read_text(pci / "max_link_speed").replace(" PCIe", "")
        max_wid = read_text(pci / "max_link_width")
        if cur_spd and cur_wid:
            info["pcie_link"] = f"{cur_spd} x{cur_wid}"
        if max_spd and max_wid:
            info["pcie_max_link"] = f"{max_spd} x{max_wid}"
        if cur_spd and max_spd and cur_wid and max_wid:
            if cur_spd != max_spd or cur_wid != max_wid:
                info["pcie_downgraded"] = True

    # Kernel block I/O counters since boot (/sys/block/<dev>/stat)
    stat_raw = read_text(blk / "stat")
    if stat_raw:
        fields = stat_raw.split()
        if len(fields) >= 9:
            try:
                read_sectors = int(fields[2])
                write_sectors = int(fields[6])
                in_flight = int(fields[8])
                info["boot_read_bytes"] = read_sectors * 512
                info["boot_write_bytes"] = write_sectors * 512
                info["in_flight_io"] = in_flight
            except ValueError:
                pass

    return info


# ==========================================================
# SMART Parsing (JSON-first + Text Fallback)
# ==========================================================

def _empty_smart() -> dict[str, Any]:
    return {
        "available": False,
        "permission_denied": False,
        "protocol": "",
        "model": "",
        "serial": "",
        "firmware": "",
        "health_text": "Unknown",
        "health_color": ansi.c_dim(),
        "passed": None,
        "health_pct": None,
        "wear_pct": None,
        "available_spare_pct": None,
        "available_spare_threshold_pct": None,
        "critical_warning": None,
        "temp_c": None,
        "temp_str": "N/A",
        "temp_sensors": [],
        "power_on_hours": None,
        "power_on": "N/A",
        "power_cycles": None,
        "unsafe_shutdowns": None,
        "tbw_gb": None,
        "tbr_gb": None,
        "has_tbw": False,
        "has_tbr": False,
        "media_errors": None,
        "error_log_entries": None,
        "reallocated_sectors": None,
        "pending_sectors": None,
        "uncorrectable_sectors": None,
        "udma_crc_errors": None,
        "warning_temp_time_min": None,
        "critical_temp_time_min": None,
        "selftest_summary": "",
        "raw_messages": [],
    }


def _format_power_on(hours: Optional[int], *, compact: bool = False) -> str:
    if hours is None or hours < 0:
        return "N/A"
    days, rem_h = divmod(hours, 24)
    if compact:
        if days >= 365:
            years, rem_d = divmod(days, 365)
            return f"{hours:,}j ({years}t {rem_d}h)"
        if days > 0:
            return f"{hours:,}j ({days}h)"
        return f"{hours}j"
    if days >= 365:
        years, rem_d = divmod(days, 365)
        return f"{hours:,} jam ({years} thn {rem_d} hr)"
    if days > 0:
        return f"{hours:,} jam ({days} hari)"
    return f"{hours} jam"


def _format_storage_gb(gb_val: float, *, show_sign: bool = False) -> str:
    """Format kapasitas bertingkat MB -> GB -> TB -> PB (basis desimal 1.000)."""
    abs_gb = abs(float(gb_val))
    sign = "+" if show_sign and gb_val > 0 else ("-" if gb_val < 0 else "")
    if abs_gb == 0.0:
        return "0 MB"
    if abs_gb < 1.0:
        mb_val = abs_gb * 1000.0
        return f"{sign}{mb_val:,.1f} MB"
    if abs_gb < 1000.0:
        return f"{sign}{abs_gb:,.2f} GB"
    if abs_gb < 1_000_000.0:
        return f"{sign}{abs_gb / 1000.0:,.2f} TB"
    return f"{sign}{abs_gb / 1_000_000.0:,.2f} PB"


def _temp_badge(temp_c: float) -> tuple[str, str, str]:
    if temp_c >= 75:
        return "🔥", ansi.c_red(), "Panas Kritis!"
    if temp_c >= 65:
        return "🌡️", ansi.c_yellow(), "Hangat/Tinggi"
    if temp_c >= 45:
        return "🟢", ansi.c_cyan(), "Normal"
    return "❄️", ansi.c_green(), "Dingin"


def _health_badge(health_pct: int) -> tuple[str, str, str]:
    if health_pct >= 80:
        return "🟢", ansi.c_green(), "Sangat Baik"
    if health_pct >= 50:
        return "🟡", ansi.c_yellow(), "Normal"
    if health_pct >= 25:
        return "🟠", ansi.c_yellow(), "Mulai Menurun"
    return "🔴", ansi.c_red(), "Kritis!"


def _write_rate_badge(rate_gb_per_day: float) -> tuple[str, str, str]:
    if rate_gb_per_day > 150.0:
        return "🔴", ansi.c_red(), "Ekstrem"
    if rate_gb_per_day > 70.0:
        return "🟡", ansi.c_yellow(), "Tinggi"
    if rate_gb_per_day >= 25.0:
        return "🔵", ansi.c_cyan(), "Sedang"
    return "🟢", ansi.c_green(), "Ringan"


def _partition_badge(pct: float) -> tuple[str, str, str]:
    if pct >= 95.0:
        return "🔴", ansi.c_red(), " (Penuh kritis!)"
    if pct >= 85.0:
        return "🟠", ansi.c_yellow(), " (Hampir penuh)"
    if pct >= 70.0:
        return "🟡", ansi.c_yellow(), ""
    return "🟢", ansi.c_green(), ""


def _status_badge(status: str) -> str:
    return {
        "HEALTHY": "✅ HEALTHY",
        "ATTENTION": "⚠️ ATTENTION",
        "CRITICAL": "🚨 CRITICAL",
        "LIMITED": "🔒 LIMITED",
    }.get(status, status)


def parse_smartctl_json(raw_json: str) -> Optional[dict[str, Any]]:
    """Parse output JSON dari `smartctl -j -i -H -A ...`."""
    try:
        data = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    out = _empty_smart()
    raw_meta = data.get("smartctl")
    smartctl_meta: dict[str, Any] = raw_meta if isinstance(raw_meta, dict) else {}
    raw_messages = smartctl_meta.get("messages")
    messages: List[Any] = raw_messages if isinstance(raw_messages, list) else []
    msg_texts = [str(m.get("string") or "") for m in messages if isinstance(m, dict) and m.get("string")]
    out["raw_messages"] = msg_texts

    exit_status = _safe_int(smartctl_meta.get("exit_status")) or 0
    joined_msgs = " ".join(msg_texts).lower()
    if "permission denied" in joined_msgs or (exit_status & 0x02 and "open device" in joined_msgs and not data.get("device") and not data.get("smart_status")):
        out["permission_denied"] = True
        return out

    raw_dev_meta = data.get("device")
    device_meta: dict[str, Any] = raw_dev_meta if isinstance(raw_dev_meta, dict) else {}
    out["protocol"] = str(device_meta.get("protocol") or device_meta.get("type") or "").strip()
    out["model"] = str(data.get("model_name") or "").strip()
    out["serial"] = str(data.get("serial_number") or "").strip()
    out["firmware"] = str(data.get("firmware_version") or "").strip()

    smart_status = data.get("smart_status")
    if isinstance(smart_status, dict) and "passed" in smart_status:
        passed = bool(smart_status.get("passed"))
        out["passed"] = passed
        out["available"] = True
        if passed:
            out["health_text"] = "PASSED"
            out["health_color"] = ansi.c_green()
        else:
            out["health_text"] = "FAILED"
            out["health_color"] = ansi.c_red()

    # Temperature
    temp_obj = data.get("temperature")
    if isinstance(temp_obj, dict) and _safe_float(temp_obj.get("current")) is not None:
        tc = float(temp_obj["current"])
        out["temp_c"] = tc
        out["temp_str"] = f"{tc:.0f}°C"
        out["available"] = True

    # Power on / cycles
    poh_obj = data.get("power_on_time")
    if isinstance(poh_obj, dict) and _safe_int(poh_obj.get("hours")) is not None:
        hours = int(poh_obj["hours"])
        out["power_on_hours"] = hours
        out["power_on"] = _format_power_on(hours)
        out["available"] = True
    if _safe_int(data.get("power_cycle_count")) is not None:
        out["power_cycles"] = _safe_int(data.get("power_cycle_count"))

    # NVMe SMART log
    nvme_log = data.get("nvme_smart_health_information_log")
    if isinstance(nvme_log, dict) and nvme_log:
        out["available"] = True
        if not out["protocol"]:
            out["protocol"] = "NVMe"
        cw = _safe_int(nvme_log.get("critical_warning"))
        out["critical_warning"] = cw
        if out["temp_c"] is None and _safe_float(nvme_log.get("temperature")) is not None:
            tc = float(nvme_log["temperature"])
            out["temp_c"] = tc
            out["temp_str"] = f"{tc:.0f}°C"
        sensors = nvme_log.get("temperature_sensors")
        if isinstance(sensors, list):
            out["temp_sensors"] = [float(s) for s in sensors if _safe_float(s) is not None]

        pct_used = _safe_int(nvme_log.get("percentage_used"))
        if pct_used is not None:
            out["wear_pct"] = pct_used
            out["health_pct"] = max(0, min(100, 100 - pct_used))

        out["available_spare_pct"] = _safe_int(nvme_log.get("available_spare"))
        out["available_spare_threshold_pct"] = _safe_int(nvme_log.get("available_spare_threshold"))

        du_written = _safe_int(nvme_log.get("data_units_written"))
        if du_written is not None:
            out["tbw_gb"] = round((du_written * _NVME_DATA_UNIT_BYTES) / _GB_DIVISOR, 2)
            out["has_tbw"] = True

        du_read = _safe_int(nvme_log.get("data_units_read"))
        if du_read is not None:
            out["tbr_gb"] = round((du_read * _NVME_DATA_UNIT_BYTES) / _GB_DIVISOR, 2)
            out["has_tbr"] = True

        if out["power_on_hours"] is None and _safe_int(nvme_log.get("power_on_hours")) is not None:
            hours = int(nvme_log["power_on_hours"])
            out["power_on_hours"] = hours
            out["power_on"] = _format_power_on(hours)
        if out["power_cycles"] is None:
            out["power_cycles"] = _safe_int(nvme_log.get("power_cycles"))
        out["unsafe_shutdowns"] = _safe_int(nvme_log.get("unsafe_shutdowns"))
        out["media_errors"] = _safe_int(nvme_log.get("media_errors"))
        out["error_log_entries"] = _safe_int(nvme_log.get("num_err_log_entries"))
        out["warning_temp_time_min"] = _safe_int(nvme_log.get("warning_temp_time"))
        out["critical_temp_time_min"] = _safe_int(nvme_log.get("critical_comp_time"))

    # ATA / SATA SMART attribute table
    ata_table = ((data.get("ata_smart_attributes") or {}).get("table")) if isinstance(data.get("ata_smart_attributes"), dict) else None
    if isinstance(ata_table, list) and ata_table:
        out["available"] = True
        if not out["protocol"]:
            out["protocol"] = "ATA/SATA"
        lbs = _safe_int(data.get("logical_block_size")) or 512
        for attr in ata_table:
            if not isinstance(attr, dict):
                continue
            aid = _safe_int(attr.get("id"))
            aname = str(attr.get("name") or "").lower()
            val = _safe_int(attr.get("value"))
            raw_field = attr.get("raw")
            raw_obj: dict[str, Any] = raw_field if isinstance(raw_field, dict) else {}
            raw_val = _safe_int(raw_obj.get("value"))
            raw_str = str(raw_obj.get("string") or "")

            if aid == 5 or "reallocated_sector" in aname:
                out["reallocated_sectors"] = raw_val
            elif aid == 197 or "current_pending_sector" in aname:
                out["pending_sectors"] = raw_val
            elif aid == 198 or "offline_uncorrectable" in aname:
                out["uncorrectable_sectors"] = raw_val
            elif aid == 199 or "udma_crc_error" in aname:
                out["udma_crc_errors"] = raw_val
            elif aid == 9 and out["power_on_hours"] is None and raw_val is not None:
                hours = int(str(raw_str).split()[0]) if raw_str and str(raw_str).split()[0].isdigit() else raw_val
                out["power_on_hours"] = hours
                out["power_on"] = _format_power_on(hours)
            elif aid == 12 and out["power_cycles"] is None:
                out["power_cycles"] = raw_val
            elif aid in (194, 190) and out["temp_c"] is None and raw_val is not None:
                # Raw value pada beberapa vendor mengemas min/max di byte atas; byte terendah adalah suhu aktual
                tc = raw_val & 0xFF if raw_val > 150 else raw_val
                if 0 <= tc <= 125:
                    out["temp_c"] = float(tc)
                    out["temp_str"] = f"{tc}°C"
            elif aid in (231, 233, 177) and val is not None and out["health_pct"] is None:
                if 0 <= val <= 100:
                    out["health_pct"] = val
                    out["wear_pct"] = 100 - val
            elif aid == 241 and raw_val is not None and not out["has_tbw"]:
                out["tbw_gb"] = round((raw_val * lbs) / _GB_DIVISOR, 2)
                out["has_tbw"] = True
            elif aid == 242 and raw_val is not None and not out["has_tbr"]:
                out["tbr_gb"] = round((raw_val * lbs) / _GB_DIVISOR, 2)
                out["has_tbr"] = True

    # Deep logs (error log / self-test) jika ada
    ata_err = data.get("ata_smart_error_log")
    if isinstance(ata_err, dict):
        summary = ata_err.get("summary")
        if isinstance(summary, dict) and _safe_int(summary.get("count")) is not None:
            out["error_log_entries"] = _safe_int(summary.get("count"))

    nvme_selftest = data.get("nvme_self_test_log")
    if isinstance(nvme_selftest, dict):
        table = nvme_selftest.get("table")
        if isinstance(table, list) and table:
            latest = table[0]
            if isinstance(latest, dict):
                out["selftest_summary"] = str(latest.get("self_test_result", {}).get("string") or latest.get("result") or "").strip()

    ata_selftest = data.get("ata_smart_self_test_log")
    if isinstance(ata_selftest, dict) and not out["selftest_summary"]:
        standard = ata_selftest.get("standard")
        if isinstance(standard, dict) and isinstance(standard.get("table"), list) and standard["table"]:
            latest = standard["table"][0]
            if isinstance(latest, dict):
                status_str = str((latest.get("status") or {}).get("string") or "").strip()
                out["selftest_summary"] = status_str

    return out


def _extract_leading_int(text: str) -> Optional[int]:
    cleaned = (text or "").strip().replace(",", "")
    m = re.match(r"^(\d+)", cleaned)
    return int(m.group(1)) if m else None


def parse_smart_health(smart_a: str, smart_h: str, smart_i: str = "") -> dict[str, Any]:
    """Parser fallback berbasis teks untuk output `smartctl -A`, `-H`, `-i`."""
    out = _empty_smart()
    combined = "\n".join(part for part in (smart_i, smart_h, smart_a) if part)
    if "permission denied" in combined.lower():
        out["permission_denied"] = True
        return out

    # Identity (-i)
    for ln in (smart_i or "").splitlines():
        s = ln.strip()
        if s.startswith("Model Number:") or s.startswith("Device Model:"):
            out["model"] = s.split(":", 1)[1].strip()
        elif s.startswith("Serial Number:"):
            out["serial"] = s.split(":", 1)[1].strip()
        elif s.startswith("Firmware Version:"):
            out["firmware"] = s.split(":", 1)[1].strip()

    # Health (-H)
    sh_upper = (smart_h or "").upper()
    if "PASSED" in sh_upper or "SMART OVERALL-HEALTH SELF-ASSESSMENT TEST RESULT: PASSED" in sh_upper or "SMART HEALTH STATUS: OK" in sh_upper:
        out["health_text"] = "PASSED"
        out["health_color"] = ansi.c_green()
        out["passed"] = True
        out["available"] = True
    elif "FAILED" in sh_upper:
        out["health_text"] = "FAILED"
        out["health_color"] = ansi.c_red()
        out["passed"] = False
        out["available"] = True

    # Attributes (-A)
    for ln in (smart_a or "").splitlines():
        s = ln.strip()
        if not s:
            continue
        low = s.lower()

        # NVMe key:value lines
        if ":" in s:
            key, val = [p.strip() for p in s.split(":", 1)]
            klow = key.lower()
            if klow == "critical warning":
                try:
                    out["critical_warning"] = int(val.split()[0], 0)
                    out["available"] = True
                except ValueError:
                    pass
            elif klow == "temperature" and "celsius" in val.lower() and out["temp_c"] is None:
                t = _extract_leading_int(val)
                if t is not None:
                    out["temp_c"] = float(t)
                    out["temp_str"] = f"{t}°C"
                    out["available"] = True
            elif klow.startswith("temperature sensor"):
                t = _extract_leading_int(val)
                if t is not None:
                    out["temp_sensors"].append(float(t))
            elif klow == "available spare":
                pct = _extract_leading_int(val.replace("%", ""))
                if pct is not None:
                    out["available_spare_pct"] = pct
            elif klow == "available spare threshold":
                pct = _extract_leading_int(val.replace("%", ""))
                if pct is not None:
                    out["available_spare_threshold_pct"] = pct
            elif klow == "percentage used":
                pct = _extract_leading_int(val.replace("%", ""))
                if pct is not None:
                    out["wear_pct"] = pct
                    out["health_pct"] = max(0, min(100, 100 - pct))
                    out["available"] = True
            elif klow == "data units read":
                units = _extract_leading_int(val)
                if units is not None:
                    out["tbr_gb"] = round((units * _NVME_DATA_UNIT_BYTES) / _GB_DIVISOR, 2)
                    out["has_tbr"] = True
                    out["available"] = True
            elif klow == "data units written":
                units = _extract_leading_int(val)
                if units is not None:
                    out["tbw_gb"] = round((units * _NVME_DATA_UNIT_BYTES) / _GB_DIVISOR, 2)
                    out["has_tbw"] = True
                    out["available"] = True
            elif klow == "power cycles":
                out["power_cycles"] = _extract_leading_int(val)
            elif klow == "power on hours":
                hrs = _extract_leading_int(val)
                if hrs is not None:
                    out["power_on_hours"] = hrs
                    out["power_on"] = _format_power_on(hrs)
                    out["available"] = True
            elif klow == "unsafe shutdowns":
                out["unsafe_shutdowns"] = _extract_leading_int(val)
            elif klow == "media and data integrity errors":
                out["media_errors"] = _extract_leading_int(val)
            elif klow == "error information log entries":
                out["error_log_entries"] = _extract_leading_int(val)
            continue

        # ATA tabular SMART lines: ID# ATTRIBUTE_NAME FLAG VALUE WORST THRESH TYPE UPDATED WHEN_FAILED RAW_VALUE
        parts = s.split()
        if len(parts) >= 10 and parts[0].isdigit():
            aid = int(parts[0])
            val_col = _safe_int(parts[3])
            raw_tok = parts[9]
            raw_num = _extract_leading_int(raw_tok)
            if aid == 9 and raw_num is not None and out["power_on_hours"] is None:
                out["power_on_hours"] = raw_num
                out["power_on"] = _format_power_on(raw_num)
                out["available"] = True
            elif aid == 12 and raw_num is not None and out["power_cycles"] is None:
                out["power_cycles"] = raw_num
            elif aid in (194, 190) and raw_num is not None and out["temp_c"] is None and 0 <= raw_num <= 125:
                out["temp_c"] = float(raw_num)
                out["temp_str"] = f"{raw_num}°C"
                out["available"] = True
            elif aid == 5 and raw_num is not None:
                out["reallocated_sectors"] = raw_num
                out["available"] = True
            elif aid == 197 and raw_num is not None:
                out["pending_sectors"] = raw_num
            elif aid == 198 and raw_num is not None:
                out["uncorrectable_sectors"] = raw_num
            elif aid == 199 and raw_num is not None:
                out["udma_crc_errors"] = raw_num
            elif aid in (231, 233, 177) and val_col is not None and 0 <= val_col <= 100 and out["health_pct"] is None:
                out["health_pct"] = val_col
                out["wear_pct"] = 100 - val_col
                out["available"] = True
            elif aid == 241 and raw_num is not None and not out["has_tbw"]:
                out["tbw_gb"] = round((raw_num * 512) / _GB_DIVISOR, 2)
                out["has_tbw"] = True
                out["available"] = True
            elif aid == 242 and raw_num is not None and not out["has_tbr"]:
                out["tbr_gb"] = round((raw_num * 512) / _GB_DIVISOR, 2)
                out["has_tbr"] = True
                out["available"] = True
            elif "temperature" in low and raw_num is not None and out["temp_c"] is None and 0 <= raw_num <= 125:
                out["temp_c"] = float(raw_num)
                out["temp_str"] = f"{raw_num}°C"

    return out


# ==========================================================
# smartctl Execution & Privilege Handling
# ==========================================================

def _run_cmd_raw(argv: List[str], timeout: int = 8) -> tuple[int, str, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return int(p.returncode), (p.stdout or ""), (p.stderr or "")
    except Exception as ex:
        return 1, "", str(ex)


def _ensure_sudo_ready() -> bool:
    """Siapkan sesi sudo sekali saja agar tidak memicu prompt berulang tiap disk."""
    if os.geteuid() == 0:
        return True
    if not shutil.which("sudo"):
        return False
    rc, _, _ = _run_cmd_raw(["sudo", "-n", "true"], timeout=3)
    if rc == 0:
        return True
    if not sys.stdin.isatty():
        return False
    try:
        p = subprocess.run(["sudo", "-v"], timeout=30, check=False)
        return p.returncode == 0
    except Exception:
        return False


def collect_smart_for_disk(dev: str, *, allow_sudo: bool = False, deep: bool = False, sudo_ready: bool = False) -> dict[str, Any]:
    """Ambil data SMART untuk satu device menggunakan JSON-first lalu text fallback."""
    if not shutil.which("smartctl"):
        res = _empty_smart()
        res["raw_messages"] = ["smartctl tidak terpasang"]
        return res

    json_flags = ["-j", "-i", "-H", "-A"]
    if deep:
        json_flags.extend(["-l", "error", "-l", "selftest"])

    def _query_once(prefix: List[str]) -> tuple[dict[str, Any], bool]:
        rc, out_j, err_j = _run_cmd_raw([*prefix, "smartctl", *json_flags, dev], timeout=10)
        parsed_j = parse_smartctl_json(out_j)
        if parsed_j is not None:
            if parsed_j["permission_denied"]:
                return parsed_j, True
            if parsed_j["available"] or parsed_j["model"]:
                return parsed_j, False

        # Fallback text mode jika JSON gagal/tidak didukung
        rc_a, out_a, err_a = _run_cmd_raw([*prefix, "smartctl", "-A", dev], timeout=8)
        rc_h, out_h, err_h = _run_cmd_raw([*prefix, "smartctl", "-H", dev], timeout=8)
        rc_i, out_i, err_i = _run_cmd_raw([*prefix, "smartctl", "-i", dev], timeout=8)
        combined = f"{out_a}\n{out_h}\n{out_i}\n{err_a}\n{err_h}\n{err_i}".lower()
        if "permission denied" in combined or ((rc_a & 0x02) and not out_a):
            denied = _empty_smart()
            denied["permission_denied"] = True
            return denied, True
        parsed_t = parse_smart_health(out_a, out_h, out_i)
        return parsed_t, False

    prefix = ["sudo", "-n"] if (os.geteuid() != 0 and allow_sudo and sudo_ready) else []
    parsed, need_priv = _query_once(prefix)
    if need_priv and not prefix and allow_sudo and sudo_ready:
        parsed, _ = _query_once(["sudo", "-n"])
    return parsed


# ==========================================================
# Diagnostic Intelligence & History
# ==========================================================

def evaluate_disk_diagnostic(
    disk: dict[str, Any],
    sysfs: dict[str, Any],
    smart: dict[str, Any],
) -> DiskDiagnostic:
    """Analisis kesehatan drive, risiko suhu, link PCIe, wear, dan kapasitas partisi."""
    alerts: List[str] = []
    notes: List[str] = []
    severity = 0  # 0=HEALTHY, 1=ATTENTION, 2=CRITICAL

    def bump(level: int, msg: str) -> None:
        nonlocal severity
        severity = max(severity, level)
        alerts.append(msg)

    if smart.get("passed") is False:
        bump(2, "SMART overall health melaporkan FAILED — segera backup data!")

    cw = smart.get("critical_warning")
    if isinstance(cw, int) and cw > 0:
        bump(2, f"NVMe critical warning aktif (bitmask 0x{cw:x}).")

    for label, val in (
        ("media/data integrity errors", smart.get("media_errors")),
        ("reallocated sectors", smart.get("reallocated_sectors")),
        ("pending sectors", smart.get("pending_sectors")),
        ("offline uncorrectable sectors", smart.get("uncorrectable_sectors")),
    ):
        if isinstance(val, int) and val > 0:
            bump(2 if label != "reallocated sectors" or val >= 10 else 1, f"Terdeteksi {val} {label}.")

    crc = smart.get("udma_crc_errors")
    if isinstance(crc, int) and crc > 0:
        bump(1, f"UDMA CRC errors={crc} (periksa kabel/konektor SATA).")

    spare = smart.get("available_spare_pct")
    spare_thr = smart.get("available_spare_threshold_pct")
    if isinstance(spare, int) and isinstance(spare_thr, int) and spare <= spare_thr:
        bump(2, f"Available spare kritis ({spare}% <= batas {spare_thr}%).")
    elif isinstance(spare, int) and spare <= 20:
        bump(1, f"Available spare rendah ({spare}%).")

    health_pct = smart.get("health_pct")
    if isinstance(health_pct, int):
        if health_pct <= 10:
            bump(2, f"Sisa umur SSD sangat rendah ({health_pct}%).")
        elif health_pct <= 25:
            bump(1, f"Sisa umur SSD menurun ({health_pct}%).")

    # Suhu: SMART atau hwmon sysfs
    temp_c = smart.get("temp_c")
    if temp_c is None and sysfs.get("temps"):
        temp_c = sysfs["temps"][0].get("temp_c")
    if isinstance(temp_c, (int, float)):
        if temp_c >= 75:
            bump(2, f"Suhu disk tinggi kritis ({temp_c:.1f}°C).")
        elif temp_c >= 65:
            bump(1, f"Suhu disk hangat/tinggi ({temp_c:.1f}°C).")

    if sysfs.get("pcie_downgraded"):
        notes.append(
            f"Link PCIe berjalan di {sysfs.get('pcie_link')} (maks {sysfs.get('pcie_max_link')})."
        )

    for part in disk.get("partitions") or []:
        pct = part.get("fsuse_pct")
        mp = part.get("mountpoint")
        if isinstance(pct, (int, float)) and mp:
            if pct >= 95.0:
                bump(2, f"Partisi '{mp}' hampir penuh ({pct:.0f}%).")
            elif pct >= 85.0:
                bump(1, f"Partisi '{mp}' mulai penuh ({pct:.0f}%).")

    if not smart.get("available"):
        if smart.get("permission_denied"):
            notes.append("SMART penuh butuh hak root (`sudo ai mon disk` atau `ai mon disk --sudo`).")
        else:
            notes.append("Data SMART tidak tersedia dari device.")
        if severity == 0:
            return DiskDiagnostic("LIMITED", ansi.c_yellow(), alerts=alerts, notes=notes)

    if severity >= 2:
        return DiskDiagnostic("CRITICAL", ansi.c_red(), alerts=alerts, notes=notes)
    if severity == 1:
        return DiskDiagnostic("ATTENTION", ansi.c_yellow(), alerts=alerts, notes=notes)
    return DiskDiagnostic("HEALTHY", ansi.c_green(), alerts=alerts, notes=notes)


def _resolve_history_item_id(
    canonical_id: str,
    legacy_id: str,
    metric: str = "tbw_gb",
) -> str:
    """Gunakan canonical_id (Model#Serial) atau fallback ke nama device lama bila DB belum dimigrasi."""
    if list_metric_dates("disk", canonical_id, metric) or list_metric_dates("disk", canonical_id, "health_pct"):
        return canonical_id
    if legacy_id and legacy_id != canonical_id:
        if list_metric_dates("disk", legacy_id, metric) or list_metric_dates("disk", legacy_id, "power_on_hours"):
            return legacy_id
    return canonical_id


def _record_and_compare_history(
    item_id: str,
    smart: dict[str, Any],
    *,
    legacy_id: str = "",
    window_months: int,
    compare_date: Optional[str],
    record_snapshots: bool = True,
) -> dict[str, Any]:
    """Catat snapshot harian dan hitung perbandingan time-travel & laju tulis."""
    metrics: List[tuple[str, Optional[float], str]] = [
        ("tbw_gb", smart.get("tbw_gb") if smart.get("has_tbw") else None, " GB"),
        ("tbr_gb", smart.get("tbr_gb") if smart.get("has_tbr") else None, " GB"),
        ("health_pct", float(smart["health_pct"]) if isinstance(smart.get("health_pct"), int) else None, "%"),
        ("power_on_hours", float(smart["power_on_hours"]) if isinstance(smart.get("power_on_hours"), int) else None, " jam"),
        ("temp_c", float(smart["temp_c"]) if isinstance(smart.get("temp_c"), (int, float)) else None, "°C"),
    ]

    if record_snapshots:
        for metric_name, value, _unit in metrics:
            if isinstance(value, (int, float)):
                snapshot_metric("disk", item_id, metric_name, float(value))

    read_id = _resolve_history_item_id(item_id, legacy_id)
    db_disks = get_category_metrics("disk")
    item_metrics = db_disks.get(read_id, {})

    from datetime import date as _date
    today_iso = _date.today().isoformat()
    comparisons: dict[str, str] = {}
    dates_tbw = sorted(item_metrics.get("tbw_gb", {}).keys())

    # Hitung laju tulis harian untuk TBW lebih dulu agar bisa ditampilkan inline
    daily_write_gb: Optional[float] = None
    tbw_map = dict(item_metrics.get("tbw_gb", {}))
    if smart.get("has_tbw") and isinstance(smart.get("tbw_gb"), (int, float)):
        tbw_map[today_iso] = float(smart["tbw_gb"])
    tbw_delta = _compute_metric_delta(tbw_map, compare_date=compare_date, default_days=30)
    if tbw_delta and tbw_delta["span_days"] > 0:
        daily_write_gb = round(max(0.0, float(tbw_delta["diff"])) / tbw_delta["span_days"], 2)

    for metric_name, value, _unit in metrics[:4]:
        if isinstance(value, (int, float)):
            m_map = dict(item_metrics.get(metric_name, {}))
            m_map[today_iso] = float(value)
            delta = _compute_metric_delta(m_map, compare_date=compare_date, default_days=30)
            if delta:
                comparisons[metric_name] = _format_delta_line(
                    metric_name,
                    delta,
                    extra_rate_gb=daily_write_gb if metric_name == "tbw_gb" else None,
                )

    return {
        "item_id": read_id,
        "comparisons": comparisons,
        "dates": dates_tbw,
        "daily_write_gb": daily_write_gb,
    }


def _collect_all_dates_for_metrics(metrics_map: dict[str, dict[str, float]]) -> List[str]:
    dates: set[str] = set()
    for date_vals in metrics_map.values():
        if isinstance(date_vals, dict):
            dates.update(str(d) for d in date_vals.keys())
    return sorted(dates)


def _compute_metric_delta(
    date_vals: dict[str, float],
    *,
    compare_date: Optional[str],
    compare_end_date: Optional[str] = None,
    compare_days: Optional[int] = None,
    default_days: int = 30,
) -> Optional[dict[str, Any]]:
    """Hitung perbandingan nilai: rentang tanggal, tanggal spesifik, N hari lalu, atau default 30 hari (fallback terlama)."""
    if not date_vals:
        return None
    dates = sorted(date_vals.keys())

    from datetime import date as _date, timedelta as _timedelta
    from ..storage import _nearest_date_on_or_before, _parse_iso_date

    if compare_end_date:
        resolved_end = compare_end_date if compare_end_date in dates else _nearest_date_on_or_before(dates, compare_end_date)
        if not resolved_end:
            return None
        end_dt = resolved_end
    else:
        end_dt = dates[-1]
    end_val = float(date_vals[end_dt])

    ref_dt: Optional[str] = None
    if compare_date:
        ref_dt = compare_date if compare_date in dates else _nearest_date_on_or_before(dates, compare_date)
    else:
        days_back = compare_days if compare_days is not None else default_days
        target_iso = (_date.today() - _timedelta(days=max(1, days_back))).isoformat()
        ref_dt = _nearest_date_on_or_before(dates, target_iso)

    if not ref_dt:
        ref_dt = dates[0]

    ref_val = float(date_vals[ref_dt]) if ref_dt in date_vals else end_val
    span_days = 0
    d_ref = _parse_iso_date(ref_dt)
    d_end = _parse_iso_date(end_dt)
    if d_ref and d_end:
        span_days = (d_end - d_ref).days

    end_idx = dates.index(end_dt)
    prev_dt = dates[end_idx - 1] if end_idx >= 1 else None
    prev_val = float(date_vals[prev_dt]) if prev_dt else None
    prev_days = 0
    if prev_dt:
        d_prev = _parse_iso_date(prev_dt)
        if d_prev and d_end:
            prev_days = (d_end - d_prev).days

    return {
        "latest_date": end_dt,
        "latest_value": end_val,
        "ref_date": ref_dt,
        "ref_value": ref_val,
        "diff": round(end_val - ref_val, 2),
        "span_days": span_days,
        "prev_date": prev_dt,
        "prev_value": prev_val,
        "prev_diff": round(end_val - prev_val, 2) if prev_val is not None else None,
        "prev_days": prev_days,
    }


def _build_history_rows(metrics_map: dict[str, dict[str, float]], limit: Optional[int] = 15) -> List[dict[str, Any]]:
    all_dates = _collect_all_dates_for_metrics(metrics_map)
    dates = all_dates if limit is None else all_dates[-limit:]
    rows: List[dict[str, Any]] = []
    for dt in dates:
        rows.append({
            "date": dt,
            "tbw_gb": metrics_map.get("tbw_gb", {}).get(dt),
            "tbr_gb": metrics_map.get("tbr_gb", {}).get(dt),
            "health_pct": metrics_map.get("health_pct", {}).get(dt),
            "power_on_hours": metrics_map.get("power_on_hours", {}).get(dt),
            "temp_c": metrics_map.get("temp_c", {}).get(dt),
        })
    return rows


def _build_history_entries(item_id: str, limit: int = 10) -> List[dict[str, Any]]:
    """Ambil ringkasan tabel snapshot historis untuk item tertentu."""
    dates = list_metric_dates("disk", item_id, "tbw_gb") or list_metric_dates("disk", item_id, "health_pct")
    entries: List[dict[str, Any]] = []
    for dt in dates[-limit:]:
        entries.append({
            "date": dt,
            "tbw_gb": get_metric_value("disk", item_id, "tbw_gb", dt),
            "tbr_gb": get_metric_value("disk", item_id, "tbr_gb", dt),
            "health_pct": get_metric_value("disk", item_id, "health_pct", dt),
            "power_on_hours": get_metric_value("disk", item_id, "power_on_hours", dt),
        })
    return entries


# ==========================================================
# Rendering
# ==========================================================

def _format_capacity_gb(gb_val: float) -> str:
    return _format_storage_gb(gb_val)


def _media_kind_label(disk: dict[str, Any], sysfs: dict[str, Any], smart: dict[str, Any]) -> str:
    tran = str(disk.get("tran") or sysfs.get("transport") or "").upper()
    proto = str(smart.get("protocol") or "").upper()
    rota = sysfs.get("rotational")
    if rota is None and disk.get("rota") in ("0", "1"):
        rota = disk.get("rota") == "1"
    kind = "HDD" if rota is True else "SSD" if rota is False else "Disk"
    bus = tran or proto
    if bus == "NVME" or bus == "PCIE":
        return "NVMe SSD"
    if bus:
        return f"{bus} {kind}"
    return kind


def _lbl(text: str, tier: str = "normal", width: int = 14) -> str:
    """Format label kolom kiri dengan hierarki prioritas (accent | primary | normal | meta)."""
    padded = f"{text:<{width}}"
    if tier == "accent":
        return f"{ansi.c_bold()}{ansi.c_yellow()}{padded}{ansi.c_reset()}"
    if tier == "primary":
        return f"{ansi.c_bold()}{ansi.c_cyan()}{padded}{ansi.c_reset()}"
    if tier == "meta":
        return f"{ansi.c_dim()}{padded}{ansi.c_reset()}"
    return padded


def _draw_health_bar(health_pct: int, width: int = 12) -> tuple[str, str]:
    """Render health bar where higher % is better (green >= 70, yellow >= 30, red < 30)."""
    val = max(0, min(100, int(health_pct)))
    fill = int(width * val / 100.0)
    hcol = ansi.c_green() if val >= 70 else (ansi.c_yellow() if val >= 30 else ansi.c_red())
    bar = f"{hcol}{'█' * fill}{ansi.c_dim()}{'░' * (width - fill)}{ansi.c_reset()}"
    return bar, hcol


def _render_disk_block(entry: dict[str, Any], *, show_history: bool) -> None:
    disk = entry["disk"]
    sysfs = entry["sysfs"]
    smart = entry["smart"]
    diag: DiskDiagnostic = entry["diagnostic"]
    hist = entry["history"]

    name = disk["name"]
    model = smart.get("model") or disk.get("model") or sysfs.get("model") or "-"
    firmware = smart.get("firmware") or sysfs.get("firmware") or "-"
    serial = smart.get("serial") or disk.get("serial") or "-"
    kind = _media_kind_label(disk, sysfs, smart)

    header = f"\n{ansi.tag(name, ansi.c_cyan())} {ansi.c_dim()}({disk['size']}, {kind}){ansi.c_reset()}"
    badge = f"[{diag.color}{_status_badge(diag.status)}{ansi.c_reset()}]"
    print(f"{header}  {badge}")

    print(f"  {_lbl('Model')}: {model}")
    if firmware != "-" or serial != "-":
        print(f"  {_lbl('Firmware/SN', 'meta')}: {ansi.c_dim()}{firmware}  |  SN: {serial}{ansi.c_reset()}")

    # Link & Queue info (tanpa sudo)
    link_bits: List[str] = []
    if sysfs.get("pcie_link"):
        link_bits.append(f"PCIe {sysfs['pcie_link']}")
    if sysfs.get("scheduler"):
        link_bits.append(f"scheduler={sysfs['scheduler']}")
    if sysfs.get("state"):
        link_bits.append(f"state={sysfs['state']}")
    if link_bits:
        print(f"  {_lbl('Bus/Kernel', 'meta')}: {ansi.c_dim()}{' · '.join(link_bits)}{ansi.c_reset()}")

    # SMART & Endurance
    if smart.get("available"):
        h_icon = "✅" if smart.get("passed") is True else ("🚨" if smart.get("passed") is False else "ℹ️")
        print(f"  {_lbl('SMART Health', 'primary')}: {h_icon} {smart['health_color']}{smart['health_text']}{ansi.c_reset()}")
        hpct = smart.get("health_pct")
        if isinstance(hpct, int):
            wear = smart.get("wear_pct")
            bar, _ = _draw_health_bar(hpct, width=12)
            h_emo, hcol, h_lbl = _health_badge(hpct)
            wear_note = f" · terpakai {wear}%" if isinstance(wear, int) else ""
            spare_note = f" · spare {smart['available_spare_pct']}%" if isinstance(smart.get("available_spare_pct"), int) else ""
            print(f"  {_lbl('Sisa Umur', 'primary')}: {h_emo} {hcol}{hpct}% ({h_lbl}){ansi.c_reset()}{wear_note}{spare_note}  {ansi.c_dim()}[{ansi.c_reset()}{bar}{ansi.c_dim()}]{ansi.c_reset()}")
    else:
        reason = "butuh --sudo" if smart.get("permission_denied") else "SMART tidak tersedia"
        print(f"  {_lbl('SMART Health', 'primary')}: 🔒 {ansi.c_yellow()}LIMITED{ansi.c_reset()} {ansi.c_dim()}({reason}){ansi.c_reset()}")

    # Temperature (SMART or hwmon fallback)
    temp_c = smart.get("temp_c")
    hwmon_temps = sysfs.get("temps") or []
    if temp_c is None and hwmon_temps:
        temp_c = hwmon_temps[0].get("temp_c")
    if isinstance(temp_c, (int, float)):
        t_emo, tcol, t_lbl = _temp_badge(float(temp_c))
        extra_sensors = ""
        if hwmon_temps:
            parts_t = [f"{t['label']} {t['temp_c']:.0f}°C" for t in hwmon_temps[:3]]
            extra_sensors = f"  {ansi.c_dim()}({', '.join(parts_t)}){ansi.c_reset()}"
        print(f"  {_lbl('Temperature', 'primary')}: {t_emo} {tcol}{temp_c:.0f}°C ({t_lbl}){ansi.c_reset()}{extra_sensors}")
    else:
        print(f"  {_lbl('Temperature', 'primary')}: {ansi.c_dim()}N/A{ansi.c_reset()}")

    # Power On & Cycles
    if smart.get("available"):
        cycles_txt = f"  |  Power Cycles: {smart['power_cycles']:,}" if isinstance(smart.get("power_cycles"), int) else ""
        unsafe_txt = f"  |  Unsafe Shutdowns: {smart['unsafe_shutdowns']:,}" if isinstance(smart.get("unsafe_shutdowns"), int) else ""
        print(f"  {_lbl('Power On')}: {smart.get('power_on') or 'N/A'}{cycles_txt}{unsafe_txt}")

        if smart.get("has_tbw") and isinstance(smart.get("tbw_gb"), (int, float)):
            print(f"  {_lbl('Total Written', 'primary')}: {_format_capacity_gb(float(smart['tbw_gb']))}")
        else:
            print(f"  {_lbl('Total Written', 'primary')}: {ansi.c_dim()}N/A{ansi.c_reset()}")

        if smart.get("has_tbr") and isinstance(smart.get("tbr_gb"), (int, float)):
            print(f"  {_lbl('Total Read')}: {_format_capacity_gb(float(smart['tbr_gb']))}")

        err_bits: List[str] = []
        for lbl, key in (
            ("MediaErr", "media_errors"),
            ("ErrLog", "error_log_entries"),
            ("Realloc", "reallocated_sectors"),
            ("Pending", "pending_sectors"),
            ("Uncorr", "uncorrectable_sectors"),
            ("CRC", "udma_crc_errors"),
        ):
            if isinstance(smart.get(key), int):
                err_bits.append(f"{lbl}={smart[key]}")
        if err_bits:
            print(f"  {_lbl('Integritas')}: {'  '.join(err_bits)}")
        if smart.get("selftest_summary"):
            print(f"  {_lbl('Self-Test')}: {smart['selftest_summary']}")

    # Kernel I/O sejak boot (selalu tersedia di Linux tanpa sudo)
    br = sysfs.get("boot_read_bytes")
    bw = sysfs.get("boot_write_bytes")
    if isinstance(br, int) and isinstance(bw, int):
        print(f"  {_lbl('I/O Sejak Boot')}: Baca={human_bytes(float(br))}  Tulis={human_bytes(float(bw))}")

    # Mounted / detected partitions
    parts = disk.get("partitions") or []
    mounted = [p for p in parts if p.get("mountpoint")]
    if mounted:
        print(f"  {ansi.c_bold()}[ PARTISI TERPASANG ]{ansi.c_reset()}")
        for p in mounted:
            pct = p.get("fsuse_pct")
            fs = p.get("fstype") or "-"
            mp = p.get("mountpoint") or "-"
            used_b = p.get("fsused_bytes")
            tot_b = p.get("fssize_bytes")
            if isinstance(pct, (int, float)) and isinstance(used_b, int) and isinstance(tot_b, int):
                bar = draw_bar(float(pct), width=10, limits={"warn": 80, "crit": 92})
                p_emo, p_col, p_note = _partition_badge(float(pct))
                pname = p["name"] if len(p["name"]) <= 14 else (p["name"][:13] + "…")
                print(
                    f"    {p_emo} {pname:<14} {fs:<5} {bar} {p_col}{pct:>4.0f}%{ansi.c_reset()}{p_note}  "
                    f"{human_bytes(float(used_b))}/{human_bytes(float(tot_b))}  {ansi.c_dim()}{mp}{ansi.c_reset()}"
                )
            else:
                pname = p["name"] if len(p["name"]) <= 14 else (p["name"][:13] + "…")
                sz = human_bytes(float(p["size_bytes"])) if isinstance(p.get("size_bytes"), int) else "-"
                print(f"    ⚪ {pname:<14} {fs:<5} {sz:<10} {ansi.c_dim()}{mp}{ansi.c_reset()}")

    # Time Travel / History
    comps: dict[str, str] = hist.get("comparisons") or {}
    dates: List[str] = hist.get("dates") or []
    if comps:
        print(f"  {ansi.c_bold()}[ TIME TRAVEL ]{ansi.c_reset()}")
        for key, label in (("tbw_gb", "Total Written"), ("tbr_gb", "Total Read"), ("health_pct", "Sisa Umur"), ("power_on_hours", "Power On")):
            if key in comps:
                print(f"    • {label:<14}: {comps[key]}")
        if dates:
            print(f"    {ansi.c_dim()}Tracking: 📅 {len(dates)} snapshots ({dates[0]} -> {dates[-1]}) · Detail: ai mon disk --history{ansi.c_reset()}")

    # Diagnostics & Recommendations
    if diag.alerts or diag.notes:
        print(f"  {ansi.c_bold()}[ DIAGNOSTIK ]{ansi.c_reset()}")
        for a in diag.alerts:
            col = ansi.c_red() if diag.status == "CRITICAL" else ansi.c_yellow()
            print(f"    {col}• {a}{ansi.c_reset()}")
        for n in diag.notes:
            print(f"    {ansi.c_dim()}• {n}{ansi.c_reset()}")


# ==========================================================
# Entry Point
# ==========================================================

def _format_history_delta_value(metric: str, val: float, *, show_sign: bool = False) -> str:
    if metric in ("tbw_gb", "tbr_gb"):
        return _format_storage_gb(val, show_sign=show_sign)
    if metric == "health_pct":
        sign = "+" if show_sign and val > 0 else ""
        return f"{sign}{val:.0f}%"
    if metric == "power_on_hours":
        if show_sign:
            sign = "+" if val > 0 else ("-" if val < 0 else "")
            return f"{sign}{_format_power_on(int(abs(round(val))))}"
        return _format_power_on(int(round(val)))
    sign = "+" if show_sign and val > 0 else ""
    return f"{sign}{val:,.0f}"


def _format_delta_line(
    metric: str,
    delta: dict[str, Any],
    *,
    extra_rate_gb: Optional[float] = None,
) -> str:
    lat_s = _format_history_delta_value(metric, float(delta["latest_value"]))
    ref_s = _format_history_delta_value(metric, float(delta["ref_value"]))
    if delta["ref_date"] == delta["latest_date"]:
        return f"{lat_s} {ansi.c_dim()}[{delta['latest_date']}] (baru 1 snapshot){ansi.c_reset()}"

    diff_val = float(delta["diff"])
    diff_s = _format_history_delta_value(metric, diff_val, show_sign=True)
    days_txt = f"{delta['span_days']} hari"

    # Conditional formatting warna & emoji per metrik
    if metric == "health_pct":
        if diff_val <= -5:
            emo, dcol = "📉", ansi.c_red()
        elif diff_val < 0:
            emo, dcol = "📉", ansi.c_yellow()
        else:
            emo, dcol = "🟢", ansi.c_green()
    elif metric == "tbw_gb" and isinstance(extra_rate_gb, (int, float)):
        emo, dcol, rate_lbl = _write_rate_badge(extra_rate_gb)
        rate_txt = f" · {dcol}~{_format_storage_gb(extra_rate_gb)}/hari ({rate_lbl}){ansi.c_reset()}"
        return (
            f"{ref_s} {ansi.c_dim()}[{delta['ref_date']}]{ansi.c_reset()} -> "
            f"{lat_s} {ansi.c_dim()}[{delta['latest_date']}]{ansi.c_reset()} "
            f"({emo} {dcol}{diff_s}{ansi.c_reset()} / {days_txt}{rate_txt})"
        )
    elif metric == "power_on_hours":
        emo, dcol = "⏱️", ansi.c_cyan()
    else:
        emo, dcol = ("📈", ansi.c_cyan()) if diff_val > 0 else ("⚪", ansi.c_dim())

    return (
        f"{ref_s} {ansi.c_dim()}[{delta['ref_date']}]{ansi.c_reset()} -> "
        f"{lat_s} {ansi.c_dim()}[{delta['latest_date']}]{ansi.c_reset()} "
        f"({emo} {dcol}{diff_s}{ansi.c_reset()} / {days_txt})"
    )


def _history_insight_line(entry: dict[str, Any]) -> str:
    """Buat ringkasan otomatis agar user langsung paham kondisi disk tanpa baca angka satu per satu."""
    parts: List[str] = []
    comps = entry.get("comparisons") or {}
    rate = entry.get("daily_write_gb")
    if isinstance(rate, (int, float)):
        r_emo, r_col, r_lbl = _write_rate_badge(float(rate))
        parts.append(f"{r_emo} {r_col}Tulis {r_lbl} (~{_format_storage_gb(float(rate))}/hari){ansi.c_reset()}")

    hp_comp = comps.get("health_pct")
    if isinstance(hp_comp, dict):
        hp = int(round(float(hp_comp["latest_value"])))
        h_emo, h_col, h_lbl = _health_badge(hp)
        parts.append(f"{h_emo} {h_col}Umur {hp}% ({h_lbl}){ansi.c_reset()}")

    temp_comp = comps.get("temp_c")
    if isinstance(temp_comp, dict):
        tc = float(temp_comp["latest_value"])
        t_emo, t_col, t_lbl = _temp_badge(tc)
        parts.append(f"{t_emo} {t_col}Suhu {tc:.0f}°C ({t_lbl}){ansi.c_reset()}")

    if not parts and len(entry.get("dates") or []) <= 1:
        parts.append(f"🔵 {ansi.c_cyan()}Baru 1 snapshot — jalankan lagi di hari lain untuk tren{ansi.c_reset()}")
    return " · ".join(parts)


def _render_history_block(entry: dict[str, Any], *, full_mode: bool = False) -> None:
    item_id = entry["item_id"]
    dev_name = entry.get("dev_name") or ""
    attached = entry.get("attached", False)
    dot = "🟢" if attached else "⚪"
    status_txt = f"{dev_name} · Terpasang" if (attached and dev_name) else (f"terakhir {dev_name} · Tidak terpasang" if dev_name else "Tidak terpasang")
    col = ansi.c_green() if attached else ansi.c_dim()

    print(f"\n{ansi.tag(item_id, ansi.c_cyan())} {dot} {ansi.c_dim()}({col}{status_txt}{ansi.c_reset()}{ansi.c_dim()}){ansi.c_reset()}")
    if entry.get("model") or entry.get("serial"):
        m_txt = entry.get("model") or "-"
        s_txt = entry.get("serial") or "-"
        print(f"  {_lbl('Identitas', 'meta')}: {ansi.c_dim()}{m_txt}  |  SN: {s_txt}{ansi.c_reset()}")

    dates = entry["dates"]
    if not dates:
        print(f"  {ansi.c_dim()}Belum ada snapshot historis untuk disk ini. Jalankan `ai mon disk --sudo` untuk mulai merekam.{ansi.c_reset()}")
        return

    print(f"  {_lbl('Tracking', 'meta')}: 📅 {ansi.c_dim()}{len(dates)} snapshots ({dates[0]} -> {dates[-1]}){ansi.c_reset()}")
    if not full_mode:
        insight = _history_insight_line(entry)
        if insight:
            print(f"  {_lbl('Kesimpulan', 'accent')}: {insight}")
        if entry.get("compare_label"):
            print(f"  {_lbl('Mode Compare', 'meta')}: {ansi.c_dim()}{entry['compare_label']}{ansi.c_reset()}")
        comps = entry["comparisons"]

        if "tbw_gb" in comps:
            print(f"  {_lbl('Total Written', 'primary')}: {_format_delta_line('tbw_gb', comps['tbw_gb'], extra_rate_gb=entry.get('daily_write_gb'))}")
            prev_d = comps["tbw_gb"]
            if prev_d.get("prev_date") and prev_d["prev_date"] != prev_d["ref_date"] and not entry.get("custom_range"):
                p_diff = float(prev_d["prev_diff"])
                print(
                    f"  {_lbl('Snapshot Lalu', 'meta')}: {ansi.c_dim()}{_format_storage_gb(float(prev_d['prev_value']))} [{prev_d['prev_date']}] -> "
                    f"{_format_storage_gb(float(prev_d['latest_value']))} ({_format_storage_gb(p_diff, show_sign=True)} / {prev_d['prev_days']} hari){ansi.c_reset()}"
                )
        if "tbr_gb" in comps:
            print(f"  {_lbl('Total Read')}: {_format_delta_line('tbr_gb', comps['tbr_gb'])}")
        if "health_pct" in comps:
            print(f"  {_lbl('Sisa Umur', 'primary')}: {_format_delta_line('health_pct', comps['health_pct'])}")
        if "power_on_hours" in comps:
            print(f"  {_lbl('Power On')}: {_format_delta_line('power_on_hours', comps['power_on_hours'])}")

    rows = entry["rows"]
    if rows:
        title = f"Semua Riwayat ({len(rows)} snapshot):" if full_mode else f"Riwayat ({len(rows)} terbaru):"
        num_w = max(4, len(str(len(rows))) + 2)
        print(f"  {ansi.c_bold()}{title}{ansi.c_reset()}")
        print(f"    {ansi.c_dim()}{'No':<{num_w}}{'Tanggal':<12}{'TBW':<13}{'TBR':<13}{'Umur':<8}{'POH':<18}{'Suhu'}{ansi.c_reset()}")
        for idx, r in enumerate(rows, start=1):
            tbw_plain = _format_storage_gb(float(r["tbw_gb"])) if isinstance(r.get("tbw_gb"), (int, float)) else "-"
            tbr_plain = _format_storage_gb(float(r["tbr_gb"])) if isinstance(r.get("tbr_gb"), (int, float)) else "-"
            tbw_s = f"{tbw_plain:<13}"
            tbr_s = f"{tbr_plain:<13}"

            if isinstance(r.get("health_pct"), (int, float)):
                hp_val = int(round(float(r["health_pct"])))
                _, h_col, _ = _health_badge(hp_val)
                hp_plain = f"{hp_val}%"
                hp_s = f"{h_col}{hp_plain:<8}{ansi.c_reset()}"
            else:
                hp_s = f"{'-':<8}"

            poh_plain = _format_power_on(int(round(float(r["power_on_hours"]))), compact=True) if isinstance(r.get("power_on_hours"), (int, float)) else "-"
            poh_s = f"{poh_plain:<18}"

            if isinstance(r.get("temp_c"), (int, float)):
                tc_val = float(r["temp_c"])
                t_emo, t_col, _ = _temp_badge(tc_val)
                tmp_s = f"{t_col}{tc_val:.0f}°C{ansi.c_reset()} {t_emo}"
            else:
                tmp_s = "-"

            no_s = f"{ansi.c_dim()}{idx:<{num_w}}{ansi.c_reset()}"
            print(f"    {no_s}{r['date']:<12}{tbw_s}{tbr_s}{hp_s}{poh_s}{tmp_s}")


def _run_history_mode(opts: DiskReportOptions, cfg: dict[str, Any]) -> int:
    """Mode khusus `--history`: tanpa sudo, fokus riwayat & perbandingan historis."""
    use_serial_id = bool(get_nested(cfg, ["disk", "use_serial_id"], True))
    window_months = int(
        get_nested(cfg, ["disk", "history_window_months"], None)
        or get_nested(cfg, ["collectors", "disk_history_window_months"], 30)
        or 30
    )
    known_raw = get_nested(cfg, ["disk", "known_devices"], {})
    known_devices: dict[str, dict[str, Any]] = known_raw if isinstance(known_raw, dict) else {}

    live_disks = lsblk_disks()
    db_disks = get_category_metrics("disk")

    # Petakan disk yang terpasang sekarang ke item_id
    entries_by_id: dict[str, dict[str, Any]] = {}
    matched_db_keys: set[str] = set()

    for d in live_disks:
        sysfs = collect_sysfs_disk_info(d["name"])
        model = str(d.get("model") or sysfs.get("model") or "").strip()
        serial = str(d.get("serial") or sysfs.get("serial") or "").strip()
        canonical_id = build_disk_item_id(d, sysfs, use_serial_id=use_serial_id)

        if canonical_id in db_disks:
            db_key = canonical_id
        elif d["name"] in db_disks:
            db_key = d["name"]
        else:
            db_key = canonical_id
        if db_key in db_disks:
            matched_db_keys.add(db_key)

        entries_by_id[db_key] = {
            "item_id": db_key,
            "dev_name": d["name"],
            "model": model,
            "serial": serial,
            "attached": True,
            "live_disk": d,
            "metrics": db_disks.get(db_key, {}),
        }

    # Tambahkan disk dari history.db yang sedang tidak terpasang (mis. drive eksternal/SATA lama)
    for db_key, metrics_map in sorted(db_disks.items()):
        if db_key in matched_db_keys or db_key in entries_by_id:
            continue
        kinfo = known_devices.get(db_key) if isinstance(known_devices.get(db_key), dict) else {}
        model = str((kinfo or {}).get("model") or "")
        serial = str((kinfo or {}).get("serial") or "")
        if not model and "#" in db_key:
            parts_id = db_key.split("#", 1)
            model, serial = parts_id[0], parts_id[1]
        entries_by_id[db_key] = {
            "item_id": db_key,
            "dev_name": str((kinfo or {}).get("last_dev") or (db_key if "#" not in db_key else "")),
            "model": model,
            "serial": serial,
            "attached": False,
            "live_disk": None,
            "metrics": metrics_map,
        }

    # Filter --only (mendukung nama device, mountpoint, serial, model, atau item_id)
    selected: List[dict[str, Any]] = []
    if opts.only:
        target = opts.only.strip()
        tlow = target.lower()
        norm_dev = target.removeprefix("/dev/").lower()
        for entry in entries_by_id.values():
            live_d = entry.get("live_disk")
            if live_d and _disk_matches_filter(live_d, target, item_id=entry["item_id"]):
                selected.append(entry)
                continue
            if (
                tlow == entry["item_id"].lower()
                or norm_dev == str(entry.get("dev_name") or "").lower()
                or (entry.get("serial") and tlow == str(entry["serial"]).lower())
                or (entry.get("model") and len(tlow) >= 3 and tlow in str(entry["model"]).lower())
            ):
                selected.append(entry)

        if not selected:
            avail = ", ".join(entries_by_id.keys()) or "-"
            err = f"Riwayat disk '{opts.only}' tidak ditemukan. Tersedia: {avail}."
            if opts.as_json:
                print(json.dumps({"error": err}, ensure_ascii=False))
            else:
                ansi.print_brief_error(err)
            return 2
    else:
        selected = list(entries_by_id.values())

    if opts.compare_date and opts.compare_end_date:
        compare_label = f"{opts.compare_date} vs {opts.compare_end_date}"
    elif opts.compare_date:
        compare_label = f"vs {opts.compare_date}"
    elif opts.compare_days is not None:
        compare_label = f"{opts.compare_days} hari terakhir (fallback data terlama)"
    else:
        compare_label = "30 hari terakhir (default · fallback data terlama)"

    rendered_entries: List[dict[str, Any]] = []
    for item in selected:
        item_metrics: dict[str, dict[str, float]] = item["metrics"]
        all_dates = _collect_all_dates_for_metrics(item_metrics)
        comps: dict[str, dict[str, Any]] = {}
        daily_rate: Optional[float] = None
        if not opts.full_history:
            for mname in ("tbw_gb", "tbr_gb", "health_pct", "power_on_hours", "temp_c"):
                d_info = _compute_metric_delta(
                    item_metrics.get(mname, {}),
                    compare_date=opts.compare_date,
                    compare_end_date=opts.compare_end_date,
                    compare_days=opts.compare_days,
                    default_days=30,
                )
                if d_info:
                    comps[mname] = d_info

            if "tbw_gb" in comps and comps["tbw_gb"]["span_days"] > 0:
                daily_rate = round(max(0.0, comps["tbw_gb"]["diff"]) / comps["tbw_gb"]["span_days"], 2)

        rendered_entries.append({
            "item_id": item["item_id"],
            "dev_name": item["dev_name"],
            "model": item["model"],
            "serial": item["serial"],
            "attached": item["attached"],
            "dates": all_dates,
            "compare_label": "" if opts.full_history else compare_label,
            "custom_range": bool(opts.compare_date and opts.compare_end_date),
            "comparisons": comps,
            "daily_write_gb": daily_rate,
            "rows": _build_history_rows(item_metrics, limit=None if opts.full_history else 15),
        })

    if opts.as_json:
        print(json.dumps({"mode": "history", "full": opts.full_history, "disks": rendered_entries}, indent=2, ensure_ascii=False))
        return 0

    header_title = "STORAGE HISTORY (FULL DUMP)" if opts.full_history else "STORAGE HISTORY (COMPARE & TREND)"
    ansi.print_system(header_title)
    if not rendered_entries:
        print("Belum ada data disk atau riwayat historis yang tersimpan.")
        return 0

    for entry in rendered_entries:
        _render_history_block(entry, full_mode=opts.full_history)
    print()
    return 0


# ==========================================================
# Entry Point
# ==========================================================

def run_disk_report(args: List[str]) -> int:
    """Jalankan laporan kesehatan disk lengkap dengan SMART, sysfs, diagnostik, dan history."""
    opts = parse_disk_args(args)
    if opts.show_help:
        print_disk_help()
        return 0
    if opts.error:
        if opts.as_json:
            print(json.dumps({"error": opts.error}, ensure_ascii=False))
        else:
            ansi.print_brief_error(opts.error)
        return 2

    cfg = load_config()
    if opts.show_history:
        return _run_history_mode(opts, cfg)

    disks = lsblk_disks()
    if not disks:
        if not opts.as_json:
            ansi.print_system("STORAGE HEALTH (INTELLIGENT MODE)")
            print("Tidak ada disk fisik yang terdeteksi.")
        else:
            print(json.dumps({"disks": []}, indent=2))
        return 0

    disks, filter_err = filter_disks(disks, opts.only)
    if filter_err:
        if opts.as_json:
            print(json.dumps({"error": filter_err}, ensure_ascii=False))
        else:
            ansi.print_brief_error(filter_err)
        return 2

    has_smartctl = bool(shutil.which("smartctl"))
    sudo_ready = _ensure_sudo_ready() if (opts.use_sudo and has_smartctl) else (os.geteuid() == 0)

    use_serial_id = bool(get_nested(cfg, ["disk", "use_serial_id"], True))
    window_months = int(
        get_nested(cfg, ["disk", "history_window_months"], None)
        or get_nested(cfg, ["collectors", "disk_history_window_months"], 30)
        or 30
    )

    entries: List[dict[str, Any]] = []
    any_permission_denied = False

    for d in disks:
        name = d["name"]
        dev = d["dev"]
        sysfs = collect_sysfs_disk_info(name)
        smart = collect_smart_for_disk(
            dev,
            allow_sudo=opts.use_sudo,
            deep=opts.deep,
            sudo_ready=sudo_ready,
        )
        if smart.get("permission_denied"):
            any_permission_denied = True

        item_id = build_disk_item_id(d, sysfs, smart, use_serial_id=use_serial_id)
        model_val = str(smart.get("model") or d.get("model") or sysfs.get("model") or "").strip()
        serial_val = str(smart.get("serial") or d.get("serial") or sysfs.get("serial") or "").strip()
        if use_serial_id and (model_val or serial_val):
            register_known_disk(item_id, model=model_val, serial=serial_val, dev_name=name)

        diag = evaluate_disk_diagnostic(d, sysfs, smart)
        hist = _record_and_compare_history(
            item_id,
            smart,
            legacy_id=name,
            window_months=window_months,
            compare_date=opts.compare_date,
            record_snapshots=smart.get("available", False),
        )
        entries.append({
            "item_id": item_id,
            "disk": d,
            "sysfs": sysfs,
            "smart": smart,
            "diagnostic": diag,
            "history": hist,
            "history_rows": [],
        })

    if opts.as_json:
        payload = {
            "smartctl_available": has_smartctl,
            "disks": [
                {
                    "item_id": e["item_id"],
                    "disk": e["disk"],
                    "sysfs": e["sysfs"],
                    "smart": {k: v for k, v in e["smart"].items() if k != "health_color"},
                    "diagnostic": {
                        "status": e["diagnostic"].status,
                        "alerts": e["diagnostic"].alerts,
                        "notes": e["diagnostic"].notes,
                    },
                    "history": {
                        "dates": e["history"]["dates"],
                        "daily_write_gb": e["history"]["daily_write_gb"],
                    },
                }
                for e in entries
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    ansi.print_system("STORAGE HEALTH (INTELLIGENT MODE)")
    if not has_smartctl:
        print(
            f"{ansi.c_yellow()}Info:{ansi.c_reset()} 'smartmontools' belum terpasang — "
            f"hanya menampilkan telemetri sysfs & partisi. Install: sudo dnf install smartmontools"
        )
    elif any_permission_denied and not opts.use_sudo and os.geteuid() != 0:
        print(
            f"{ansi.c_yellow()}Info:{ansi.c_reset()} akses SMART/TBW membutuhkan privilege root; "
            f"menampilkan telemetri sysfs + partisi."
        )
        print(f"  Jalankan: {ansi.c_cyan()}sudo ai mon disk{ansi.c_reset()} atau {ansi.c_cyan()}ai mon disk --sudo{ansi.c_reset()}")

    for entry in entries:
        _render_disk_block(entry, show_history=opts.show_history)

    print()
    return 0

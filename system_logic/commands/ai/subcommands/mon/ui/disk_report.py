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

from ..config import get_nested, load_config
from ..storage import (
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
    compare_date: Optional[str] = None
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
        if raw == "--compare":
            if i + 1 >= len(args) or not args[i + 1].strip():
                opts.error = "Opsi --compare membutuhkan tanggal YYYY-MM-DD."
                return opts
            opts.compare_date = args[i + 1].strip()
            i += 2
            continue
        if raw.startswith("--compare="):
            val = raw.split("=", 1)[1].strip()
            if not val:
                opts.error = "Opsi --compare=YYYY-MM-DD tidak boleh kosong."
                return opts
            opts.compare_date = val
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

    if opts.compare_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", opts.compare_date):
        opts.error = f"Format tanggal --compare tidak valid: '{opts.compare_date}' (gunakan YYYY-MM-DD)."
    return opts


def print_disk_help() -> None:
    """Tampilkan bantuan khusus untuk `ai mon disk`."""
    ansi.print_info("AI Monitor — Storage Health & SMART Intelligence (`ai mon disk`)")
    print()
    print(f"{ansi.c_bold()}PENGGUNAAN{ansi.c_reset()}")
    print("  ai mon disk [DEV] [--only DEV] [--sudo|--deep] [--history] [--compare YYYY-MM-DD] [--json]")
    print()
    print(f"{ansi.c_bold()}OPSI{ansi.c_reset()}")
    print("  --only DEV             Filter satu disk fisik (contoh: nvme0n1, /dev/sda, atau mount '/')")
    print("  --sudo                 Gunakan sudo untuk membaca atribut SMART/TBW lengkap")
    print("  --deep                 Mode lengkap (--sudo + cek error log & self-test SMART)")
    print("  --history              Tampilkan riwayat snapshot harian TBW/health dari database MON")
    print("  --compare YYYY-MM-DD   Bandingkan metrik saat ini dengan snapshot tanggal tertentu")
    print("  --json                 Keluarkan hasil terstruktur dalam format JSON")
    print("  -h, --help             Tampilkan bantuan ini")
    print()
    print(f"{ansi.c_bold()}CONTOH{ansi.c_reset()}")
    print("  ai mon disk")
    print("  sudo ai mon disk --deep")
    print("  ai mon disk --sudo --only nvme0n1 --history")
    print("  ai mon disk --only / --json")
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


def filter_disks(disks: List[dict[str, Any]], only: Optional[str]) -> tuple[List[dict[str, Any]], Optional[str]]:
    """Filter daftar disk berdasarkan nama device, `/dev/...`, nama partisi, atau mountpoint."""
    if not only:
        return disks, None

    target = only.strip()
    norm_dev = target.removeprefix("/dev/").lower()
    matched: List[dict[str, Any]] = []

    for d in disks:
        dname = str(d.get("name") or "").lower()
        ddev = str(d.get("dev") or "").lower()
        if norm_dev == dname or target.lower() == ddev:
            matched.append(d)
            continue
        parts = d.get("partitions") or []
        if any(
            str(p.get("name") or "").lower() == norm_dev
            or target == str(p.get("mountpoint") or "")
            or target in [m.strip() for m in str(p.get("mountpoint") or "").split(",") if m.strip()]
            for p in parts
        ):
            matched.append(d)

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


def _format_power_on(hours: Optional[int]) -> str:
    if hours is None or hours < 0:
        return "N/A"
    days, rem_h = divmod(hours, 24)
    if days >= 365:
        years, rem_d = divmod(days, 365)
        return f"{hours:,} jam ({years}th {rem_d}h)"
    if days > 0:
        return f"{hours:,} jam ({days}h {rem_h}j)"
    return f"{hours} jam"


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


def _record_and_compare_history(
    item_id: str,
    smart: dict[str, Any],
    *,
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

    comparisons: dict[str, str] = {}
    dates_tbw = list_metric_dates("disk", item_id, "tbw_gb")
    for metric_name, value, unit in metrics[:4]:
        if isinstance(value, (int, float)):
            txt = get_comparison_text(
                "disk",
                item_id,
                metric_name,
                round(float(value), 2),
                unit,
                ref_date=compare_date,
                window_months=window_months,
            )
            if txt:
                comparisons[metric_name] = txt

    # Proyeksi laju tulis harian jika ada >= 2 hari snapshot TBW
    daily_write_gb: Optional[float] = None
    if len(dates_tbw) >= 2 and isinstance(smart.get("tbw_gb"), (int, float)):
        from datetime import date as _date
        first_iso = dates_tbw[0]
        last_iso = dates_tbw[-1]
        first_val = get_metric_value("disk", item_id, "tbw_gb", first_iso)
        try:
            span_days = (_date.fromisoformat(last_iso) - _date.fromisoformat(first_iso)).days
        except ValueError:
            span_days = 0
        if first_val is not None and span_days > 0:
            daily_write_gb = round(max(0.0, float(smart["tbw_gb"]) - first_val) / span_days, 2)

    return {
        "comparisons": comparisons,
        "dates": dates_tbw,
        "daily_write_gb": daily_write_gb,
    }


def _build_history_entries(item_id: str, limit: int = 10) -> List[dict[str, Any]]:
    """Ambil ringkasan tabel snapshot historis untuk `--history`."""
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
    if gb_val >= 1000.0:
        return f"{gb_val:,.2f} GB ({gb_val / 1000.0:.2f} TB)"
    return f"{gb_val:,.2f} GB"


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
    badge = f"[{diag.color}{diag.status}{ansi.c_reset()}]"
    print(f"{header}  {badge}")

    print(f"  Model         : {model}")
    if firmware != "-" or serial != "-":
        print(f"  Firmware/SN   : {firmware}  |  SN: {serial}")

    # Link & Queue info (tanpa sudo)
    link_bits: List[str] = []
    if sysfs.get("pcie_link"):
        link_bits.append(f"PCIe {sysfs['pcie_link']}")
    if sysfs.get("scheduler"):
        link_bits.append(f"scheduler={sysfs['scheduler']}")
    if sysfs.get("state"):
        link_bits.append(f"state={sysfs['state']}")
    if link_bits:
        print(f"  Bus/Kernel    : {ansi.c_dim()}{' · '.join(link_bits)}{ansi.c_reset()}")

    # SMART & Endurance
    if smart.get("available"):
        print(f"  SMART Health  : {smart['health_color']}{smart['health_text']}{ansi.c_reset()}")
        hpct = smart.get("health_pct")
        if isinstance(hpct, int):
            wear = smart.get("wear_pct")
            bar, hcol = _draw_health_bar(hpct, width=12)
            wear_note = f" (wear {wear}%)" if isinstance(wear, int) else ""
            spare_note = f", spare {smart['available_spare_pct']}%" if isinstance(smart.get("available_spare_pct"), int) else ""
            print(f"  Sisa Umur     : {hcol}{hpct}%{ansi.c_reset()}{wear_note}{spare_note}  {ansi.c_dim()}[{ansi.c_reset()}{bar}{ansi.c_dim()}]{ansi.c_reset()}")
    else:
        reason = "butuh --sudo" if smart.get("permission_denied") else "SMART tidak tersedia"
        print(f"  SMART Health  : {ansi.c_yellow()}LIMITED{ansi.c_reset()} {ansi.c_dim()}({reason}){ansi.c_reset()}")

    # Temperature (SMART or hwmon fallback)
    temp_c = smart.get("temp_c")
    hwmon_temps = sysfs.get("temps") or []
    if temp_c is None and hwmon_temps:
        temp_c = hwmon_temps[0].get("temp_c")
    if isinstance(temp_c, (int, float)):
        tcol = ansi.c_red() if temp_c >= 75 else (ansi.c_yellow() if temp_c >= 65 else ansi.c_green())
        extra_sensors = ""
        if hwmon_temps:
            parts_t = [f"{t['label']} {t['temp_c']:.0f}°C" for t in hwmon_temps[:3]]
            extra_sensors = f"  {ansi.c_dim()}({', '.join(parts_t)}){ansi.c_reset()}"
        print(f"  Temperature   : {tcol}{temp_c:.0f}°C{ansi.c_reset()}{extra_sensors}")
    else:
        print(f"  Temperature   : {ansi.c_dim()}N/A{ansi.c_reset()}")

    # Power On & Cycles
    if smart.get("available"):
        cycles_txt = f"  |  Power Cycles: {smart['power_cycles']:,}" if isinstance(smart.get("power_cycles"), int) else ""
        unsafe_txt = f"  |  Unsafe Shutdowns: {smart['unsafe_shutdowns']:,}" if isinstance(smart.get("unsafe_shutdowns"), int) else ""
        print(f"  Power On      : {smart.get('power_on') or 'N/A'}{cycles_txt}{unsafe_txt}")

        if smart.get("has_tbw") and isinstance(smart.get("tbw_gb"), (int, float)):
            print(f"  Total Written : {_format_capacity_gb(float(smart['tbw_gb']))}")
        else:
            print(f"  Total Written : {ansi.c_dim()}N/A{ansi.c_reset()}")

        if smart.get("has_tbr") and isinstance(smart.get("tbr_gb"), (int, float)):
            print(f"  Total Read    : {_format_capacity_gb(float(smart['tbr_gb']))}")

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
            print(f"  Integritas    : {'  '.join(err_bits)}")
        if smart.get("selftest_summary"):
            print(f"  Self-Test     : {smart['selftest_summary']}")

    # Kernel I/O sejak boot (selalu tersedia di Linux tanpa sudo)
    br = sysfs.get("boot_read_bytes")
    bw = sysfs.get("boot_write_bytes")
    if isinstance(br, int) and isinstance(bw, int):
        print(f"  I/O Sejak Boot: Baca={human_bytes(float(br))}  Tulis={human_bytes(float(bw))}")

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
                print(
                    f"    {p['name']:<10} {fs:<5} {bar} {pct:>4.0f}%  "
                    f"{human_bytes(float(used_b))}/{human_bytes(float(tot_b))}  {ansi.c_dim()}{mp}{ansi.c_reset()}"
                )
            else:
                sz = human_bytes(float(p["size_bytes"])) if isinstance(p.get("size_bytes"), int) else "-"
                print(f"    {p['name']:<10} {fs:<5} {sz:<10} {ansi.c_dim()}{mp}{ansi.c_reset()}")

    # Time Travel / History
    comps: dict[str, str] = hist.get("comparisons") or {}
    dates: List[str] = hist.get("dates") or []
    if comps or (show_history and entry.get("history_rows")):
        print(f"  {ansi.c_bold()}[ TIME TRAVEL ]{ansi.c_reset()}")
        for key, label in (("tbw_gb", "Total Written"), ("tbr_gb", "Total Read"), ("health_pct", "Sisa Umur"), ("power_on_hours", "Power On")):
            if key in comps:
                print(f"    • {label:<13}: {comps[key]}")
        if isinstance(hist.get("daily_write_gb"), (int, float)):
            print(f"    • Rata tulis   : ~{hist['daily_write_gb']:.2f} GB/hari")
        if dates:
            print(f"    {ansi.c_dim()}Tracking: {len(dates)} snapshots ({dates[0]} -> {dates[-1]}){ansi.c_reset()}")

        if show_history and entry.get("history_rows"):
            print(f"    {ansi.c_dim()}Riwayat terbaru:{ansi.c_reset()}")
            for row in entry["history_rows"]:
                tbw_s = f"{row['tbw_gb']:.2f} GB" if isinstance(row.get("tbw_gb"), (int, float)) else "-"
                hp_s = f"{row['health_pct']:.0f}%" if isinstance(row.get("health_pct"), (int, float)) else "-"
                poh_s = f"{row['power_on_hours']:.0f}j" if isinstance(row.get("power_on_hours"), (int, float)) else "-"
                print(f"      {row['date']}  TBW={tbw_s:<12} Health={hp_s:<5} POH={poh_s}")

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

    cfg = load_config()
    window_months = int(get_nested(cfg, ["collectors", "disk_history_window_months"], 30) or 30)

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

        diag = evaluate_disk_diagnostic(d, sysfs, smart)
        hist = _record_and_compare_history(
            name,
            smart,
            window_months=window_months,
            compare_date=opts.compare_date,
            record_snapshots=smart.get("available", False),
        )
        history_rows = _build_history_entries(name) if opts.show_history else []
        entries.append({
            "disk": d,
            "sysfs": sysfs,
            "smart": smart,
            "diagnostic": diag,
            "history": hist,
            "history_rows": history_rows,
        })

    if opts.as_json:
        payload = {
            "smartctl_available": has_smartctl,
            "disks": [
                {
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
                        "rows": e["history_rows"],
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

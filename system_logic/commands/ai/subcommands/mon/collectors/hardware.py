"""
MON Hardware Collector.
Membaca: Battery (live + capacity/health), Disk (mounted + SMART), Thermal/Fan sensors.

Classes:
    PowerReader  — Baca sysfs battery untuk watt/volt/amp/health (pindahan dari dashboard.py)

Functions:
    collect_battery_stats()     — Battery level via psutil (simple)
    collect_disk_stats()        — Mounted disks + optional SMART
    collect_thermal_stats()     — CPU temp, fan RPM
    collect_hardware_stats()    — Aggregator semua hardware stats
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

from ..utils import run_cmd, read_text, read_int, read_float

import psutil


# ==========================================================
# RAPL package-power reader
# ==========================================================

class RaplPowerReader:
    """Estimate CPU package power from Intel RAPL energy deltas.

    RAPL exposes cumulative energy, not instantaneous watts.  The power
    estimate is therefore calculated as ``delta_energy / delta_time``.  The
    first read intentionally returns ``None`` because there is no baseline.
    """

    def __init__(self, package_path: Optional[Path] = None) -> None:
        self._package_path = package_path if package_path is not None else self._find_package()
        self._last_energy_uj: Optional[float] = None
        self._last_time: Optional[float] = None
        self.status = "unavailable" if self._package_path is None else "sampling"

    @staticmethod
    def _find_package() -> Optional[Path]:
        """Find the primary Intel RAPL package domain, if exposed."""
        candidates = (
            Path("/sys/class/powercap/intel-rapl:0"),
            Path("/sys/devices/virtual/powercap/intel-rapl/intel-rapl:0"),
        )
        for path in candidates:
            if (path / "energy_uj").is_file():
                return path
        return None

    @staticmethod
    def find_subdomain(target_name: str) -> Optional[Path]:
        """Locate an Intel RAPL powercap domain/subdomain matching target_name."""
        base = Path("/sys/class/powercap")
        if not base.exists():
            return None
        for entry in sorted(base.glob("intel-rapl*")):
            name_file = entry / "name"
            energy_file = entry / "energy_uj"
            if not (name_file.is_file() and energy_file.is_file()):
                continue
            try:
                if name_file.read_text().strip().lower() == target_name.lower():
                    return entry
            except OSError:
                continue
        return None

    @staticmethod
    def read_tdp_limits() -> Dict[str, Optional[float]]:
        """Read readable PL1/PL2 TDP limits (Watts) from powercap sysfs without root."""
        limits: Dict[str, Optional[float]] = {
            "pl1_w": None,
            "pl2_w": None,
            "mmio_pl1_w": None,
            "mmio_pl2_w": None,
        }

        def _read_uw(p: Path) -> Optional[float]:
            try:
                v = float(p.read_text().strip())
                return round(v / 1_000_000.0, 1) if v > 0 else None
            except (OSError, ValueError):
                return None

        pkg = RaplPowerReader._find_package()
        if pkg is not None:
            limits["pl1_w"] = _read_uw(pkg / "constraint_0_power_limit_uw")
            limits["pl2_w"] = _read_uw(pkg / "constraint_1_power_limit_uw")

        mmio = Path("/sys/class/powercap/intel-rapl-mmio:0")
        if mmio.exists():
            limits["mmio_pl1_w"] = _read_uw(mmio / "constraint_0_power_limit_uw")
            limits["mmio_pl2_w"] = _read_uw(mmio / "constraint_1_power_limit_uw")
        return limits

    @staticmethod
    def _read_float(path: Path) -> Optional[float]:
        try:
            return float(path.read_text().strip())
        except (OSError, ValueError):
            return None

    def read_from_value(
        self,
        energy_uj: Optional[float],
        now: Optional[float] = None,
        *,
        max_range_uj: Optional[float] = None,
    ) -> Optional[float]:
        """Compute watts from a sampled energy_uj counter using delta energy / delta time."""
        path = self._package_path
        sample_time = time.monotonic() if now is None else now
        if energy_uj is None:
            self.status = "permission_denied_or_unreadable" if path is not None else "unavailable"
            return None

        previous_energy = self._last_energy_uj
        previous_time = self._last_time
        self._last_energy_uj = energy_uj
        self._last_time = sample_time

        if previous_energy is None or previous_time is None:
            self.status = "sampling"
            return None

        delta_energy_uj = energy_uj - previous_energy
        if delta_energy_uj < 0:
            max_range = max_range_uj
            if max_range is None and path is not None:
                max_range = self._read_float(path / "max_energy_range_uj")
            if max_range is None or max_range <= 0:
                return None
            delta_energy_uj += max_range

        delta_time = sample_time - previous_time
        if delta_time <= 0 or delta_energy_uj < 0:
            self.status = "invalid_delta"
            return None

        self.status = "ok"
        return round((delta_energy_uj / delta_time) / 1_000_000.0, 3)

    def read(self) -> Optional[float]:
        """Return package watts, or ``None`` until a valid delta is available."""
        path = self._package_path
        if path is None:
            return None
        energy_uj = self._read_float(path / "energy_uj")
        return self.read_from_value(energy_uj)


# PowerReader — Battery health + live power via sysfs
# (Logic dipindah dari ui/dashboard.py agar collectors tetap
#  menjadi satu-satunya sumber data hardware)
# ==========================================================

class PowerReader:
    """
    Membaca data battery lengkap langsung dari sysfs.
    Lebih presisi dari psutil untuk watt/volt/amp dan health%.

    Usage:
        pr = PowerReader()
        cap  = pr.read_capacity_health()   # health, full, design, cycle
        live = pr.read()                   # percent, status, watt, volt, amp
    """

    def __init__(self, *, use_sudo: bool = False) -> None:
        self._use_sudo = use_sudo
        self._batt_path: Optional[Path] = self._find_battery()
        self._ac_path: Optional[Path] = self._find_ac_adapter()
        self._rapl = RaplPowerReader()
        core_path = RaplPowerReader.find_subdomain("core")
        uncore_path = RaplPowerReader.find_subdomain("uncore")
        psys_path = RaplPowerReader.find_subdomain("psys")
        self._rapl_core = RaplPowerReader(core_path) if core_path is not None else None
        self._rapl_uncore = RaplPowerReader(uncore_path) if uncore_path is not None else None
        self._rapl_psys = RaplPowerReader(psys_path) if psys_path is not None else None
        self._tdp_limits = RaplPowerReader.read_tdp_limits()

    def _read_rapl_sudo_batch(self) -> Dict[str, Optional[float]]:
        """Batch-read all active RAPL energy_uj counters in one fast sudo -n call."""
        out: Dict[str, Optional[float]] = {
            "pkg": None,
            "core": None,
            "uncore": None,
            "psys": None,
        }
        if not (self._use_sudo and shutil.which("sudo") and os.geteuid() != 0):
            return out

        readers: List[tuple[str, RaplPowerReader, Path]] = []
        for key, reader in (
            ("pkg", self._rapl),
            ("core", self._rapl_core),
            ("uncore", self._rapl_uncore),
            ("psys", self._rapl_psys),
        ):
            if reader is not None and reader._package_path is not None:
                e_path = reader._package_path / "energy_uj"
                if e_path.is_file():
                    readers.append((key, reader, e_path))

        if not readers:
            return out

        paths_str = [str(item[2]) for item in readers]
        try:
            proc = subprocess.run(
                ["sudo", "-n", "head", "-n", "1", "-q", *paths_str],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            now = time.monotonic()
            if proc.returncode == 0 and proc.stdout:
                lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
                if len(lines) == len(readers):
                    for (key, reader, _epath), val_str in zip(readers, lines):
                        try:
                            val = float(val_str)
                        except ValueError:
                            val = None
                        out[key] = reader.read_from_value(val, now)
                    return out
        except Exception:
            pass
        return out

    @staticmethod
    def _find_battery() -> Optional[Path]:
        """Cari path battery pertama di sysfs."""
        base = Path("/sys/class/power_supply")
        if not base.exists():
            return None
        bats = sorted(base.glob("BAT*"))
        return bats[0] if bats else None

    @staticmethod
    def _find_ac_adapter() -> Optional[Path]:
        """Find the AC/mains power-supply node, if exposed."""
        base = Path("/sys/class/power_supply")
        if not base.exists():
            return None
        for path in sorted(base.iterdir()):
            try:
                if (path / "type").read_text().strip().lower() == "mains":
                    return path
            except (OSError, ValueError):
                continue
        return None

    @staticmethod
    def _sysfs_text(p: Path) -> Optional[str]:
        try:
            return p.read_text().strip() or None
        except Exception:
            return None

    @staticmethod
    def _sysfs_float(p: Path) -> Optional[float]:
        try:
            return float(p.read_text().strip())
        except Exception:
            return None

    def read_capacity_health(self) -> Dict[str, Any]:
        """
        Membaca kapasitas dan health battery dari sysfs.

        Returns dict:
            ok (bool), model (str), health_pct (float),
            full (float), design (float), unit (str), cycle (str|None)
        """
        batt = self._batt_path
        if batt is None:
            return {"ok": False, "error": "No battery found"}

        # Coba energy (Wh) dulu, fallback ke charge (mAh)
        full_now   = self._sysfs_float(batt / "energy_full")
        design_now = self._sysfs_float(batt / "energy_full_design")
        unit = "Wh"

        if full_now is None or design_now is None:
            full_now   = self._sysfs_float(batt / "charge_full")
            design_now = self._sysfs_float(batt / "charge_full_design")
            unit = "mAh"

        if full_now is None or design_now is None or design_now == 0:
            return {"ok": False, "error": "Capacity data not available"}

        # Konversi dari µWh / µAh ke Wh / mAh
        divisor = 1_000_000.0 if unit == "Wh" else 1_000.0
        full   = full_now   / divisor
        design = design_now / divisor

        health_pct = round((full / design) * 100.0, 2) if design > 0 else 0.0

        # Cycle count (opsional)
        cycle_raw = self._sysfs_text(batt / "cycle_count")
        cycle = cycle_raw if cycle_raw and cycle_raw.isdigit() else None

        # Model name & extra identity/threshold metadata
        model = self._sysfs_text(batt / "model_name") or batt.name
        manufacturer = self._sysfs_text(batt / "manufacturer") or ""
        technology = self._sysfs_text(batt / "technology") or ""
        serial = (self._sysfs_text(batt / "serial_number") or "").strip()
        limit_raw = self._sysfs_text(batt / "charge_control_end_threshold")
        charge_limit_pct = int(limit_raw) if (limit_raw and limit_raw.isdigit()) else None
        vmin_uv = self._sysfs_float(batt / "voltage_min_design")
        voltage_design = round(float(vmin_uv) / 1_000_000.0, 2) if vmin_uv is not None else None

        return {
            "ok": True,
            "model": model,
            "manufacturer": manufacturer,
            "technology": technology,
            "serial": serial,
            "health_pct": health_pct,
            "full": round(full, 2),
            "design": round(design, 2),
            "unit": unit,
            "cycle": cycle,
            "cycle_int": int(cycle) if cycle is not None else None,
            "charge_limit_pct": charge_limit_pct,
            "voltage_design": voltage_design,
        }

    def read(self) -> Dict[str, Any]:
        """
        Membaca live power data (percent, status, watt, volt, amp).

        Returns dict:
            ok (bool), status_raw (str), percent (int|None),
            plugged (bool|None), secs_left (int|None),
            watt (float|None), volt (float|None), amp (float|None),
            watt_str (str), volt_str (str), amp_str (str),
            batt_name (str), battery_flow_w (float|None),
            battery_direction (str), battery_direction_w (float|None),
            battery_direction_str (str), package_power_w (float|None), package_power_str (str),
            package_power_source (str)
        """
        res: Dict[str, Any] = {
            "ok": False,
            "status_raw": "Unknown",
            "percent": None,
            "secs_left": None,
            "plugged": None,
            "watt": None,
            "volt": None,
            "amp": None,
            "watt_str": "N/A",
            "volt_str": "N/A",
            "amp_str": "N/A",
            "batt_name": "",
            "ac_online": None,
            "battery_flow_w": None,
            "battery_in_w": None,
            "battery_in_str": "N/A",
            "battery_out_w": None,
            "battery_out_str": "N/A",
            "battery_direction": "unknown",
            "battery_direction_w": None,
            "battery_direction_str": "N/A",
            "package_power_w": None,
            "package_power_str": "N/A",
            "package_power_source": "unavailable",
            "package_power_status": self._rapl.status,
            "core_power_w": None,
            "core_power_str": "N/A",
            "uncore_power_w": None,
            "uncore_power_str": "N/A",
            "psys_power_w": None,
            "psys_power_str": "N/A",
            "pl1_w": self._tdp_limits.get("pl1_w"),
            "pl2_w": self._tdp_limits.get("pl2_w"),
            "mmio_pl1_w": self._tdp_limits.get("mmio_pl1_w"),
            "mmio_pl2_w": self._tdp_limits.get("mmio_pl2_w"),
        }

        # RAPL is independent of battery presence and measures package/core/uncore power.
        package_w = self._rapl.read()
        core_w: Optional[float] = None
        uncore_w: Optional[float] = None
        psys_w: Optional[float] = None

        if self._rapl.status == "permission_denied_or_unreadable":
            if self._use_sudo:
                sudo_domains = self._read_rapl_sudo_batch()
                package_w = sudo_domains["pkg"]
                core_w = sudo_domains["core"]
                uncore_w = sudo_domains["uncore"]
                psys_w = sudo_domains["psys"]
        else:
            core_w = self._rapl_core.read() if self._rapl_core is not None else None
            uncore_w = self._rapl_uncore.read() if self._rapl_uncore is not None else None
            psys_w = self._rapl_psys.read() if self._rapl_psys is not None else None

        res["package_power_status"] = self._rapl.status
        if package_w is not None:
            res["package_power_w"] = package_w
            res["package_power_str"] = f"{package_w:.2f} W"
            res["package_power_source"] = "intel_rapl"
        if core_w is not None:
            res["core_power_w"] = core_w
            res["core_power_str"] = f"{core_w:.2f} W"
        if uncore_w is not None:
            res["uncore_power_w"] = uncore_w
            res["uncore_power_str"] = f"{uncore_w:.2f} W"
        if psys_w is not None:
            res["psys_power_w"] = psys_w
            res["psys_power_str"] = f"{psys_w:.2f} W"

        batt = self._batt_path
        if batt is None:
            return res

        res["batt_name"]   = batt.name
        res["status_raw"]  = self._sysfs_text(batt / "status") or "Unknown"
        if self._ac_path is not None:
            ac_online = self._sysfs_text(self._ac_path / "online")
            if ac_online in {"0", "1"}:
                res["ac_online"] = ac_online == "1"
        status_lower = res["status_raw"].lower()
        is_discharging = "discharg" in status_lower
        is_charging = (
            "charging" in status_lower
            and "not charging" not in status_lower
            and not is_discharging
        )

        # Percent + plugged + secs_left via psutil
        if psutil is not None:
            try:
                b = psutil.sensors_battery()
                if b:
                    res["percent"]   = int(getattr(b, "percent", 0) or 0)
                    res["plugged"]   = bool(getattr(b, "power_plugged", False))
                    res["secs_left"] = getattr(b, "secsleft", None)
            except Exception:
                pass

        # Voltage
        v_uv = self._sysfs_float(batt / "voltage_now")
        if v_uv is not None:
            res["volt"] = round(float(v_uv) / 1e6, 3)

        # Energy / charge remaining
        e_uwh = self._sysfs_float(batt / "energy_now")
        if e_uwh is not None:
            res["energy_now_wh"] = round(float(e_uwh) / 1_000_000.0, 2)

        # Power (watt)
        p_uw = None
        for fname in ("power_now", "power_avg"):
            if (batt / fname).exists():
                p_uw = self._sysfs_float(batt / fname)
                break

        # Current (amp)
        c_ua = None
        if (batt / "current_now").exists():
            c_ua = self._sysfs_float(batt / "current_now")

        if p_uw is not None:
            res["watt"] = round(float(p_uw) / 1e6, 3)
        elif c_ua is not None and res["volt"] is not None:
            a = round(float(c_ua) / 1e6, 3)
            res["amp"]  = a
            res["watt"] = round(float(res["volt"]) * a, 3)

        # Derive amp dari watt/volt jika belum ada
        if (res["amp"] is None
                and res["watt"] is not None
                and res["volt"] is not None
                and float(res["volt"]) > 0):
            res["amp"] = round(float(res["watt"]) / float(res["volt"]), 3)

        # Keep the legacy ``watt`` key for callers, but expose a truthful name
        # for the dashboard and reports.
        res["battery_flow_w"] = res["watt"]
        if is_charging and res["watt"] is not None:
            res["battery_in_w"] = res["watt"]
            w_in = float(res["battery_in_w"])
            res["battery_in_str"] = f"{w_in*1000:.0f} mW" if w_in < 1.0 else f"{w_in:.2f} W"
            res["battery_direction"] = "in"
            res["battery_direction_w"] = res["battery_in_w"]
            res["battery_direction_str"] = res["battery_in_str"]
        elif is_discharging and res["watt"] is not None:
            res["battery_out_w"] = res["watt"]
            w_out = float(res["battery_out_w"])
            res["battery_out_str"] = f"{w_out*1000:.0f} mW" if w_out < 1.0 else f"{w_out:.2f} W"
            res["battery_direction"] = "out"
            res["battery_direction_w"] = res["battery_out_w"]
            res["battery_direction_str"] = res["battery_out_str"]
        elif status_lower in {"not charging", "full"}:
            # The battery is not accepting charge, even if the adapter is
            # powering the rest of the laptop.
            res["battery_in_w"] = 0.0
            res["battery_in_str"] = "0 W"
            res["battery_direction"] = "hold"
            res["battery_direction_w"] = 0.0
            res["battery_direction_str"] = "0 W"

        # Format strings
        if res["watt"] is not None:
            w = float(res["watt"])
            res["watt_str"] = f"{w*1000:.0f} mW" if w < 1.0 else f"{w:.2f} W"
        if res["volt"] is not None:
            res["volt_str"] = f"{float(res['volt']):.2f} V"
        if res["amp"] is not None:
            res["amp_str"] = f"{float(res['amp']):.3f} A"

        res["ok"] = True
        return res


# ==========================================================
# Simple battery stats via psutil (untuk dashboard live HUD)
# ==========================================================

def collect_battery_stats() -> Dict[str, Any]:
    """
    Membaca statistik battery sederhana via psutil.
    Untuk data lengkap (health/watt/volt), gunakan PowerReader.
    """
    if not psutil:
        return {"ok": False, "error": "psutil not available"}

    try:
        batt = psutil.sensors_battery()
        if not batt:
            return {"ok": False, "error": "No battery found"}

        return {
            "ok": True,
            "percent": batt.percent,
            "plugged": batt.power_plugged,
            "time_left_sec": batt.secsleft if batt.secsleft and batt.secsleft > 0 else None,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ==========================================================
# Disk stats
# ==========================================================

def collect_disk_stats(use_sudo: bool = False) -> Dict[str, Any]:
    """
    Membaca statistik disk mounted + SMART (optional).

    Args:
        use_sudo: Jika True, gunakan sudo untuk smartctl
    """
    if not psutil:
        return {"ok": False, "error": "psutil not available"}

    try:
        partitions = psutil.disk_partitions(all=False)
        disks = []

        for part in partitions:
            try:
                usage = psutil.disk_usage(part.mountpoint)
                disks.append({
                    "device":     part.device,
                    "mountpoint": part.mountpoint,
                    "fstype":     part.fstype,
                    "total":      usage.total,
                    "used":       usage.used,
                    "free":       usage.free,
                    "percent":    usage.percent,
                })
            except (PermissionError, OSError):
                continue

        smart_data = _read_smart_data() if use_sudo else {}

        return {
            "ok":    True,
            "disks": disks,
            "smart": smart_data,
        }

    except Exception as e:
        return {"ok": False, "error": str(e)}


def _read_smart_data() -> Dict[str, Any]:
    """
    Membaca SMART data menggunakan smartctl.
    Requires: smartmontools package & sudo access.
    """
    smart: Dict[str, Any] = {}

    try:
        nvme_devices = list(Path("/dev").glob("nvme*n*"))

        for dev in nvme_devices:
            dev_name = dev.name
            rc, out = run_cmd(["sudo", "smartctl", "-A", str(dev)], timeout=5)

            if rc == 0 and out:
                attrs: Dict[str, Any] = {}
                for line in out.split("\n"):
                    if "Percentage Used" in line:
                        parts = line.split()
                        if len(parts) >= 3:
                            try:
                                attrs["wear_pct"] = int(parts[2].rstrip("%"))
                            except ValueError:
                                pass
                    elif "Data Units Written" in line:
                        parts = line.split()
                        if len(parts) >= 3:
                            try:
                                blocks = int(parts[2].replace(",", ""))
                                tbw = (blocks * 512 * 1024) / (1024 ** 4)
                                attrs["tbw"] = round(tbw, 2)
                            except (ValueError, IndexError):
                                pass

                if attrs:
                    smart[dev_name] = attrs

    except Exception:
        pass

    return smart


# ==========================================================
# Thermal stats
# ==========================================================

def collect_thermal_stats() -> Dict[str, Any]:
    """Membaca sensor thermal (CPU temp, Fan RPM)."""
    if not psutil:
        return {"ok": False, "error": "psutil not available"}

    try:
        temps: Dict[str, Any] = {}
        fans:  Dict[str, Any] = {}

        try:
            temp_dict = psutil.sensors_temperatures()
            for name, entries in temp_dict.items():
                for entry in entries:
                    label = entry.label or name
                    temps[label] = {
                        "current":  entry.current,
                        "high":     entry.high,
                        "critical": entry.critical,
                    }
        except (AttributeError, OSError):
            pass

        try:
            fan_dict = psutil.sensors_fans()
            for name, f_entries in fan_dict.items():
                for f_entry in f_entries:
                    label = f_entry.label or name
                    fans[label] = f_entry.current
        except (AttributeError, OSError):
            pass

        return {"ok": True, "temperatures": temps, "fans": fans}

    except Exception as e:
        return {"ok": False, "error": str(e)}


# ==========================================================
# Aggregator
# ==========================================================

def collect_hardware_stats(use_sudo: bool = False) -> Dict[str, Any]:
    """
    Aggregator untuk semua hardware stats.

    Args:
        use_sudo: Untuk SMART data
    """
    return {
        "battery": collect_battery_stats(),
        "disks":   collect_disk_stats(use_sudo=use_sudo),
        "thermal": collect_thermal_stats(),
    }

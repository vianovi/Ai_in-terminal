"""
MON Fan & Thermal Profile Control (`ai mon fan`).

Perintah ringan bergaya tombol cepat untuk laptop ASUS (`asus-nb-wmi` / ACPI platform_profile):
- Profil BIOS resmi : quiet | balanced | performance
- Fan Boost aman    : pwm1_enable=0 (Full Speed) dengan batas default 1m & maksimal keras 35m,
                      dijadwalkan auto-revert ke Auto (2) via systemd-run timer.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from system_logic.core.paths import MON_FAN_BOOST_STATE
from system_logic.core.storage import atomic_write_json, ensure_dir, read_json_safe
from system_logic.terminal import ansi


DEFAULT_BOOST_SEC = 60          # 1 menit
MIN_BOOST_SEC = 10              # 10 detik
MAX_BOOST_SEC = 35 * 60         # maksimal keras 35 menit (2100 detik)
DEFAULT_COOL_TARGET_C = 68.0    # otomatis mati lebih awal bila suhu CPU <= 68°C
DEFAULT_COOL_MIN_HOLD_SEC = 6.0 # jeda singkat sebelum cek batas dingin
REVERT_UNIT = "ai-term-fan-revert"

PLATFORM_PROFILE_PATH = Path("/sys/firmware/acpi/platform_profile")
PLATFORM_CHOICES_PATH = Path("/sys/firmware/acpi/platform_profile_choices")
ASUS_PLATFORM_DIR = Path("/sys/devices/platform/asus-nb-wmi")

_PROFILE_ALIASES = {
    "quiet": "quiet",
    "silent": "quiet",
    "whisper": "quiet",
    "low": "quiet",
    "balanced": "balanced",
    "bal": "balanced",
    "normal": "balanced",
    "performance": "performance",
    "perf": "performance",
    "turbo": "performance",
    "high": "performance",
}


def find_pwm_enable_path(
    *,
    asus_dir: Path = ASUS_PLATFORM_DIR,
    hwmon_root: Path = Path("/sys/class/hwmon"),
) -> Optional[Path]:
    """Temukan path pwm1_enable secara dinamis (aman walau nomor hwmon bergeser)."""
    asus_hwmon = asus_dir / "hwmon"
    if asus_hwmon.exists():
        for hm in sorted(asus_hwmon.glob("hwmon*")):
            cand = hm / "pwm1_enable"
            if cand.exists():
                return cand

    if hwmon_root.exists():
        for hm in sorted(hwmon_root.glob("hwmon*")):
            name_p = hm / "name"
            cand = hm / "pwm1_enable"
            try:
                if cand.exists() and name_p.exists() and "asus" in name_p.read_text().strip().lower():
                    return cand
            except OSError:
                continue
    return None


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip() or None
    except OSError:
        return None


def read_fan_control_state(
    *,
    profile_path: Path = PLATFORM_PROFILE_PATH,
    choices_path: Path = PLATFORM_CHOICES_PATH,
    asus_dir: Path = ASUS_PLATFORM_DIR,
    state_path: Optional[Path] = None,
    now_epoch: Optional[float] = None,
) -> Dict[str, Any]:
    """Baca kondisi profil BIOS, mode PWM (Auto/Full), dan sisa waktu boost tanpa sudo."""
    target_state = state_path or MON_FAN_BOOST_STATE
    profile = _read_text(profile_path)
    raw_choices = _read_text(choices_path) or ""
    choices = [c for c in raw_choices.split() if c]

    pwm_path = find_pwm_enable_path(asus_dir=asus_dir)
    pwm_raw = _read_text(pwm_path) if pwm_path is not None else None
    pwm_mode = "full" if pwm_raw == "0" else ("auto" if pwm_raw == "2" else "unknown")

    fan_rpm: Optional[int] = None
    if pwm_path is not None:
        rpm_raw = _read_text(pwm_path.parent / "fan1_input")
        if rpm_raw and rpm_raw.isdigit():
            fan_rpm = int(rpm_raw)

    boost_rem_sec: Optional[int] = None
    now_ts = time.time() if now_epoch is None else float(now_epoch)
    if pwm_mode == "full":
        st = read_json_safe(target_state, default=None)
        if isinstance(st, dict) and isinstance(st.get("expires_at"), (int, float)):
            rem = int(round(float(st["expires_at"]) - now_ts))
            if rem > 0:
                boost_rem_sec = rem
    elif target_state.exists():
        # Auto sudah aktif kembali -> bersihkan file status boost lama
        try:
            target_state.unlink(missing_ok=True)
        except OSError:
            pass

    return {
        "profile": profile,
        "choices": choices,
        "pwm_path": str(pwm_path) if pwm_path else None,
        "pwm_raw": pwm_raw,
        "pwm_mode": pwm_mode,
        "fan_rpm": fan_rpm,
        "boost_rem_sec": boost_rem_sec,
    }


def parse_boost_duration(raw: Optional[str]) -> Tuple[int, bool]:
    """
    Parse durasi boost (default 1m, min 10s, maksimal keras 35m).
    Returns: (seconds, was_clamped_to_max)
    """
    if raw is None or not raw.strip():
        return DEFAULT_BOOST_SEC, False

    val = raw.strip().lower()
    m = re.fullmatch(r"(\d+)\s*(s|sec|detik|m|min|mnt|menit)?", val)
    if not m:
        raise ValueError(f"Format durasi tidak valid: '{raw}' (contoh: 1m, 10m, 30s, max 35m)")

    num = int(m.group(1))
    unit = m.group(2) or "m"
    secs = num if unit in ("s", "sec", "detik") else num * 60

    if secs <= 0:
        raise ValueError("Durasi boost harus lebih dari 0.")
    if secs < MIN_BOOST_SEC:
        secs = MIN_BOOST_SEC
    if secs > MAX_BOOST_SEC:
        return MAX_BOOST_SEC, True
    return secs, False


def _run_root_shell(script: str) -> Tuple[bool, str]:
    """Jalankan skrip pendek sebagai root (langsung bila euid==0, atau via sudo)."""
    if os.geteuid() == 0:
        argv = ["/bin/sh", "-c", script]
    else:
        if not shutil.which("sudo"):
            return False, "Perintah 'sudo' tidak ditemukan."
        argv = ["sudo", "/bin/sh", "-c", script]

    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode == 0:
            return True, (proc.stdout or "").strip()
        err = (proc.stderr or proc.stdout or "").strip() or f"exit code {proc.returncode}"
        return False, err
    except Exception as ex:
        return False, str(ex)


def _set_platform_profile(target: str) -> int:
    if not PLATFORM_PROFILE_PATH.exists():
        ansi.print_brief_error("Kontrol platform_profile tidak tersedia di kernel ini.")
        return 1

    raw_choices = _read_text(PLATFORM_CHOICES_PATH) or ""
    choices = raw_choices.split()
    if choices and target not in choices:
        ansi.print_brief_error(f"Profil '{target}' tidak didukung. Pilihan: {', '.join(choices)}")
        return 2

    q_path = shlex.quote(str(PLATFORM_PROFILE_PATH))
    q_val = shlex.quote(target)
    ok, msg = _run_root_shell(f"printf '%s\\n' {q_val} > {q_path}")
    if not ok:
        ansi.print_brief_error(f"Gagal mengubah profil kipas: {msg}")
        return 1

    ansi.print_success(f"Fan/Thermal profile → {target}")
    return 0


def _set_fan_auto(*, state_path: Optional[Path] = None) -> int:
    target_state = state_path or MON_FAN_BOOST_STATE
    pwm_path = find_pwm_enable_path()
    if pwm_path is None:
        ansi.print_brief_error("Kontrol pwm1_enable ASUS tidak ditemukan.")
        return 1

    q_pwm = shlex.quote(str(pwm_path))
    q_unit = shlex.quote(REVERT_UNIT)
    script = (
        f"systemctl stop {q_unit}.timer {q_unit}.service >/dev/null 2>&1 || true; "
        f"printf '2\\n' > {q_pwm}"
    )
    ok, msg = _run_root_shell(script)
    if not ok:
        ansi.print_brief_error(f"Gagal mengembalikan kipas ke Auto: {msg}")
        return 1

    try:
        target_state.unlink(missing_ok=True)
    except OSError:
        pass
    ansi.print_success("Fan PWM → Auto (2)")
    return 0


def _start_fan_boost(
    raw_dur: Optional[str],
    *,
    bypass_temp: bool = False,
    state_path: Optional[Path] = None,
) -> int:
    target_state = state_path or MON_FAN_BOOST_STATE
    try:
        secs, clamped = parse_boost_duration(raw_dur)
    except ValueError as ex:
        ansi.print_brief_error(str(ex))
        return 2

    pwm_path = find_pwm_enable_path()
    if pwm_path is None:
        ansi.print_brief_error("Kontrol pwm1_enable ASUS tidak ditemukan.")
        return 1

    if clamped:
        ansi.print_warn("Durasi melebihi batas aman bearing — dibatasi ke maksimal 35 menit (35m).")

    q_pwm = shlex.quote(str(pwm_path))
    q_unit = shlex.quote(REVERT_UNIT)
    q_state = shlex.quote(str(target_state))
    repo_root = Path(__file__).resolve().parents[5]
    q_root = shlex.quote(str(repo_root))
    q_py = shlex.quote(sys.executable or "/usr/bin/python3")
    cool_target_arg = 0.0 if bypass_temp else DEFAULT_COOL_TARGET_C
    watchdog_cmd = (
        f"/usr/bin/env PYTHONPATH={q_root} {q_py} -m system_logic.commands.ai.subcommands.mon.fan "
        f"--watchdog {q_pwm} {secs} {cool_target_arg:g} {q_state}"
    )

    if shutil.which("systemd-run"):
        timer_cmd = f"systemd-run --quiet --unit={q_unit} {watchdog_cmd}"
    else:
        timer_cmd = f"nohup {watchdog_cmd} >/dev/null 2>&1 &"

    script = (
        f"systemctl stop {q_unit}.timer {q_unit}.service >/dev/null 2>&1 || true; "
        f"printf '0\\n' > {q_pwm} && {timer_cmd}"
    )
    ok, msg = _run_root_shell(script)
    if not ok:
        ansi.print_brief_error(f"Gagal mengaktifkan Fan Boost: {msg}")
        return 1

    now_ts = time.time()
    expires_at = now_ts + secs
    ensure_dir(target_state.parent)
    atomic_write_json(target_state, {
        "active": True,
        "started_at": now_ts,
        "expires_at": expires_at,
        "duration_sec": secs,
        "cool_target_c": None if bypass_temp else DEFAULT_COOL_TARGET_C,
    })

    end_str = datetime.fromtimestamp(expires_at).strftime("%H:%M:%S")
    dur_lbl = f"{secs // 60}m" if secs % 60 == 0 else f"{secs}s"
    if bypass_temp:
        ansi.print_success(f"Fan Boost ON ({dur_lbl}, bypass suhu — auto-Auto jam {end_str})")
    else:
        ansi.print_success(f"Fan Boost ON ({dur_lbl}, auto-Auto jam {end_str} atau CPU ≤ {DEFAULT_COOL_TARGET_C:g}°C)")
    return 0


def _read_sysfs_cpu_temp(hwmon_root: Path = Path("/sys/class/hwmon")) -> Optional[float]:
    """Baca suhu CPU package langsung dari /sys/class/hwmon tanpa dependensi berat."""
    if not hwmon_root.exists():
        return None
    fallback: Optional[float] = None
    for hm in sorted(hwmon_root.glob("hwmon*")):
        name = (_read_text(hm / "name") or "").lower()
        is_cpu = any(k in name for k in ("coretemp", "k10temp", "zenpower"))
        is_acpi = "acpitz" in name
        if not (is_cpu or is_acpi):
            continue
        for tin in sorted(hm.glob("temp*_input")):
            raw = _read_text(tin)
            if not raw:
                continue
            try:
                val_c = float(raw) / 1000.0
            except ValueError:
                continue
            if not (0.0 < val_c < 130.0):
                continue
            lbl_path = tin.with_name(tin.name.replace("_input", "_label"))
            lbl = (_read_text(lbl_path) or "").lower()
            if is_cpu and ("package" in lbl or "tctl" in lbl or tin.name == "temp1_input"):
                return val_c
            if fallback is None:
                fallback = val_c
    return fallback


def run_boost_watchdog(
    pwm_path: Path,
    duration_sec: int,
    *,
    target_temp_c: Optional[float] = DEFAULT_COOL_TARGET_C,
    state_path: Optional[Path] = None,
    min_hold_sec: float = DEFAULT_COOL_MIN_HOLD_SEC,
    poll_interval_sec: float = 2.0,
    hwmon_root: Path = Path("/sys/class/hwmon"),
) -> int:
    """Awasi durasi boost & suhu CPU; matikan boost ke Auto (2) saat habis waktu atau <= target_temp_c."""
    stop_flag = False

    def _on_sig(_signum: int, _frame: Any) -> None:
        nonlocal stop_flag
        stop_flag = True

    try:
        signal.signal(signal.SIGTERM, _on_sig)
        signal.signal(signal.SIGINT, _on_sig)
    except ValueError:
        pass

    start_m = time.monotonic()
    deadline = start_m + max(1, int(duration_sec))
    cool_streak = 0
    enforce_temp = target_temp_c is not None and float(target_temp_c) > 0.0

    try:
        while not stop_flag:
            now_m = time.monotonic()
            if now_m >= deadline:
                break
            cur_pwm = _read_text(pwm_path)
            if cur_pwm is not None and cur_pwm != "0":
                break

            if enforce_temp and target_temp_c is not None and (now_m - start_m) >= min_hold_sec:
                cpu_c = _read_sysfs_cpu_temp(hwmon_root=hwmon_root)
                if cpu_c is not None and cpu_c <= float(target_temp_c):
                    cool_streak += 1
                    if cool_streak >= 2:
                        break
                else:
                    cool_streak = 0

            rem = max(0.0, deadline - time.monotonic())
            wait = min(poll_interval_sec, rem)
            end_sleep = time.monotonic() + wait
            while not stop_flag and time.monotonic() < end_sleep:
                time.sleep(min(0.5, max(0.05, end_sleep - time.monotonic())))
    finally:
        try:
            pwm_path.write_text("2\n", encoding="utf-8")
        except OSError:
            pass
        if state_path is not None:
            try:
                state_path.unlink(missing_ok=True)
            except OSError:
                pass
    return 0


def _print_fan_status() -> int:
    st = read_fan_control_state()
    prof = st.get("profile") or "N/A"
    pwm = "FULL SPEED (0)" if st.get("pwm_mode") == "full" else ("Auto (2)" if st.get("pwm_mode") == "auto" else "N/A")
    rpm = f"{st['fan_rpm']} RPM" if isinstance(st.get("fan_rpm"), int) else "N/A"
    rem = st.get("boost_rem_sec")
    extra = f" · sisa boost {rem // 60:02d}:{rem % 60:02d}" if isinstance(rem, int) and rem > 0 else ""
    print(f"Profile: {prof} | PWM: {pwm}{extra} | Fan: {rpm}")
    return 0


def _print_fan_help() -> None:
    ansi.print_info("AI MON Fan — Kontrol Cepat Kipas & Profil Thermal ASUS")
    print("  ai mon fan                      Cek status singkat (detail live ada di 'ai mon')")
    print("  ai mon fan quiet                Mode hening (BIOS quiet)")
    print("  ai mon fan balanced             Mode seimbang (BIOS balanced)")
    print("  ai mon fan performance          Mode kencang (BIOS performance)")
    print(f"  ai mon fan boost [DURASI] [--no-temp]")
    print(f"                                  Full Speed sementara (default 1m, max 35m, stop <= {DEFAULT_COOL_TARGET_C:g}°C)")
    print(f"  ai mon fan bypass [DURASI]      Full Speed abaikan batas suhu {DEFAULT_COOL_TARGET_C:g}°C (tetap max 35m)")
    print("  ai mon fan auto                 Kembalikan kipas ke Auto (2) sekarang")


def _parse_boost_args(args: List[str]) -> Tuple[Optional[str], bool]:
    dur_arg: Optional[str] = None
    bypass_temp = False
    bypass_tokens = {"--no-temp", "--bypass-temp", "--bypass", "--force", "-f", "no-temp", "bypass"}
    for raw in args:
        tok = (raw or "").strip()
        if not tok:
            continue
        low = tok.lower()
        if low in bypass_tokens:
            bypass_temp = True
        elif tok.startswith("-"):
            raise ValueError(f"Opsi tidak dikenal: '{tok}' (gunakan --no-temp / --bypass-temp)")
        elif dur_arg is None:
            dur_arg = tok
        else:
            raise ValueError(f"Argumen berlebih: '{tok}'")
    return dur_arg, bypass_temp


def handle_fan_command(argv: List[str]) -> int:
    """Tombol cepat untuk mengontrol profil BIOS & Fan Boost aman."""
    if not argv or argv[0].strip().lower() in ("status",):
        return _print_fan_status()

    action = argv[0].strip().lower()
    if action in ("help", "-h", "--help"):
        _print_fan_help()
        return 0

    if action in _PROFILE_ALIASES:
        return _set_platform_profile(_PROFILE_ALIASES[action])

    if action == "mode" and len(argv) >= 2:
        sub = argv[1].strip().lower()
        if sub in _PROFILE_ALIASES:
            return _set_platform_profile(_PROFILE_ALIASES[sub])
        ansi.print_brief_error(f"Profil tidak dikenal: '{argv[1]}'. Gunakan: quiet | balanced | performance")
        return 2

    if action in ("boost", "full", "max"):
        try:
            dur_arg, bypass_temp = _parse_boost_args(argv[1:])
        except ValueError as ex:
            ansi.print_brief_error(str(ex))
            return 2
        return _start_fan_boost(dur_arg, bypass_temp=bypass_temp)

    if action in ("bypass", "bypass-temp", "no-temp", "force"):
        try:
            dur_arg, _ = _parse_boost_args(argv[1:])
        except ValueError as ex:
            ansi.print_brief_error(str(ex))
            return 2
        return _start_fan_boost(dur_arg, bypass_temp=True)

    if action in ("auto", "normal", "stop", "off"):
        return _set_fan_auto()

    ansi.print_brief_error(f"Perintah fan tidak dikenal: '{argv[0]}'")
    _print_fan_help()
    return 2


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "--watchdog":
        raw_target = sys.argv[4].strip().lower()
        target_t: Optional[float] = None if raw_target in ("0", "none", "off") else float(raw_target)
        raise SystemExit(
            run_boost_watchdog(
                Path(sys.argv[2]),
                int(sys.argv[3]),
                target_temp_c=target_t,
                state_path=Path(sys.argv[5]) if len(sys.argv) >= 6 else None,
            )
        )

"""
MON Configuration Manager.
Menangani pemuatan konfigurasi dinamis (JSON) untuk Thresholds, UI Colors, dan Sentinel Rules.

Fitur:
- Auto-generate 'mon_config.json' jika belum ada.
- Fail-safe loading (kembali ke default jika JSON korup).
- Deep merge — nested keys dari user config tidak menimpa seluruh section default.
- Menyimpan parameter vital untuk OOM Killer (Sentinel).

CHANGELOG v6.0:
- UPDATE: Sentinel thresholds → 5-phase model (SLEEP/WATCH/WARN/SWAP_ACTIVE/DANGER)
- UPDATE: Logging frequency per phase (phase1_interval_sec, dst)
- UPDATE: phase3 trigger = ram_total_pct (RAM+zRAM gabungan)
- UPDATE: phase4 trigger = swap_file_pct (swap file saja, bukan aggregate)
- KEEP: deep merge, fail-safe, atomic write
"""

from __future__ import annotations

from typing import Any

from system_logic.core.paths import MON_CONFIG_PATH, SENTINEL_LOG_PATH, SENTINEL_LOG_ARCHIVE, MON_LOG_DIR
from system_logic.core.storage import atomic_write_json, ensure_dir, read_json_safe


# ==========================================================
# DEFAULT CONFIGURATION
# ==========================================================

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 6.0,

    "sentinel": {
        "enabled":          True,
        "interval_seconds": 1.0,
        "log_path":         str(SENTINEL_LOG_PATH),
        "archive_path":     str(SENTINEL_LOG_ARCHIVE),

        # --------------------------------------------------
        # 5-PHASE THRESHOLD MODEL
        # --------------------------------------------------
        # Phase 0 (SLEEP)       : semua di bawah threshold phase1
        # Phase 1 (WATCH)       : RAM >= phase1_ram_pct → mulai log
        # Phase 2 (WARN)        : RAM >= phase2_ram_pct → visual warning
        # Phase 3 (SWAP_ACTIVE) : RAM total (termasuk zRAM) >= phase3_ram_total_pct
        #                         → kernel autopilot swap, sentinel log intensif
        # Phase 4 (DANGER)      : swap file >= phase4_swap_file_pct → kill process
        # --------------------------------------------------
        "thresholds": {
            "phase1_watch": {
                "ram_pct":          75.0,   # % dari RAM fisik (psutil virtual_memory)
            },
            "phase2_warn": {
                "ram_pct":          80.0,   # % dari RAM fisik
            },
            "phase3_swap_active": {
                "ram_total_pct":    85.0,   # % dari RAM fisik + zRAM gabungan
            },
            "phase4_danger": {
                "swap_file_pct":    95.0,   # % dari swap FILE saja (bukan aggregate)
            },
        },

        # --------------------------------------------------
        # LOGGING FREQUENCY & ROTATION (mulai catat di Phase 2+)
        # --------------------------------------------------
        # 0 = log setiap tick (immediate)
        "logging": {
            "max_file_mb":         5.0,
            "phase2_interval_sec": 2.0,
            "phase3_interval_sec": 1.0,
            "phase4_interval_sec": 0.0,
        },

        # --------------------------------------------------
        # WHITELIST — tidak akan di-kill di Phase 4
        # --------------------------------------------------
        "whitelist": [
            "systemd", "init",
            "Xorg", "wayland", "kwin_wayland", "gnome-shell", "surfaceflinger",
            "dbus-daemon", "dbus-broker",
            "pipewire", "pulseaudio", "wireplumber",
            "NetworkManager", "wpa_supplicant",
            "sshd", "login", "bash", "fish", "zsh",
            "python", "python3", "ai-term",
            "code", "dockerd", "containerd",
        ],

        "kill_strategy": "largest_rss",
    },

    "ui": {
        "refresh_rate": 1.0,
        "show_disks":   True,
        "compact_mode": False,

        "limits": {
            "cpu_warn":  70,
            "cpu_crit":  90,
            "ram_warn":  80,
            "ram_crit":  90,
            "temp_warn": 70,
            "temp_crit": 85,
            "ping_warn": 50,
            "ping_crit": 150,
        },
    },

    "collectors": {
        "ping_target":                "google.com",
        "ping_interval":              2.0,
        "disk_history_window_months": 30,
    },

    "disk": {
        "use_serial_id":         True,
        "history_window_months": 30,
        "known_devices":         {},
    },

    "battery": {
        "history_default_days":  30,
    },
}


# ==========================================================
# DEEP MERGE HELPER
# ==========================================================

def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """
    Merge dua dict secara rekursif (deep merge).

    Untuk setiap key di override:
    - Jika value-nya dict DAN key yang sama juga dict di base
      → merge rekursif (tidak overwrite seluruh section)
    - Selain itu → override menang

    Contoh masalah shallow merge:
        base     = {"sentinel": {"whitelist": [...], "thresholds": {...}}}
        override = {"sentinel": {"enabled": true}}
        shallow  → {"sentinel": {"enabled": true}}  ← whitelist & thresholds HILANG!
        deep     → {"sentinel": {"enabled": true, "whitelist": [...], "thresholds": {...}}}
    """
    result = base.copy()
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = val
    return result


# ==========================================================
# DIRECTORIES
# ==========================================================

def _ensure_directories() -> None:
    """Pastikan semua direktori yang dibutuhkan ada."""
    ensure_dir(MON_CONFIG_PATH.parent)
    ensure_dir(MON_LOG_DIR)


# ==========================================================
# SAVE & LOAD
# ==========================================================

def save_config(data: dict[str, Any]) -> None:
    """Tulis konfigurasi ke file JSON secara atomic."""
    _ensure_directories()
    try:
        atomic_write_json(MON_CONFIG_PATH, data, indent=2)
    except Exception as e:
        print(f"[CONFIG] Gagal menyimpan config: {e}")


def load_config() -> dict[str, Any]:
    """
    Memuat konfigurasi dengan deep merge ke DEFAULT_CONFIG.

    Priority:
    1. File tidak ada         → buat baru dari DEFAULT_CONFIG
    2. File ada tapi corrupt  → return DEFAULT_CONFIG (fail-safe)
    3. File ada               → deep merge user_config ke DEFAULT_CONFIG
                                (user values menang, default mengisi yang kosong)
    """
    _ensure_directories()

    if not MON_CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG

    user_config = read_json_safe(MON_CONFIG_PATH, default=None)

    if user_config is None or not isinstance(user_config, dict):
        return DEFAULT_CONFIG

    return _deep_merge(DEFAULT_CONFIG, user_config)


# ==========================================================
# UTILITY
# ==========================================================

def get_nested(data: dict[str, Any], keys: list[Any], default: Any = None) -> Any:
    """
    Ambil value dari nested dict secara aman.

    Contoh:
        get_nested(cfg, ['sentinel', 'thresholds', 'phase1_watch'], {})
    """
    curr = data
    for k in keys:
        if isinstance(curr, dict) and k in curr:
            curr = curr[k]
        else:
            return default
    return curr


def register_known_disk(
    item_id: str,
    *,
    model: str = "",
    serial: str = "",
    dev_name: str = "",
) -> bool:
    """Simpan identitas disk (model + serial) ke mon_config.json bila ada perubahan."""
    if not item_id:
        return False
    cfg = load_config()
    disk_cfg = cfg.setdefault("disk", {})
    if not isinstance(disk_cfg, dict):
        disk_cfg = {}
        cfg["disk"] = disk_cfg
    known = disk_cfg.setdefault("known_devices", {})
    if not isinstance(known, dict):
        known = {}
        disk_cfg["known_devices"] = known

    entry: dict[str, str] = {}
    if model:
        entry["model"] = model
    if serial:
        entry["serial"] = serial
    if dev_name:
        entry["last_dev"] = dev_name

    if not entry:
        return False

    existing = known.get(item_id)
    if isinstance(existing, dict) and all(existing.get(k) == v for k, v in entry.items()):
        return False

    merged_entry = dict(existing) if isinstance(existing, dict) else {}
    merged_entry.update(entry)
    known[item_id] = merged_entry
    save_config(cfg)
    return True
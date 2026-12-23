"""
MON Configuration Manager.
Menangani pemuatan konfigurasi dinamis (JSON) untuk Thresholds, UI Colors, dan Sentinel Rules.

Fitur:
- Auto-generate 'mon_config.json' jika belum ada.
- Fail-safe loading (kembali ke default jika JSON korup).
- Deep merge — nested keys dari user config tidak menimpa seluruh section default.
- Menyimpan parameter vital untuk OOM Killer (Sentinel).

CHANGELOG v7.0:
- UPDATE: Sentinel 3-Tier anti-freeze priority (never_kill / disposable / priority_apps)
- UPDATE: Phase 3 & 4 pakai available RAM % + zRAM % + swapfile % (tahan freeze)
- UPDATE: Threshold selaras dengan swapfile kecil (2–3 GB) + confirm ticks & cooldown
"""

from __future__ import annotations

from typing import Any

from system_logic.core.paths import MON_CONFIG_PATH, SENTINEL_LOG_PATH, SENTINEL_LOG_ARCHIVE, MON_LOG_DIR
from system_logic.core.storage import atomic_write_json, ensure_dir, read_json_safe


# ==========================================================
# DEFAULT CONFIGURATION
# ==========================================================

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 7.0,

    "sentinel": {
        "enabled":          True,
        "interval_seconds": 1.0,
        "log_path":         str(SENTINEL_LOG_PATH),
        "archive_path":     str(SENTINEL_LOG_ARCHIVE),

        # --------------------------------------------------
        # 5-PHASE ANTI-FREEZE MODEL
        # --------------------------------------------------
        # Phase 0 (SLEEP)       : normal (tidak menulis log)
        # Phase 1 (WATCH)       : RAM >= phase1_ram_pct -> tampil di UI saja (tidak log)
        # Phase 2 (WARN)        : RAM >= phase2_ram_pct -> mulai log + warning kuning
        # Phase 3 (SWAP_ACTIVE) : available RAM <= 12% atau zRAM>=85% + swapfile>=25%
        # Phase 4 (DANGER)      : available RAM <= 7% atau swapfile>=60% -> kill bertingkat
        # --------------------------------------------------
        "thresholds": {
            "phase1_watch": {
                "ram_pct": 78.0,               # RAM fisik >= 78% (UI WATCH saja, tidak log)
            },
            "phase2_warn": {
                "ram_pct": 84.0,               # RAM fisik >= 84% -> mulai tulis log
            },
            "phase3_swap_active": {
                "ram_avail_pct": 12.0,         # available RAM <= 12% (~1.8 GB)
                "zram_pct":      85.0,         # atau zRAM >= 85% + swapfile >= 25%
                "swap_file_pct": 25.0,
            },
            "phase4_danger": {
                "ram_avail_pct":          6.0,   # Kondisi 1: Avail RAM <= 6% (~900 MB)
                "zram_pct":               92.0,  # Kondisi 2: zRAM hampir penuh (>= 92%)
                "swap_file_pct":          40.0,  # Kondisi 3 (bila swapfile ada): Swap SSD >= 40% (~800 MB)
                "zram_only_avail_pct":    5.5,   # Fallback bila tanpa swapfile: Avail <= 5.5% & zRAM >= 92%
                "critical_ram_avail_pct": 2.5,   # Darurat ekstrem: Avail <= 2.5% (tetap wajib zRAM >= 92%)
                "critical_swap_file_pct": 80.0,  # Darurat ekstrem: Swap SSD >= 80% (~1.6 GB pada 2 GB)
                "confirm_ticks":          3,     # 3 detik berturut-turut anti-spike (tab tidak gampang kena snap)
                "emergency_confirm_ticks": 2,    # 2 detik berturut-turut untuk kondisi darurat
                "min_victim_mb":          120.0, # abaikan proses kecil < 120 MB
                "post_kill_cooldown_sec": 3.0,   # beri napas 3s agar kernel reclaim setelah kill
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
        # TIER 0 (never_kill) & TIER 2 (priority_apps)
        # --------------------------------------------------
        # Tier 0: nyawa OS/compositor/shell — jangan pernah di-kill
        "never_kill": [
            "systemd", "init",
            "Xorg", "wayland", "kwin_wayland", "gnome-shell", "surfaceflinger",
            "dbus-daemon", "dbus-broker",
            "pipewire", "pulseaudio", "wireplumber",
            "NetworkManager", "wpa_supplicant",
            "sshd", "login", "bash", "fish", "zsh",
            "konsole", "gnome-terminal", "alacritty", "kitty", "wezterm", "tmux",
            "ai-term",
        ],

        # Tier 2: aplikasi kerja prioritas — ditunda selama Tier 1 (tab/app biasa) masih bisa dikorbankan;
        # hanya di-kill sebagai last resort bila laptop nyaris freeze total.
        "priority_apps": [
            "code", "dockerd", "containerd",
        ],

        "kill_strategy": "tiered_anti_freeze",
    },

    "ui": {
        "refresh_rate":  1.0,
        "show_disks":    True,
        "show_hdd_temp": True,
        "compact_mode":  False,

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
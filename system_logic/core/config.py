from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from system_logic.core.paths import APP_DIR, CONFIG_PATH
from system_logic.core.storage import atomic_write_json, ensure_dir, read_json_safe


DEFAULT_CONFIG: dict[str, Any] = {
    "backend_mode": "auto",  # "local" | "api" | "auto"
    "ollama": {
        "host": "http://localhost:11434",
        "active_model_ask": "llama3.1:8b",
        "active_model_cmd": "llama3.1:8b",
    },
    "api": {
        "provider": "gemini",
        "active_model": "gemini-2.5-flash",  # boleh juga "models/gemini-2.5-flash"
        "openai_api_key_env": "OPENAI_API_KEY",
        "gemini_api_key_env": "GEMINI_API_KEY",
    },
    "image": {
        "base_url": "",  # Separate 9Router endpoint; no text-provider fallback.
        "model": "",  # Empty selects from the router's image catalog interactively.
        "api_key_env": "NINEROUTER_KEY",
        "timeout_seconds": 300,
    },
    "memory": {
        "enabled": True,
        "max_chars": 900,
    },
    # Execution preferences (new in 1.5)
    "exec": {
        # "fish" is recommended for Silvia's environment. Supported: fish|bash|sh|/absolute/path
        "shell": "fish",
    },
    # UI preferences (new in 1.5)
    "ui": {
        "no_emoji": False,
    },
    "xray": {
        "provider": "gemini",
        "model": "gemini-2.5-flash",
        "timeout_seconds": 12,
        "socket_timeout_seconds": 0.6,
        "max_network_hosts": 1,
        "max_scan_ports": 12,
        "phone_default_region": "ID",
        "hibp_api_key_env": "HIBP_API_KEY",
        "numverify_api_key_env": "NUMVERIFY_API_KEY",
    },
}


def _deep_merge(dst: dict[str, Any], src: Mapping[str, Any]) -> dict[str, Any]:
    """Merge src into dst recursively, without overwriting existing scalars."""
    for k, v in src.items():
        if k not in dst:
            dst[k] = deepcopy(v)
            continue
        
        dst_val = dst.get(k)
        if isinstance(dst_val, dict) and isinstance(v, Mapping):
            _deep_merge(dst_val, v)
    return dst


def load_config() -> dict[str, Any]:
    """Load config with backward-compatible defaults merged in."""
    ensure_dir(APP_DIR)

    if not CONFIG_PATH.exists():
        # First run: create a fresh config atomically.
        atomic_write_json(CONFIG_PATH, DEFAULT_CONFIG)
        return deepcopy(DEFAULT_CONFIG)

    raw = read_json_safe(CONFIG_PATH, default={})
    cfg: dict[str, Any] = raw if isinstance(raw, dict) else {}

    merged = deepcopy(cfg)
    _deep_merge(merged, DEFAULT_CONFIG)
    return merged

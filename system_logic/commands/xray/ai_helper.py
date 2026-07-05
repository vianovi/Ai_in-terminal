from __future__ import annotations

import copy
import json
from typing import Any

from system_logic.backends.api_gemini import generate as gemini_generate
from system_logic.backends.api_gemini import validate_api_config
from system_logic.core.utils import normalize_model_id


XRAY_SYSTEM_PROMPTS: dict[str, str] = {
    "osint": (
        "You are a defensive cybersecurity OSINT analyst. Interpret public-data "
        "findings clearly and concisely. Highlight uncertainty, suspicious signals, "
        "and practical defensive meaning. Do not suggest harassment or abuse."
    ),
    "steg": (
        "You are a digital forensics analyst specializing in steganography. Explain "
        "what the static analysis suggests, what remains uncertain, and safe next "
        "steps for learning or CTF practice."
    ),
    "file": (
        "You are a static file forensics analyst. Interpret hashes, file structure, "
        "strings, and entropy. Never suggest executing suspicious files."
    ),
    "net": (
        "You are a defensive network analyst. Interpret conservative network "
        "inspection results and keep advice limited to owned or authorized systems."
    ),
}


def interpret_result(cfg: dict, result: dict[str, Any]) -> tuple[bool, str]:
    xray_cfg = cfg.get("xray", {}) if isinstance(cfg.get("xray"), dict) else {}
    provider = str(xray_cfg.get("provider") or "gemini").strip().lower()
    model = normalize_model_id(str(xray_cfg.get("model") or "gemini-2.5-flash"))

    if provider != "gemini":
        return False, f"provider XRAY belum didukung: {provider}"

    api_cfg = copy.deepcopy(cfg)
    api_cfg.setdefault("api", {})
    api_cfg["api"]["provider"] = "gemini"
    api_cfg["api"]["active_model"] = model

    ok, note, detail = validate_api_config(api_cfg)
    if not ok:
        return False, f"{note} {detail}".strip()

    module = str(result.get("module") or "").lower()
    system_prompt = XRAY_SYSTEM_PROMPTS.get(module, XRAY_SYSTEM_PROMPTS["file"])
    payload = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "Interpret this XRAY result for a terminal user. Keep it concise, "
                "defensive, and uncertainty-aware.\n\n" + payload
            ),
        },
    ]

    try:
        text = gemini_generate(api_cfg, messages, timeout=35, max_output_tokens=420)
        return True, text.strip()
    except Exception as ex:
        return False, str(ex)


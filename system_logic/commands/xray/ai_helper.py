from __future__ import annotations

import copy
import json
from typing import Any

from system_logic.backends.api_gemini import generate as gemini_generate
from system_logic.backends.api_gemini import validate_api_config
from system_logic.core.utils import normalize_model_id


XRAY_SYSTEM_PROMPTS: dict[str, str] = {
    "osint": (
        "Kamu adalah analis OSINT cybersecurity defensif. Interpretasikan temuan "
        "data publik dengan jelas dan ringkas. Soroti ketidakpastian, sinyal "
        "mencurigakan, dan makna defensif praktis. Jangan menyarankan pelecehan "
        "atau penyalahgunaan."
    ),
    "steg": (
        "Kamu adalah analis forensik digital yang fokus pada steganografi. Jelaskan "
        "apa yang disarankan analisis statis, bagian mana yang masih belum pasti, "
        "dan langkah aman berikutnya untuk belajar atau latihan CTF."
    ),
    "file": (
        "Kamu adalah analis forensik file statis. Interpretasikan hash, struktur "
        "file, strings, dan entropy. Jangan pernah menyarankan eksekusi file "
        "mencurigakan."
    ),
    "net": (
        "Kamu adalah analis jaringan defensif. Interpretasikan hasil inspeksi "
        "jaringan konservatif dan batasi saran hanya untuk sistem yang dimiliki "
        "atau diotorisasi."
    ),
}


def interpret_result(cfg: dict[str, Any], result: dict[str, Any]) -> tuple[bool, str]:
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
                "Interpretasikan hasil XRAY ini untuk pengguna terminal. Jawab "
                "secara ringkas, defensif, dan sadar ketidakpastian.\n\n" + payload
            ),
        },
    ]

    try:
        text = gemini_generate(api_cfg, messages, timeout=35, max_output_tokens=420)
        return True, text.strip()
    except Exception as ex:
        return False, str(ex)

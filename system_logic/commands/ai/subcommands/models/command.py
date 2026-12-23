from __future__ import annotations
from typing import Any
from system_logic.terminal.ansi import c_cyan, c_green, c_yellow, c_dim, c_reset, print_info
from system_logic.backends.local_ollama import list_models as ollama_list, ollama_host
from system_logic.backends.api_gemini import list_models as gemini_list

def handle(argv: list[str], cfg: dict[str, Any]) -> int:
    print(f"\n{c_cyan()}=== DAFTAR MODEL AI TERSEDIA ==={c_reset()}\n")
    
    # 1. LOCAL MODELS
    host = ollama_host(cfg)
    print(f"{c_green()}[LOCAL] Ollama ({host}){c_reset()}")
    try:
        locals_found = ollama_list(host)
        if locals_found:
            for m in sorted(locals_found):
                print(f"  • {c_yellow()}{m}{c_reset()}")
        else:
            print(f"  {c_dim()}Tidak ada model yang terunduh. (Gunakan: ollama pull <nama-model>){c_reset()}")
    except Exception as e:
        print(f"  {c_dim()}Gagal menghubungi Ollama lokal: {e}{c_reset()}")
        
    print()
    
    # 2. API MODELS (Gemini)
    print(f"{c_green()}[API] Gemini (Google){c_reset()}")
    try:
        api_found = gemini_list(cfg, timeout=8)
        if api_found:
            for model in api_found:
                name = model.get("name", "").replace("models/", "")
                # Hanya tampilkan model utama yang relevan untuk memperpendek list
                if "gemini" in name.lower() and "vision" not in name.lower():
                    print(f"  • {c_yellow()}{name}{c_reset()} {c_dim()}({model.get('displayName')}){c_reset()}")
        else:
            print(f"  {c_dim()}Gagal memuat daftar model API (Kunci API mungkin belum diset).{c_reset()}")
    except Exception as e:
        print(f"  {c_dim()}Gagal memuat daftar model API: {e}{c_reset()}")

    print()
    return 0

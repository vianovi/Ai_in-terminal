from __future__ import annotations

from typing import Any

def not_supported(*_a: Any, **_k: Any) -> Any:
    raise RuntimeError("Provider OpenAI belum didukung di versi ini (placeholder).")

"""Read-only checker for 9Router image-generation models.

Follows the Gemini secret convention: config stores only the environment
variable *name*. The value comes from os.environ, with a safe fallback to the
local ~/.config/ai-term/secrets.fish file used by this project. That file is
parsed as data, never executed. GET requests only; no uploads or prompts.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
import re
import shlex
from typing import Any
from urllib.parse import urlencode, urlsplit

from system_logic.core.config import load_config
from system_logic.core.utils import http_json

DEFAULT_KEY_ENV = "NINEROUTER_KEY"
DEFAULT_URL_ENV = "NINEROUTER_URL"
DEFAULT_BASE_URL = "http://localhost:20128"
GENERATION_ENDPOINT = "/v1/images/generations"
SECRETS_FILE = Path.home() / ".config" / "ai-term" / "secrets.fish"
_SET_VAR = re.compile(r"^\s*set\s+(?:-[A-Za-z]+\s+)*([A-Za-z_][A-Za-z0-9_]*)\s+(.*)$")


class ProbeConfigError(ValueError):
    """Raised when the router URL or credential configuration is unusable."""


@dataclass(frozen=True)
class ImageModel:
    id: str
    endpoint: str
    capabilities: frozenset[str]

    @property
    def can_text_to_image(self) -> bool:
        return "text2img" in self.capabilities

    @property
    def can_edit(self) -> bool:
        return "edit" in self.capabilities

    @property
    def can_multi_image(self) -> bool:
        return "multiImage" in self.capabilities

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "endpoint": self.endpoint,
            "capabilities": sorted(self.capabilities),
            "can_text_to_image": self.can_text_to_image,
            "can_edit": self.can_edit,
            "can_multi_image": self.can_multi_image,
        }


@dataclass(frozen=True)
class ProbeSettings:
    base_url: str
    api_key_env: str = DEFAULT_KEY_ENV
    api_key: str = field(default="", repr=False)
    timeout: float = 12.0

    @classmethod
    def from_config(cls, cfg: dict[str, Any] | None = None) -> "ProbeSettings":
        cfg = cfg if cfg is not None else load_config()
        raw = cfg.get("image", {})
        if not isinstance(raw, dict):
            raise ProbeConfigError("Konfigurasi image harus berupa objek JSON.")

        base = str(os.environ.get(DEFAULT_URL_ENV) or raw.get("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")
        try:
            parsed = urlsplit(base)
            _ = parsed.port
        except ValueError:
            raise ProbeConfigError("Base URL 9Router tidak valid.") from None
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment):
            raise ProbeConfigError("Base URL harus HTTP(S), tanpa kredensial, query, atau fragmen.")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ProbeConfigError("Gunakan HTTPS untuk 9Router jarak jauh; HTTP hanya untuk localhost.")

        key_env = str(raw.get("api_key_env") or DEFAULT_KEY_ENV)
        key = os.environ.get(key_env, "").strip()
        if not key:
            key = _read_secret_from_fish(SECRETS_FILE, key_env)
        return cls(base if base.endswith("/v1") else base + "/v1", key_env, key)


def _read_secret_from_fish(path: Path, name: str) -> str:
    """Read one exported variable from secrets.fish without executing the file."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        match = _SET_VAR.match(line)
        if not match or match.group(1) != name:
            continue
        try:
            parts = shlex.split(match.group(2), comments=True)
        except ValueError:
            return ""
        return parts[0].strip() if parts else ""
    return ""


class ImageModelProbe:
    """Discover and validate image models using read-only 9Router endpoints."""

    def __init__(self, settings: ProbeSettings | None = None):
        self.settings = settings or ProbeSettings.from_config()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = "Bearer " + self.settings.api_key
        return headers

    def _get(self, path: str) -> dict[str, Any]:
        return http_json("GET", self.settings.base_url + path, None,
                         timeout=self.settings.timeout, headers=self._headers())

    def discover(self) -> list[dict[str, Any]]:
        data = self._get("/models/image")
        models = data.get("data")
        if not isinstance(models, list):
            raise RuntimeError("Format katalog model image 9Router tidak dikenali.")
        return [m for m in models if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]]

    def validate(self, model_id: str) -> ImageModel:
        query = urlencode({"id": model_id, "kind": "image"})
        data = self._get("/models/info?" + query)
        if data.get("id") != model_id or data.get("kind") != "image":
            raise RuntimeError("Metadata model tidak cocok dengan permintaan.")
        endpoint = str(data.get("endpoint") or "")
        if endpoint.rstrip("/") != (self.settings.base_url + GENERATION_ENDPOINT).rstrip("/") and endpoint != GENERATION_ENDPOINT:
            raise RuntimeError(f"Endpoint model bukan {GENERATION_ENDPOINT}: {endpoint}")
        caps = data.get("capabilities") or []
        if not isinstance(caps, list):
            raise RuntimeError("Capabilities model bukan daftar.")
        return ImageModel(model_id, endpoint, frozenset(str(c) for c in caps))

    def inspect(self, model_id: str | None = None) -> list[ImageModel]:
        catalog = self.discover()
        if not catalog:
            return []
        targets = [model_id] if model_id else [str(m["id"]) for m in catalog]
        results: list[ImageModel] = []
        for target in targets:
            if target not in {str(m["id"]) for m in catalog}:
                raise RuntimeError(f"Model '{target}' tidak ada di katalog image 9Router.")
            results.append(self.validate(target))
        return results


def main() -> None:
    """Print validated image models, or explain why none are available."""
    probe = ImageModelProbe()
    try:
        models = probe.inspect()
    except Exception as exc:
        print(f"Gagal memeriksa model image 9Router: {exc}")
        return
    if not models:
        print(f"Tidak ada model image di {probe.settings.base_url}/models/image.")
        print("Aktifkan provider image di 9Router, lalu ulangi.")
        return
    for model in models:
        info = model.as_dict()
        caps = ", ".join(info["capabilities"]) or "-"
        print(f"{info['id']} | {info['endpoint']} | {caps}")


if __name__ == "__main__":
    main()

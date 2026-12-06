"""9Router image API: explicit attachments, capability checks, bounded inline results.

This backend never reads dotenv files, uses chat completions, or retries a paid POST.
The 9Router adapter accepts data-URL strings, not OpenAI's images-object schema.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from io import BytesIO
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import stat
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import warnings


MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_TOTAL_BYTES = 40 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
MAX_IMAGES = 8
MAX_PIXELS = 40_000_000
FORMATS = {"PNG": ("image/png", ".png"), "JPEG": ("image/jpeg", ".jpg"), "WEBP": ("image/webp", ".webp")}


class ImageError(ValueError):
    """Safe, user-facing error; no server body or credentials attached."""


@dataclass(frozen=True)
class ImageSettings:
    base_url: str
    model: str = ""
    api_key: str = field(default="", repr=False)
    timeout: float = 300

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> ImageSettings:
        raw = cfg.get("image", {})
        if not isinstance(raw, dict):
            raise ImageError("Konfigurasi image harus berupa objek JSON.")
        base = str(os.environ.get("NINEROUTER_URL") or raw.get("base_url") or "").strip().rstrip("/")
        if not base:
            raise ImageError("9Router belum diatur. Isi image.base_url di config atau export NINEROUTER_URL. Lihat toolkit image --help.")
        try:
            url = urlsplit(base)
            _ = url.port  # Validate malformed/out-of-range port numbers, too.
        except ValueError:
            raise ImageError("Base URL 9Router tidak valid.") from None
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
                or url.query or url.fragment or any(ord(c) < 33 for c in base)):
            raise ImageError("Base URL harus HTTP(S), tanpa kredensial, query, atau fragmen.")
        if url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ImageError("Gunakan HTTPS untuk 9Router jarak jauh; HTTP hanya diizinkan untuk localhost.")
        try:
            timeout = float(raw.get("timeout_seconds", 300))
        except (ValueError, TypeError):
            raise ImageError("image.timeout_seconds harus angka positif (maksimal 1800).") from None
        if not math.isfinite(timeout) or not 0 < timeout <= 1800:
            raise ImageError("image.timeout_seconds harus angka positif (maksimal 1800).")
        env_name = str(raw.get("api_key_env") or "NINEROUTER_KEY")
        key = os.environ.get(env_name, "")
        if any(ord(c) < 32 or ord(c) > 126 for c in key):
            raise ImageError("API key pada environment memiliki karakter tidak valid.")
        return cls(base if base.endswith("/v1") else base + "/v1", str(raw.get("model") or ""), key, timeout)


@dataclass(frozen=True)
class Attachment:
    path: Path
    width: int
    height: int
    data_url: str = field(repr=False)
    size: int


def _image_info(data: bytes) -> tuple[str, int, int]:
    try:
        from PIL import Image
    except ImportError:
        raise ImageError("Pillow belum terpasang; pasang dependency requirements-toolkit.txt terlebih dahulu.") from None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as img:
                fmt = img.format or ""
                width, height = img.size
                if fmt not in FORMATS or getattr(img, "n_frames", 1) != 1:
                    raise ImageError("Gunakan gambar statis PNG, JPG/JPEG, atau WebP (bukan animasi).")
                if width * height > MAX_PIXELS:
                    raise ImageError("Gambar melebihi batas 40 megapiksel.")
                img.verify()
            # verify() alone does not decode every format (notably JPEG).
            with Image.open(BytesIO(data)) as decoded:
                decoded.load()
        return fmt, width, height
    except ImageError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageError("Isi gambar rusak, terlalu besar, atau bukan gambar yang didukung.") from None


def load_attachments(paths: list[str]) -> list[Attachment]:
    if len(paths) > MAX_IMAGES:
        raise ImageError("Maksimal 8 gambar per permintaan.")
    result = []
    total = 0
    for value in paths:
        original = Path(value).expanduser()
        path = original.resolve()
        # Check both the supplied path and symlink target BEFORE opening any file.
        if any(part.lower() == ".env" or part.lower().startswith(".env.")
               for p in (original, path) for part in p.parts):
            raise ImageError("File .env tidak boleh dibaca atau dilampirkan.")
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise ImageError("Lampiran harus PNG, JPG/JPEG, atau WebP.")
        try:
            if not stat.S_ISREG(path.stat().st_mode):
                raise ImageError("Lampiran harus file gambar biasa, bukan folder/perangkat.")
            with path.open("rb") as source:
                data = source.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            raise ImageError("Gambar tidak ditemukan/tidak dapat dibaca; nama relatif dicari dari direktori aktif.") from None
        total += len(data)
        if len(data) > MAX_IMAGE_BYTES or total > MAX_TOTAL_BYTES:
            raise ImageError("Batas lampiran: 20 MiB per gambar, total 40 MiB.")
        fmt, width, height = _image_info(data)
        mime = FORMATS[fmt][0]
        result.append(Attachment(path, width, height, f"data:{mime};base64," + base64.b64encode(data).decode("ascii"), len(data)))
    return result


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        # Never forward Authorization or reference images to a redirected host.
        return None


class ImageClient:
    def __init__(self, settings: ImageSettings):
        self.settings = settings

    def _request(self, route: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = "Bearer " + self.settings.api_key
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.settings.base_url + route, headers=headers,
                          data=json.dumps(body).encode("utf-8") if body is not None else None)
        try:
            with build_opener(_NoRedirect()).open(request, timeout=self.settings.timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            hints = {401: "Periksa API key 9Router pada environment.", 403: "Akses model ditolak.",
                     404: "Periksa base URL, endpoint katalog gambar, dan versi 9Router.",
                     429: "Kuota/rate limit tercapai; tunggu sebelum mencoba kembali."}
            raise ImageError(f"9Router mengembalikan HTTP {code}. " + hints.get(code, "Permintaan tidak berhasil; periksa dashboard 9Router.") +
                             (" Tidak diulang otomatis untuk menghindari biaya ganda." if body is not None else "")) from None
        except (URLError, OSError, ValueError, HTTPException):
            raise ImageError("Koneksi 9Router gagal/timeout. Periksa server. Permintaan tidak diulang otomatis; jika sudah terkirim, proses mungkin masih berjalan di provider.") from None
        if len(data) > MAX_RESPONSE_BYTES:
            raise ImageError("Respons gambar melebihi batas 64 MiB.")
        try:
            result = json.loads(data)
        except (ValueError, UnicodeError):
            raise ImageError("Respons 9Router bukan JSON gambar; periksa endpoint dan versi server.") from None
        if not isinstance(result, dict) or "error" in result:
            raise ImageError("9Router tidak memberikan respons gambar yang valid. Periksa dashboard provider.")
        return result

    def models(self) -> list[dict[str, Any]]:
        data = self._request("/models/image").get("data")
        if not isinstance(data, list):
            raise ImageError("Format katalog model gambar 9Router tidak dikenali.")
        models = [m for m in data if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]]
        if not models:
            raise ImageError("Belum ada model gambar. Aktifkan provider gambar di 9Router terlebih dahulu.")
        return models

    def model_info(self, model: str) -> dict[str, Any]:
        info = self._request("/models/info?" + urlencode({"id": model, "kind": "image"}))
        if info.get("id") != model or info.get("kind") != "image" or info.get("endpoint") != "/v1/images/generations":
            raise ImageError("Metadata model tidak cocok dengan endpoint gambar 9Router yang didukung.")
        return info

    def generate(self, info: dict[str, Any], prompt: str, attachments: list[Attachment]) -> list[tuple[bytes, str]]:
        validate_capabilities(info, len(attachments))
        if not prompt.strip():
            raise ImageError("Prompt tidak boleh kosong.")
        body: dict[str, Any] = {"model": info["id"], "prompt": prompt, "response_format": "b64_json"}
        if attachments:
            if "multiImage" in info.get("capabilities", []):
                body["images"] = [item.data_url for item in attachments]
            else:
                body["image"] = attachments[0].data_url
        response = self._request("/images/generations", body)
        return decode_images(response)


def validate_capabilities(info: dict[str, Any], count: int) -> None:
    caps = info.get("capabilities") or []
    if not isinstance(caps, list):
        raise ImageError("Metadata kemampuan model tidak valid.")
    if not count and caps and "text2img" not in caps:
        raise ImageError("Model ini tidak menyatakan dukungan membuat gambar dari teks. Pilih model text2img atau tambahkan referensi.")
    if count and "edit" not in caps:
        raise ImageError("Model ini tidak menyatakan dukungan edit gambar. Pilih model berkemampuan edit; lampiran tidak dikirim.")
    if count > 1 and "multiImage" not in caps:
        raise ImageError("Model ini hanya mendukung satu referensi. Pilih model multiImage atau gunakan satu gambar.")


def decode_images(response: dict[str, Any]) -> list[tuple[bytes, str]]:
    items = response.get("data")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_IMAGES:
        raise ImageError("Respons tidak berisi gambar (atau melebihi 8 hasil).")
    results = []
    for item in items:
        if not isinstance(item, dict):
            raise ImageError("Format hasil gambar tidak valid.")
        encoded = item.get("b64_json") or item.get("url")
        if not isinstance(encoded, str):
            raise ImageError("Tidak ditemukan b64_json/data URL dalam hasil.")
        if encoded.startswith("data:image/"):
            header, sep, encoded = encoded.partition(",")
            if not sep or not header.endswith(";base64"):
                raise ImageError("Data URL gambar bukan base64.")
        elif ":" in encoded:
            raise ImageError("Provider hanya memberi URL hasil. Versi ini memerlukan b64_json/data URL; tidak ada unduhan URL otomatis. Permintaan sudah diproses, jangan langsung mengulang.")
        if len(encoded) > (MAX_IMAGE_BYTES + 2) // 3 * 4:
            raise ImageError("Hasil gambar melebihi batas 20 MiB per file.")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ImageError("Base64 hasil gambar tidak valid.") from None
        if len(data) > MAX_IMAGE_BYTES:
            raise ImageError("Hasil gambar melebihi batas 20 MiB per file.")
        fmt, _, _ = _image_info(data)
        results.append((data, FORMATS[fmt][1]))
    return results


def validate_output_name(name: str) -> str:
    if not name.strip() or name in {".", ".."} or name.startswith(".") or any(c in name for c in '/\\') or any(ord(c) < 32 for c in name):
        raise ImageError("Nama hasil harus nama file biasa, tanpa path atau awalan titik.")
    if len(name.encode("utf-8")) > 180:
        raise ImageError("Nama hasil terlalu panjang (maksimal 180 byte).")
    return name


def save_images(images: list[tuple[bytes, str]], folder: Path, name: str) -> list[Path]:
    """Exclusive creation preserves originals; report partial success if a disk write fails."""
    validate_output_name(name)
    folder.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for index, (data, suffix) in enumerate(images, 1):
        stem = name if len(images) == 1 else f"{name}-{index}"
        counter = 0
        while True:
            target = folder / (stem + (f"-{counter}" if counter else "") + suffix)
            try:
                stream = target.open("xb")
                break
            except FileExistsError:
                counter += 1
            except OSError:
                raise ImageError("Tidak dapat membuat file hasil. Hasil yang sudah tersimpan: " + (", ".join(map(str, saved)) or "belum ada")) from None
        try:
            with stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            target.unlink(missing_ok=True)  # only the incomplete file created by this call
            raise
        saved.append(target)
    return saved

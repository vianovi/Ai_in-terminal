from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


def http_json(
    method: str, 
    url: str, 
    payload: dict[str, Any] | None = None, 
    timeout: float = 60.0, 
    headers: dict[str, str] | None = None
) -> dict[str, Any]:
    """
    Melakukan HTTP request dan mengembalikan response JSON.

    Args:
        method (str): HTTP method (misal: "GET", "POST").
        url (str): Target URL.
        payload (dict[str, Any] | None): Payload JSON untuk request body.
        timeout (float): Waktu maksimal request dalam detik.
        headers (dict[str, str] | None): Header tambahan.

    Returns:
        dict[str, Any]: JSON response yang sudah di-parse.

    Raises:
        RuntimeError: Jika terjadi kegagalan jaringan atau HTTP error.
    """
    data = None
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url=url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw) if raw.strip() else {}
            if isinstance(parsed, dict):
                return parsed
            return {"data": parsed}
    except urllib.error.HTTPError as ex:
        body = ex.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {ex.code}: {body}") from ex
    except TimeoutError as ex:
        raise RuntimeError(f"Timeout saat menghubungi {url}") from ex
    except urllib.error.URLError as ex:
        raise RuntimeError(f"Koneksi gagal ke {url}: {ex.reason}") from ex
    except json.JSONDecodeError as ex:
        raise RuntimeError(f"Gagal memparsing JSON response dari {url}: {ex}") from ex
    except Exception as ex:
        raise RuntimeError(f"Terjadi kesalahan yang tidak terduga pada {url}: {ex}") from ex


def looks_like_conn_refused(err: Exception) -> bool:
    """
    Mengecek apakah exception berkaitan dengan connection refused.
    
    Args:
        err (Exception): Exception yang akan dicek.
        
    Returns:
        bool: True jika connection refused, False sebaliknya.
    """
    s = str(err).lower()
    return ("errno 111" in s) or ("connection refused" in s)


def normalize_model_id(model: str) -> str:
    """
    Menghapus prefix 'models/' dari string model ID.
    
    Args:
        model (str): String model ID mentah.
        
    Returns:
        str: Model ID yang sudah dinormalisasi.
    """
    m = (model or "").strip()
    return m[7:] if m.startswith("models/") else m

def translate_api_error(ex: Exception) -> str:
    msg = str(ex).lower()
    if "429" in msg or "quota" in msg or "exhausted" in msg:
        return "Limit kuota API tercapai"
    if "400" in msg or "api key not valid" in msg or "invalid_argument" in msg:
        return "Kunci API tidak valid"
    if "503" in msg or "unavailable" in msg or "overloaded" in msg:
        return "Server AI sedang penuh/sibuk"
    if "404" in msg or "not found" in msg:
        return "Model tidak ditemukan"
    if "timeout" in msg:
        return "Koneksi timeout"
    return "Gangguan koneksi/sistem"

from __future__ import annotations

import socket
import ssl
import urllib.parse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Any


def inspect_url(url: str, timeout: float = 10.0) -> dict[str, Any]:
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return {
            "status": "error",
            "message": "URL tidak valid. Format URL harus diawali http:// atau https://.",
        }

    parsed = urllib.parse.urlparse(url)
    hostname = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    res: dict[str, Any] = {
        "status": "ok",
        "url": url,
        "hostname": hostname,
        "port": port,
        "scheme": parsed.scheme,
        "http_code": None,
        "http_reason": None,
        "content_type": None,
        "content_length": None,
        "content_disposition": None,
        "final_url": None,
        "redirected": False,
        "ssl_info": None,
        "error": None,
    }

    # 1. Fetch HTTP response headers & track redirects
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ai-term-toolkit/1.0"},
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            res["http_code"] = resp.status
            res["http_reason"] = resp.reason
            res["final_url"] = resp.geturl()
            res["redirected"] = (res["final_url"] != url)

            headers = resp.headers
            res["content_type"] = headers.get("Content-Type", "Unknown")
            res["content_disposition"] = headers.get("Content-Disposition")
            cl = headers.get("Content-Length")
            res["content_length"] = int(cl) if cl and cl.isdigit() else None
    except urllib.error.HTTPError as ex:
        res["http_code"] = ex.code
        res["http_reason"] = ex.reason
        res["final_url"] = ex.url
        res["redirected"] = (ex.url != url)
        if hasattr(ex, "headers") and ex.headers:
            res["content_type"] = ex.headers.get("Content-Type", "Unknown")
            res["content_disposition"] = ex.headers.get("Content-Disposition")
            cl = ex.headers.get("Content-Length")
            res["content_length"] = int(cl) if cl and cl.isdigit() else None
    except urllib.error.URLError as ex:
        return {
            "status": "error",
            "message": f"Gagal terhubung ke host '{hostname}': {ex.reason}",
            "url": url,
        }
    except Exception as ex:
        return {
            "status": "error",
            "message": f"Terjadi kesalahan saat memeriksa URL: {ex}",
            "url": url,
        }

    # 2. SSL Inspection if HTTPS
    if parsed.scheme == "https" and hostname:
        ssl_data = _inspect_ssl(hostname, port, timeout=timeout)
        res["ssl_info"] = ssl_data

    return res


def _inspect_ssl(hostname: str, port: int, timeout: float = 5.0) -> dict[str, Any]:
    context = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = dict(ssock.getpeercert() or {})
                if not cert: return {"valid": False, "error": "No certificate returned."}
                cipher = ssock.cipher()
                version = ssock.version()

                subject = _dict_from_ssl_dn(cert.get("subject", ())) # type: ignore
                issuer = _dict_from_ssl_dn(cert.get("issuer", ())) # type: ignore
                not_before_str = str(cert.get("notBefore", ""))
                not_after_str = str(cert.get("notAfter", ""))

                days_remaining = None
                is_expired = False
                not_after_iso = None
                not_before_iso = None

                if not_after_str:
                    try:
                        # Format: 'May 26 23:59:59 2026 GMT'
                        dt_after = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
                        not_after_iso = dt_after.isoformat()
                        now = datetime.now(timezone.utc)
                        delta = dt_after - now
                        days_remaining = delta.days
                        if days_remaining < 0:
                            is_expired = True
                    except Exception:
                        pass

                if not_before_str:
                    try:
                        dt_before = datetime.strptime(not_before_str, "%b %d %H:%M:%S %Y GMT").replace(tzinfo=timezone.utc)
                        not_before_iso = dt_before.isoformat()
                    except Exception:
                        pass

                return {
                    "valid": True,
                    "version": version,
                    "cipher": cipher[0] if cipher else None,
                    "subject_cn": subject.get("commonName"),
                    "subject_org": subject.get("organizationName"),
                    "issuer_cn": issuer.get("commonName"),
                    "issuer_org": issuer.get("organizationName"),
                    "not_before": not_before_iso,
                    "not_after": not_after_iso,
                    "days_remaining": days_remaining,
                    "is_expired": is_expired,
                    "alt_names": [item[1] for item in cert.get("subjectAltName", ()) if item[0] == "DNS"],
                }
    except ssl.SSLError as ex:
        return {
            "valid": False,
            "error": f"SSL Error: {ex.reason if hasattr(ex, 'reason') else ex}",
        }
    except Exception as ex:
        return {
            "valid": False,
            "error": f"Gagal mendapatkan sertifikat SSL: {ex}",
        }


def _dict_from_ssl_dn(dn_tuple: tuple[Any, ...]) -> dict[str, str]:
    res = {}
    for rdn in dn_tuple:
        for k, v in rdn:
            res[k] = v
    return res

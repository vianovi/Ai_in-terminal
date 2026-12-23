from __future__ import annotations

import email.utils
import ipaddress
import os
import re
import shutil
import socket
import subprocess
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, quote
from urllib.request import Request, urlopen

from system_logic.core.utils import http_json


DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(?:\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$")


def run(subcommand: str, args: list[str], cfg: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    handlers = {
        "ip": _ip,
        "domain": _domain,
        "email": _email,
        "web": _web,
        "phone": _phone,
    }
    fn = handlers.get(subcommand)
    if fn is None:
        return _error("Subcommand OSINT tidak dikenal", f"Subcommand tidak dikenal: osint {subcommand}")
    return fn(args, cfg)


def _timeout(cfg: dict[str, Any]) -> int:
    try:
        return max(3, min(30, int(cfg.get("xray", {}).get("timeout_seconds", 12))))
    except Exception:
        return 12


def _error(title: str, message: str) -> dict[str, Any]:
    return {
        "status": "error",
        "title": title,
        "summary": message,
        "errors": [message],
        "findings": {},
    }


def _warn_result(title: str, summary: str, findings: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
    return {
        "status": "warn" if warnings else "ok",
        "title": title,
        "summary": summary,
        "findings": findings,
        "warnings": warnings,
    }


def _ip(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Alamat IP belum diisi", "Cara pakai: xray osint ip <address>")
    target = args[0].strip()
    warnings: list[str] = []

    try:
        ip = ipaddress.ip_address(target)
    except ValueError:
        return _error("Alamat IP tidak valid", f"Target bukan IP valid: {target}")

    findings: dict[str, Any] = {
        "address": str(ip),
        "version": ip.version,
        "is_private": ip.is_private,
        "is_global": ip.is_global,
        "is_loopback": ip.is_loopback,
        "is_multicast": ip.is_multicast,
    }

    if not ip.is_global:
        warnings.append("IP bukan global/public; geolocation publik mungkin tidak relevan.")
    else:
        fields = ",".join(
            [
                "status",
                "message",
                "country",
                "regionName",
                "city",
                "zip",
                "lat",
                "lon",
                "timezone",
                "isp",
                "org",
                "as",
                "asname",
                "query",
                "reverse",
                "proxy",
                "hosting",
                "mobile",
            ]
        )
        url = f"http://ip-api.com/json/{ip}?fields={fields}"
        try:
            data = http_json("GET", url, None, timeout=_timeout(cfg))
            if data.get("status") == "success":
                findings["public_geo"] = {
                    "country": data.get("country"),
                    "region": data.get("regionName"),
                    "city": data.get("city"),
                    "zip": data.get("zip"),
                    "timezone": data.get("timezone"),
                    "coordinates": {
                        "lat": data.get("lat"),
                        "lon": data.get("lon"),
                    },
                    "isp": data.get("isp"),
                    "org": data.get("org"),
                    "asn": data.get("as"),
                    "as_name": data.get("asname"),
                    "reverse": data.get("reverse"),
                    "proxy": data.get("proxy"),
                    "hosting": data.get("hosting"),
                    "mobile": data.get("mobile"),
                }
            else:
                warnings.append(str(data.get("message") or "ip-api.com tidak mengembalikan hasil sukses."))
        except Exception as ex:
            warnings.append(f"Lookup ip-api.com gagal: {ex}")

    return _warn_result(
        "OSINT IP",
        "Ringkasan IP publik selesai dengan data lokal dan lookup publik jika tersedia.",
        findings,
        warnings,
    )


def _domain(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Domain belum diisi", "Cara pakai: xray osint domain <domain>")
    domain = _normalize_domain(args[0])
    if not domain:
        return _error("Domain tidak valid", f"Domain tidak valid: {args[0]}")

    warnings: list[str] = []
    findings: dict[str, Any] = {"domain": domain}
    timeout = _timeout(cfg)

    try:
        infos = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
        ips = sorted({item[4][0] for item in infos})
        findings["addresses"] = ips
    except socket.gaierror as ex:
        warnings.append(f"DNS getaddrinfo gagal: {ex}")

    dns_records, dns_warnings = _dns_records(domain, timeout=timeout)
    if dns_records:
        findings["dns_records"] = dns_records
    warnings.extend(dns_warnings)

    whois_summary, whois_warning = _whois_summary(domain, timeout=timeout)
    if whois_summary:
        findings["whois"] = whois_summary
    if whois_warning:
        warnings.append(whois_warning)

    return _warn_result(
        "OSINT Domain",
        "Ringkasan domain memakai DNS lokal/publik dan WHOIS jika tersedia.",
        findings,
        warnings,
    )


def _email(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Email belum diisi", "Cara pakai: xray osint email <email>")
    raw = args[0].strip()
    parsed = email.utils.parseaddr(raw)[1]
    if not parsed or "@" not in parsed:
        return _error("Email tidak valid", f"Email tidak valid: {raw}")
    local, domain = parsed.rsplit("@", 1)
    normalized_domain = _normalize_domain(domain)
    if not local or not normalized_domain:
        return _error("Email tidak valid", f"Email tidak valid: {raw}")

    warnings: list[str] = []
    findings: dict[str, Any] = {
        "email": parsed,
        "domain": normalized_domain,
        "local_length": len(local),
    }

    mx_records, dns_warnings = _dns_records(normalized_domain, timeout=_timeout(cfg), wanted=("MX",))
    findings["mx_records"] = mx_records.get("MX", [])
    warnings.extend(dns_warnings)

    xray_cfg = cfg.get("xray", {}) if isinstance(cfg.get("xray"), dict) else {}
    env_name = str(xray_cfg.get("hibp_api_key_env") or "HIBP_API_KEY")
    api_key = (os.environ.get(env_name) or "").strip()
    if not api_key:
        warnings.append(f"HIBP breach lookup tidak dijalankan; env {env_name} belum tersedia.")
        findings["breach_lookup"] = {"status": "not_run", "reason": "missing_api_key"}
    else:
        ok, breach_data, warning = _hibp_lookup(parsed, api_key, timeout=_timeout(cfg))
        findings["breach_lookup"] = breach_data
        if warning:
            warnings.append(warning)
        if ok and breach_data.get("breaches_count", 0) > 0:
            warnings.append("Email muncul di hasil breach HIBP. Perlakukan sebagai data sensitif.")

    return _warn_result(
        "OSINT Email",
        "Ringkasan email selesai. Lookup breach hanya berjalan jika API key tersedia.",
        findings,
        warnings,
    )


def _web(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("URL belum diisi", "Cara pakai: xray osint web <url>")
    raw_url = args[0].strip()
    url = raw_url if "://" in raw_url else f"https://{raw_url}"
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return _error("URL tidak valid", f"URL tidak valid: {raw_url}")

    warnings: list[str] = []
    findings: dict[str, Any] = {
        "url": url,
        "host": parsed.hostname,
        "scheme": parsed.scheme,
    }

    try:
        status, final_url, headers = _fetch_headers(url, timeout=_timeout(cfg))
        header_map = {k.lower(): v for k, v in headers.items()}
        findings.update(
            {
                "status_code": status,
                "final_url": final_url,
                "server": header_map.get("server"),
                "content_type": header_map.get("content-type"),
                "powered_by": header_map.get("x-powered-by"),
                "security_headers": _security_headers(header_map),
                "technology_hints": _technology_hints(header_map),
            }
        )
    except Exception as ex:
        warnings.append(f"HTTP header lookup gagal: {ex}")

    return _warn_result(
        "OSINT Web",
        "Ringkasan web memakai request HTTP ringan untuk membaca header dan sinyal dasar.",
        findings,
        warnings,
    )


def _phone(args: list[str], cfg: dict[str, Any]) -> dict[str, Any]:
    if not args:
        return _error("Nomor telepon belum diisi", "Cara pakai: xray osint phone <number>")
    raw = args[0].strip()
    warnings: list[str] = []
    findings: dict[str, Any] = {"input": raw}

    try:
        import phonenumbers
        from phonenumbers import carrier, geocoder, timezone
    except Exception as ex:
        return _warn_result(
            "OSINT Nomor Telepon",
            "Parsing nomor telepon tidak bisa dijalankan karena dependency opsional hilang.",
            findings,
            [f"Dependensi phonenumbers tidak tersedia: {ex}"],
        )

    xray_cfg = cfg.get("xray", {}) if isinstance(cfg.get("xray"), dict) else {}
    default_region = str(xray_cfg.get("phone_default_region") or "ID").upper()
    try:
        parsed = phonenumbers.parse(raw, None if raw.startswith("+") else default_region)
    except Exception as ex:
        return _error("Nomor telepon tidak valid", f"Nomor tidak bisa diparse: {ex}")

    number_type = phonenumbers.number_type(parsed)
    type_name = _phone_type_name(phonenumbers, number_type)
    valid = phonenumbers.is_valid_number(parsed)
    possible = phonenumbers.is_possible_number(parsed)
    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)

    findings.update(
        {
            "e164": e164,
            "international": phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
            "country_code": parsed.country_code,
            "region": phonenumbers.region_code_for_number(parsed),
            "country_or_area": geocoder.description_for_number(parsed, "en"),
            "carrier": carrier.name_for_number(parsed, "en"),
            "timezones": list(timezone.time_zones_for_number(parsed)),
            "type": type_name,
            "valid": valid,
            "possible": possible,
        }
    )
    if not valid:
        warnings.append("Nomor tidak valid menurut libphonenumber.")

    return _warn_result(
        "OSINT Nomor Telepon",
        "Ringkasan nomor telepon memakai libphonenumber lokal; reputasi spam tidak dicek tanpa provider khusus.",
        findings,
        warnings,
    )


def _normalize_domain(value: str) -> str:
    candidate = value.strip().lower().rstrip(".")
    try:
        candidate = candidate.encode("idna").decode("ascii")
    except Exception:
        return ""
    if not DOMAIN_RE.match(candidate):
        return ""
    return candidate


def _dns_records(domain: str, *, timeout: int, wanted: tuple[str, ...] = ("A", "AAAA", "MX", "NS", "TXT")) -> tuple[dict[str, list[str]], list[str]]:
    warnings: list[str] = []
    records: dict[str, list[str]] = {}
    try:
        import dns.resolver
    except Exception as ex:
        return records, [f"Dependensi dnspython tidak tersedia; detail DNS dilewati: {ex}"]

    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    resolver.timeout = min(timeout, 5)
    for rtype in wanted:
        try:
            answers = resolver.resolve(domain, rtype, raise_on_no_answer=False)
            rows = [str(item).strip().strip('"') for item in answers if str(item).strip()]
            if rows:
                records[rtype] = rows[:20]
        except Exception as ex:
            warnings.append(f"DNS {rtype} lookup gagal/empty: {ex}")
    return records, warnings


def _whois_summary(domain: str, *, timeout: int) -> tuple[dict[str, Any], str | None]:
    if not shutil.which("whois"):
        return {}, "Program whois tidak tersedia; WHOIS dilewati."
    try:
        proc = subprocess.run(
            ["whois", domain],
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except Exception as ex:
        return {}, f"WHOIS gagal: {ex}"
    if proc.returncode != 0 and not proc.stdout.strip():
        return {}, (proc.stderr.strip() or f"WHOIS return code {proc.returncode}")

    summary: dict[str, Any] = {}
    wanted = {
        "registrar": ("registrar",),
        "creation_date": ("creation date", "created", "registered on"),
        "expiry_date": ("registry expiry date", "expiration date", "expires", "paid-till"),
        "updated_date": ("updated date",),
        "name_servers": ("name server", "nserver"),
    }
    name_servers: list[str] = []
    for line in proc.stdout.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        k = key.strip().lower()
        v = value.strip()
        if not v:
            continue
        for out_key, names in wanted.items():
            if any(k == name or k.endswith(name) for name in names):
                if out_key == "name_servers":
                    name_servers.append(v)
                elif out_key not in summary:
                    summary[out_key] = v
    if name_servers:
        summary["name_servers"] = sorted(set(name_servers))[:12]
    if not summary:
        summary["note"] = "Respons WHOIS diterima, tapi field umum tidak terdeteksi."
    return summary, None


def _hibp_lookup(email_address: str, api_key: str, *, timeout: int) -> tuple[bool, dict[str, Any], str | None]:
    safe_email = quote(email_address)
    url = f"https://haveibeenpwned.com/api/v3/breachedaccount/{safe_email}?truncateResponse=false"
    req = Request(
        url,
        method="GET",
        headers={
            "hibp-api-key": api_key,
            "user-agent": "ai-term-xray",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            import json

            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw.strip() else []
            if not isinstance(data, list):
                return False, {"status": "unexpected_response"}, "HIBP response tidak sesuai format."
            breaches = [
                {
                    "name": item.get("Name"),
                    "domain": item.get("Domain"),
                    "breach_date": item.get("BreachDate"),
                    "data_classes": item.get("DataClasses", [])[:12],
                }
                for item in data[:20]
                if isinstance(item, dict)
            ]
            return True, {"status": "ok", "breaches_count": len(data), "breaches": breaches}, None
    except HTTPError as ex:
        if ex.code == 404:
            return True, {"status": "ok", "breaches_count": 0, "breaches": []}, None
        return False, {"status": "failed", "http_code": ex.code}, f"HIBP lookup gagal: HTTP {ex.code}"
    except (URLError, TimeoutError, Exception) as ex:
        return False, {"status": "failed"}, f"HIBP lookup gagal: {ex}"


def _fetch_headers(url: str, *, timeout: int) -> tuple[int, str, dict[str, str]]:
    req = Request(url, method="HEAD", headers={"user-agent": "ai-term-xray"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.geturl(), dict(resp.headers.items())
    except HTTPError as ex:
        if ex.code in (405, 403):
            req = Request(url, method="GET", headers={"user-agent": "ai-term-xray", "range": "bytes=0-0"})
            with urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.geturl(), dict(resp.headers.items())
        return ex.code, url, dict(ex.headers.items())


def _security_headers(headers: dict[str, str]) -> dict[str, str]:
    wanted = [
        "strict-transport-security",
        "content-security-policy",
        "x-frame-options",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
    ]
    return {name: ("present" if headers.get(name) else "missing") for name in wanted}


def _technology_hints(headers: dict[str, str]) -> list[str]:
    hints: list[str] = []
    server = (headers.get("server") or "").lower()
    powered = (headers.get("x-powered-by") or "").lower()
    all_text = " ".join([server, powered])
    for needle, label in [
        ("cloudflare", "Cloudflare"),
        ("nginx", "nginx"),
        ("apache", "Apache"),
        ("express", "Express"),
        ("php", "PHP"),
        ("asp.net", "ASP.NET"),
        ("vercel", "Vercel"),
        ("netlify", "Netlify"),
    ]:
        if needle in all_text:
            hints.append(label)
    return sorted(set(hints))


def _phone_type_name(phonenumbers_module: Any, number_type: int) -> str:
    mapping = {
        phonenumbers_module.PhoneNumberType.FIXED_LINE: "fixed_line",
        phonenumbers_module.PhoneNumberType.MOBILE: "mobile",
        phonenumbers_module.PhoneNumberType.FIXED_LINE_OR_MOBILE: "fixed_line_or_mobile",
        phonenumbers_module.PhoneNumberType.TOLL_FREE: "toll_free",
        phonenumbers_module.PhoneNumberType.PREMIUM_RATE: "premium_rate",
        phonenumbers_module.PhoneNumberType.VOIP: "voip",
        phonenumbers_module.PhoneNumberType.UNKNOWN: "unknown",
    }
    return mapping.get(number_type, "other")

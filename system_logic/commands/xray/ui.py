from __future__ import annotations

import json
from typing import Any

from system_logic.terminal.ansi import (
    c_bold,
    c_cyan,
    c_dim,
    c_green,
    c_red,
    c_reset,
    c_yellow,
    hr,
    print_brief_error,
    print_info,
    print_success,
    print_warn,
    tag,
    term_size,
    wrap,
)


MODULE_HELP: dict[str, list[tuple[str, str]]] = {
    "osint": [
        ("ip <address>", "Geolokasi IP publik dan petunjuk ASN"),
        ("domain <domain>", "Ringkasan DNS dan WHOIS domain publik"),
        ("email <email>", "Metadata email aman dan kesiapan cek breach"),
        ("web <url>", "Header HTTP dan petunjuk keamanan web dasar"),
        ("phone <number>", "Format nomor, negara, dan metadata operator"),
    ],
    "steg": [
        ("detect <file>", "Petunjuk steganografi ringan berbasis LSB/statistik"),
        ("extract <file>", "Coba ekstraksi teks LSB secara aman"),
        ("embed <file> <message>", "Tulis image baru dengan pesan tersembunyi"),
        ("meta <file>", "Inspeksi metadata image dan EXIF"),
    ],
    "file": [
        ("analyze <file>", "Analisis statis tipe, ukuran, hash, entropy, strings"),
        ("hash <file>", "Buat hash MD5, SHA1, dan SHA256"),
        ("strings <file>", "Ekstrak string terbaca dari bytes file"),
        ("entropy <file>", "Hitung Shannon entropy"),
    ],
    "net": [
        ("lookup <domain/ip>", "Ringkasan DNS dan reverse lookup"),
        ("trace <host>", "Traceroute konservatif jika tersedia"),
        ("scan <host>", "Scan socket konservatif pada port umum"),
        ("arp", "Baca tabel ARP/neighbour lokal"),
        ("monitor", "Snapshot counter interface lokal"),
    ],
}

FIELD_LABELS = {
    "address": "alamat",
    "addresses": "alamat",
    "args": "argumen",
    "assessment": "penilaian",
    "bytes_analyzed": "bytes dianalisis",
    "bytes_recv": "bytes diterima",
    "bytes_sent": "bytes dikirim",
    "country": "negara",
    "country_code": "kode negara",
    "country_or_area": "negara/area",
    "creation_date": "tanggal dibuat",
    "dns_records": "record DNS",
    "elapsed_seconds": "durasi detik",
    "errors": "error",
    "expiry_date": "tanggal kedaluwarsa",
    "extension": "ekstensi",
    "extension_guess": "tebakan ekstensi",
    "file": "file",
    "final_url": "URL akhir",
    "findings": "temuan",
    "format": "format",
    "height": "tinggi",
    "host": "host",
    "input": "input",
    "international": "format internasional",
    "is_global": "IP global",
    "is_loopback": "loopback",
    "is_multicast": "multicast",
    "is_private": "IP privat",
    "latency_ms": "latency ms",
    "limit": "batas",
    "magic_bytes_guess": "tebakan magic bytes",
    "message_found": "pesan ditemukan",
    "message_length": "panjang pesan",
    "message_preview": "preview pesan",
    "min_length": "panjang minimum",
    "name": "nama",
    "name_servers": "name server",
    "open_count": "jumlah terbuka",
    "optional_tools": "tool opsional",
    "packets_recv": "paket diterima",
    "packets_sent": "paket dikirim",
    "path": "path",
    "pil_info": "info PIL",
    "port": "port",
    "ports_checked": "port dicek",
    "public_geo": "geolokasi publik",
    "recommendations": "catatan",
    "region": "region",
    "registrar": "registrar",
    "resolved_address": "alamat hasil resolusi",
    "results": "hasil",
    "returned_count": "jumlah dikembalikan",
    "reverse": "reverse lookup",
    "scheme": "scheme",
    "security_headers": "security header",
    "service_hint": "petunjuk service",
    "size_bytes": "ukuran bytes",
    "source": "sumber",
    "status_code": "kode status",
    "state": "status port",
    "strings_sample": "contoh strings",
    "target": "target",
    "technology_hints": "petunjuk teknologi",
    "timezones": "zona waktu",
    "type": "tipe",
    "updated_date": "tanggal update",
    "valid": "valid",
    "version": "versi",
    "warnings": "peringatan",
    "width": "lebar",
}


def print_help() -> None:
    cols, _ = term_size()
    w = min(cols, 110)
    lines = [
        f"{tag('SILI', c_cyan())} {tag('XRAY', c_yellow())} {c_dim()}alat investigasi digital terminal{c_reset()}",
        "",
        wrap("Cara pakai:", width=w),
        "  xray [module] [subcommand] [target] [--options]",
        "",
        wrap("Flag global:", width=w),
        "  --help, -h              Tampilkan bantuan",
        "  --pretty                Tampilkan output terminal yang lebih rapi",
        "  --export [path]         Ekspor hasil sebagai .html, .json, atau .txt",
        "  --export-format html|json|txt  Format saat path export tidak punya ekstensi",
        "  --ai                    Interpretasi hasil dengan model API yang dikonfigurasi",
        "",
        wrap("Modul:", width=w),
    ]
    for name, commands in MODULE_HELP.items():
        lines.append(f"  {name:<8} {commands[0][1]}")
    lines.extend(
        [
            "",
            wrap("Contoh:", width=w),
            "  xray osint ip 8.8.8.8",
            "  xray osint web https://example.com --pretty",
            "  xray file hash sample.bin --export",
            "  xray file hash sample.bin --export report.txt",
            "  xray steg meta image.png",
            "  xray net scan 127.0.0.1",
            "",
            wrap("Keamanan:", width=w),
            "  Gunakan XRAY hanya untuk belajar, latihan CTF, file lokal, dan target yang kamu miliki/diizinkan.",
        ]
    )
    print("\n".join(lines))


def print_module_help(module: str) -> None:
    commands = MODULE_HELP.get(module)
    if not commands:
        unknown_module(module)
        return

    print_info(f"Cara pakai: xray {module} <subcommand> [target] [--options]")
    print("")
    for usage, desc in commands:
        print(f"  {usage:<28} {desc}")


def unknown_module(module: str) -> None:
    print_brief_error(f"XRAY module tidak dikenal: {module}")
    print_info("Module tersedia: osint, steg, file, net")


def unknown_subcommand(module: str, subcommand: str) -> None:
    print_brief_error(f"Subcommand XRAY tidak dikenal: {module} {subcommand}")
    print_module_help(module)


def print_result(result: dict[str, Any], *, pretty: bool = False) -> None:
    cols, _ = term_size()
    width = min(cols, 120)
    module = str(result.get("module") or "xray").upper()
    subcommand = str(result.get("subcommand") or "")
    status = str(result.get("status") or "ok").upper()
    title = str(result.get("title") or f"{module} {subcommand}".strip())
    summary = str(result.get("summary") or "").strip()

    status_color = c_green() if status == "OK" else c_yellow() if status == "WARN" else c_red()
    print(f"{tag('SILI', c_cyan())} {tag('XRAY', c_yellow())} {c_dim()}•{c_reset()} {module} {subcommand}")
    if pretty:
        print(f"{c_dim()}{hr(width=min(cols, 72))}{c_reset()}")
    print(f"{c_bold()}{title}{c_reset()} {status_color}[{status}]{c_reset()}")
    if summary:
        print(wrap(summary, width=width))

    findings = result.get("findings")
    if isinstance(findings, dict) and findings:
        print("")
        print(f"{c_bold()}Temuan{c_reset()}")
        for key, value in findings.items():
            _print_value(key, value, width=width)

    warnings = result.get("warnings")
    if isinstance(warnings, list) and warnings:
        print("")
        print(f"{c_bold()}Peringatan{c_reset()}")
        for item in warnings:
            print(wrap(f"- {item}", width=width))

    errors = result.get("errors")
    if isinstance(errors, list) and errors:
        print("")
        print(f"{c_bold()}Error{c_reset()}")
        for item in errors:
            print(wrap(f"- {item}", width=width))

    recommendations = result.get("recommendations")
    if isinstance(recommendations, list) and recommendations:
        print("")
        print(f"{c_bold()}Catatan{c_reset()}")
        for item in recommendations:
            print(wrap(f"- {item}", width=width))


def _print_value(key: str, value: Any, *, width: int, indent: int = 2) -> None:
    pad = " " * indent
    label = FIELD_LABELS.get(str(key), str(key).replace("_", " "))
    if isinstance(value, dict):
        print(f"{pad}{c_dim()}{label}:{c_reset()}")
        for child_key, child_value in value.items():
            _print_value(str(child_key), child_value, width=width, indent=indent + 2)
        return
    if isinstance(value, list):
        print(f"{pad}{c_dim()}{label}:{c_reset()}")
        if not value:
            print(f"{pad}  - (none)")
            return
        for item in value:
            if isinstance(item, dict):
                print(f"{pad}  -")
                for child_key, child_value in item.items():
                    _print_value(str(child_key), child_value, width=width, indent=indent + 4)
            else:
                print(wrap(f"{pad}  - {item}", width=width))
        return
    display_value = "-" if value is None else value
    print(wrap(f"{pad}{c_dim()}{label:<18}{c_reset()} : {display_value}", width=width))


def result_to_text(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"XRAY {str(result.get('module') or '').upper()} {result.get('subcommand') or ''}".strip())
    lines.append("=" * max(10, len(lines[0])))
    lines.append(f"Status: {result.get('status') or 'ok'}")
    if result.get("target") is not None:
        lines.append(f"Target: {result.get('target')}")
    if result.get("generated_at"):
        lines.append(f"Dibuat: {result.get('generated_at')}")
    if result.get("summary"):
        lines.extend(["", "Ringkasan", str(result.get("summary"))])
    if isinstance(result.get("findings"), dict):
        lines.extend(["", "Temuan"])
        _append_text_value(lines, result["findings"], indent=0)
    if isinstance(result.get("warnings"), list) and result["warnings"]:
        lines.extend(["", "Peringatan"])
        for item in result["warnings"]:
            lines.append(f"- {item}")
    if isinstance(result.get("errors"), list) and result["errors"]:
        lines.extend(["", "Error"])
        for item in result["errors"]:
            lines.append(f"- {item}")
    if isinstance(result.get("recommendations"), list) and result["recommendations"]:
        lines.extend(["", "Catatan"])
        for item in result["recommendations"]:
            lines.append(f"- {item}")
    return "\n".join(lines).rstrip() + "\n"


def _append_text_value(lines: list[str], value: Any, *, indent: int) -> None:
    pad = " " * indent
    if isinstance(value, dict):
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                lines.append(f"{pad}{key}:")
                _append_text_value(lines, child, indent=indent + 2)
            else:
                lines.append(f"{pad}{key}: {child}")
        return
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                lines.append(f"{pad}- {json.dumps(item, ensure_ascii=False, sort_keys=True)}")
            else:
                lines.append(f"{pad}- {item}")
        return
    lines.append(f"{pad}{value}")


def print_export_success(path: str) -> None:
    print_success(f"Hasil XRAY berhasil diexport: {path}")


def print_ai_analysis(text: str) -> None:
    print("")
    print(f"{c_bold()}Interpretasi AI{c_reset()}")
    print(wrap((text or "").strip(), width=min(term_size()[0], 120)))


def print_ai_warning(text: str) -> None:
    print_warn(f"Interpretasi AI dilewati: {text}")

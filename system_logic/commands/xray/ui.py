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
        ("ip <address>", "Public IP geolocation and ASN hints"),
        ("domain <domain>", "DNS and WHOIS-style public domain summary"),
        ("email <email>", "Breach-check readiness and safe email metadata"),
        ("web <url>", "HTTP headers and basic web security hints"),
        ("phone <number>", "Phone format, country, and carrier metadata"),
    ],
    "steg": [
        ("detect <file>", "Light LSB/statistical steganography hints"),
        ("extract <file>", "Try safe LSB text extraction"),
        ("embed <file> <message>", "Write a new image with an embedded message"),
        ("meta <file>", "Image metadata and EXIF inspection"),
    ],
    "file": [
        ("analyze <file>", "Static file type, size, hashes, entropy, strings"),
        ("hash <file>", "Generate MD5, SHA1, and SHA256"),
        ("strings <file>", "Extract readable strings from bytes"),
        ("entropy <file>", "Calculate Shannon entropy"),
    ],
    "net": [
        ("lookup <domain/ip>", "DNS and reverse lookup summary"),
        ("trace <host>", "Conservative traceroute wrapper if available"),
        ("scan <host>", "Conservative common-port socket scan"),
        ("arp", "Read local ARP/neighbour table"),
        ("monitor", "Local interface counters snapshot"),
    ],
}


def print_help() -> None:
    cols, _ = term_size()
    w = min(cols, 110)
    lines = [
        f"{tag('SILI', c_cyan())} {tag('XRAY', c_yellow())} {c_dim()}digital investigation toolkit{c_reset()}",
        "",
        wrap("Usage:", width=w),
        "  xray [module] [subcommand] [target] [--options]",
        "",
        wrap("Global flags:", width=w),
        "  --help, -h              Show help",
        "  --pretty                Render a slightly richer terminal view",
        "  --export [path]         Export result as .json or .txt",
        "  --export-format json|txt  Format to use when export path has no extension",
        "  --ai                    Interpret result with configured API model",
        "",
        wrap("Modules:", width=w),
    ]
    for name, commands in MODULE_HELP.items():
        lines.append(f"  {name:<8} {commands[0][1]}")
    lines.extend(
        [
            "",
            wrap("Examples:", width=w),
            "  xray osint ip 8.8.8.8",
            "  xray osint web https://example.com --pretty",
            "  xray file hash sample.bin --export",
            "  xray file hash sample.bin --export report.txt",
            "  xray steg meta image.png",
            "  xray net scan 127.0.0.1",
            "",
            wrap("Safety:", width=w),
            "  Use XRAY only for learning, CTF practice, local files, and authorized targets.",
        ]
    )
    print("\n".join(lines))


def print_module_help(module: str) -> None:
    commands = MODULE_HELP.get(module)
    if not commands:
        unknown_module(module)
        return

    print_info(f"Usage: xray {module} <subcommand> [target] [--options]")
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
        print(f"{c_bold()}Findings{c_reset()}")
        for key, value in findings.items():
            _print_value(key, value, width=width)

    warnings = result.get("warnings")
    if isinstance(warnings, list) and warnings:
        print("")
        print(f"{c_bold()}Warnings{c_reset()}")
        for item in warnings:
            print(wrap(f"- {item}", width=width))

    errors = result.get("errors")
    if isinstance(errors, list) and errors:
        print("")
        print(f"{c_bold()}Errors{c_reset()}")
        for item in errors:
            print(wrap(f"- {item}", width=width))

    recommendations = result.get("recommendations")
    if isinstance(recommendations, list) and recommendations:
        print("")
        print(f"{c_bold()}Notes{c_reset()}")
        for item in recommendations:
            print(wrap(f"- {item}", width=width))


def _print_value(key: str, value: Any, *, width: int, indent: int = 2) -> None:
    pad = " " * indent
    label = str(key).replace("_", " ")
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
                print(f"{pad}  - {json.dumps(item, ensure_ascii=False, sort_keys=True)}")
            else:
                print(wrap(f"{pad}  - {item}", width=width))
        return
    print(wrap(f"{pad}{c_dim()}{label:<18}{c_reset()} : {value}", width=width))


def result_to_text(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"XRAY {str(result.get('module') or '').upper()} {result.get('subcommand') or ''}".strip())
    lines.append("=" * max(10, len(lines[0])))
    lines.append(f"Status: {result.get('status') or 'ok'}")
    if result.get("target") is not None:
        lines.append(f"Target: {result.get('target')}")
    if result.get("generated_at"):
        lines.append(f"Generated: {result.get('generated_at')}")
    if result.get("summary"):
        lines.extend(["", "Summary", str(result.get("summary"))])
    if isinstance(result.get("findings"), dict):
        lines.extend(["", "Findings"])
        _append_text_value(lines, result["findings"], indent=0)
    if isinstance(result.get("warnings"), list) and result["warnings"]:
        lines.extend(["", "Warnings"])
        for item in result["warnings"]:
            lines.append(f"- {item}")
    if isinstance(result.get("errors"), list) and result["errors"]:
        lines.extend(["", "Errors"])
        for item in result["errors"]:
            lines.append(f"- {item}")
    if isinstance(result.get("recommendations"), list) and result["recommendations"]:
        lines.extend(["", "Notes"])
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
    print_success(f"XRAY result exported: {path}")


def print_ai_analysis(text: str) -> None:
    print("")
    print(f"{c_bold()}AI interpretation{c_reset()}")
    print(wrap((text or "").strip(), width=min(term_size()[0], 120)))


def print_ai_warning(text: str) -> None:
    print_warn(f"AI interpretation skipped: {text}")


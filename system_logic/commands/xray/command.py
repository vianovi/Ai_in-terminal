from __future__ import annotations

import importlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from system_logic.commands.xray import ui
from system_logic.core.paths import XRAY_EXPORT_DIR
from system_logic.core.storage import atomic_write_json, atomic_write_text
from system_logic.terminal.ansi import print_brief_error


MODULES = {
    "osint": "system_logic.commands.xray.modules.osint",
    "steg": "system_logic.commands.xray.modules.steg",
    "file": "system_logic.commands.xray.modules.file_forensics",
    "net": "system_logic.commands.xray.modules.net",
}


@dataclass
class XrayOptions:
    pretty: bool = False
    ai: bool = False
    export_requested: bool = False
    export_path: str | None = None
    export_format: str | None = None
    help_requested: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "pretty": self.pretty,
            "ai": self.ai,
            "export_requested": self.export_requested,
            "export_path": self.export_path,
            "export_format": self.export_format,
            "help_requested": self.help_requested,
        }


def handle(argv: list[str], cfg: dict[str, Any]) -> int:
    args, opts, parse_error = _parse_global_options(argv or [])
    if parse_error:
        print_brief_error(parse_error)
        ui.print_help()
        return 2

    if opts.help_requested and not args:
        ui.print_help()
        return 0

    if not args:
        ui.print_help()
        return 0

    module = (args[0] or "").strip().lower()
    rest = args[1:]

    if module in ("help", "-h", "--help"):
        ui.print_help()
        return 0

    if module not in MODULES:
        ui.unknown_module(module)
        return 2

    if opts.help_requested or not rest or rest[0] in ("help", "-h", "--help"):
        ui.print_module_help(module)
        return 0

    subcommand = (rest[0] or "").strip().lower()
    sub_args = rest[1:]

    try:
        mod = importlib.import_module(MODULES[module])
    except Exception as ex:
        print_brief_error(f"XRAY module gagal dimuat: {module}: {ex}")
        return 2

    runner = getattr(mod, "run", None)
    if not callable(runner):
        print_brief_error(f"XRAY module belum punya runner: {module}")
        return 2

    try:
        result = runner(subcommand, sub_args, cfg, opts.as_dict())
    except KeyboardInterrupt:
        print_brief_error("Dibatalkan")
        return 130
    except Exception as ex:
        print_brief_error(f"XRAY gagal menjalankan {module} {subcommand}: {ex}")
        return 2

    if not isinstance(result, dict):
        print_brief_error("XRAY module mengembalikan format hasil yang tidak valid.")
        return 2

    result = _normalize_result(result, module=module, subcommand=subcommand, args=sub_args)
    ui.print_result(result, pretty=opts.pretty)

    if opts.ai:
        from system_logic.commands.xray.ai_helper import interpret_result

        ok, message = interpret_result(cfg, result)
        result["ai_interpretation"] = {
            "status": "ok" if ok else "skipped",
            "text": message,
        }
        if ok:
            ui.print_ai_analysis(message)
        else:
            ui.print_ai_warning(message)

    if opts.export_requested:
        try:
            path = _export_result(result, opts)
        except Exception as ex:
            print_brief_error(f"Gagal export hasil XRAY: {ex}")
            return 2
        ui.print_export_success(str(path))

    return 0 if result.get("status") in ("ok", "warn") else 2


def _parse_global_options(argv: list[str]) -> tuple[list[str], XrayOptions, str | None]:
    opts = XrayOptions()
    rest: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            opts.help_requested = True
            i += 1
            continue
        if arg == "--pretty":
            opts.pretty = True
            i += 1
            continue
        if arg == "--ai":
            opts.ai = True
            i += 1
            continue
        if arg == "--export":
            opts.export_requested = True
            if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                val = argv[i + 1].lower()
                if val in ("html", "json", "txt"):
                    opts.export_format = val
                else:
                    opts.export_path = argv[i + 1]
                i += 2
            else:
                i += 1
            continue
        if arg.startswith("--export="):
            opts.export_requested = True
            opts.export_path = arg.split("=", 1)[1].strip() or None
            i += 1
            continue
        if arg == "--export-format":
            if i + 1 >= len(argv):
                return rest, opts, "--export-format membutuhkan nilai json, txt, atau html."
            opts.export_format = argv[i + 1].strip().lower()
            if opts.export_format not in ("json", "txt", "html"):
                return rest, opts, "--export-format hanya mendukung json, txt, atau html."
            i += 2
            continue
        if arg.startswith("--export-format="):
            opts.export_format = arg.split("=", 1)[1].strip().lower()
            if opts.export_format not in ("json", "txt", "html"):
                return rest, opts, "--export-format hanya mendukung json, txt, atau html."
            i += 1
            continue
        rest.append(arg)
        i += 1
    return rest, opts, None


def _normalize_result(
    result: dict[str, Any],
    *,
    module: str,
    subcommand: str,
    args: list[str],
) -> dict[str, Any]:
    normalized = dict(result)
    normalized.setdefault("module", module)
    normalized.setdefault("subcommand", subcommand)
    normalized.setdefault("args", list(args))
    normalized.setdefault("status", "ok")
    normalized.setdefault("warnings", [])
    normalized.setdefault("errors", [])
    normalized.setdefault("recommendations", [])
    normalized.setdefault("findings", {})
    normalized.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
    return normalized


def _export_result(result: dict[str, Any], opts: XrayOptions) -> Path:
    fmt = _resolve_export_format(opts)
    path = _resolve_export_path(result, opts, fmt)
    if fmt == "html":
        from system_logic.commands.xray.html_exporter import generate_report

        generate_report(result, str(path))
    elif fmt == "txt":
        atomic_write_text(path, ui.result_to_text(result))
    else:
        atomic_write_json(path, result, indent=2)
    return path


def _resolve_export_format(opts: XrayOptions) -> str:
    if opts.export_path:
        suffix = Path(opts.export_path).suffix.lower()
        if suffix == ".html":
            return "html"
        if suffix == ".txt":
            return "txt"
        if suffix == ".json":
            return "json"
    return opts.export_format or "json"


def _resolve_export_path(result: dict[str, Any], opts: XrayOptions, fmt: str) -> Path:
    if opts.export_path:
        path = Path(opts.export_path).expanduser()
        if not path.suffix:
            path = path.with_suffix(f".{fmt}")
        elif path.suffix.lower() not in (".json", ".txt", ".html"):
            path = path.with_name(f"{path.name}.{fmt}")
        return path
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    module = str(result.get("module") or "xray")
    subcommand = str(result.get("subcommand") or "result")
    return XRAY_EXPORT_DIR / f"{stamp}_{module}_{subcommand}.{fmt}"

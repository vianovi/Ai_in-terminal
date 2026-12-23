"""Opsi dan penulisan laporan XRAY; path data tetap di core.paths."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from system_logic.commands.xray import ui
from system_logic.core.paths import XRAY_EXPORT_DIR
from system_logic.core.storage import atomic_write_json, atomic_write_text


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
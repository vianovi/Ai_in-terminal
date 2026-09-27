from __future__ import annotations

from typing import Any

"""
system_logic.bridge
Root command dispatcher.
Routing: ask | cmd | ai | toolkit | xray
"""

from system_logic.terminal.ansi import print_brief_error, print_info, c_cyan, c_reset, c_dim


def _prog_name() -> str:
    try:
        import sys
        return sys.argv[0] or "./ai-term"
    except Exception:
        return "./ai-term"


def _root_help() -> None:
    prog = _prog_name()
    print_info("Format penggunaan:")
    print(f"  {c_cyan()}{prog} ask{c_reset()} \"...\"             {c_dim()}# Bertanya langsung pada AI (one-shot){c_reset()}")
    print(f"  {c_cyan()}{prog} ask --chat{c_reset()}           {c_dim()}# Buka sesi percakapan interaktif{c_reset()}")
    print(f"  {c_cyan()}{prog} cmd{c_reset()} \"...\"             {c_dim()}# Generate perintah shell berdasarkan prompt{c_reset()}")
    print(f"  {c_cyan()}{prog} ai status{c_reset()}            {c_dim()}# Buka Dashboard / Control Panel Sistem{c_reset()}")
    print(f"  {c_cyan()}{prog} ai mon{c_reset()}               {c_dim()}# Buka System Monitor (CPU, RAM, Net, HW){c_reset()}")
    print(f"  {c_cyan()}{prog} toolkit help{c_reset()}         {c_dim()}# Alat jaringan (Download chunk, inspect, speedtest){c_reset()}")
    print(f"  {c_cyan()}{prog} xray --help{c_reset()}          {c_dim()}# Security & Analysis Scanner (OSINT, Steg, Net, File){c_reset()}")
    print(f"  {c_cyan()}{prog} gitx help{c_reset()}            {c_dim()}# Toolkit spesifik Git & AI Commit{c_reset()}")
    print("\nFish tip:")
    print("  Kamu bisa pakai fungsi fish langsung: ask / cmd / ai / toolkit / xray / mon / gitx")


def dispatch(argv: list[str], cfg: dict[str, Any]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        _root_help()
        return 2

    root_cmd = argv[0].strip().lower()
    rest = argv[1:]

    if root_cmd == "ask":
        from system_logic.commands.ask.command import handle
        return handle(rest, cfg)

    if root_cmd == "cmd":
        from system_logic.commands.cmd.command import handle
        return handle(rest, cfg)

    if root_cmd == "ai":
        from system_logic.commands.ai.command import handle
        return handle(rest, cfg)

    if root_cmd == "toolkit":
        from system_logic.commands.toolkit.command import handle
        return handle(rest, cfg)

    if root_cmd == "xray":
        from system_logic.commands.xray.command import handle
        return handle(rest, cfg)

    print_brief_error(f"Command '{root_cmd}' tidak dikenal.")
    _root_help()
    return 2
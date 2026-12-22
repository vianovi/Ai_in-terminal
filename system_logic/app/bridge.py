from __future__ import annotations

import os
import sys
from typing import Any

"""
system_logic.bridge
Root command dispatcher.
Routing: ask | cmd | ai | toolkit | xray
"""

from system_logic.terminal.ansi import print_brief_error, print_info, c_cyan, c_red, c_reset, c_dim


_SUDO_SUPPORTED_MON_MODES = frozenset({"disk", "storage", "smart", "batt", "battery", "power"})


def _build_sudo_gate_message(argv: list[str]) -> str:
    clean = [arg for arg in argv if arg != "--sudo"]
    cmd_display = " ".join(clean) if clean else "ai-term"

    if len(clean) >= 3 and clean[0].strip().lower() == "ai" and clean[1].strip().lower() == "mon":
        sub = clean[2].strip().lower()
        if sub in _SUDO_SUPPORTED_MON_MODES:
            suggested = " ".join([*clean, "--sudo"])
            return f'Running "{cmd_display}" with sudo is discouraged. Please run "{suggested}" instead.'

    return f'Running "{cmd_display}" with sudo is discouraged. Please run "{cmd_display}" without sudo instead.'


def check_root_invocation(argv: list[str]) -> int | None:
    """Reject root/sudo invocation at the outer gate, Dolphin-style."""
    geteuid = getattr(os, "geteuid", None)
    blocked_by_wrapper = os.environ.get("AI_TERM_SUDO_WRAPPER") == "1"
    if blocked_by_wrapper or (callable(geteuid) and geteuid() == 0):
        msg = _build_sudo_gate_message(argv)
        if msg.startswith("Running ") and "with sudo is discouraged." in msg:
            head, tail = msg.split("with sudo is discouraged.", 1)
            print(f"{c_red()}{head}with sudo is discouraged.{c_reset()}{tail}", file=sys.stderr)
        else:
            print(f"{c_red()}{msg}{c_reset()}", file=sys.stderr)
        return 1
    return None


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
    print(f"  {c_cyan()}toolkit --help{c_reset()}             {c_dim()}# Toolkit media, dokumen, dan utilitas{c_reset()}")
    print(f"  {c_cyan()}{prog} xray --help{c_reset()}          {c_dim()}# Security & Analysis Scanner (OSINT, Steg, Net, File){c_reset()}")
    print(f"  {c_cyan()}{prog} gitx help{c_reset()}            {c_dim()}# Toolkit spesifik Git & AI Commit{c_reset()}")
    print("\nFish tip:")
    print("  Kamu bisa pakai fungsi fish langsung: ask / cmd / ai / toolkit / xray / mon / gitx")


def dispatch(argv: list[str], cfg: dict[str, Any]) -> int:
    gate_rc = check_root_invocation(argv)
    if gate_rc is not None:
        return gate_rc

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

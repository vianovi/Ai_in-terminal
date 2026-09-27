"""
commands/cmd/ui.py
==================
Display & rendering layer untuk `cmd` command.

Exported:
    print_help()                                          -> None
    render_blocks(purpose, command, risk, backend)        -> None

Internal (tidak diexport):
    _persona(backend)  -> tuple[str, str]
    _detect_risk_level(command, risk) -> tuple[str, str, str]
    _strip_ansi(text)  -> str
"""
from __future__ import annotations

import re
from typing import Any

from system_logic.terminal.ansi import (
    c_bold,
    c_cyan,
    c_dim,
    c_green,
    c_red,
    c_reset,
    c_yellow,
    tag,
    term_size,
    wrap,
)


# ============================================================
# Internal Helpers
# ============================================================

def _persona(backend: str) -> tuple[str, str]:
    if backend == "api":
        return ("Sili Pinter", "💍")
    return ("Sili AI", "🌿")


def _strip_ansi(text: str) -> str:
    return re.sub(r'\x1b\[[0-9;]*m', '', text)


def _detect_risk_level(command: str, risk: str) -> tuple[str, str, str]:
    """
    Kembalikan (label, color_code, icon) berdasarkan deteksi potensi bahaya.
    """
    cmd_lower = (command or "").lower()
    risk_lower = (risk or "").lower()

    high_keywords = {
        "rm -rf", "dd ", "mkfs", "chmod 777", "> /dev/", "chown", "fdisk", "parted",
        "drop database", "drop table", "truncate", "purge"
    }
    medium_keywords = {
        "rm ", "mv ", "cp ", "chmod", "systemctl", "dnf ", "pip ", "git push", "kill",
        "shutdown", "reboot"
    }

    if any(k in cmd_lower for k in high_keywords) or any(k in risk_lower for k in ("bahaya", "tinggi", "permanen", "hilang")):
        return ("HIGH RISK", c_red(), "🔴")
    if any(k in cmd_lower for k in medium_keywords) or any(k in risk_lower for k in ("sedang", "perhatian", "hati-hati")):
        return ("MEDIUM RISK", c_yellow(), "🟡")
    
    return ("LOW RISK", c_green(), "🟢")


# ============================================================
# Public: Help
# ============================================================

def print_help() -> None:
    """Tampilkan halaman bantuan untuk command `cmd`."""
    cols, _ = term_size()
    w = min(cols, 100)

    lines: list[str] = [
        (
            f"{tag('SILI', c_cyan())} {tag('CMD', c_yellow())} "
            f"{c_dim()}•{c_reset()} "
            "Generate 1 command Linux yang aman + siap dieksekusi"
        ),
        "",
        wrap("📌 Cara pakai:", width=w),
        wrap('  cmd "apa yang kamu mau lakukan"', width=w),
        "",
        wrap("🎛️  Flags:", width=w),
        wrap("  --help, -h   Tampilkan halaman ini", width=w),
        "",
        wrap("🧠 Output yang dihasilkan:", width=w),
        wrap("  Tujuan   — penjelasan singkat apa yang dilakukan command", width=w),
        wrap("  Command  — satu baris siap pakai", width=w),
        wrap("  Risiko   — 1–3 kalimat tentang efek samping / bahaya", width=w),
        "",
        wrap("✅ Aksi setelah generate:", width=w),
        wrap("  run  / r  — Langsung jalankan di shell", width=w),
        wrap("  copy / c  — Print command untuk dicopy", width=w),
        wrap("  edit / e  — Edit command sebelum dijalankan", width=w),
        wrap("  cancel / q — Batalkan tanpa melakukan apapun", width=w),
    ]
    print("\n".join(lines))


# ============================================================
# Public: Cyber-Card Result Renderer
# ============================================================

def render_blocks(purpose: str, command: str, risk: str, backend: str) -> None:
    """
    Render hasil generate ke terminal dalam format Cyber-Card Rounded Box.
    """
    cols, _ = term_size()
    w = max(60, min(cols - 4, 90))
    name, emo = _persona(backend)

    risk_label, risk_color, risk_icon = _detect_risk_level(command, risk)

    header_title = f" 🎯 COMMAND PROPOSAL ({emo} {name}) "
    risk_badge = f" [ {risk_icon} {risk_label} ] "
    
    title_len = len(header_title)
    badge_len = len(risk_badge)
    dash_count = max(4, w - 2 - title_len - badge_len)

    top_border = (
        f"{c_cyan()}╭─{c_bold()}{header_title}{c_reset()}"
        f"{c_cyan()}{'─' * dash_count}{c_reset()}"
        f"{c_bold()}{risk_color}{risk_badge}{c_reset()}"
        f"{c_cyan()}─╮{c_reset()}"
    )

    bot_border = f"{c_cyan()}╰{'─' * (w - 2)}╯{c_reset()}"
    border_l = f"{c_cyan()}│{c_reset()}"
    border_r = f"{c_cyan()}│{c_reset()}"

    def print_line(content: str) -> None:
        clean = _strip_ansi(content)
        pad = " " * max(0, (w - 2) - len(clean))
        print(f"{border_l}{content}{pad}{border_r}")

    print(f"\n{top_border}")
    print_line("")

    # 1. Purpose section
    if purpose:
        purpose_wrapped = wrap(purpose, width=w - 18).splitlines()
        for i, line in enumerate(purpose_wrapped):
            prefix = f"  {c_bold()}{c_yellow()}📌 Purpose{c_reset()} : " if i == 0 else "               "
            print_line(f"{prefix}{line}")
        print_line("")

    # 2. Command Section
    print_line(f"  {c_bold()}{c_cyan()}💻 Command{c_reset()} :")
    cmd_str = command if command else "(kosong)"
    cmd_wrapped = wrap(cmd_str, width=w - 12).splitlines()
    for line in cmd_wrapped:
        print_line(f"     {c_bold()}{c_green()}➜{c_reset()}  {c_bold()}{c_cyan()}{line}{c_reset()}")
    print_line("")

    # 3. Risk Section
    risk_text = risk if risk else "Tidak ada efek samping signifikan."
    risk_wrapped = wrap(risk_text, width=w - 18).splitlines()
    for i, line in enumerate(risk_wrapped):
        prefix = f"  {c_bold()}{risk_color}⚠️ Risk{c_reset()}    : " if i == 0 else "               "
        print_line(f"{prefix}{line}")

    print_line("")
    print(bot_border)

    # 4. Action bar footer
    print(
        f"\n  {c_dim()}👉 Aksi:{c_reset()} "
        f"{c_bold()}{c_green()}[r] Run{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_cyan()}[c] Copy{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_yellow()}[e] Edit{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_red()}[q] Cancel{c_reset()}\n"
    )

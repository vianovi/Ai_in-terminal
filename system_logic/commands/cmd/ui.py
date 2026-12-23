"""
commands/cmd/ui.py
==================
Display & rendering layer untuk `cmd` command (Line & Tab Indent Layout).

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
    hr,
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
        wrap("  cmd otomatis masuk AI Agent Mode untuk tugas multi-langkah yang memakai kapabilitas internal (API aktif).", width=w),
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
# Public: Clean Line & Tab-Indent Result Renderer
# ============================================================

def render_blocks(purpose: str, command: str, risk: str, backend: str) -> None:
    """
    Render hasil generate ke terminal tanpa box (menggunakan garis horizontal & indentasi spasi/tab).
    """
    cols, _ = term_size()
    w = max(50, min(cols - 2, 85))
    name, emo = _persona(backend)

    risk_label, risk_color, risk_icon = _detect_risk_level(command, risk)

    header_text = f" {emo} {c_bold()}{name}{c_reset()} {c_dim()}•{c_reset()} {c_cyan()}{c_bold()}CMD PROPOSAL{c_reset()}"
    badge_text = f"{risk_color}{c_bold()}[ {risk_icon} {risk_label} ]{c_reset()}"
    
    clean_hdr = _strip_ansi(header_text)
    clean_bdg = _strip_ansi(badge_text)
    spaces = " " * max(2, w - len(clean_hdr) - len(clean_bdg))
    
    print(f"\n{header_text}{spaces}{badge_text}")
    print(f"{c_dim()}{hr(width=w)}{c_reset()}\n")

    # 1. Purpose section
    if purpose:
        print(f"  {c_yellow()}{c_bold()}📌 Purpose{c_reset()}")
        print(f"     {wrap(purpose, width=w - 5)}\n")

    # 2. Command Section
    print(f"  {c_cyan()}{c_bold()}💻 Command{c_reset()}")
    cmd_str = command if command else "(kosong)"
    print(f"     {c_bold()}{c_green()}➜  {cmd_str}{c_reset()}\n")

    # 3. Risk Section
    risk_text = risk if risk else "Tidak ada efek samping signifikan."
    print(f"  {risk_color}{c_bold()}⚠️ Risk{c_reset()}")
    print(f"     {wrap(risk_text, width=w - 5)}\n")

    # Footer separator & action bar
    print(f"{c_dim()}{hr(width=w)}{c_reset()}")
    print(
        f"  {c_dim()}👉 Aksi:{c_reset()} "
        f"{c_bold()}{c_green()}[r] Run{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_cyan()}[c] Copy{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_yellow()}[e] Edit{c_reset()}  {c_dim()}│{c_reset()}  "
        f"{c_bold()}{c_red()}[q] Cancel{c_reset()}\n"
    )

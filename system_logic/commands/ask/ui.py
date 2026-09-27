"""
commands/ask/ui.py
==================
Display & rendering layer untuk `ask` command (Warm & Romantic Style).

Exported:
    persona_label(backend)                              -> tuple[str, str]
    format_answer_block(backend, answer)                -> str
    print_help()                                        -> None
    print_chat_turn(label, backend, answer, plain)      -> None
    print_user_turn(text, plain)                        -> None
    print_chat_header(mode, current_route, plain)       -> None
    print_generated_block_header(backend)               -> None
    print_root_help_hint()                              -> None
"""
from __future__ import annotations

import sys
from typing import Any

from system_logic.terminal.ansi import (
    c_bold,
    c_cyan,
    c_dim,
    c_magenta,
    c_reset,
    c_yellow,
    hr,
    print_info,
    tag,
    term_size,
    wrap,
    clear_screen,
)


# ============================================================
# Persona resolver
# ============================================================

def persona_label(backend: str) -> tuple[str, str]:
    if backend == "api":
        return ("Sili Pinter", "💍")
    return ("Sili AI", "🌿")


# ============================================================
# Answer rendering (Oneshot)
# ============================================================

def format_answer_block(backend: str, answer: str) -> str:
    cols, _ = term_size()
    label, emo = persona_label(backend)
    header = f"{c_bold()}{emo} {label}:{c_reset()}"
    body   = wrap((answer or "").strip(), width=min(cols, 110))
    return f"{header}\n{body}\n"


# ============================================================
# Help
# ============================================================

def print_help() -> None:
    cols, _ = term_size()
    w = min(cols, 100)
    lines: list[str] = [
        (
            f"{tag('SILI', c_cyan())} {tag('ASK', c_yellow())} "
            f"{c_dim()}•{c_reset()} ngobrol/oneshot di terminal"
        ),
        "",
        wrap("📌 Cara pakai:", width=w),
        wrap('  ask "pertanyaanmu"', width=w),
        wrap("  ask --chat", width=w),
        "",
        wrap("🎛️  Flags:", width=w),
        wrap("  --chat, -c   Masuk mode chat (alt-screen)", width=w),
        wrap("  --plain      Output polos (tanpa header/emoji) — cocok buat piping", width=w),
        wrap("  --help, -h   Tampilkan halaman ini", width=w),
        "",
        wrap("💡 Tips cepat:", width=w),
        wrap(
            "  Mode API = 'Sili Pinter 💍' (hangat & dewasa). "
            "Mode LOCAL = 'Sili AI 🌿' (teman lembut).",
            width=w,
        ),
        wrap(
            "  Keluar dari chat: ketik 'exit' atau 'keluar' (Ctrl+C juga bisa).",
            width=w,
        ),
    ]
    print("\n".join(lines))


# ============================================================
# Warm & Romantic Chat UI Layer
# ============================================================

def print_chat_header(mode: str, current_route: str, plain: bool) -> None:
    clear_screen()
    if plain:
        print(f"SILI CHAT • {current_route}\n")
        return
    cols, _ = term_size()
    w = min(cols, 88)
    print(
        f"{tag('SILI CHAT', c_cyan())} {tag('💖 WARM CHAT', c_magenta())} "
        f"{c_dim()}•{c_reset()} {current_route}"
    )
    print(f"{c_dim()}⌨️  Ketik 'exit' atau 'keluar' untuk berpamitan • Ctrl+C juga bisa 🌸{c_reset()}")
    print(f"{c_dim()}{hr(width=w)}{c_reset()}\n")


def print_user_turn(text: str, plain: bool) -> None:
    cols, _ = term_size()
    w = min(cols, 88)
    if plain:
        print(f"Kamu: {text}\n")
        return
    print(f"\n  {c_bold()}{c_cyan()}💌 Kamu{c_reset()}")
    print(f"  {c_dim()}{'─' * max(20, w - 24)}{c_reset()}")
    for line in wrap(text, width=w - 6).splitlines():
        print(f"  {line}")
    print()


def print_chat_turn(label: str, backend: str, answer: str, plain: bool) -> None:
    cols, _ = term_size()
    w = min(cols, 88)
    if plain:
        print(f"{label}: {answer}\n")
        return
    _, emo = persona_label(backend)
    heart = "💖" if backend == "api" else "🌿"
    print(f"\n  {c_bold()}{c_magenta()}{emo} {label} {heart}{c_reset()}")
    print(f"  {c_dim()}{'─' * max(20, w - 24)}{c_reset()}")
    for line in wrap(answer, width=w - 6).splitlines():
        print(f"  {line}")
    print(f"\n{c_dim()}{hr(width=w)}{c_reset()}\n")


def print_chat_turn_stream(label: str, backend: str, stream_iter: Any, plain: bool) -> str:
    cols, _ = term_size()
    if not plain:
        _, emo = persona_label(backend)
        print(f"{c_dim()}{hr(width=min(cols, 56))}{c_reset()}")
        sys.stdout.write(f"{c_bold()}{emo} {label}:{c_reset()} ")
    else:
        sys.stdout.write(f"{label}: ")
        
    sys.stdout.flush()
    full_answer = ""
    for chunk in stream_iter:
        sys.stdout.write(chunk)
        sys.stdout.flush()
        full_answer += chunk
    print("\n")
    return full_answer


# ============================================================
# Utility display (dipanggil dari modul eksternal / bridge)
# ============================================================

def print_generated_block_header(backend: str) -> None:
    cols, _ = term_size()
    label, emo = persona_label(backend)
    print(f"{c_bold()}{emo} {label}:{c_reset()} {c_dim()}(hasil generate){c_reset()}")
    print(f"{c_dim()}{hr(width=min(cols, 60))}{c_reset()}")


def print_root_help_hint() -> None:
    print_info("Coba: ./ai-term ask --help")

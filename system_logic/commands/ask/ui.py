"""
commands/ask/ui.py
==================
Display & rendering layer untuk `ask` command (Super Clean Full-Width + ANSI Markdown Colorizer).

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

import re
import sys
from typing import Any

from system_logic.terminal.ansi import (
    c_bold,
    c_cyan,
    c_dim,
    c_magenta,
    c_reset,
    c_yellow,
    c_green,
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
# ANSI Markdown Formatter & Colorizer
# ============================================================

def format_markdown_ansi(text: str, width: int) -> str:
    """
    Format & beri warna pada elemen Markdown dalam teks jawaban AI:
    - Code block ```...``` -> Kotak border cyan bertag bahasa
    - Inline code `...` -> Cyan Bold
    - Teaks Tebal **...** -> Cyan/Blue Bold
    - Bullet list - / * -> Bullet kuning
    - Header # -> Cyan Bold ber-emoji
    """
    lines = (text or "").strip().splitlines()
    formatted_lines: list[str] = []
    in_code_block = False

    for line in lines:
        stripped = line.strip()

        # Handle Code Block fences ```
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            if in_code_block:
                lang = stripped.replace("```", "").strip()
                lbl = f" [{lang.upper()}] " if lang else " [CODE] "
                formatted_lines.append(f"{c_dim()}{c_cyan()}┌──{c_bold()}{lbl}{c_dim()}{'─' * max(5, width - len(lbl) - 5)}{c_reset()}")
            else:
                formatted_lines.append(f"{c_dim()}{c_cyan()}└──{'─' * max(5, width - 5)}{c_reset()}")
            continue

        if in_code_block:
            formatted_lines.append(f"{c_dim()}{c_cyan()}│ {c_reset()}{c_bold()}{c_cyan()}{line}{c_reset()}")
            continue

        # Headers (#, ##, ###)
        if stripped.startswith("#"):
            h_text = stripped.lstrip("#").strip()
            formatted_lines.append(f"\n{c_bold()}{c_cyan()}📌 {h_text}{c_reset()}")
            continue

        # Bullet points (*, -, •)
        if re.match(r"^[\*\-\•]\s+", stripped):
            b_content = re.sub(r"^[\*\-\•]\s+", "", stripped)
            line_str = f"  {c_bold()}{c_yellow()}•{c_reset()} {b_content}"
        else:
            line_str = line

        # Inline code `code` -> Cyan bold
        line_str = re.sub(r'`([^`]+)`', rf'{c_bold()}{c_cyan()}\1{c_reset()}', line_str)

        # Bold **text** -> Blue/Cyan bold
        line_str = re.sub(r'\*\*([^\*]+)\*\*', rf'{c_bold()}{c_cyan()}\1{c_reset()}', line_str)

        wrapped = wrap(line_str, width=width)
        formatted_lines.append(wrapped)

    result = "\n".join(formatted_lines)
    result = re.sub(r'\n{3,}', '\n\n', result)
    return result


# ============================================================
# Answer rendering (Oneshot)
# ============================================================

def format_answer_block(backend: str, answer: str) -> str:
    cols, _ = term_size()
    w = max(40, cols - 2)
    label, emo = persona_label(backend)
    header = f"\n{c_bold()}{emo} {label}:{c_reset()}"
    body   = format_markdown_ansi((answer or "").strip(), width=w)
    return f"{header}\n{body}\n"


# ============================================================
# Help
# ============================================================

def print_help() -> None:
    cols, _ = term_size()
    w = max(40, cols - 2)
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
# Polished Clean Full-Width Chat UI Layer
# ============================================================

def print_chat_header(mode: str, current_route: str, plain: bool) -> None:
    clear_screen()
    if plain:
        print(f"SILI CHAT • {current_route}\n")
        return
    cols, _ = term_size()
    w = max(40, cols - 2)
    print(f"\n {tag('SILI CHAT', c_cyan())} {c_dim()}•{c_reset()} {tag(mode.upper(), c_yellow())} {c_dim()}•{c_reset()} {c_bold()}{c_green()}{current_route}{c_reset()}")
    print(f" {c_dim()}⌨️  exit/keluar untuk menutup sesi  •  Ctrl+C untuk dibatalkan{c_reset()}")
    print(f"{c_dim()}{hr(width=w)}{c_reset()}\n")


def print_user_turn(text: str, plain: bool) -> None:
    cols, _ = term_size()
    w = max(40, cols - 2)
    if plain:
        print(f"User: {text}\n")
        return
    print(f"{c_bold()}{c_cyan()}👤 User ›{c_reset()} {wrap(text, width=w - 10)}\n")


def print_chat_turn(label: str, backend: str, answer: str, plain: bool) -> None:
    cols, _ = term_size()
    w = max(40, cols - 2)
    if plain:
        print(f"{label}: {answer}\n")
        return
    _, emo = persona_label(backend)
    print(f"\n{c_bold()}{c_magenta()}{emo} {label}:{c_reset()}")
    print(format_markdown_ansi(answer, width=w))
    print(f"\n{c_dim()}{hr(width=w)}{c_reset()}\n")


def print_chat_turn_stream(label: str, backend: str, stream_iter: Any, plain: bool) -> str:
    cols, _ = term_size()
    w = max(40, cols - 2)
    if not plain:
        _, emo = persona_label(backend)
        print(f"{c_bold()}{c_magenta()}{emo} {label}:{c_reset()} ")
    else:
        sys.stdout.write(f"{label}: ")
        
    sys.stdout.flush()
    full_answer = ""
    for chunk in stream_iter:
        sys.stdout.write(chunk)
        sys.stdout.flush()
        full_answer += chunk
    print(f"\n\n{c_dim()}{hr(width=w)}{c_reset()}\n")
    return full_answer


# ============================================================
# Utility display (dipanggil dari modul eksternal / bridge)
# ============================================================

def print_generated_block_header(backend: str) -> None:
    cols, _ = term_size()
    w = max(40, cols - 2)
    label, emo = persona_label(backend)
    print(f"{c_bold()}{emo} {label}:{c_reset()} {c_dim()}(hasil generate){c_reset()}")
    print(f"{c_dim()}{hr(width=w)}{c_reset()}")


def print_root_help_hint() -> None:
    print_info("Coba: ./ai-term ask --help")

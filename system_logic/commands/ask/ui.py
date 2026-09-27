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
# Antigravity CLI Engine Chat UI Layer
# ============================================================

def _strip_ansi(text: str) -> str:
    return re.sub(r'\x1b\[[0-9;]*m', '', text)


def print_chat_header(mode: str, current_route: str, plain: bool) -> None:
    clear_screen()
    if plain:
        print(f"ANTIGRAVITY CLI CHAT • {current_route}\n")
        return
    cols, _ = term_size()
    w = max(60, min(cols - 2, 92))
    
    title = " 🚀 ANTIGRAVITY CLI ENGINE "
    model_tag = f" [ {mode.upper()} • {current_route} ] "
    
    t_len = len(title)
    m_len = len(model_tag)
    dashes = max(4, w - 2 - t_len - m_len)
    
    top_line = (
        f"{c_bold()}{c_cyan()}╭─{c_reset()}"
        f"{c_bold()}{c_cyan()}{title}{c_reset()}"
        f"{c_cyan()}{'─' * dashes}{c_reset()}"
        f"{c_bold()}{c_yellow()}{model_tag}{c_reset()}"
        f"{c_cyan()}─╮{c_reset()}"
    )
    bot_line = f"{c_cyan()}╰{'─' * (w - 2)}╯{c_reset()}"
    border = f"{c_cyan()}│{c_reset()}"
    
    def print_l(text: str):
        clean = _strip_ansi(text)
        pad = " " * max(0, (w - 2) - len(clean))
        print(f"{border}{text}{pad}{border}")

    print(f"\n{top_line}")
    print_l(f"  {c_dim()}Tips:{c_reset()} {c_bold()}'exit'{c_reset()} {c_dim()}(keluar){c_reset()}  {c_dim()}│{c_reset()}  {c_bold()}'Ctrl+C'{c_reset()} {c_dim()}(interrupt){c_reset()}")
    print(bot_line)
    print()


def print_user_turn(text: str, plain: bool) -> None:
    cols, _ = term_size()
    w = max(60, min(cols - 2, 92))
    if plain:
        print(f"User: {text}\n")
        return
    border = f"{c_cyan()}│{c_reset()}"
    
    header = f"{c_cyan()}┌── {c_bold()}{c_cyan()}👤 USER INPUT{c_reset()}{c_cyan()} {'─' * max(4, w - 18)}┐{c_reset()}"
    footer = f"{c_cyan()}└{'─' * (w - 2)}┘{c_reset()}"

    print(header)
    for line in wrap(text, width=w - 6).splitlines():
        clean = _strip_ansi(f"  {line}")
        pad = " " * max(0, (w - 2) - len(clean))
        print(f"{border}  {line}{pad}{border}")
    print(footer)
    print()


def print_chat_turn(label: str, backend: str, answer: str, plain: bool) -> None:
    cols, _ = term_size()
    w = max(60, min(cols - 2, 92))
    if plain:
        print(f"{label}: {answer}\n")
        return
    _, emo = persona_label(backend)
    border = f"{c_magenta()}│{c_reset()}"
    
    title = f" {emo} {label} "
    badge = f" [ RESPONSE OK ] "
    t_len = len(title)
    b_len = len(badge)
    dashes = max(4, w - 2 - t_len - b_len)

    header = (
        f"{c_magenta()}╭─{c_bold()}{c_magenta()}{title}{c_reset()}"
        f"{c_magenta()}{'─' * dashes}{c_reset()}"
        f"{c_bold()}{c_green()}{badge}{c_reset()}"
        f"{c_magenta()}─╮{c_reset()}"
    )
    footer = f"{c_magenta()}╰{'─' * (w - 2)}╯{c_reset()}"

    print(header)
    for line in wrap(answer, width=w - 6).splitlines():
        clean = _strip_ansi(f"  {line}")
        pad = " " * max(0, (w - 2) - len(clean))
        print(f"{border}  {line}{pad}{border}")
    print(footer)
    print()

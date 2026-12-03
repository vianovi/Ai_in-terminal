"""Dedicated terminal presentation for the conversational Agent session."""
from __future__ import annotations

import re

from system_logic.terminal.ansi import c_bold, c_cyan, c_dim, c_reset, print_system, prompt_text


def start_session() -> None:
    print(
        f"\n{c_cyan()}{c_bold()}╭─ AI AGENT MODE · API{c_reset()}\n"
        f"{c_cyan()}│{c_reset()} Sesi percakapan aktif; aksi hanya berjalan setelah disetujui.\n"
        f"{c_cyan()}╰─{c_reset()} Ketik {c_bold()}interupsi{c_reset()} kapan saja untuk berhenti."
    )


def render_message(message: str) -> None:
    if message.strip():
        message = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b\x0c\x0e-\x1f]", "", message)
        if message.lstrip().startswith("Rencana aksi:"):
            print_system(f"\n{c_cyan()}{c_bold()}AKSI · MENUNGGU PERSETUJUAN{c_reset()}{message}")
            return
        print_system(f"\n{c_cyan()}{c_bold()}AGENT{c_reset()} {message}")


def prompt(label: str) -> str:
    """Ask for natural-language direction or explicit action approval."""
    if label == "user> ":
        return prompt_text(f"\n{c_bold()}user>{c_reset()} ")
    return prompt_text(f"\n{c_dim()}{label}{c_reset()}")

"""Shared terminal layout helpers for Toolkit command output."""
from __future__ import annotations

import textwrap

from system_logic.terminal.ansi import c_bold, c_cyan, c_dim, c_reset, term_size


def section(title: str) -> None:
    width = min(max(term_size()[0] - 2, 32), 76)
    print(f"\n{c_cyan()}{c_bold()}{title}{c_reset()}")
    print(c_dim() + "─" * width + c_reset())


def field(label: str, value: str) -> None:
    width = min(max(term_size()[0] - 2, 32), 76)
    label_width = 14
    value_width = max(16, width - label_width - 4)
    lines = textwrap.wrap(
        str(value), width=value_width, break_long_words=True, break_on_hyphens=False
    ) or [""]
    print(f"  {label:<{label_width}}: {lines[0]}")
    for line in lines[1:]:
        print(f"  {'':<{label_width}}  {line}")

from __future__ import annotations

from typing import Any, Protocol


class Subcommand(Protocol):
    def handle(self, argv: list[str], cfg: dict[str, Any]) -> int: ...

"""Agent Mode internals: typed capability registry and session protocol."""

from system_logic.commands.cmd.agent.registry import (
    Capability,
    CapabilityError,
    CapabilityRegistry,
    new_registry,
)

__all__ = ["Capability", "CapabilityError", "CapabilityRegistry", "new_registry"]

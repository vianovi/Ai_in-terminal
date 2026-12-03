"""Typed registry for explicitly approved internal Agent capabilities.

Handlers are Python callables, never shell strings. The Agent may only invoke
names present in this registry and every invocation requires user approval.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


CapabilityHandler = Callable[[dict[str, Any]], Any]


@dataclass(frozen=True)
class Capability:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: CapabilityHandler
    requires_confirmation: bool = True


class CapabilityError(ValueError):
    """Invalid or unavailable Agent capability request."""


class CapabilityRegistry:
    """Small registry with strict validation for JSON-like tool arguments."""

    def __init__(self) -> None:
        self._capabilities: dict[str, Capability] = {}

    def register(self, capability: Capability) -> None:
        name = capability.name.strip()
        if not name or name != capability.name or "." not in name:
            raise ValueError("Nama capability harus berupa namespace.name.")
        if name in self._capabilities:
            raise ValueError(f"Capability sudah terdaftar: {name}")
        if not callable(capability.handler):
            raise ValueError("Handler capability harus callable.")
        self._capabilities[name] = capability

    def get(self, name: str) -> Capability | None:
        return self._capabilities.get(name)

    def catalog(self) -> list[dict[str, Any]]:
        """Return prompt-safe metadata; handler implementations are excluded."""
        return [
            {
                "name": item.name,
                "description": item.description,
                "input_schema": item.input_schema,
                "requires_confirmation": item.requires_confirmation,
            }
            for item in sorted(self._capabilities.values(), key=lambda cap: cap.name)
        ]

    def invoke(
        self, name: str, arguments: dict[str, Any], *, approved: bool = False
    ) -> Any:
        capability = self.get(name)
        if capability is None:
            raise CapabilityError(f"Capability tidak tersedia: {name}")
        if capability.requires_confirmation and not approved:
            raise CapabilityError("Persetujuan pengguna diperlukan sebelum aksi dijalankan.")
        _validate_object(arguments, capability.input_schema, path="arguments")
        return capability.handler(arguments)


def _validate_object(value: Any, schema: dict[str, Any], *, path: str) -> None:
    if not isinstance(value, dict):
        raise CapabilityError(f"{path} harus berupa object.")
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if schema.get("type") != "object" or not isinstance(properties, dict):
        raise CapabilityError("Schema capability harus mendefinisikan object properties.")
    if not isinstance(required, list) or any(not isinstance(key, str) for key in required):
        raise CapabilityError("Schema capability memiliki daftar required yang invalid.")
    missing = [key for key in required if key not in value]
    if missing:
        raise CapabilityError(f"Argumen wajib belum diisi: {', '.join(missing)}")
    if schema.get("additionalProperties", False) is False:
        extra = sorted(set(value) - set(properties))
        if extra:
            raise CapabilityError(f"Argumen tidak dikenal: {', '.join(extra)}")
    for key, item in value.items():
        prop = properties.get(key)
        if not isinstance(prop, dict):
            continue
        expected = prop.get("type")
        type_map: dict[str, tuple[type, ...]] = {
            "string": (str,),
            "integer": (int,),
            "number": (int, float),
            "boolean": (bool,),
            "object": (dict,),
            "array": (list,),
        }
        if not isinstance(expected, str) or expected not in type_map:
            raise CapabilityError(f"Tipe schema tidak didukung untuk {path}.{key}.")
        expected_types = type_map[expected]
        if not isinstance(item, expected_types) or (
            expected == "integer" and isinstance(item, bool)
        ):
            raise CapabilityError(f"{path}.{key} harus bertipe {expected}.")
        enum = prop.get("enum")
        if isinstance(enum, list) and item not in enum:
            raise CapabilityError(f"{path}.{key} bukan pilihan yang diizinkan.")


def new_registry() -> CapabilityRegistry:
    """Create an isolated registry; application capabilities register in a later stage."""
    return CapabilityRegistry()

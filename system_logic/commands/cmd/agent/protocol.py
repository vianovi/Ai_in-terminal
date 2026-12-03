"""Structured response contract for the API-backed Agent conversation."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


AGENT_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["message", "tool_call", "done"]},
        "message": {"type": "string"},
        "capability": {"type": "string"},
        "arguments": {"type": "string"},
    },
    "required": ["kind", "message", "capability", "arguments"],
}


@dataclass(frozen=True)
class AgentResponse:
    kind: str
    message: str
    capability: str = ""
    arguments: dict[str, Any] | None = None


def parse_agent_response(raw: str) -> AgentResponse:
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as ex:
        raise ValueError("Respons Agent bukan JSON valid.") from ex
    if not isinstance(data, dict):
        raise ValueError("Respons Agent harus berupa object JSON.")
    kind = data.get("kind")
    message = data.get("message")
    capability = data.get("capability") or ""
    arguments_value = data.get("arguments") or "{}"
    if kind not in {"message", "tool_call", "done"}:
        raise ValueError("Jenis respons Agent tidak dikenal.")
    if not isinstance(message, str) or not isinstance(capability, str):
        raise ValueError("Field message/capability harus berupa teks.")
    if isinstance(arguments_value, str):
        try:
            arguments = json.loads(arguments_value)
        except json.JSONDecodeError as ex:
            raise ValueError("Field arguments harus berisi JSON object valid.") from ex
    else:
        arguments = arguments_value
    if not isinstance(arguments, dict):
        raise ValueError("Field arguments harus berisi JSON object.")
    if kind == "tool_call" and not capability.strip():
        raise ValueError("Permintaan tool_call harus menyebut capability.")
    if kind != "tool_call" and (capability or arguments):
        raise ValueError("Capability dan arguments hanya valid untuk tool_call.")
    return AgentResponse(kind, message.strip(), capability.strip(), arguments)

from __future__ import annotations

import json
import unittest

from system_logic.commands.cmd.agent.protocol import parse_agent_response
from system_logic.commands.cmd.agent.registry import Capability, CapabilityRegistry
from system_logic.commands.cmd.agent.session import run_agent_session


def _reply(kind: str, message: str = "", capability: str = "", arguments: object = None) -> str:
    return json.dumps(
        {
            "kind": kind,
            "message": message,
            "capability": capability,
            "arguments": arguments if arguments is not None else {},
        }
    )


class TestAgentProtocol(unittest.TestCase):
    def test_parses_valid_response(self) -> None:
        result = parse_agent_response(_reply("tool_call", "Perlu cek file", "toolkit.inspect", {"path": "a.pdf"}))
        self.assertEqual(result.kind, "tool_call")
        self.assertEqual(result.capability, "toolkit.inspect")
        self.assertEqual(result.arguments, {"path": "a.pdf"})

    def test_rejects_invalid_json_and_missing_tool_name(self) -> None:
        for value in ("not-json", _reply("tool_call", "Cek")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_agent_response(value)

    def test_parses_schema_string_arguments_as_json(self) -> None:
        value = json.dumps(
            {
                "kind": "tool_call",
                "message": "Run hash",
                "capability": "xray.file.hash",
                "arguments": '{"path":"fixture.bin"}',
            }
        )
        self.assertEqual(parse_agent_response(value).arguments, {"path": "fixture.bin"})


class TestAgentSession(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.registry = CapabilityRegistry()
        self.registry.register(
            Capability(
                name="toolkit.inspect",
                description="Inspect a local file.",
                input_schema={
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=lambda args: self.calls.append(args) or {"status": "ok"},
            )
        )

    def test_executes_only_after_explicit_approval_and_keeps_context_in_memory(self) -> None:
        outputs: list[str] = []
        prompts = iter(["setuju"])
        generated: list[list[dict[str, object]]] = []
        responses = iter(
            [
                _reply("tool_call", "Aku akan memeriksa file", "toolkit.inspect", {"path": "a.pdf"}),
                _reply("done", "Pemeriksaan selesai."),
            ]
        )

        def generate(messages: list[dict[str, object]]) -> str:
            generated.append(messages)
            return next(responses)

        result = run_agent_session(
            "Cek PDF ini",
            "system",
            self.registry,
            generate=generate,
            prompt=lambda _label: next(prompts),
            emit=outputs.append,
        )
        self.assertEqual(result, 0)
        self.assertEqual(self.calls, [{"path": "a.pdf"}])
        self.assertTrue(any("Rencana aksi" in item for item in outputs))
        self.assertTrue(any("dikirim ke AI provider" in item for item in outputs))
        self.assertTrue(
            any("HASIL CAPABILITY" in str(item.get("content")) for item in generated[-1])
        )
        self.assertNotIn("messages", generated[-1][0])

    def test_rejecting_or_interrupting_never_executes(self) -> None:
        for answer, expected in (("jangan, cek folder lain", 0), ("interupsi", 130)):
            with self.subTest(answer=answer):
                self.calls.clear()
                responses = iter(
                    [
                        _reply("tool_call", "Jalankan inspeksi", "toolkit.inspect", {"path": "a.pdf"}),
                        _reply("done", "Tidak jadi menjalankan inspeksi."),
                    ]
                )
                result = run_agent_session(
                    "Cek PDF",
                    "system",
                    self.registry,
                    generate=lambda _messages: next(responses),
                    prompt=lambda _label: answer,
                    emit=lambda _text: None,
                    max_turns=2,
                )
                self.assertEqual(result, expected)
                self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()

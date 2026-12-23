from __future__ import annotations

import unittest

from system_logic.commands.cmd.agent.registry import (
    Capability,
    CapabilityError,
    CapabilityRegistry,
)


class TestCapabilityRegistry(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.registry = CapabilityRegistry()
        self.registry.register(
            Capability(
                name="toolkit.convert",
                description="Convert an image file locally.",
                input_schema={
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=self.calls.append,
            )
        )

    def test_catalog_exposes_metadata_not_handler(self) -> None:
        catalog = self.registry.catalog()
        self.assertEqual([item["name"] for item in catalog], ["toolkit.convert"])
        self.assertTrue(catalog[0]["requires_confirmation"])
        self.assertNotIn("handler", catalog[0])

    def test_invoke_validates_then_calls_handler(self) -> None:
        result = self.registry.invoke(
            "toolkit.convert", {"path": "photo.jpg"}, approved=True
        )
        self.assertIsNone(result)
        self.assertEqual(self.calls, [{"path": "photo.jpg"}])

    def test_rejects_unknown_capability_and_extra_arguments(self) -> None:
        with self.assertRaises(CapabilityError):
            self.registry.invoke(
                "shell.run", {"command": "echo unsafe"}, approved=True
            )
        with self.assertRaises(CapabilityError):
            self.registry.invoke(
                "toolkit.convert", {"path": "photo.jpg", "force": True},
                approved=True,
            )
        self.assertEqual(self.calls, [])

    def test_rejects_missing_and_wrongly_typed_arguments(self) -> None:
        for arguments in ({}, {"path": 3}):
            with self.subTest(arguments=arguments), self.assertRaises(CapabilityError):
                self.registry.invoke("toolkit.convert", arguments, approved=True)
        self.assertEqual(self.calls, [])

    def test_requires_approval_even_with_valid_arguments(self) -> None:
        with self.assertRaises(CapabilityError):
            self.registry.invoke("toolkit.convert", {"path": "photo.jpg"})
        self.assertEqual(self.calls, [])

    def test_rejects_duplicate_and_invalid_names(self) -> None:
        capability = self.registry.get("toolkit.convert")
        assert capability is not None
        with self.assertRaises(ValueError):
            self.registry.register(capability)
        with self.assertRaises(ValueError):
            self.registry.register(
                Capability("convert", "bad", {}, self.calls.append)
            )


if __name__ == "__main__":
    unittest.main()

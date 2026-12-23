from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from system_logic.commands.cmd.agent.capabilities import _document_operation, build_registry


class TestBuiltInAgentCapabilities(unittest.TestCase):
    def test_catalog_contains_audited_toolkit_and_xray_operations(self) -> None:
        registry = build_registry({})
        self.assertEqual(
            [entry["name"] for entry in registry.catalog()],
            [
                "toolkit.download_media",
                "toolkit.images_to_pdf",
                "toolkit.merge_pdfs",
                "toolkit.ocr_pdf",
                "toolkit.pdf_to_docx",
                "toolkit.split_pdf",
                "xray.file.entropy",
                "xray.file.hash",
            ],
        )
        self.assertTrue(all(entry["requires_confirmation"] for entry in registry.catalog()))

    def test_hash_capability_reads_fixture_without_network_or_mutation(self) -> None:
        registry = build_registry({})
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "fixture.bin"
            source.write_bytes(b"fixture-data")
            before = source.read_bytes()

            result = registry.invoke(
                "xray.file.hash", {"path": str(source)}, approved=True
            )

            self.assertEqual(result["status"], "ok")
            self.assertEqual(
                result["findings"]["sha256"], hashlib.sha256(before).hexdigest()
            )
            self.assertEqual(source.read_bytes(), before)

    def test_path_is_required_and_unknown_fields_are_rejected(self) -> None:
        registry = build_registry({})
        for arguments in ({}, {"path": "/tmp/file", "operation": "embed"}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                registry.invoke("xray.file.hash", arguments, approved=True)

    def test_agent_image_pdf_tool_requires_approval_and_uses_requested_output(self) -> None:
        registry = build_registry({})
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            image = root / "photo.png"
            self._write_image(image)
            output = root / "custom.pdf"
            with self.assertRaises(ValueError):
                registry.invoke(
                    "toolkit.images_to_pdf",
                    {"source": str(image), "output": str(output)},
                )
            result = registry.invoke(
                "toolkit.images_to_pdf",
                {"source": str(image), "output": str(output)},
                approved=True,
            )
            self.assertEqual(result, {"status": "ok", "output": str(output)})
            self.assertTrue(output.is_file())

    def _write_image(self, path: Path) -> None:
        from PIL import Image

        Image.new("RGB", (12, 10), "purple").save(path)

    def test_default_docx_capability_uses_docx_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "source.pdf"
            source.write_bytes(b"fixture")
            handler = _document_operation(
                lambda _source, output, **_kwargs: Path(output),
                lambda _category: root / "results",
                "documents",
                "toolkit.pdf_to_docx",
            )
            result = handler({"source": str(source)})
            self.assertEqual(result["output"], str(root / "results/source.docx"))


if __name__ == "__main__":
    unittest.main()

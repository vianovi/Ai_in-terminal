"""Built-in capability adapters. Only audited operations are registered here."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from system_logic.commands.cmd.agent.registry import Capability, CapabilityRegistry


_PATH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"path": {"type": "string"}},
    "required": ["path"],
    "additionalProperties": False,
}


def build_registry(cfg: dict[str, Any]) -> CapabilityRegistry:
    """Build an isolated registry; local file operations are explicit and read-only."""
    registry = CapabilityRegistry()
    from system_logic.commands.xray.modules import file_forensics

    for operation_name, title, description in (
        (
            "hash",
            "Hitung hash file",
            "Hitung checksum file lokal secara streaming; tidak mengubah file.",
        ),
        (
            "entropy",
            "Ukur entropi file",
            "Analisis statistik byte file lokal; tidak mengeksekusi atau mengubah file.",
        ),
    ):
        registry.register(
            Capability(
                name=f"xray.file.{operation_name}",
                description=title + ". " + description,
                input_schema=_PATH_SCHEMA,
                handler=_file_operation(file_forensics.run, operation_name, cfg),
            )
        )

    from system_logic.commands.toolkit.documents import (
        default_output_dir,
        images_to_pdf,
        merge_pdfs,
        ocr_pdf,
        pdf_to_docx,
        split_pdf,
    )
    from system_logic.commands.toolkit.media import download_media

    document_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "source": {"type": "string"},
            "output": {"type": "string"},
        },
        "required": ["source"],
        "additionalProperties": False,
    }
    for name, operation_fn, description, category in (
        (
            "toolkit.images_to_pdf",
            images_to_pdf,
            "Ubah satu gambar atau semua gambar di satu folder menjadi PDF lokal; tidak mengirim isi gambar ke AI.",
            "media",
        ),
        (
            "toolkit.merge_pdfs",
            merge_pdfs,
            "Gabungkan PDF yang dipilih atau seluruh PDF di satu folder; sumber tetap utuh dan diproses lokal.",
            "documents",
        ),
        (
            "toolkit.ocr_pdf",
            ocr_pdf,
            "Buat PDF searchable dengan OCR lokal; tidak mengirim isi dokumen ke AI.",
            "documents",
        ),
        (
            "toolkit.pdf_to_docx",
            pdf_to_docx,
            "Konversi PDF ke DOCX lokal; hasil dokumen tidak dibaca atau dikirim ke AI.",
            "documents",
        ),
        (
            "toolkit.split_pdf",
            split_pdf,
            "Pisahkan PDF menjadi satu file per halaman secara lokal.",
            "documents",
        ),
    ):
        schema = document_schema
        if name == "toolkit.ocr_pdf":
            schema = {
                **document_schema,
                "properties": {
                    **document_schema["properties"],
                    "language": {"type": "string"},
                },
            }
        elif name == "toolkit.pdf_to_docx":
            schema = {
                **document_schema,
                "properties": {
                    **document_schema["properties"],
                    "ocr_first": {"type": "boolean"},
                    "language": {"type": "string"},
                },
            }
        registry.register(
            Capability(
                name=name,
                description=description,
                input_schema=schema,
                handler=_document_operation(
                    operation_fn, default_output_dir, category, name
                ),
            )
        )

    registry.register(
        Capability(
            name="toolkit.download_media",
            description="Unduh video atau audio lewat yt-dlp; mode YouTube juga dapat mengunduh thumbnail. URL, output, dan tindakan ditampilkan sebelum persetujuan.",
            input_schema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "action": {"type": "string", "enum": ["video", "audio", "thumbnail"]},
                    "quality": {"type": "integer"},
                    "output_dir": {"type": "string"},
                    "output_name": {"type": "string"},
                    "youtube_only": {"type": "boolean"},
                },
                "required": ["url", "action"],
                "additionalProperties": False,
            },
            handler=lambda args: download_media(**args),
        )
    )
    return registry


def _file_operation(
    runner: Any, operation: str, cfg: dict[str, Any]
) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def execute(arguments: dict[str, Any]) -> dict[str, Any]:
        path = arguments["path"].strip()
        if not path:
            raise ValueError("Path file tidak boleh kosong.")
        result = runner(operation, [path], cfg, {})
        if not isinstance(result, dict):
            raise RuntimeError("XRAY mengembalikan hasil yang tidak valid.")
        return result

    return execute


def _document_operation(
    operation: Callable[..., Any],
    output_dir_for: Callable[[str], Path],
    category: str,
    capability_name: str,
) -> Callable[[dict[str, Any]], dict[str, str]]:
    def execute(arguments: dict[str, Any]) -> dict[str, str]:
        source = Path(arguments["source"]).expanduser()
        output_value = str(arguments.get("output") or "").strip()
        if output_value:
            output = Path(output_value).expanduser()
        else:
            stem = source.stem if source.is_file() else (source.name or "output")
            suffix = ".docx" if capability_name == "toolkit.pdf_to_docx" else ".pdf"
            output = output_dir_for(category) / f"{stem}{suffix}"
        if capability_name == "toolkit.split_pdf":
            output_dir = Path(output_value).expanduser() if output_value else output_dir_for(category)
            result = operation(source, output_dir, source.stem)
            return {"status": "ok", "output_count": str(len(result)), "output_dir": str(output_dir)}
        if capability_name == "toolkit.ocr_pdf":
            result = operation(source, output, str(arguments.get("language") or "eng"))
        elif capability_name == "toolkit.pdf_to_docx":
            result = operation(
                source,
                output,
                ocr_first=bool(arguments.get("ocr_first", False)),
                language=str(arguments.get("language") or "eng"),
            )
        else:
            result = operation(source, output)
        return {"status": "ok", "output": str(result)}

    return execute

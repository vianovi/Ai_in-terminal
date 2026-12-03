"""Friendly interactive entry point for local image and PDF tasks."""
from __future__ import annotations

from pathlib import Path
import subprocess
from typing import Any

from system_logic.commands.toolkit.documents import (
    default_output_dir,
    images_to_pdf,
    merge_pdfs,
    ocr_pdf,
    pdf_to_docx,
    split_pdf,
)
from system_logic.terminal.ansi import print_brief_error, print_info, print_success, prompt_text


def handle(argv: list[str], _cfg: dict[str, Any]) -> int:
    try:
        return _handle(argv)
    except KeyboardInterrupt:
        print_brief_error("Dibatalkan")
        return 130


def _handle(argv: list[str]) -> int:
    if argv and argv[0] in ("-h", "--help", "help"):
        print_help()
        return 0
    print_help()
    choice = prompt_text("Pilih tool [1-5 / q] › ").strip().lower()
    if choice in {"q", "quit", "exit", "0"}:
        return 0
    if choice not in {"1", "2", "3", "4", "5"}:
        print_brief_error("Pilihan tidak dikenal.")
        return 2

    source_text = prompt_text("Path file/folder sumber › ").strip()
    if not source_text:
        print_info("Dibatalkan; belum ada sumber yang dipilih.")
        return 0
    source = Path(source_text).expanduser()
    if not source.exists():
        print_brief_error(f"Sumber tidak ditemukan: {source}")
        return 2

    category = "media" if choice == "1" else "documents"
    default_name = source.stem if source.is_file() else source.name
    default_name = default_name.strip() or ("images" if choice == "1" else "merged")
    default_dir = default_output_dir(category)
    try:
        if choice == "5":
            custom_name = prompt_text(f"Awalan nama halaman [{default_name}] › ").strip()
            location = prompt_text(f"Folder output [{default_dir}] › ").strip()
            output_dir = Path(location).expanduser() if location else default_dir
            split_results = split_pdf(source, output_dir, custom_name or default_name)
            print_success(f"Selesai: {len(split_results)} file dibuat di {output_dir}")
            return 0

        ocr_first = False
        ocr_language = "eng"
        if choice == "4":
            ocr_first = prompt_text("PDF hasil scan? Jalankan OCR lokal dahulu? [y/N] › ").strip().lower() in {"y", "yes", "ya"}
            if ocr_first:
                ocr_language = prompt_text("Bahasa OCR [eng] › ").strip() or "eng"
        suffix = ".docx" if choice == "4" else ".pdf"
        suggested_name = f"{default_name}-searchable" if choice == "3" else default_name
        custom_name = prompt_text(f"Nama output [{suggested_name}{suffix}] › ").strip()
        name = _safe_filename(custom_name or suggested_name, suffix) + suffix
        location = prompt_text(f"Folder output [{default_dir}] › ").strip()
        output_dir = Path(location).expanduser() if location else default_dir
        output = output_dir / name
        if choice == "1":
            result_path = images_to_pdf(source, output)
        elif choice == "2":
            result_path = merge_pdfs(source, output)
        elif choice == "3":
            language = prompt_text("Bahasa OCR [eng] › ").strip() or "eng"
            result_path = ocr_pdf(source, output, language)
        else:
            result_path = pdf_to_docx(
                source, output, ocr_first=ocr_first, language=ocr_language
            )
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as ex:
        print_brief_error(str(ex))
        return 2
    print_success(f"Selesai: {result_path}")
    return 0


def print_help() -> None:
    print_info("Toolkit Media & Dokumen · pemrosesan lokal")
    print("\n  1  Ubah satu gambar atau seluruh folder gambar menjadi PDF")
    print("  2  Merge beberapa PDF, termasuk semua PDF di satu folder")
    print("  3  OCR PDF dengan Tesseract lokal (PDF tidak diunggah)")
    print("  4  Konversi PDF ke Word/DOCX secara lokal (memerlukan pdf2docx)")
    print("  5  Pisahkan PDF menjadi satu file per halaman")
    print("  q  Kembali")
    print("\n  Format gambar : JPG/JPEG, PNG, WebP, BMP, TIFF")
    print("  Output default: Documents/ai-astnt_documents")
    print("  Nama dan folder output dapat dikosongkan untuk memakai default.\n")


def _safe_filename(value: str, suffix: str = ".pdf") -> str:
    clean = "".join("_" if char in "/\\\0" or ord(char) < 32 else char for char in value)
    clean = clean.strip(" .")[:150]
    if not clean or clean in {".", ".."}:
        return "output"
    if clean.lower().endswith(suffix):
        clean = clean[: -len(suffix)]
    return clean

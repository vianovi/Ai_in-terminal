"""Read bounded, local source metadata for the conversion wizard."""
from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PdfSummary:
    title: str = ""
    pages: int | None = None
    text_sample: bool | None = None
    sampled_pages: int = 0
    note: str = ""


def inspect_pdf(source: Path) -> PdfSummary:
    """Inspect metadata and at most three pages; never upload document contents."""
    with source.open("rb") as stream:
        if b"%PDF-" not in stream.read(1024):
            raise ValueError("File berekstensi PDF tetapi header PDF tidak ditemukan.")
    pdfinfo = shutil.which("pdfinfo")
    if not pdfinfo:
        return PdfSummary(note="Detail halaman belum tersedia: pdfinfo belum terpasang.")
    env = {**os.environ, "LC_ALL": "C"}
    try:
        result = subprocess.run(
            [pdfinfo, str(source)], capture_output=True, text=True, errors="replace",
            timeout=20, check=False, env=env,
        )
    except subprocess.TimeoutExpired:
        return PdfSummary(note="Pemeriksaan metadata melewati batas waktu; jenis isi belum diketahui.")
    if result.returncode:
        raise ValueError("PDF tidak dapat dibaca; file mungkin rusak atau dilindungi kata sandi.")
    metadata = dict(line.split(":", 1) for line in result.stdout.splitlines() if ":" in line)
    pages_text = metadata.get("Pages", "").strip()
    pages = int(pages_text) if pages_text.isdigit() else None
    title = metadata.get("Title", "").strip()
    if metadata.get("Encrypted", "").strip().startswith("yes"):
        raise ValueError("PDF dilindungi enkripsi. Gunakan salinan tanpa enkripsi untuk konversi.")
    pdftotext = shutil.which("pdftotext")
    sample_count = min(pages, 3) if pages else 3
    if not pdftotext:
        return PdfSummary(title, pages, note="Jenis isi belum diketahui: pdftotext belum terpasang.")
    try:
        result = subprocess.run(
            [pdftotext, "-f", "1", "-l", str(sample_count), "-enc", "UTF-8", str(source), "-"],
            capture_output=True, text=True, errors="replace", timeout=20, check=False, env=env,
        )
    except subprocess.TimeoutExpired:
        return PdfSummary(title, pages, note="Pemeriksaan teks melewati batas waktu; jenis isi belum diketahui.")
    if result.returncode:
        return PdfSummary(title, pages, note="Sampel teks tidak terbaca; jenis isi belum dapat ditentukan.")
    return PdfSummary(title, pages, bool(result.stdout.strip()), sample_count)

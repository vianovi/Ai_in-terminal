"""Offline image/PDF operations with safe, deterministic output handling."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
_AUDIO_SUFFIXES = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma", ".aiff", ".alac"}
_VIDEO_SUFFIXES = {".mp4", ".m4v", ".mkv", ".mov", ".avi", ".webm", ".mpeg", ".mpg", ".ts", ".wmv", ".3gp"}
_DOCUMENT_SUFFIXES = {".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".csv"}


def default_output_dir(category: str) -> Path:
    safe_category = "".join(ch for ch in category.lower() if ch.isalnum() or ch in "_-")
    roots = {
        "documents": "Documents",
        "document": "Documents",
        "media": "Videos",
        "video": "Videos",
        "audio": "Music",
        "music": "Music",
        "thumbnails": "Pictures",
        "image": "Pictures",
        "images": "Pictures",
        "picture": "Pictures",
        "pictures": "Pictures",
        "downloads": "Downloads",
    }
    root_name = roots.get(safe_category, "Downloads")
    if not safe_category:
        raise ValueError("Kategori output tidak valid.")
    return Path.home() / root_name / f"ai-astnt_{safe_category}"


def download_category(filename: str, content_type: str = "") -> str:
    """Choose a user library folder from a downloaded file's extension/MIME."""
    suffix = Path(filename).suffix.lower()
    mime = content_type.split(";", 1)[0].strip().lower()
    if suffix in IMAGE_SUFFIXES or mime.startswith("image/"):
        return "images"
    if suffix in _AUDIO_SUFFIXES or mime.startswith("audio/"):
        return "audio"
    if suffix in _VIDEO_SUFFIXES or mime.startswith("video/"):
        return "video"
    if suffix in _DOCUMENT_SUFFIXES or mime in {"application/pdf", "application/msword"}:
        return "documents"
    return "downloads"


def collect_images(source: str | Path) -> list[Path]:
    path = Path(source).expanduser()
    if path.is_file():
        candidates = [path]
    elif path.is_dir():
        candidates = [item for item in path.iterdir() if item.is_file()]
    else:
        raise FileNotFoundError(f"File/folder tidak ditemukan: {path}")
    images = sorted(
        (item for item in candidates if item.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda item: item.name.casefold(),
    )
    if not images:
        raise ValueError("Tidak ada file gambar yang didukung di lokasi tersebut.")
    if path.is_file() and len(images) != 1:
        raise ValueError("Sumber file bukan format gambar yang didukung.")
    return images


def images_to_pdf(source: str | Path, output: str | Path) -> Path:
    images = collect_images(source)
    destination = Path(output).expanduser()
    if destination.suffix.lower() != ".pdf":
        raise ValueError("Nama output harus berakhiran .pdf.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".ai-term-", suffix=".pdf", dir=destination.parent)
    os.close(fd)
    temporary = Path(temp_name)
    try:
        try:
            from PIL import Image
        except ImportError as ex:
            raise RuntimeError("Konversi gambar memerlukan Pillow (PIL).") from ex
        pages = []
        for image_path in images:
            with Image.open(image_path) as image:
                frame = image.convert("RGB")
                pages.append(frame.copy())
        first, *remaining = pages
        first.save(
            temporary,
            format="PDF",
            save_all=True,
            append_images=remaining,
            resolution=150.0,
        )
        _publish_without_overwrite(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
        for page in locals().get("pages", []):
            page.close()
    return destination


def collect_pdfs(source: str | Path) -> list[Path]:
    path = Path(source).expanduser()
    if path.is_file():
        candidates = [path]
    elif path.is_dir():
        candidates = [item for item in path.iterdir() if item.is_file()]
    else:
        raise FileNotFoundError(f"File/folder tidak ditemukan: {path}")
    pdfs = sorted(
        (item for item in candidates if item.suffix.lower() == ".pdf"),
        key=lambda item: item.name.casefold(),
    )
    if len(pdfs) < 2:
        raise ValueError("Merge memerlukan minimal dua file PDF.")
    return pdfs


def merge_pdfs(source: str | Path, output: str | Path) -> Path:
    pdfs = collect_pdfs(source)
    destination = Path(output).expanduser()
    if destination.suffix.lower() != ".pdf":
        raise ValueError("Nama output harus berakhiran .pdf.")
    pdfunite = shutil.which("pdfunite")
    if not pdfunite:
        raise RuntimeError("Program pdfunite belum terpasang (paket poppler-utils).")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".ai-term-", suffix=".pdf", dir=destination.parent)
    os.close(fd)
    temporary = Path(temp_name)
    temporary.unlink()
    try:
        proc = subprocess.run(
            [pdfunite, *(str(path) for path in pdfs), str(temporary)],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0 or not temporary.is_file():
            detail = (proc.stderr or proc.stdout or "pdfunite gagal.").strip()
            raise RuntimeError(detail[:500])
        _publish_without_overwrite(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def ocr_pdf(source: str | Path, output: str | Path, language: str = "eng") -> Path:
    """Build a searchable PDF using local Tesseract + Poppler binaries only."""
    source_path = _require_pdf(source)
    destination = _new_destination(output, source_path)
    pdfinfo = _require_binary("pdfinfo", "paket poppler-utils")
    tesseract = _require_binary("tesseract", "Tesseract OCR")
    ocrmypdf = shutil.which("ocrmypdf")
    pdftoppm = shutil.which("pdftoppm")
    pdfunite = shutil.which("pdfunite")
    if not ocrmypdf:
        if not pdftoppm:
            raise RuntimeError("Program pdftoppm belum tersedia; pasang paket poppler-utils.")
        if not pdfunite:
            raise RuntimeError("Program pdfunite belum tersedia; pasang paket poppler-utils.")
    if not language or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_+.-" for char in language):
        raise ValueError("Kode bahasa OCR tidak valid.")
    info = subprocess.run(
        [pdfinfo, str(source_path)], capture_output=True, text=True, timeout=20, check=False
    )
    if info.returncode:
        raise RuntimeError((info.stderr or "PDF tidak dapat dibaca.").strip()[:500])
    pages = _pdf_page_count(info.stdout)
    if pages < 1 or pages > 200:
        raise ValueError(f"OCR hanya menerima PDF 1–200 halaman; dokumen ini {pages} halaman.")
    languages = subprocess.run(
        [tesseract, "--list-langs"], capture_output=True, text=True, timeout=20, check=False
    )
    installed = set((languages.stdout + languages.stderr).split())
    if any(code not in installed for code in language.split("+")):
        raise RuntimeError(f"Data bahasa Tesseract belum terpasang: {language}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    if ocrmypdf:
        fd, temp_output = tempfile.mkstemp(prefix=".ai-term-", suffix=".pdf", dir=destination.parent)
        os.close(fd)
        temporary = Path(temp_output)
        temporary.unlink()
        try:
            result = subprocess.run(
                [
                    ocrmypdf,
                    "--skip-text",
                    "--rotate-pages",
                    "--deskew",
                    "--jobs",
                    "1",
                    "-l",
                    language,
                    str(source_path),
                    str(temporary),
                ],
                capture_output=True,
                text=True,
                timeout=1200,
                check=False,
            )
            if result.returncode or not temporary.is_file():
                raise RuntimeError((result.stderr or "OCRmyPDF gagal memproses dokumen.").strip()[:500])
            _publish_without_overwrite(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return destination

    with tempfile.TemporaryDirectory(prefix="ai-term-ocr-") as temp_name:
        work = Path(temp_name)
        raster_prefix = work / "page"
        raster = subprocess.run(
                [pdftoppm or "pdftoppm", "-r", "220", "-png", str(source_path), str(raster_prefix)],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if raster.returncode:
            raise RuntimeError((raster.stderr or "Gagal merender halaman PDF.").strip()[:500])
        images = sorted(work.glob("page-*.png"), key=_trailing_number)
        if len(images) != pages:
            raise RuntimeError(f"PDF renderer menghasilkan {len(images)} dari {pages} halaman.")
        ocr_pages: list[Path] = []
        for number, image_path in enumerate(images, start=1):
            base = work / f"ocr-{number:04d}"
            result = subprocess.run(
                [tesseract, str(image_path), str(base), "-l", language, "pdf"],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            page_pdf = base.with_suffix(".pdf")
            if result.returncode or not page_pdf.is_file():
                raise RuntimeError((result.stderr or f"OCR halaman {number} gagal.").strip()[:500])
            ocr_pages.append(page_pdf)
        fd, temp_output = tempfile.mkstemp(prefix=".ai-term-", suffix=".pdf", dir=destination.parent)
        os.close(fd)
        temporary = Path(temp_output)
        temporary.unlink()
        try:
            merged = subprocess.run(
                [pdfunite or "pdfunite", *(str(page) for page in ocr_pages), str(temporary)],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            if merged.returncode or not temporary.is_file():
                raise RuntimeError((merged.stderr or "Gagal menyatukan hasil OCR.").strip()[:500])
            _publish_without_overwrite(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination


def pdf_to_docx(
    source: str | Path,
    output: str | Path,
    *,
    ocr_first: bool = False,
    language: str = "eng",
) -> Path:
    """Convert digital PDF layout, or write local OCR text as editable Word paragraphs."""
    source_path = _require_pdf(source)
    destination = _new_destination(output, source_path, suffix=".docx")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".ai-term-", suffix=".docx", dir=destination.parent)
    os.close(fd)
    temporary = Path(temp_name)
    temporary.unlink()
    try:
        if ocr_first:
            _ocr_text_to_docx(source_path, temporary, language)
        else:
            try:
                from pdf2docx import Converter  # type: ignore[import-not-found, import-untyped]
            except ImportError as ex:
                raise RuntimeError("PDF ke Word memerlukan pdf2docx. Pasang dependensi Toolkit terlebih dahulu.") from ex
            _convert_docx(Converter, source_path, temporary)
        if not temporary.is_file():
            raise RuntimeError("Konverter tidak menghasilkan file DOCX.")
        _publish_without_overwrite(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def _ocr_text_to_docx(source: Path, output: Path, language: str) -> None:
    """Read the OCR text layer instead of passing scanned page images to pdf2docx."""
    try:
        from docx import Document
    except ImportError as ex:
        raise RuntimeError("Word dengan OCR memerlukan python-docx. Pasang dependensi Toolkit terlebih dahulu.") from ex
    pdftotext = _require_binary("pdftotext", "paket poppler-utils")
    with tempfile.TemporaryDirectory(prefix="ai-term-docx-ocr-") as work_name:
        work = Path(work_name)
        searchable = ocr_pdf(source, work / "searchable.pdf", language)
        extracted = work / "text.txt"
        result = subprocess.run(
            [pdftotext, "-layout", "-enc", "UTF-8", str(searchable), str(extracted)],
            capture_output=True, text=True, timeout=120, check=False,
        )
        if result.returncode or not extracted.is_file():
            raise RuntimeError("Teks hasil OCR tidak dapat diekstrak; file Word tidak dibuat.")
        text = extracted.read_text(encoding="utf-8")
        # Form-feed boundaries identify source pages; remove only Poppler's final delimiter.
        pages = text.split("\f")
        if len(pages) > 1 and not pages[-1].strip():
            pages.pop()
        # Remove controls disallowed by XML 1.0 while preserving Unicode, tabs and newlines.
        pages = ["".join(char for char in page if char in "\t\n\r" or
                 0x20 <= ord(char) <= 0xD7FF or 0xE000 <= ord(char) <= 0xFFFD or
                 0x10000 <= ord(char) <= 0x10FFFF) for page in pages]
        if not any(page.strip() for page in pages):
            raise RuntimeError("OCR tidak menemukan teks yang dapat dibaca. Cek bahasa dan kejelasan scan; file Word tidak dibuat.")
        document = Document()
        for index, page in enumerate(pages):
            if index:
                document.add_page_break()
            for paragraph in page.strip().split("\n\n"):
                if paragraph.strip():
                    document.add_paragraph(paragraph.strip())
        document.save(str(output))


def _convert_docx(converter_class: Any, source: Path, output: Path) -> None:
    converter = converter_class(str(source))
    try:
        converter.convert(str(output), start=0, end=None)
    finally:
        converter.close()


def split_pdf(
    source: str | Path, output_dir: str | Path, name_prefix: str | None = None
) -> list[Path]:
    """Split a PDF into single-page files, preserving the source document."""
    source_path = _require_pdf(source)
    destination_dir = Path(output_dir).expanduser()
    pdfseparate = _require_binary("pdfseparate", "paket poppler-utils")
    destination_dir.mkdir(parents=True, exist_ok=True)
    prefix = _safe_stem(name_prefix or source_path.stem)
    with tempfile.TemporaryDirectory(prefix="ai-term-split-") as temp_name:
        template = Path(temp_name) / "page-%d.pdf"
        result = subprocess.run(
            [pdfseparate, str(source_path), str(template)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if result.returncode:
            raise RuntimeError((result.stderr or "Gagal memisahkan halaman PDF.").strip()[:500])
        pages = sorted(Path(temp_name).glob("page-*.pdf"), key=_trailing_number)
        if not pages:
            raise RuntimeError("PDF tidak memiliki halaman yang bisa dipisahkan.")
        targets = [destination_dir / f"{prefix}-{index:03d}.pdf" for index in range(1, len(pages) + 1)]
        collisions = [str(path) for path in targets if path.exists()]
        if collisions:
            raise FileExistsError(f"Output sudah ada: {collisions[0]}")
        published: list[Path] = []
        try:
            for page, target in zip(pages, targets):
                _publish_without_overwrite(page, target)
                published.append(target)
        except Exception:
            for target in published:
                target.unlink(missing_ok=True)
            raise
    return targets


def _require_pdf(source: str | Path) -> Path:
    path = Path(source).expanduser()
    if not path.is_file() or path.suffix.lower() != ".pdf":
        raise ValueError(f"Sumber harus file PDF yang ada: {path}")
    return path


def _new_destination(output: str | Path, source: Path, suffix: str = ".pdf") -> Path:
    destination = Path(output).expanduser()
    if destination.suffix.lower() != suffix:
        raise ValueError(f"Nama output harus berakhiran {suffix}.")
    if destination.resolve() == source.resolve():
        raise ValueError("Output tidak boleh menimpa file sumber.")
    return destination


def _require_binary(name: str, package: str) -> str:
    binary = shutil.which(name)
    if not binary:
        raise RuntimeError(f"Program {name} belum tersedia; pasang {package} untuk fitur ini.")
    return binary


def _pdf_page_count(info: str) -> int:
    for line in info.splitlines():
        if line.strip().lower().startswith("pages:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError as ex:
                raise RuntimeError("Jumlah halaman PDF tidak terbaca.") from ex
    raise RuntimeError("Metadata PDF tidak memuat jumlah halaman.")


def _trailing_number(path: Path) -> int:
    suffix = path.stem.rsplit("-", 1)[-1]
    try:
        return int(suffix)
    except ValueError:
        return 0


def _safe_stem(value: str) -> str:
    stem = "".join("_" if char in "/\\\0" or ord(char) < 32 else char for char in value)
    return stem.strip(" .")[:120] or "document"


def _publish_without_overwrite(temporary: Path, destination: Path) -> None:
    """Publish atomically without replacing an existing user file."""
    try:
        os.link(temporary, destination)
    except FileExistsError as ex:
        raise FileExistsError(f"Output sudah ada: {destination}") from ex
    temporary.unlink()

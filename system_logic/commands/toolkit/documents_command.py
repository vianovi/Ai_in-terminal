"""Source-first interactive conversion of local images and PDFs."""
from __future__ import annotations

from pathlib import Path
from importlib.util import find_spec
import shutil
import subprocess
from typing import Any

from rich.console import Console

from system_logic.commands.toolkit.document_source import inspect_pdf
from system_logic.commands.toolkit.documents import (
    IMAGE_SUFFIXES, default_output_dir, images_to_pdf, merge_pdfs,
    ocr_pdf, pdf_to_docx, split_pdf,
)
from system_logic.commands.toolkit.presentation import field, section
from system_logic.terminal.ansi import print_brief_error, print_info, print_success, prompt_text


TOOLS = {
    "word": ("PDF → Word (.docx)", "Untuk PDF dengan teks yang bisa dipilih. Mencoba mempertahankan tata letak; hasil mungkin perlu dirapikan."),
    "word-ocr": ("PDF scan → Word dengan OCR (.docx)", "Membaca tulisan pada scan menjadi paragraf Word yang bisa diedit, dengan pemisah halaman. Mode teks: gambar dan tata letak tabel asli tidak dipertahankan; ejaan OCR perlu diperiksa."),
    "searchable": ("PDF → PDF searchable (.pdf)", "Menambahkan teks OCR agar PDF bisa dicari/disalin. Hasil tetap PDF, bukan Word."),
    "split": ("Pisahkan halaman PDF", "Membuat satu PDF untuk setiap halaman; dokumen sumber tetap utuh."),
    "images": ("Gambar → PDF (.pdf)", "Satu gambar atau seluruh gambar dalam folder menjadi satu PDF, urut berdasarkan nama file."),
    "merge": ("Gabungkan PDF (.pdf)", "Menggabungkan semua PDF dalam folder, urut berdasarkan nama file; minimal dua PDF."),
}


def handle(argv: list[str], _cfg: dict[str, Any]) -> int:
    try:
        return _handle(argv)
    except (KeyboardInterrupt, EOFError):
        print_info("Dibatalkan.")
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as ex:
        print_brief_error(str(ex))
        return 2


def _handle(argv: list[str]) -> int:
    if any(arg in {"-h", "--help"} for arg in argv) or argv == ["help"]:
        print_help()
        return 0
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print_brief_error('Gunakan: toolkit convert ["file atau folder"]. Lihat toolkit convert --help.')
        return 2
    print_info("Toolkit Convert · pilih sumber → pilih hasil → simpan")
    source_text = argv[0] if argv else _unquote(prompt_text("File/folder sumber (Enter = batal) › ").strip())
    if not source_text:
        print_info("Dibatalkan; sumber belum dipilih.")
        return 0
    source = Path(source_text).expanduser().resolve()
    if not source.exists():
        raise ValueError(f"Sumber tidak ditemukan: {source}\nNama relatif dicari dari direktori aktif: {Path.cwd()}")
    section("1 · INFORMASI SUMBER")
    field("Nama", source.name)
    field("Lokasi", str(source.parent))
    pages = None
    if source.is_dir():
        children = [item for item in source.iterdir() if item.is_file()]
        image_count = sum(item.suffix.lower() in IMAGE_SUFFIXES for item in children)
        pdf_count = sum(item.suffix.lower() == ".pdf" for item in children)
        field("Jenis", "Folder (tanpa subfolder)")
        field("Isi", f"{image_count} gambar · {pdf_count} PDF")
        field("Diabaikan", f"{len(children) - image_count - pdf_count} file berformat lain")
        field("Urutan", "Nama file, A–Z; gunakan awalan 01, 02, … untuk mengatur urutan")
        operations = (["images"] if image_count else []) + (["merge"] if pdf_count >= 2 else [])
        if pdf_count == 1:
            print_info("Untuk mengolah satu PDF, jalankan convert dengan nama file PDF tersebut.")
    elif source.is_file():
        field("Format", (source.suffix.lstrip(".") or "tanpa ekstensi").upper() + " (berdasarkan ekstensi)")
        size = source.stat().st_size
        field("Ukuran", f"{size / 1024:.1f} KB" if size < 1024 ** 2 else f"{size / 1024 ** 2:.1f} MB")
        if source.suffix.lower() == ".pdf":
            field("Jenis", "Dokumen PDF")
            with Console().status("Membaca informasi PDF secara lokal…"):
                summary = inspect_pdf(source)
            pages = summary.pages
            if summary.title:
                field("Judul PDF", summary.title)
            field("Halaman", str(pages) if pages is not None else "Belum diketahui")
            if summary.text_sample is not None:
                field("Isi", ("Teks terdeteksi" if summary.text_sample else "Tidak ditemukan teks; mungkin scan/gambar") + f" pada {summary.sampled_pages} halaman awal")
                field("Saran", "Coba PDF → Word biasa lebih dulu." if summary.text_sample else "Untuk hasil Word, pilih PDF scan → Word dengan OCR.")
                field("Catatan", "Pemeriksaan sampel, bukan jaminan seluruh halaman memiliki jenis isi yang sama.")
            elif summary.note:
                field("Catatan", summary.note)
            operations = ["word", "word-ocr", "searchable", "split"]
        elif source.suffix.lower() in IMAGE_SUFFIXES:
            field("Jenis", "Gambar")
            operations = ["images"]
        else:
            operations = []
    else:
        raise ValueError("Sumber harus berupa file biasa atau folder.")
    if not operations:
        raise ValueError("Tidak ada tool yang sesuai. Gunakan PDF, gambar, atau folder berisi gambar/minimal dua PDF.")

    section("2 · PILIH HASIL")
    availability = {operation: _missing_requirements(operation, pages) for operation in operations}
    for index, operation in enumerate(operations, 1):
        title, description = TOOLS[operation]
        field(str(index), title)
        field("Kegunaan", description)
        if availability[operation]:
            field("Belum siap", "; ".join(availability[operation]))
        print()
    field("q", "Batalkan")
    while True:
        choice = prompt_text(f"Pilihan [1-{len(operations)}, Enter/q = batal] › ").strip().lower()
        if choice in {"q", "quit", "exit", "0", ""}:
            return 0
        if choice.isascii() and choice.isdigit() and 1 <= int(choice) <= len(operations):
            operation = operations[int(choice) - 1]
            if availability[operation]:
                print_info("Tool belum siap: " + "; ".join(availability[operation]))
                print_info("Pilih tool lain atau q untuk keluar. Detail dependensi: toolkit convert --help.")
                continue
            break
        print_brief_error("Pilih nomor yang ditampilkan atau q untuk batal.")
    operation = operations[int(choice) - 1]
    language = "eng"
    if operation in {"word-ocr", "searchable"}:
        language = _choose_ocr_language()

    section("3 · SIMPAN HASIL")
    default_dir = default_output_dir("documents")
    suffix = ".docx" if operation in {"word", "word-ocr"} else ".pdf"
    suggested = source.stem if source.is_file() else source.name
    if operation == "searchable":
        suggested += "-searchable"
    elif operation == "word-ocr":
        suggested += "-ocr"
    elif operation == "merge":
        suggested += "-merged"
    label = "Awalan nama halaman" if operation == "split" else "Nama file tanpa ekstensi"
    name = _safe_filename(prompt_text(f"{label} [{suggested}] › ").strip() or suggested, suffix)
    location = _unquote(prompt_text(f"Folder tujuan [{default_dir}] › ").strip())
    output_dir = Path(location).expanduser().resolve() if location else default_dir
    output = output_dir / (name + suffix)
    if output_dir.exists() and not output_dir.is_dir():
        raise ValueError(f"Tujuan bukan folder: {output_dir}")
    if operation != "split" and output.exists():
        raise ValueError(f"File hasil sudah ada: {output}. Pilih nama lain; file lama tidak ditimpa.")
    section("RINGKASAN")
    field("Aksi", TOOLS[operation][0])
    field("Hasil", str(output_dir / (name + "-001.pdf, …")) if operation == "split" else str(output))
    if operation in {"word-ocr", "searchable"}:
        field("Bahasa OCR", language)
    print_info("Memproses dokumen secara lokal…" + (" OCR dapat memerlukan beberapa menit." if operation in {"word-ocr", "searchable"} else ""))
    if operation == "split":
        with Console().status("Memisahkan halaman PDF…"):
            results = split_pdf(source, output_dir, name)
        print_success(f"Selesai · {len(results)} file PDF dibuat")
        print(f"Folder hasil: {output_dir}")
        return 0
    with Console().status(TOOLS[operation][0] + " · sedang diproses…"):
        if operation == "images":
            result = images_to_pdf(source, output)
        elif operation == "merge":
            result = merge_pdfs(source, output)
        elif operation == "searchable":
            result = ocr_pdf(source, output, language)
        else:
            result = pdf_to_docx(source, output, ocr_first=operation == "word-ocr", language=language)
    print_success(f"Selesai · {result.suffix.lstrip('.').upper()} dibuat")
    # Keep the full path copyable instead of inserting whitespace mid-path.
    print(f"File hasil: {result}")
    return 0


def print_help() -> None:
    print_info("toolkit convert · konversi dokumen dan gambar secara lokal")
    section("PENGGUNAAN")
    print('  toolkit convert ["file atau folder"]')
    print('  toolkit convert "Jadwal dan Lokasi Ujian.pdf"')
    print('  toolkit convert ~/Documents/kumpulan-pdf')
    print('  toolkit convert --help')
    section("ALUR")
    print("  1. Nama file relatif dicari dari direktori terminal saat ini.")
    print("  2. Informasi sumber dan pilihan hasil yang sesuai ditampilkan.")
    print("  3. Pilih tool, nama hasil, dan folder tujuan. Enter memakai default.")
    print("  Tanpa argumen: sumber ditanyakan terlebih dahulu. q di menu = batal.")
    section("PILIHAN UNTUK PDF")
    for key in ("word", "word-ocr", "searchable", "split"):
        title, description = TOOLS[key]
        print(f"  {title}")
        field("Hasil", description)
    section("GAMBAR DAN FOLDER")
    print("  Gambar → PDF; folder gambar → satu PDF; folder ≥2 PDF → gabungan PDF.")
    print("  Gambar: JPG/JPEG, PNG, WebP, BMP, TIF/TIFF. Urutan folder: nama file.")
    section("DEPENDENSI")
    print("  Gambar → PDF: Pillow. PDF → Word biasa: pdf2docx.")
    print("  Word OCR: python-docx, Tesseract + data bahasa, poppler-utils; OCRmyPDF opsional.")
    print("  PDF searchable: Tesseract + data bahasa, poppler-utils; OCRmyPDF opsional.")
    print("  Merge/split: poppler-utils. Paket Python: requirements-toolkit.txt.")
    section("OUTPUT")
    print(f"  Default: {default_output_dir('documents')}")
    print("  File sumber dan file hasil yang sudah ada tidak ditimpa.")


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '\"'}:
        return value[1:-1]
    return value


def _missing_requirements(operation: str, pages: int | None) -> list[str]:
    missing = []
    package = {"images": "PIL", "word": "pdf2docx", "word-ocr": "docx"}.get(operation)
    if package and find_spec(package) is None:
        missing.append("Paket Python " + {"PIL": "Pillow", "docx": "python-docx"}.get(package, package) + " belum terpasang")
    binaries = {"merge": ["pdfunite"], "split": ["pdfseparate"]}.get(operation, [])
    if operation in {"word-ocr", "searchable"}:
        binaries = ["pdfinfo", "tesseract"]
        if not shutil.which("ocrmypdf"):
            binaries += ["pdftoppm", "pdfunite"]
        if operation == "word-ocr":
            binaries += ["pdftotext"]
        if pages is not None and not 1 <= pages <= 200:
            missing.append("OCR mendukung 1–200 halaman per file")
    absent = [name for name in binaries if not shutil.which(name)]
    if absent:
        missing.append("Program belum terpasang: " + ", ".join(absent))
    return missing


def _choose_ocr_language() -> str:
    tesseract = shutil.which("tesseract")
    if not tesseract:
        raise RuntimeError("Tesseract belum terpasang.")
    result = subprocess.run([tesseract, "--list-langs"], capture_output=True, text=True, timeout=20, check=False)
    if result.returncode:
        raise RuntimeError("Daftar bahasa Tesseract tidak dapat dibaca.")
    installed = sorted(set(line.strip() for line in result.stdout.splitlines() if line.strip() and not line.startswith("List of")) - {"osd"})
    if not installed:
        raise RuntimeError("Data bahasa OCR belum terpasang. Pasang data Tesseract bahasa Indonesia (ind) atau Inggris (eng).")
    languages = (["ind+eng"] if {"ind", "eng"} <= set(installed) else [])
    languages += [code for code in ("ind", "eng") if code in installed]
    languages += [code for code in installed if code not in {"ind", "eng"}]
    labels = {"ind+eng": "Indonesia + Inggris", "ind": "Indonesia", "eng": "Inggris"}
    section("BAHASA DALAM DOKUMEN")
    print("  Pilih bahasa tulisan pada dokumen; ini bukan fitur terjemahan.")
    for index, code in enumerate(languages, 1):
        field(str(index), labels.get(code, code) + (" · default" if index == 1 else ""))
    while True:
        choice = prompt_text("Bahasa [1; q = batal] › ").strip().lower() or "1"
        if choice == "q":
            raise KeyboardInterrupt
        if choice.isascii() and choice.isdigit() and 1 <= int(choice) <= len(languages):
            return languages[int(choice) - 1]
        if all(code in installed for code in choice.split("+")):
            return choice
        print_brief_error("Pilih nomor bahasa yang tersedia; tekan q untuk batal.")


def _safe_filename(value: str, suffix: str = ".pdf") -> str:
    clean = "".join("_" if char in "/\\\0" or ord(char) < 32 else char for char in value)
    clean = clean.strip(" .")[:150]
    if clean.lower().endswith(suffix):
        clean = clean[: -len(suffix)]
    return clean.strip(" .") or "output"

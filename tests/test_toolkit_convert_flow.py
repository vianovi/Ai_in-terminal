"""Conversion wizard regression cases; all data stays in temporary directories."""
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

from system_logic.commands.toolkit import document_source, documents_command as command


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(command, "default_output_dir", lambda _: tmp_path / "output")
    return tmp_path


@pytest.fixture
def scan(workspace):
    path = workspace / "Jadwal dan Lokasi Ujian _ MyUT Mahasiswa-ASLI.pdf"
    with Image.new("RGB", (1200, 400), "white") as page:
        ImageDraw.Draw(page).text((40, 60), "LOCAL DOCUMENT 2048", fill="black", font_size=48)
        page.save(path, "PDF", title="Jadwal Ujian", resolution=120)
    return path


def answers(monkeypatch, values):
    prompt = Mock(side_effect=values)
    monkeypatch.setattr(command, "prompt_text", prompt)
    return prompt


def test_relative_pdf_is_inspected_before_menu_without_reasking_path(scan, monkeypatch, capsys):
    prompt = answers(monkeypatch, ["q"])
    assert command.handle([scan.name], {}) == 0
    output = capsys.readouterr().out
    assert output.index("INFORMASI SUMBER") < output.index("PILIH HASIL")
    assert "Dokumen PDF" in output
    assert "PDF scan → Word dengan OCR (.docx)" in output
    assert "Hasil tetap PDF, bukan Word" in " ".join(output.split())
    assert "Gambar → PDF" not in output
    assert "Gabungkan PDF" not in output
    assert prompt.call_count == 1
    assert "Pilihan" in prompt.call_args.args[0]


def test_convert_dispatch_with_real_stdin_from_another_directory(scan):
    root = Path(__file__).resolve().parents[1]
    driver = (
        f"import sys; sys.path.insert(0, {str(root)!r}); "
        "from system_logic.commands.toolkit.command import handle; "
        "raise SystemExit(handle(sys.argv[1:], {}))"
    )
    result = subprocess.run(
        [sys.executable, "-c", driver, "convert", scan.name], cwd=scan.parent,
        input="q\n", capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "INFORMASI SUMBER" in result.stdout
    assert "File/folder sumber" not in result.stdout
    assert "PDF scan → Word dengan OCR (.docx)" in result.stdout


def test_interactive_source_is_asked_first_and_accepts_pasted_quotes(scan, monkeypatch):
    prompt = answers(monkeypatch, [f"'{scan.name}'", "q"])
    assert command.handle([], {}) == 0
    assert "File/folder sumber" in prompt.call_args_list[0].args[0]
    assert "Pilihan" in prompt.call_args_list[1].args[0]


def test_image_menu_and_real_pdf_output(workspace, monkeypatch, capsys):
    image = workspace / "Foto.png"
    with Image.new("RGB", (20, 20), "blue") as source:
        source.save(image)
    before = image.read_bytes()
    answers(monkeypatch, ["1", "", ""])
    assert command.handle([image.name], {}) == 0
    result = workspace / "output" / "Foto.pdf"
    assert result.read_bytes().startswith(b"%PDF-")
    assert image.read_bytes() == before
    output = capsys.readouterr().out
    assert "Gambar → PDF" in output
    assert "PDF scan → Word" not in output
    assert str(result) in output


def test_mixed_folder_only_offers_image_pdf_and_merge(scan, workspace, monkeypatch, capsys):
    (workspace / "second.pdf").write_bytes(scan.read_bytes())
    with Image.new("RGB", (20, 20)) as image:
        image.save(workspace / "01.png")
    (workspace / "notes.txt").write_text("ignore this")
    answers(monkeypatch, ["q"])
    assert command.handle([str(workspace)], {}) == 0
    output = capsys.readouterr().out
    assert "1 gambar · 2 PDF" in output
    assert "Gambar → PDF" in output
    assert "Gabungkan PDF" in output
    assert "PDF scan → Word" not in output


@pytest.mark.parametrize("name,content", [("bad.pdf", b"not a PDF"), ("notes.txt", b"notes")])
def test_invalid_or_unsupported_source_stops_before_menu(workspace, monkeypatch, capsys, name, content):
    (workspace / name).write_bytes(content)
    prompt = answers(monkeypatch, [])
    assert command.handle([name], {}) == 2
    prompt.assert_not_called()
    assert "PILIH HASIL" not in capsys.readouterr().out


def test_missing_relative_file_explains_current_directory(workspace, monkeypatch, capsys):
    prompt = answers(monkeypatch, [])
    assert command.handle(["tidak ada.pdf"], {}) == 2
    assert str(workspace) in capsys.readouterr().err
    prompt.assert_not_called()


def test_missing_word_engine_is_shown_before_output_questions(scan, monkeypatch, capsys):
    monkeypatch.setattr(command, "find_spec", lambda _: None)
    prompt = answers(monkeypatch, ["1", "q"])
    assert command.handle([scan.name], {}) == 0
    assert "pdf2docx belum terpasang" in capsys.readouterr().out
    assert all("Pilihan" in call.args[0] for call in prompt.call_args_list)


@pytest.mark.parametrize("choice,ocr,suffix", [("1", False, ".docx"), ("2", True, "-ocr.docx")])
def test_word_selection_routes_correct_mode_and_docx_output(scan, workspace, monkeypatch, choice, ocr, suffix):
    monkeypatch.setattr(command, "_missing_requirements", lambda *_: [])
    monkeypatch.setattr(command, "_choose_ocr_language", lambda: "ind+eng")
    convert = Mock(side_effect=lambda source, output, **kwargs: output)
    monkeypatch.setattr(command, "pdf_to_docx", convert)
    answers(monkeypatch, [choice, "", ""])
    assert command.handle([scan.name], {}) == 0
    convert.assert_called_once_with(
        scan, workspace / "output" / (scan.stem + suffix),
        ocr_first=ocr, language="ind+eng" if ocr else "eng",
    )


def test_installed_ocr_languages_are_numbered_and_invalid_choice_retries(monkeypatch, capsys):
    monkeypatch.setattr(command.shutil, "which", lambda _: "/fixture/tesseract")
    monkeypatch.setattr(command.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "List of available languages (2):\neng\nind\n", ""))
    answers(monkeypatch, ["99", ""])
    assert command._choose_ocr_language() == "ind+eng"
    assert "Indonesia + Inggris" in capsys.readouterr().out


@pytest.mark.skipif(not shutil.which("pdfinfo") or not shutil.which("pdftotext"), reason="Poppler not installed")
def test_real_scan_summary_has_page_count_title_and_scan_hint(scan):
    info = document_source.inspect_pdf(scan)
    assert info.pages == 1
    assert info.title == "Jadwal Ujian"
    assert info.text_sample is False


def test_text_pdf_recommends_regular_word_without_showing_document_text(scan, monkeypatch, capsys):
    monkeypatch.setattr(command, "inspect_pdf", lambda _: document_source.PdfSummary("Digital PDF", 7, True, 3))
    answers(monkeypatch, ["q"])
    assert command.handle([scan.name], {}) == 0
    output = capsys.readouterr().out
    assert "Coba PDF → Word biasa lebih dulu" in output
    assert "3 halaman awal" in output


def test_unknown_pdf_sample_does_not_claim_scanned_content(scan, monkeypatch, capsys):
    monkeypatch.setattr(command, "inspect_pdf", lambda _: document_source.PdfSummary(note="Detail belum tersedia"))
    answers(monkeypatch, ["q"])
    assert command.handle([scan.name], {}) == 0
    output = capsys.readouterr().out
    assert "Detail belum tersedia" in output
    assert "mungkin scan" not in output


def test_existing_output_is_not_overwritten(scan, workspace, monkeypatch):
    monkeypatch.setattr(command, "_missing_requirements", lambda *_: [])
    result = workspace / "output" / (scan.stem + ".docx")
    result.parent.mkdir()
    result.write_bytes(b"existing document")
    convert = Mock()
    monkeypatch.setattr(command, "pdf_to_docx", convert)
    answers(monkeypatch, ["1", "", ""])
    assert command.handle([scan.name], {}) == 2
    assert result.read_bytes() == b"existing document"
    convert.assert_not_called()


@pytest.mark.skipif(not all(shutil.which(name) for name in ("pdfinfo", "pdftotext", "pdftoppm", "pdfunite", "tesseract")), reason="OCR binaries not installed")
def test_real_searchable_pdf_wizard_preserves_source_and_produces_searchable_text(scan, workspace, monkeypatch):
    languages = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=True)
    if "eng" not in languages.stdout.split():
        pytest.skip("English OCR data not installed")
    before = scan.read_bytes()
    answers(monkeypatch, ["3", "eng", "", ""])
    assert command.handle([scan.name], {}) == 0
    result = workspace / "output" / (scan.stem + "-searchable.pdf")
    assert result.read_bytes().startswith(b"%PDF-")
    extracted = subprocess.run(["pdftotext", str(result), "-"], capture_output=True, text=True, check=True)
    assert "LOCAL DOCUMENT 2048" in extracted.stdout
    assert scan.read_bytes() == before

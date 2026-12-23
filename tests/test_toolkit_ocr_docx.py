"""Prove OCR Word output contains editable OOXML text, not page screenshots."""
import importlib.util
import shutil
import sys
import zipfile
from xml.etree import ElementTree

import pytest
from PIL import Image, ImageDraw

from system_logic.commands.toolkit.documents import pdf_to_docx


WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
HAS_OCR = all(shutil.which(name) for name in ("tesseract", "pdfinfo", "pdftoppm", "pdfunite", "pdftotext"))


@pytest.fixture
def scanned_pdf(tmp_path):
    first = Image.new("RGB", (1500, 500), "white")
    second = Image.new("RGB", (1500, 500), "white")
    ImageDraw.Draw(first).text((60, 70), "JADWAL UJIAN 2048", fill="black", font_size=56)
    ImageDraw.Draw(second).text((60, 70), "LOKASI KAMPUS 2049", fill="black", font_size=56)
    source = tmp_path / "Jadwal dan Lokasi.pdf"
    try:
        first.save(source, "PDF", save_all=True, append_images=[second], resolution=150)
    finally:
        first.close()
        second.close()
    return source


@pytest.mark.skipif(not HAS_OCR or importlib.util.find_spec("docx") is None, reason="OCR/Word dependencies not installed")
def test_scanned_pdf_produces_editable_word_text_on_each_page(scanned_pdf, tmp_path, monkeypatch):
    # OCR Word must not fall back to the image-only pdf2docx path.
    monkeypatch.setitem(sys.modules, "pdf2docx", None)
    before = scanned_pdf.read_bytes()
    output = pdf_to_docx(scanned_pdf, tmp_path / "hasil.docx", ocr_first=True, language="eng")
    with zipfile.ZipFile(output) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
        text = " ".join(node.text or "" for node in document.findall(".//w:t", WORD_NS))
        assert "JADWAL UJIAN 2048" in text
        assert "LOKASI KAMPUS 2049" in text
        assert document.findall('.//w:br[@w:type="page"]', WORD_NS)
        assert not any(name.startswith("word/media/") for name in archive.namelist())
    assert scanned_pdf.read_bytes() == before


@pytest.mark.skipif(not HAS_OCR or importlib.util.find_spec("docx") is None, reason="OCR/Word dependencies not installed")
def test_blank_scan_does_not_publish_an_empty_word_document(tmp_path):
    source = tmp_path / "blank.pdf"
    with Image.new("RGB", (1000, 400), "white") as page:
        page.save(source, "PDF", resolution=150)
    output = tmp_path / "blank.docx"
    with pytest.raises(RuntimeError, match="OCR tidak menemukan teks"):
        pdf_to_docx(source, output, ocr_first=True)
    assert not output.exists()
    assert not list(tmp_path.glob(".ai-term-*"))


@pytest.mark.skipif(importlib.util.find_spec("pdf2docx") is None or importlib.util.find_spec("fitz") is None, reason="PDF layout conversion dependencies not installed")
def test_regular_digital_pdf_to_word_retains_editable_text(tmp_path, monkeypatch):
    import fitz
    from system_logic.commands.toolkit import documents

    def unexpected_ocr(*args, **kwargs):
        raise AssertionError("Digital PDF conversion should not invoke OCR")

    monkeypatch.setattr(documents, "ocr_pdf", unexpected_ocr)
    source = tmp_path / "digital.pdf"
    with fitz.open() as document:
        page = document.new_page()
        page.insert_text((60, 60), "DIGITAL DOCUMENT 2048")
        document.save(source)
    output = pdf_to_docx(source, tmp_path / "digital.docx")
    with zipfile.ZipFile(output) as archive:
        document_xml = ElementTree.fromstring(archive.read("word/document.xml"))
        text = " ".join(node.text or "" for node in document_xml.findall(".//w:t", WORD_NS))
        assert "DIGITAL DOCUMENT 2048" in text


@pytest.mark.skipif(not HAS_OCR or importlib.util.find_spec("docx") is None, reason="OCR/Word dependencies not installed")
def test_interactive_word_ocr_selection_creates_editable_docx(scanned_pdf, tmp_path, monkeypatch):
    from system_logic.commands.toolkit import documents_command

    responses = iter(["2", "eng", "", ""])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(documents_command, "prompt_text", lambda _: next(responses))
    monkeypatch.setattr(documents_command, "default_output_dir", lambda _: tmp_path / "output")
    assert documents_command.handle([scanned_pdf.name], {}) == 0
    output = tmp_path / "output" / (scanned_pdf.stem + "-ocr.docx")
    with zipfile.ZipFile(output) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
        text = " ".join(node.text or "" for node in root.findall(".//w:t", WORD_NS))
        assert "JADWAL UJIAN 2048" in text
        assert "LOKASI KAMPUS 2049" in text

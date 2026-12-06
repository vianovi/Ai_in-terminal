from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.toolkit.documents import (
    collect_images,
    collect_pdfs,
    default_output_dir,
    images_to_pdf,
    merge_pdfs,
    ocr_pdf,
    pdf_to_docx,
    split_pdf,
)


class TestToolkitDocuments(unittest.TestCase):
    def setUp(self) -> None:
        from PIL import Image

        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.image_class = Image

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_image(self, path: Path, color: str) -> None:
        self.image_class.new("RGB", (12, 10), color).save(path)

    def test_directory_images_are_sorted_and_converted_to_one_pdf(self) -> None:
        source = self.root / "photos"
        source.mkdir()
        self._write_image(source / "02.png", "blue")
        self._write_image(source / "01.jpg", "red")
        (source / "ignore.txt").write_text("not an image")
        output = self.root / "out" / "photos.pdf"

        self.assertEqual([item.name for item in collect_images(source)], ["01.jpg", "02.png"])
        result = images_to_pdf(source, output)
        self.assertEqual(result, output)
        self.assertTrue(output.is_file())
        self.assertGreater(output.stat().st_size, 100)

    def test_existing_output_is_never_overwritten(self) -> None:
        image_path = self.root / "photo.jpg"
        self._write_image(image_path, "green")
        output = self.root / "photo.pdf"
        output.write_bytes(b"keep this")

        with self.assertRaises(FileExistsError):
            images_to_pdf(image_path, output)
        self.assertEqual(output.read_bytes(), b"keep this")

    @unittest.skipUnless(shutil.which("pdfunite"), "pdfunite/poppler is not installed")
    def test_folder_pdfs_merge_and_keep_inputs_unchanged(self) -> None:
        source = self.root / "pdfs"
        source.mkdir()
        first_image = self.root / "first.png"
        second_image = self.root / "second.png"
        self._write_image(first_image, "red")
        self._write_image(second_image, "blue")
        images_to_pdf(first_image, source / "02.pdf")
        images_to_pdf(second_image, source / "01.pdf")
        inputs_before = {path: path.read_bytes() for path in source.glob("*.pdf")}

        self.assertEqual([path.name for path in collect_pdfs(source)], ["01.pdf", "02.pdf"])
        output = merge_pdfs(source, self.root / "merged.pdf")

        self.assertTrue(output.is_file())
        self.assertEqual({path: path.read_bytes() for path in inputs_before}, inputs_before)

    def test_default_output_directory_uses_requested_category_prefix(self) -> None:
        with patch("system_logic.commands.toolkit.documents.Path.home", return_value=Path("/tmp/example")):
            self.assertEqual(
                default_output_dir("documents"), Path("/tmp/example/Documents/ai-astnt_documents")
            )

    def test_default_output_directory_uses_user_friendly_library_folders(self) -> None:
        with patch("system_logic.commands.toolkit.documents.Path.home", return_value=Path("/tmp/example")):
            self.assertEqual(default_output_dir("video"), Path("/tmp/example/Videos/ai-astnt_video"))
            self.assertEqual(default_output_dir("audio"), Path("/tmp/example/Music/ai-astnt_audio"))
            self.assertEqual(default_output_dir("images"), Path("/tmp/example/Pictures/ai-astnt_images"))
            self.assertEqual(default_output_dir("thumbnails"), Path("/tmp/example/Pictures/ai-astnt_thumbnails"))
            self.assertEqual(default_output_dir("unknown"), Path("/tmp/example/Downloads/ai-astnt_unknown"))

    def test_download_category_routes_common_extensions(self) -> None:
        from system_logic.commands.toolkit.documents import download_category

        self.assertEqual(download_category("photo.webp"), "images")
        self.assertEqual(download_category("song.flac"), "audio")
        self.assertEqual(download_category("clip.mkv"), "video")
        self.assertEqual(download_category("report.docx"), "documents")
        self.assertEqual(download_category("page.html", "text/html"), "downloads")

    @unittest.skipUnless(shutil.which("pdfseparate"), "pdfseparate/poppler is not installed")
    def test_pdf_split_creates_page_files_without_changing_source(self) -> None:
        source_image = self.root / "source.png"
        self._write_image(source_image, "cyan")
        source_pdf = images_to_pdf(source_image, self.root / "source.pdf")
        before = source_pdf.read_bytes()

        pages = split_pdf(source_pdf, self.root / "pages", "scan")

        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].name, "scan-001.pdf")
        self.assertEqual(source_pdf.read_bytes(), before)

    def test_ocr_missing_local_tool_reports_clear_dependency_error(self) -> None:
        source_image = self.root / "source.png"
        self._write_image(source_image, "black")
        source_pdf = images_to_pdf(source_image, self.root / "source.pdf")
        with patch("system_logic.commands.toolkit.documents.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "pdfinfo"):
                ocr_pdf(source_pdf, self.root / "searchable.pdf")
        self.assertFalse((self.root / "searchable.pdf").exists())

    @unittest.skipUnless(
        all(shutil.which(binary) for binary in ("pdfinfo", "pdftoppm", "tesseract", "pdfunite")),
        "local OCR toolchain is not installed",
    )
    def test_local_ocr_builds_searchable_pdf_from_fixture(self) -> None:
        source_image = self.root / "text.png"
        image = self.image_class.new("RGB", (700, 160), "white")
        from PIL import ImageDraw

        ImageDraw.Draw(image).text((24, 48), "LOCAL OCR FIXTURE 2048", fill="black")
        image.save(source_image)
        image.close()
        source_pdf = images_to_pdf(source_image, self.root / "text.pdf")
        source_before = source_pdf.read_bytes()

        result = ocr_pdf(source_pdf, self.root / "searchable.pdf", "eng")

        self.assertTrue(result.is_file())
        self.assertGreater(result.stat().st_size, 100)
        self.assertEqual(source_pdf.read_bytes(), source_before)

    def test_pdf_to_docx_missing_package_reports_local_dependency(self) -> None:
        source_image = self.root / "source.png"
        self._write_image(source_image, "black")
        source_pdf = images_to_pdf(source_image, self.root / "source.pdf")
        with patch.dict("sys.modules", {"pdf2docx": None}):
            with self.assertRaisesRegex(RuntimeError, "pdf2docx"):
                pdf_to_docx(source_pdf, self.root / "source.docx")
        self.assertFalse((self.root / "source.docx").exists())


if __name__ == "__main__":
    unittest.main()

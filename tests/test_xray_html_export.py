from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.xray.command import handle
from system_logic.commands.xray.html_exporter import generate_html_report
from system_logic.commands.xray.modules import file_forensics, net, osint, steg


class XrayExportTests(unittest.TestCase):
    def test_generate_html_report_basic(self) -> None:
        sample_result = {
            "module": "file",
            "subcommand": "entropy",
            "status": "ok",
            "title": "Entropy File",
            "summary": "Shannon entropy test",
            "target": "/tmp/test.bin",
            "generated_at": "2026-09-26T22:00:00Z",
            "findings": {
                "size_bytes": 1024,
                "entropy": {
                    "value": 7.85,
                    "display": "7.85 / 8.00 (98.13%)",
                    "percentage": 98.13,
                    "assessment": "Encrypted/Compressed/Packed",
                },
            },
            "warnings": ["Test warning"],
            "recommendations": ["Test recommendation"],
            "ai_interpretation": {
                "status": "ok",
                "text": "Solusi AI: File ini terindikasi memiliki entropy sangat tinggi.",
            },
        }

        html = generate_html_report(sample_result)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("XRAY Report", html)
        self.assertIn("7.85 / 8.00", html)
        self.assertIn("Solusi AI: File ini terindikasi memiliki entropy sangat tinggi.", html)
        self.assertIn("Test warning", html)

    def test_export_file_formats_via_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_file = tmp_path / "sample.txt"
            sample_file.write_bytes(b"Hello XRAY HTML Export Test\n" * 10)

            # Test HTML export via path suffix
            html_export_path = tmp_path / "report.html"
            code_html = handle(["file", "hash", str(sample_file), "--export", str(html_export_path)], {})
            self.assertEqual(code_html, 0)
            self.assertTrue(html_export_path.exists())
            html_content = html_export_path.read_text(encoding="utf-8")
            self.assertIn("<!DOCTYPE html>", html_content)
            self.assertIn("XRAY Report", html_content)

            # Test HTML export via --export-format html
            auto_html_path = tmp_path / "custom_report.html"
            code_fmt_html = handle(["file", "entropy", str(sample_file), "--export", str(auto_html_path), "--export-format", "html"], {})
            self.assertEqual(code_fmt_html, 0)
            self.assertTrue(auto_html_path.exists())
            self.assertIn("<!DOCTYPE html>", auto_html_path.read_text(encoding="utf-8"))

            # Test JSON export
            json_export_path = tmp_path / "report.json"
            code_json = handle(["file", "hash", str(sample_file), "--export", str(json_export_path)], {})
            self.assertEqual(code_json, 0)
            self.assertTrue(json_export_path.exists())
            self.assertIn('"status": "ok"', json_export_path.read_text(encoding="utf-8"))

            # Test TXT export
            txt_export_path = tmp_path / "report.txt"
            code_txt = handle(["file", "hash", str(sample_file), "--export", str(txt_export_path)], {})
            self.assertEqual(code_txt, 0)
            self.assertTrue(txt_export_path.exists())
            self.assertIn("XRAY FILE hash", txt_export_path.read_text(encoding="utf-8"))

    def test_steg_metadata_and_lsb_without_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dummy_img = tmp_path / "dummy.png"
            # Create simple PNG file bytes or text file acting as file
            dummy_img.write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
                b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            res_meta = steg.run("meta", [str(dummy_img)], {}, {})
            self.assertIn(res_meta["status"], ("ok", "warn"))

            res_detect = steg.run("detect", [str(dummy_img)], {}, {})
            self.assertIn(res_detect["status"], ("ok", "warn"))

    def test_file_entropy_visualization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_file = tmp_path / "high_entropy.bin"
            sample_file.write_bytes(bytes([i % 256 for i in range(5000)]))

            res = file_forensics.run("entropy", [str(sample_file)], {}, {})
            self.assertIn(res["status"], ("ok", "warn"))
            entropy_data = res["findings"]["entropy"]
            self.assertIn("display", entropy_data)
            self.assertIn("percentage", entropy_data)
            self.assertIn("visual_bar", entropy_data)

    def test_net_scan_concurrent(self) -> None:
        with patch.object(net, "_check_port", return_value=("tertutup_atau_terfilter", None)) as probe:
            res = net.run("scan", ["127.0.0.1"], {}, {})
        self.assertIn(res["status"], ("ok", "warn"))
        self.assertIn("results", res["findings"])
        self.assertTrue(probe.called)

    def test_osint_modules(self) -> None:
        res_ip = osint.run("ip", ["127.0.0.1"], {}, {})
        self.assertIn(res_ip["status"], ("ok", "warn"))


if __name__ == "__main__":
    unittest.main()

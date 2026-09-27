from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import system_logic.commands.xray.modules.file_forensics as file_forensics
from system_logic.commands.xray.modules.file_forensics import (
    _parse_strings_options,
    _extract_strings,
    _entropy_file,
    _hash_file,
    run,
)


class TestFileForensicsStringsParsing(unittest.TestCase):
    """Pengujian parsing argumen strings dan penanganan edge case iterasi."""

    def test_default_options(self) -> None:
        min_len, limit, warnings = _parse_strings_options([])
        self.assertEqual(min_len, 4)
        self.assertEqual(limit, 80)
        self.assertEqual(warnings, [])

    def test_valid_separate_options(self) -> None:
        min_len, limit, warnings = _parse_strings_options(["--min-len", "8", "--limit", "120"])
        self.assertEqual(min_len, 8)
        self.assertEqual(limit, 120)
        self.assertEqual(warnings, [])

    def test_valid_equals_options(self) -> None:
        min_len, limit, warnings = _parse_strings_options(["--min-len=12", "--limit=250"])
        self.assertEqual(min_len, 12)
        self.assertEqual(limit, 250)
        self.assertEqual(warnings, [])

    def test_bounds_clamping_min_len(self) -> None:
        # min_len harus dibatasi antara 3 dan 80
        min_low, _, _ = _parse_strings_options(["--min-len", "1"])
        self.assertEqual(min_low, 3)

        min_high, _, _ = _parse_strings_options(["--min-len=999"])
        self.assertEqual(min_high, 80)

    def test_bounds_clamping_limit(self) -> None:
        # limit harus dibatasi antara 1 dan 1000
        _, limit_low, _ = _parse_strings_options(["--limit", "-5"])
        self.assertEqual(limit_low, 1)

        _, limit_high, _ = _parse_strings_options(["--limit=99999"])
        self.assertEqual(limit_high, 1000)

    def test_fix_stage2_malformed_separate_limit_does_not_infinite_loop_or_duplicate_warning(self) -> None:
        """
        Verifikasi Fix Stage 2:
        Jika --limit diikuti nilai non-integer, blok ValueError harus melompati kedua token (i += 2),
        sehingga nilai invalid tidak diproses ulang sebagai opsi tidak dikenal pada iterasi berikutnya.
        """
        args = ["--limit", "not_a_number", "--min-len", "10"]
        min_len, limit, warnings = _parse_strings_options(args)

        self.assertEqual(min_len, 10)
        self.assertEqual(limit, 80)  # Tetap default
        # Hanya ada 1 warning untuk opsi --limit yang tidak valid
        self.assertEqual(len(warnings), 1)
        self.assertIn("Opsi strings tidak valid dan diabaikan: --limit", warnings[0])
        # Pastikan 'not_a_number' tidak dilaporkan sebagai opsi tidak dikenal
        for w in warnings:
            self.assertNotIn("not_a_number", w)

    def test_fix_stage2_malformed_separate_min_len_advances_properly(self) -> None:
        """Verifikasi Fix Stage 2 untuk --min-len dengan nilai bukan integer."""
        args = ["--min-len", "invalid_int", "--limit", "50"]
        min_len, limit, warnings = _parse_strings_options(args)

        self.assertEqual(min_len, 4)  # Tetap default
        self.assertEqual(limit, 50)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Opsi strings tidak valid dan diabaikan: --min-len", warnings[0])
        for w in warnings:
            self.assertNotIn("invalid_int", w)

    def test_fix_stage2_malformed_equals_options_advances_properly(self) -> None:
        """Verifikasi Fix Stage 2 untuk format --limit=val dan --min-len=val yang gagal parsing int."""
        args = ["--limit=abc", "--min-len=xyz"]
        min_len, limit, warnings = _parse_strings_options(args)

        self.assertEqual(min_len, 4)
        self.assertEqual(limit, 80)
        self.assertEqual(len(warnings), 2)
        self.assertIn("Opsi strings tidak valid dan diabaikan: --limit=abc", warnings[0])
        self.assertIn("Opsi strings tidak valid dan diabaikan: --min-len=xyz", warnings[1])

    def test_edge_case_flag_at_end_without_value(self) -> None:
        """Flag --limit atau --min-len di posisi paling akhir tanpa argumen pendamping."""
        min_len, limit, warnings = _parse_strings_options(["--limit"])
        self.assertEqual(limit, 80)
        self.assertEqual(len(warnings), 1)
        self.assertIn("Opsi strings tidak dikenal dan diabaikan: --limit", warnings[0])

        min_len2, limit2, warnings2 = _parse_strings_options(["--min-len"])
        self.assertEqual(min_len2, 4)
        self.assertEqual(len(warnings2), 1)
        self.assertIn("Opsi strings tidak dikenal dan diabaikan: --min-len", warnings2[0])

    def test_unrecognized_arguments(self) -> None:
        """Argumen yang tidak dikenal ditambahkan ke warnings."""
        min_len, limit, warnings = _parse_strings_options(["--random-flag", "extra_arg"])
        self.assertEqual(min_len, 4)
        self.assertEqual(limit, 80)
        self.assertEqual(len(warnings), 2)
        self.assertIn("--random-flag", warnings[0])
        self.assertIn("extra_arg", warnings[1])


class TestFileForensicsRun(unittest.TestCase):
    """Pengujian dispatching subcommand file_forensics.run()."""

    def test_unknown_subcommand(self) -> None:
        result = run("unknown_cmd", [], {}, {})
        self.assertEqual(result["status"], "error")
        self.assertIn("tidak dikenal", result["summary"])

    def test_missing_file_argument(self) -> None:
        for subcmd in ("hash", "strings", "entropy", "analyze"):
            result = run(subcmd, [], {}, {})
            self.assertEqual(result["status"], "error")
            self.assertIn("File belum diisi", result["title"])

    def test_nonexistent_file_argument(self) -> None:
        result = run("hash", ["/non/existent/path/for/xray/test.bin"], {}, {})
        self.assertEqual(result["status"], "error")
        self.assertIn("File tidak ditemukan", result["title"])

    def test_strings_execution_with_valid_and_malformed_options(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            file_path = Path(tmp_dir) / "sample.bin"
            # Buat file biner berisi beberapa printable strings dan non-printable bytes
            content = b"\x00\x01HelloXrayWorld\x00\x02\x03TestingStage3\x00\x04Short\x00"
            file_path.write_bytes(content)

            # Test dengan opsi valid
            result_ok = run("strings", [str(file_path), "--min-len", "6", "--limit", "10"], {}, {})
            self.assertEqual(result_ok["status"], "ok")
            findings = result_ok["findings"]
            self.assertEqual(findings["min_length"], 6)
            self.assertEqual(findings["limit"], 10)
            self.assertIn("HelloXrayWorld", findings["strings"])
            self.assertIn("TestingStage3", findings["strings"])
            self.assertNotIn("Short", findings["strings"])  # len 5 < min-len 6

            # Test dengan malformed opsi (Stage 2 fix verification)
            result_warn = run("strings", [str(file_path), "--limit", "invalid_limit", "--min-len=5"], {}, {})
            self.assertEqual(result_warn["status"], "warn")
            self.assertIn("Opsi strings tidak valid dan diabaikan: --limit", result_warn["warnings"][0])
            self.assertEqual(result_warn["findings"]["limit"], 80)
            self.assertEqual(result_warn["findings"]["min_length"], 5)
            self.assertIn("Short", result_warn["findings"]["strings"])

    def test_entropy_and_hash_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            file_path = Path(tmp_dir) / "test.txt"
            file_path.write_text("AAAAABBBBBCCCCCDDDDD" * 10, encoding="utf-8")

            hash_result = run("hash", [str(file_path)], {}, {})
            self.assertEqual(hash_result["status"], "ok")
            self.assertIn("md5", hash_result["findings"])
            self.assertIn("sha256", hash_result["findings"])

            entropy_result = run("entropy", [str(file_path)], {}, {})
            self.assertEqual(entropy_result["status"], "ok")
            self.assertIn("entropy", entropy_result["findings"])
            self.assertIn("visual_bar", entropy_result["findings"]["entropy"])


if __name__ == "__main__":
    unittest.main()

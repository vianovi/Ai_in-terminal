from __future__ import annotations

import io
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import system_logic.commands.toolkit.command as target_module
from system_logic.commands.toolkit.command import (
    _format_size,
    _handle_download,
    _handle_inspect,
    _handle_speedtest,
    handle,
)


class TestCommandsToolkitCommand(unittest.TestCase):
    def test_basic_import(self):
        """Verifikasi bahwa modul target_module dapat diimpor dengan benar."""
        self.assertIsNotNone(target_module)

    @patch("system_logic.commands.toolkit.youtube_command.handle", return_value=0)
    def test_download_yt_flag_routes_to_youtube_specific_flow(self, youtube_handle):
        self.assertEqual(handle(["download", "--yt"], {}), 0)
        youtube_handle.assert_called_once_with(["--yt"], {})

    @patch("system_logic.commands.toolkit.media_command.handle", return_value=0)
    def test_media_subcommand_routes_to_universal_flow(self, media_handle):
        self.assertEqual(handle(["media", "https://example.com/video"], {}), 0)
        media_handle.assert_called_once_with(["https://example.com/video"], {})

    @patch("system_logic.commands.toolkit.command.download_with_gallery_dl")
    @patch("system_logic.commands.toolkit.command.select_engine", return_value="gallery-dl")
    @patch("system_logic.commands.toolkit.command.default_output_dir", return_value=Path("/tmp/toolkit-downloads"))
    @patch("system_logic.commands.toolkit.command.prompt_text", return_value="")
    def test_known_host_routes_to_gallery_dl_before_generic_inspection(
        self, _prompt, _output_dir, _engine, gallery_download
    ):
        gallery_download.return_value = {"status": "ok", "output_dir": "/tmp/toolkit-downloads"}
        self.assertEqual(_handle_download(["https://mixdrop.top/f/file-id"]), 0)
        gallery_download.assert_called_once_with(
            "https://mixdrop.top/f/file-id", Path("/tmp/toolkit-downloads")
        )

    def test_format_size(self):
        """Verifikasi pemformatan ukuran byte ke satuan yang mudah dibaca manusia."""
        self.assertEqual(_format_size(None), "Tidakterhitung B")
        self.assertEqual(_format_size(-1), "Tidakterhitung B")
        self.assertEqual(_format_size(0), "0.00 B")
        self.assertEqual(_format_size(512), "512.00 B")
        self.assertEqual(_format_size(1024), "1.00 KB")
        self.assertEqual(_format_size(1048576), "1.00 MB")
        self.assertEqual(_format_size(1073741824), "1.00 GB")
        self.assertEqual(_format_size(1099511627776), "1.00 TB")

    # =========================================================================
    # 1. Argument Parsing: Subcommand download
    # =========================================================================

    @patch("system_logic.commands.toolkit.command.download_file")
    def test_handle_download_url_first(self, mock_download):
        """Verifikasi download dengan URL di awal sebelum opsi --out."""
        mock_download.return_value = {
            "status": "ok",
            "message": "Berhasil",
            "file_path": "/tmp/test.zip",
            "size_bytes": 1024,
            "resumed": False,
            "elapsed_seconds": 1.2,
        }
        res = _handle_download(["https://example.com/file.zip", "--out", "/tmp/test.zip"])
        self.assertEqual(res, 0)
        mock_download.assert_called_once_with("https://example.com/file.zip", out_path="/tmp/test.zip")

    @patch("system_logic.commands.toolkit.command.download_file")
    def test_handle_download_flag_before_url_stage2_fix(self, mock_download):
        """
        Verifikasi perbaikan Stage 2: Flag/opsi --out mendahului URL tidak menganggap
        flag sebagai URL.
        """
        mock_download.return_value = {
            "status": "ok",
            "message": "Berhasil",
            "file_path": "/tmp/custom.tar",
            "size_bytes": 2048,
            "resumed": False,
            "elapsed_seconds": 2.0,
        }
        res = _handle_download(["--out", "/tmp/custom.tar", "https://example.com/archive.tar"])
        self.assertEqual(res, 0)
        mock_download.assert_called_once_with("https://example.com/archive.tar", out_path="/tmp/custom.tar")

    @patch("system_logic.commands.toolkit.command.download_file")
    def test_handle_download_flag_with_equal_syntax(self, mock_download):
        """Verifikasi parsing sintaks opsi format --out=path."""
        mock_download.return_value = {
            "status": "ok",
            "message": "Berhasil",
            "file_path": "/tmp/archive.tar",
            "size_bytes": 100,
            "resumed": False,
            "elapsed_seconds": 0.5,
        }
        res = _handle_download(["--out=/tmp/archive.tar", "https://example.com/archive.tar"])
        self.assertEqual(res, 0)
        mock_download.assert_called_once_with("https://example.com/archive.tar", out_path="/tmp/archive.tar")

    @patch("system_logic.commands.toolkit.command.print_brief_error")
    def test_handle_download_missing_url(self, mock_err):
        """Verifikasi jika URL tidak diberikan (hanya opsi), keluar dengan status 2."""
        res = _handle_download(["--out", "/tmp/test.zip"])
        self.assertEqual(res, 2)
        mock_err.assert_called_once_with("URL tidak ditemukan.")

    @patch("system_logic.commands.toolkit.command.ui.print_download_help")
    def test_handle_download_empty_argv(self, mock_help):
        """Verifikasi download tanpa argumen mencetak bantuan dan mengembalikan 2."""
        res = _handle_download([])
        self.assertEqual(res, 2)
        mock_help.assert_called_once()

    @patch("system_logic.commands.toolkit.command.ui.print_download_help")
    def test_handle_download_help_flags(self, mock_help):
        """Verifikasi flag bantuan mengembalikan kode keluar 0."""
        for flag in ["-h", "--help", "help"]:
            with self.subTest(flag=flag):
                res = _handle_download([flag])
                self.assertEqual(res, 0)

        # Flag bantuan di tengah/akhir argumen
        res2 = _handle_download(["--out", "a.txt", "-h"])
        self.assertEqual(res2, 0)

    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.download_file")
    def test_handle_download_cancelled_status(self, mock_download, mock_warn):
        """Verifikasi status 'cancelled' dari downloader mengembalikan status 130."""
        mock_download.return_value = {
            "status": "cancelled",
            "message": "Unduhan dibatalkan oleh pengguna.",
        }
        res = _handle_download(["https://example.com/file.zip"])
        self.assertEqual(res, 130)
        mock_warn.assert_called_once_with("Unduhan dibatalkan oleh pengguna.")

    @patch("system_logic.commands.toolkit.command.print_brief_error")
    @patch("system_logic.commands.toolkit.command.download_file")
    def test_handle_download_error_status(self, mock_download, mock_err):
        """Verifikasi status 'error' dari downloader mengembalikan status 2."""
        mock_download.return_value = {
            "status": "error",
            "message": "Gagal mengunduh: 404 Not Found",
        }
        res = _handle_download(["https://example.com/notfound.zip"])
        self.assertEqual(res, 2)
        mock_err.assert_called_once_with("Gagal mengunduh: 404 Not Found")

    # =========================================================================
    # 2. Argument Parsing: Subcommand inspect
    # =========================================================================

    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_flag_before_url_stage2_fix(self, mock_inspect):
        """
        Verifikasi perbaikan Stage 2: Flag sebelum URL pada inspect tidak memecah
        ekstraksi URL.
        """
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://example.com",
            "final_url": "https://example.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 500,
            "ssl_info": None,
        }
        res = _handle_inspect(["--custom-flag", "https://example.com"])
        self.assertEqual(res, 0)
        mock_inspect.assert_called_once_with("https://example.com")

    @patch("system_logic.commands.toolkit.command.print_brief_error")
    def test_handle_inspect_missing_url(self, mock_err):
        """Verifikasi inspect tanpa URL mengembalikan status 2 dan pesan error."""
        res = _handle_inspect(["--some-flag"])
        self.assertEqual(res, 2)
        mock_err.assert_called_once_with("URL tidak ditemukan.")

    @patch("system_logic.commands.toolkit.command.ui.print_inspect_help")
    def test_handle_inspect_empty_argv(self, mock_help):
        """Verifikasi inspect tanpa argumen mencetak bantuan dan mengembalikan 2."""
        res = _handle_inspect([])
        self.assertEqual(res, 2)
        mock_help.assert_called_once()

    @patch("system_logic.commands.toolkit.command.ui.print_inspect_help")
    def test_handle_inspect_help_flags(self, mock_help):
        """Verifikasi flag bantuan pada inspect mengembalikan kode keluar 0."""
        for flag in ["-h", "--help", "help"]:
            with self.subTest(flag=flag):
                res = _handle_inspect([flag])
                self.assertEqual(res, 0)

        # Flag bantuan di tengah opsi
        res2 = _handle_inspect(["--opt", "-h"])
        self.assertEqual(res2, 0)

    @patch("system_logic.commands.toolkit.command.print_brief_error")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_failure_status(self, mock_inspect, mock_err):
        """Verifikasi inspect dengan status error mengembalikan status 2."""
        mock_inspect.return_value = {
            "status": "error",
            "message": "Gagal terhubung ke host 'nonexistent.domain'",
        }
        res = _handle_inspect(["https://nonexistent.domain"])
        self.assertEqual(res, 2)
        mock_err.assert_called_once_with("Gagal terhubung ke host 'nonexistent.domain'")

    # =========================================================================
    # 3. UI Rendering: Validasi Expired SSL (Stage 2 Fix)
    # =========================================================================

    @patch("builtins.print")
    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_ssl_ui_expired_stage2_fix(self, mock_inspect, mock_warn, mock_print):
        """
        Verifikasi perbaikan Stage 2: Sertifikat dengan is_expired=True dicetak
        sebagai 'TIDAK VALID (EXPIRED)' dengan warning, bukan 'VALID (TLS OK)'.
        """
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://expired.example.com",
            "final_url": "https://expired.example.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 1024,
            "ssl_info": {
                "valid": True,
                "is_expired": True,
                "days_remaining": -14,
                "version": "TLSv1.3",
                "cipher": "TLS_AES_256_GCM_SHA384",
                "subject_cn": "expired.example.com",
                "subject_org": "Example Corp",
                "issuer_cn": "Example CA",
                "issuer_org": "Example Authority",
                "not_before": "2020-01-01T00:00:00+00:00",
                "not_after": "2022-01-01T00:00:00+00:00",
                "alt_names": ["expired.example.com"],
            },
        }

        res = _handle_inspect(["https://expired.example.com"])
        self.assertEqual(res, 0)

        # Periksa peringatan status kedaluwarsa
        warn_calls = [c[0][0] for c in mock_warn.call_args_list if c[0]]
        self.assertTrue(any("TIDAK VALID (EXPIRED)" in msg for msg in warn_calls))
        self.assertTrue(any("EXPIRED (14 hari yang lalu)" in msg for msg in warn_calls))

        # Pastikan label VALID (TLS OK) tidak dicetak
        print_calls = [c[0][0] for c in mock_print.call_args_list if c[0]]
        self.assertFalse(any("VALID (TLS OK)" in str(msg) for msg in print_calls))

    @patch("builtins.print")
    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_ssl_ui_valid_healthy(self, mock_inspect, mock_warn, mock_print):
        """Verifikasi sertifikat valid dengan sisa hari > 30 dicetak 'VALID (TLS OK)' dan aman."""
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://healthy.example.com",
            "final_url": "https://healthy.example.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 1024,
            "ssl_info": {
                "valid": True,
                "is_expired": False,
                "days_remaining": 60,
                "version": "TLSv1.3",
                "cipher": "TLS_AES_256_GCM_SHA384",
                "subject_cn": "healthy.example.com",
                "subject_org": "Example Corp",
                "issuer_cn": "Example CA",
                "issuer_org": "Example Authority",
                "not_before": "2026-01-01T00:00:00+00:00",
                "not_after": "2026-12-31T00:00:00+00:00",
                "alt_names": ["healthy.example.com"],
            },
        }

        res = _handle_inspect(["https://healthy.example.com"])
        self.assertEqual(res, 0)

        print_calls = [c[0][0] for c in mock_print.call_args_list if c[0]]
        self.assertTrue(any("Status Sertifikat : VALID (TLS OK)" in str(msg) for msg in print_calls))
        self.assertTrue(any("Sisa Masa Berlaku : 60 hari lagi" in str(msg) for msg in print_calls))

    @patch("builtins.print")
    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_ssl_ui_expiring_soon(self, mock_inspect, mock_warn, mock_print):
        """Verifikasi sertifikat valid dengan sisa hari < 30 menampilkan peringatan SEGERA KADALUARSA."""
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://soon.example.com",
            "final_url": "https://soon.example.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 1024,
            "ssl_info": {
                "valid": True,
                "is_expired": False,
                "days_remaining": 7,
                "version": "TLSv1.3",
                "cipher": "TLS_AES_256_GCM_SHA384",
                "subject_cn": "soon.example.com",
                "subject_org": "Example Corp",
                "issuer_cn": "Example CA",
                "issuer_org": "Example Authority",
                "not_before": "2025-01-01T00:00:00+00:00",
                "not_after": "2026-10-04T00:00:00+00:00",
                "alt_names": ["soon.example.com"],
            },
        }

        res = _handle_inspect(["https://soon.example.com"])
        self.assertEqual(res, 0)

        warn_calls = [c[0][0] for c in mock_warn.call_args_list if c[0]]
        self.assertTrue(any("SEGERA KADALUARSA" in msg for msg in warn_calls))

    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_ssl_ui_invalid_error(self, mock_inspect, mock_warn):
        """Verifikasi sertifikat invalid (valid=False) menampilkan label ERROR."""
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://invalid.example.com",
            "final_url": "https://invalid.example.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 1024,
            "ssl_info": {
                "valid": False,
                "error": "Self-signed certificate",
            },
        }

        res = _handle_inspect(["https://invalid.example.com"])
        self.assertEqual(res, 0)

        warn_calls = [c[0][0] for c in mock_warn.call_args_list if c[0]]
        self.assertTrue(any("Status Sertifikat : ERROR (Self-signed certificate)" in msg for msg in warn_calls))

    @patch("builtins.print")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_handle_inspect_redirect_display(self, mock_inspect, mock_print):
        """Verifikasi tampilan hasil saat ada atau tidak adanya pengalihan (redirect)."""
        # Case 1: Redirected
        mock_inspect.return_value = {
            "status": "ok",
            "url": "http://example.com",
            "final_url": "https://example.com/",
            "redirected": True,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 100,
            "ssl_info": None,
        }
        _handle_inspect(["http://example.com"])
        print_calls = [c[0][0] for c in mock_print.call_args_list if c[0]]
        self.assertTrue(any("(DIALIKAN)" in str(msg) for msg in print_calls))

        # Case 2: Not redirected
        mock_print.reset_mock()
        mock_inspect.return_value["redirected"] = False
        mock_inspect.return_value["final_url"] = "http://example.com"
        _handle_inspect(["http://example.com"])
        print_calls = [c[0][0] for c in mock_print.call_args_list if c[0]]
        self.assertTrue(any("(Tanpa pengalihan)" in str(msg) for msg in print_calls))

    # =========================================================================
    # 4. Dispatcher: handle()
    # =========================================================================

    @patch("system_logic.commands.toolkit.command._handle_download")
    def test_handle_dispatch_download(self, mock_dl):
        mock_dl.return_value = 0
        res = handle(["download", "https://example.com/file"], {})
        self.assertEqual(res, 0)
        mock_dl.assert_called_once_with(["https://example.com/file"])

    @patch("system_logic.commands.toolkit.command._handle_inspect")
    def test_handle_dispatch_inspect(self, mock_insp):
        mock_insp.return_value = 0
        res = handle(["inspect", "https://example.com"], {})
        self.assertEqual(res, 0)
        mock_insp.assert_called_once_with(["https://example.com"])

    @patch("system_logic.commands.toolkit.command._handle_speedtest")
    def test_handle_dispatch_speedtest(self, mock_st):
        mock_st.return_value = 0
        res = handle(["speedtest"], {})
        self.assertEqual(res, 0)
        mock_st.assert_called_once_with([])

    @patch("system_logic.commands.toolkit.command.ui.print_help")
    def test_handle_dispatch_help(self, mock_help):
        self.assertEqual(handle(["help"], {}), 0)
        self.assertEqual(handle(["-h"], {}), 0)
        self.assertEqual(handle(["--help"], {}), 0)
        self.assertEqual(handle([], {}), 2)
        self.assertEqual(mock_help.call_count, 4)

    @patch("system_logic.commands.toolkit.command.print_brief_error")
    def test_handle_dispatch_unknown(self, mock_err):
        res = handle(["foobar"], {})
        self.assertEqual(res, 2)
        mock_err.assert_called_once()

    @patch("system_logic.commands.toolkit.command.run_speedtest")
    def test_handle_speedtest_execution(self, mock_st):
        mock_st.return_value = {"status": "ok"}
        self.assertEqual(_handle_speedtest([]), 0)

        mock_st.return_value = {"status": "error"}
        self.assertEqual(_handle_speedtest([]), 2)


if __name__ == "__main__":
    unittest.main()

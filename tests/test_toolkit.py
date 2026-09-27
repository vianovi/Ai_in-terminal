from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from system_logic.commands.toolkit import command, downloader, inspector, speedtester, ui


class ToolkitUnitTests(unittest.TestCase):
    def test_ui_help_prints(self) -> None:
        # Verify ui help handlers don't crash
        ui.print_help()
        ui.print_download_help()
        ui.print_inspect_help()
        ui.print_speedtest_help()

    def test_filename_and_ext_detection(self) -> None:
        # Test Content-Disposition header
        headers = {"Content-Disposition": 'attachment; filename="document.pdf"'}
        name = downloader.detect_filename_and_ext("https://example.com/download", headers)
        self.assertEqual(name, "document.pdf")

        # Test URL path fallback
        headers_empty: dict[str, str] = {}
        name2 = downloader.detect_filename_and_ext("https://example.com/files/image.png?v=123", headers_empty)
        self.assertEqual(name2, "image.png")

        # Test MIME fallback
        headers_mime = {"Content-Type": "text/html; charset=utf-8"}
        name3 = downloader.detect_filename_and_ext("https://example.com/page", headers_mime)
        self.assertEqual(name3, "page.html")

    def test_downloader_invalid_url(self) -> None:
        res = downloader.download_file("ftp://example.com/file.txt", progress_callback=None)
        self.assertEqual(res["status"], "error")
        self.assertIn("URL tidak valid", res["message"])

    def test_downloader_mock_success(self) -> None:
        import asyncio

        class AsyncIter:
            def __init__(self, items):
                self.items = items
                self.idx = 0
            def __aiter__(self):
                return self
            async def __anext__(self):
                if self.idx < len(self.items):
                    val = self.items[self.idx]
                    self.idx += 1
                    return val
                raise StopAsyncIteration

        class MockResponse:
            def __init__(self):
                self.url = "https://example.com/test.txt"
                self.status = 200
                self.headers = {"Content-Length": "12", "Content-Type": "text/plain"}
                self.content = self
            def raise_for_status(self):
                pass
            def iter_chunked(self, n):
                return AsyncIter([b"hello world\n"])
            async def __aenter__(self):
                return self
            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass

        class MockRetryClient:
            def __init__(self, *args, **kwargs):
                self.resp = MockResponse()
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            def head(self, url, **kwargs):
                return self.resp
            def get(self, url, **kwargs):
                return self.resp

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "out.txt")
            with patch("system_logic.commands.toolkit.downloader.RetryClient", new=MockRetryClient):
                res = downloader.download_file("https://example.com/test.txt", out_path=out_file, progress_callback=None)

            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["size_bytes"], 12)
            self.assertTrue(os.path.exists(out_file))

    def test_inspector_invalid_url(self) -> None:
        res = inspector.inspect_url("invalid-url")
        self.assertEqual(res["status"], "error")

    def test_inspector_mock_http(self) -> None:
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.reason = "OK"
        mock_response.geturl.return_value = "https://example.com/"
        mock_response.headers = {"Content-Type": "text/html", "Content-Length": "100"}
        mock_response.__enter__.return_value = mock_response

        with patch("urllib.request.urlopen", return_value=mock_response), \
             patch("system_logic.commands.toolkit.inspector._inspect_ssl", return_value={"valid": True, "version": "TLSv1.3"}):
            res = inspector.inspect_url("https://example.com")

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["http_code"], 200)
        self.assertEqual(res["content_type"], "text/html")
        self.assertEqual(res["content_length"], 100)
        self.assertIsNotNone(res["ssl_info"])

    def test_speedtester_mock(self) -> None:
        with patch("system_logic.commands.toolkit.speedtester.measure_latency", return_value=15.5), \
             patch("system_logic.commands.toolkit.speedtester.measure_download_speed", return_value={
                 "status": "ok",
                 "downloaded_bytes": 1024,
                 "elapsed_seconds": 0.5,
                 "bytes_per_sec": 2048,
                 "mbps": 10.0,
                 "mb_per_sec": 1.25,
             }):
            res = speedtester.run_speedtest(verbose_ui=False)

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["avg_latency_ms"], 15.5)
        self.assertEqual(res["peak_mbps"], 10.0)

    def test_command_dispatcher(self) -> None:
        code_help = command.handle(["help"], {})
        self.assertEqual(code_help, 0)

        code_unknown = command.handle(["unknown_subcommand"], {})
        self.assertEqual(code_unknown, 2)

    @patch("system_logic.commands.toolkit.command.download_file")
    def test_command_download_flag_order(self, mock_download: MagicMock) -> None:
        """Verifikasi parsing argumen dengan flag sebelum URL pada command handler."""
        mock_download.return_value = {
            "status": "ok",
            "message": "Berhasil",
            "file_path": "/tmp/out.bin",
            "size_bytes": 100,
            "resumed": False,
            "elapsed_seconds": 0.5,
        }
        code = command.handle(["download", "--out", "/tmp/out.bin", "https://example.com/file"], {})
        self.assertEqual(code, 0)
        mock_download.assert_called_once_with("https://example.com/file", out_path="/tmp/out.bin")

    @patch("builtins.print")
    @patch("system_logic.commands.toolkit.command.print_warn")
    @patch("system_logic.commands.toolkit.command.inspect_url")
    def test_command_inspect_expired_ssl_ui(
        self, mock_inspect: MagicMock, mock_warn: MagicMock, mock_print: MagicMock
    ) -> None:
        """Verifikasi tampilan UI command inspect untuk sertifikat SSL kadaluarsa (Stage 2 fix)."""
        mock_inspect.return_value = {
            "status": "ok",
            "url": "https://expired.com",
            "final_url": "https://expired.com",
            "redirected": False,
            "http_code": 200,
            "http_reason": "OK",
            "content_type": "text/html",
            "content_length": 50,
            "ssl_info": {
                "valid": True,
                "is_expired": True,
                "days_remaining": -5,
                "version": "TLSv1.3",
            },
        }
        code = command.handle(["inspect", "https://expired.com"], {})
        self.assertEqual(code, 0)

        warn_calls = [c[0][0] for c in mock_warn.call_args_list if c[0]]
        self.assertTrue(any("TIDAK VALID (EXPIRED)" in msg for msg in warn_calls))
        self.assertTrue(any("EXPIRED (5 hari yang lalu)" in msg for msg in warn_calls))

    def test_downloader_timeout_total_is_zero(self) -> None:
        """Verifikasi timeout aiohttp memiliki total=0 untuk unduhan file besar (Stage 2 fix)."""
        captured_timeout = None

        class InterceptSession:
            def __init__(self, timeout=None, **kwargs):
                nonlocal captured_timeout
                captured_timeout = timeout

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

        class DummyRetryClient:
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                pass
            def head(self, url, **kwargs):
                resp = MagicMock()
                resp.url = url
                resp.headers = {"Content-Length": "10"}
                resp.__aenter__.return_value = resp
                return resp
            def get(self, url, **kwargs):
                resp = MagicMock()
                resp.url = url
                resp.status = 200
                resp.headers = {}
                resp.raise_for_status = MagicMock()
                async def mock_iter(n):
                    yield b"1234567890"
                resp.content.iter_chunked = mock_iter
                resp.__aenter__.return_value = resp
                return resp

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "timeout_test.bin")
            with patch("system_logic.commands.toolkit.downloader.aiohttp.ClientSession", new=InterceptSession), \
                 patch("system_logic.commands.toolkit.downloader.RetryClient", new=DummyRetryClient):
                downloader.download_file("https://example.com/test", out_path=out_file)

        self.assertIsNotNone(captured_timeout)
        self.assertEqual(captured_timeout.total, 0)
        self.assertEqual(captured_timeout.connect, 30.0)
        self.assertEqual(captured_timeout.sock_read, 30.0)


if __name__ == "__main__":
    unittest.main()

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


if __name__ == "__main__":
    unittest.main()

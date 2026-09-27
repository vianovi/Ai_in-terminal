from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import aiohttp

import system_logic.commands.toolkit.downloader as target_module
from system_logic.commands.toolkit.downloader import (
    async_download_file,
    detect_filename_and_ext,
    download_file,
)


class AsyncChunkIter:
    """Helper untuk mensimulasikan aiohttp response.content.iter_chunked secara asynchronous."""

    def __init__(self, chunks: list[bytes]):
        self._chunks = list(chunks)
        self._idx = 0

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        if self._idx < len(self._chunks):
            chunk = self._chunks[self._idx]
            self._idx += 1
            return chunk
        raise StopAsyncIteration


class MockClientResponse:
    """Mock Response HTTP untuk client.head dan client.get."""

    def __init__(
        self,
        status: int = 200,
        url: str = "https://example.com/test",
        headers: dict[str, str] | None = None,
        chunks: list[bytes] | None = None,
    ):
        self.status = status
        self.url = url
        self.headers = headers or {}
        self.chunks = chunks if chunks is not None else [b"hello world\n"]
        self.content = self

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                request_info=MagicMock(),
                history=(),
                status=self.status,
                message=f"HTTP {self.status} Error",
            )

    def iter_chunked(self, n: int):
        return AsyncChunkIter(self.chunks)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass


class MockRetryClient:
    """Mock aiohttp_retry.RetryClient untuk mengontrol head dan get tanpa jaringan asli."""

    def __init__(
        self,
        client_session=None,
        retry_options=None,
        head_response: MockClientResponse | None = None,
        get_response: MockClientResponse | None = None,
    ):
        self.client_session = client_session
        self.retry_options = retry_options
        self.head_response = head_response or MockClientResponse(status=200, url="https://example.com/test")
        self.get_response = get_response or MockClientResponse(status=200, url="https://example.com/test")
        self.head_calls = []
        self.get_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

    def head(self, url: str, **kwargs):
        self.head_calls.append((url, kwargs))
        return self.head_response

    def get(self, url: str, **kwargs):
        self.get_calls.append((url, kwargs))
        return self.get_response


class TestCommandsToolkitDownloader(unittest.TestCase):
    def test_basic_import(self):
        """Verifikasi bahwa modul target_module dapat diimpor dengan benar."""
        self.assertIsNotNone(target_module)

    # =========================================================================
    # 1. Deteksi Nama File dan Ekstensi
    # =========================================================================

    def test_detect_filename_and_ext_content_disposition(self):
        """Verifikasi ekstraksi nama file dari header Content-Disposition."""
        headers_quoted = {"Content-Disposition": 'attachment; filename="data_export.csv"'}
        self.assertEqual(detect_filename_and_ext("https://example.com/api", headers_quoted), "data_export.csv")

        headers_unquoted = {"Content-Disposition": "attachment; filename=archive.zip"}
        self.assertEqual(detect_filename_and_ext("https://example.com/api", headers_unquoted), "archive.zip")

    def test_detect_filename_and_ext_url_path(self):
        """Verifikasi fallback deteksi nama file dari URL path."""
        headers = {}
        self.assertEqual(
            detect_filename_and_ext("https://example.com/files/installer.tar.gz?token=xyz", headers),
            "installer.tar.gz",
        )
        self.assertEqual(
            detect_filename_and_ext("https://example.com/images/banner.png", headers),
            "banner.png",
        )

    def test_detect_filename_and_ext_mime_mapping(self):
        """Verifikasi fallback penambahan ekstensi berdasarkan MIME Content-Type."""
        self.assertEqual(
            detect_filename_and_ext("https://example.com/about", {"Content-Type": "text/html; charset=utf-8"}),
            "about.html",
        )
        self.assertEqual(
            detect_filename_and_ext("https://example.com/data", {"Content-Type": "application/json"}),
            "data.json",
        )

    def test_detect_filename_and_ext_fallbacks(self):
        """Verifikasi fallback nama standar saat tidak ada ekstensi atau MIME."""
        self.assertEqual(detect_filename_and_ext("https://example.com/", {}), "downloaded_file")
        self.assertEqual(
            detect_filename_and_ext("https://example.com/", {"Content-Type": "application/pdf"}),
            "downloaded_file.pdf",
        )

    # =========================================================================
    # 2. Validasi URL
    # =========================================================================

    def test_download_file_invalid_protocol(self):
        """Verifikasi bahwa protokol non-HTTP/HTTPS ditolak dengan pesan error."""
        res_ftp = download_file("ftp://example.com/file.txt")
        self.assertEqual(res_ftp["status"], "error")
        self.assertIn("URL tidak valid", res_ftp["message"])

        res_file = download_file("file:///etc/shadow")
        self.assertEqual(res_file["status"], "error")
        self.assertIn("URL tidak valid", res_file["message"])

        res_empty = download_file("   ")
        self.assertEqual(res_empty["status"], "error")
        self.assertIn("URL tidak valid", res_empty["message"])

    # =========================================================================
    # 3. Timeout aiohttp (Stage 2 Fix: total=0, connect=timeout_sec, sock_read=timeout_sec)
    # =========================================================================

    def test_aiohttp_client_timeout_configuration_stage2_fix(self):
        """
        Verifikasi perbaikan fatal Stage 2:
        aiohttp.ClientTimeout harus dikonfigurasi dengan total=0 (tanpa batas total operasi)
        agar unduhan file besar tidak terputus karena TimeoutError setelah 30 detik.
        """
        captured_timeouts: list[aiohttp.ClientTimeout] = []

        class InterceptSession:
            def __init__(self, timeout=None, **kwargs):
                if timeout is not None:
                    captured_timeouts.append(timeout)

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                pass

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "test.txt")

            # Uji timeout default (30.0 detik)
            with patch("system_logic.commands.toolkit.downloader.aiohttp.ClientSession", new=InterceptSession), \
                 patch("system_logic.commands.toolkit.downloader.RetryClient", new=MockRetryClient):
                res = download_file("https://example.com/test.txt", out_path=out_file)

            self.assertEqual(res["status"], "ok")
            self.assertTrue(len(captured_timeouts) >= 1)
            t_default = captured_timeouts[0]
            self.assertEqual(t_default.total, 0, "total timeout harus 0 agar file besar tidak timeout")
            self.assertEqual(t_default.connect, 30.0)
            self.assertEqual(t_default.sock_read, 30.0)

            # Uji timeout kustom (60.0 detik)
            captured_timeouts.clear()
            with patch("system_logic.commands.toolkit.downloader.aiohttp.ClientSession", new=InterceptSession), \
                 patch("system_logic.commands.toolkit.downloader.RetryClient", new=MockRetryClient):
                res2 = download_file("https://example.com/test.txt", out_path=out_file, timeout=60.0)

            self.assertEqual(res2["status"], "ok")
            t_custom = captured_timeouts[0]
            self.assertEqual(t_custom.total, 0)
            self.assertEqual(t_custom.connect, 60.0)
            self.assertEqual(t_custom.sock_read, 60.0)

    # =========================================================================
    # 4. Target File Saat Resume (Stage 2 Fix: and not is_resumed)
    # =========================================================================

    def test_resume_preserves_target_path_stage2_fix(self):
        """
        Verifikasi perbaikan Stage 2:
        Pada sesi resume (is_resumed=True, status 206), jika respon GET memiliki nama file baru,
        target_path TIDAK BOLEH diubah di tengah jalan agar tidak merusak file unduhan parsial.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Buat file parsial yang sudah ada di disk
            partial_file = os.path.join(tmpdir, "downloaded_file")
            with open(partial_file, "wb") as f:
                f.write(b"PARTIAL_HEADER_DATA_")  # 20 bytes
            self.assertEqual(os.path.getsize(partial_file), 20)

            # 2. Siapkan respons HEAD (hanya tahu total_size=50, tanpa Content-Disposition)
            head_resp = MockClientResponse(
                status=200,
                url="https://example.com/",
                headers={"Content-Length": "50", "Accept-Ranges": "bytes"},
            )

            # 3. Siapkan respons GET (status 206 Partial Content, mengirim sisa 30 bytes dan header filename baru)
            get_resp = MockClientResponse(
                status=206,
                url="https://example.com/resolved_name.zip",
                headers={
                    "Content-Disposition": 'attachment; filename="resolved_name.zip"',
                    "Content-Length": "30",
                },
                chunks=[b"REMAINING_BODY_30_BYTES_CHUNK!"],  # 30 bytes
            )

            class CustomRetryClient(MockRetryClient):
                def __init__(self, *args, **kwargs):
                    super().__init__(head_response=head_resp, get_response=get_resp)

            with patch("system_logic.commands.toolkit.downloader.RetryClient", new=CustomRetryClient):
                res = download_file("https://example.com/", out_path=tmpdir)

            self.assertEqual(res["status"], "ok")
            self.assertTrue(res["resumed"])
            self.assertEqual(res["size_bytes"], 50)

            # Verifikasi: Target path tetap file awal ('downloaded_file'), TIDAK terpecah ke 'resolved_name.zip'
            self.assertTrue(os.path.exists(partial_file))
            self.assertEqual(os.path.getsize(partial_file), 50)

            corrupted_target = os.path.join(tmpdir, "resolved_name.zip")
            self.assertFalse(
                os.path.exists(corrupted_target),
                "File baru tidak boleh dibuat saat resume; penulisan harus dilanjutkan ke file parsial asal!",
            )

            # Verifikasi integritas isi gabungan file
            with open(partial_file, "rb") as f:
                content = f.read()
            self.assertEqual(content, b"PARTIAL_HEADER_DATA_REMAINING_BODY_30_BYTES_CHUNK!")

    def test_non_resume_updates_target_path_stage2_fix(self):
        """
        Verifikasi bahwa jika unduhan BUKAN resume (not is_resumed, status 200),
        target_path DIIZINKAN untuk diperbarui sesuai header GET yang lebih lengkap.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # Tidak ada file parsial sebelumnya
            head_resp = MockClientResponse(
                status=200,
                url="https://example.com/",
                headers={"Content-Length": "30"},
            )
            get_resp = MockClientResponse(
                status=200,
                url="https://example.com/actual_software.tar.gz",
                headers={
                    "Content-Disposition": 'attachment; filename="actual_software.tar.gz"',
                    "Content-Length": "30",
                },
                chunks=[b"COMPLETE_DATA_PACKAGE_30_BYTES"],
            )

            class CustomRetryClient(MockRetryClient):
                def __init__(self, *args, **kwargs):
                    super().__init__(head_response=head_resp, get_response=get_resp)

            with patch("system_logic.commands.toolkit.downloader.RetryClient", new=CustomRetryClient):
                res = download_file("https://example.com/", out_path=tmpdir)

            self.assertEqual(res["status"], "ok")
            self.assertFalse(res["resumed"])

            # Verifikasi: Nama file diperbarui menjadi 'actual_software.tar.gz'
            expected_file = os.path.join(tmpdir, "actual_software.tar.gz")
            self.assertTrue(os.path.exists(expected_file))
            self.assertEqual(os.path.getsize(expected_file), 30)

    def test_out_path_direct_file_path_respected(self):
        """Verifikasi jika out_path berupa file spesifik, path tersebut tetap digunakan."""
        with tempfile.TemporaryDirectory() as tmpdir:
            custom_out = os.path.join(tmpdir, "specific_output.bin")

            head_resp = MockClientResponse(
                status=200,
                url="https://example.com/data",
                headers={"Content-Length": "12"},
            )
            get_resp = MockClientResponse(
                status=200,
                url="https://example.com/data",
                headers={"Content-Disposition": 'attachment; filename="server_name.iso"'},
                chunks=[b"custom data!"],
            )

            class CustomRetryClient(MockRetryClient):
                def __init__(self, *args, **kwargs):
                    super().__init__(head_response=head_resp, get_response=get_resp)

            with patch("system_logic.commands.toolkit.downloader.RetryClient", new=CustomRetryClient):
                res = download_file("https://example.com/data", out_path=custom_out)

            self.assertEqual(res["status"], "ok")
            self.assertTrue(os.path.exists(custom_out))
            self.assertEqual(os.path.getsize(custom_out), 12)

    def test_file_already_fully_downloaded(self):
        """Verifikasi jika file sudah selesai diunduh penuh di disk, segera return tanpa GET."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = os.path.join(tmpdir, "complete.iso")
            with open(file_path, "wb") as f:
                f.write(b"x" * 100)

            head_resp = MockClientResponse(
                status=200,
                url="https://example.com/complete.iso",
                headers={"Content-Length": "100", "Accept-Ranges": "bytes"},
            )
            get_called = False

            class CustomRetryClient(MockRetryClient):
                def __init__(self, *args, **kwargs):
                    super().__init__(head_response=head_resp)

                def get(self, url, **kwargs):
                    nonlocal get_called
                    get_called = True
                    return super().get(url, **kwargs)

            with patch("system_logic.commands.toolkit.downloader.RetryClient", new=CustomRetryClient):
                res = download_file("https://example.com/complete.iso", out_path=file_path)

            self.assertEqual(res["status"], "ok")
            self.assertTrue(res["resumed"])
            self.assertIn("sudah terunduh secara lengkap", res["message"])
            self.assertFalse(get_called, "GET tidak boleh dipanggil jika file sudah lengkap")

    # =========================================================================
    # 5. Penanganan Error Jaringan (Network Error Handling)
    # =========================================================================

    def test_network_connector_error_handled(self):
        """Verifikasi penanganan aiohttp.ClientConnectorError."""
        class FailClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                raise aiohttp.ClientConnectorError(
                    connection_key=MagicMock(),
                    os_error=OSError("DNS unreachable"),
                )

            async def __aexit__(self, *args):
                pass

        with patch("system_logic.commands.toolkit.downloader.RetryClient", new=FailClient):
            res = download_file("https://example.com/file.zip")

        self.assertEqual(res["status"], "error")
        self.assertIn("Gagal terhubung ke host", res["message"])

    def test_network_timeout_error_handled(self):
        """Verifikasi penanganan asyncio.TimeoutError."""
        class TimeoutClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                raise asyncio.TimeoutError()

            async def __aexit__(self, *args):
                pass

        with patch("system_logic.commands.toolkit.downloader.RetryClient", new=TimeoutClient):
            res = download_file("https://example.com/file.zip")

        self.assertEqual(res["status"], "error")
        self.assertIn("Timeout saat mengunduh data", res["message"])

    def test_network_http_response_error_handled(self):
        """Verifikasi penanganan aiohttp.ClientResponseError."""
        class HttpErrorClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                raise aiohttp.ClientResponseError(
                    request_info=MagicMock(),
                    history=(),
                    status=403,
                    message="Forbidden Access",
                )

            async def __aexit__(self, *args):
                pass

        with patch("system_logic.commands.toolkit.downloader.RetryClient", new=HttpErrorClient):
            res = download_file("https://example.com/file.zip")

        self.assertEqual(res["status"], "error")
        self.assertIn("HTTP Error 403", res["message"])


if __name__ == "__main__":
    unittest.main()

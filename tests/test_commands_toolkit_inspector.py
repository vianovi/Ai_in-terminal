from __future__ import annotations

from datetime import datetime, timezone
import socket
import ssl
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

import system_logic.commands.toolkit.inspector as target_module
from system_logic.commands.toolkit.inspector import (
    _dict_from_ssl_dn,
    _inspect_ssl,
    inspect_url,
)


class TestCommandsToolkitInspector(unittest.TestCase):
    def test_basic_import(self):
        """Verifikasi bahwa modul target_module dapat diimpor dengan benar."""
        self.assertIsNotNone(target_module)

    def test_dict_from_ssl_dn(self):
        """Verifikasi parsing distinguished name (DN) dari sertifikat SSL."""
        dn_tuple = (
            (("countryName", "ID"),),
            (("organizationName", "Example Org"),),
            (("commonName", "example.org"),),
        )
        parsed = _dict_from_ssl_dn(dn_tuple)
        self.assertEqual(parsed.get("countryName"), "ID")
        self.assertEqual(parsed.get("organizationName"), "Example Org")
        self.assertEqual(parsed.get("commonName"), "example.org")

    def test_inspect_url_invalid(self):
        """Verifikasi URL kosong atau tanpa skema menghasilkan status error."""
        res_empty = inspect_url("")
        self.assertEqual(res_empty["status"], "error")
        self.assertIn("URL tidak valid", res_empty["message"])

        res_no_scheme = inspect_url("notaurl")
        self.assertEqual(res_no_scheme["status"], "error")

    def test_inspect_url_http_success(self):
        """Verifikasi inspect_url untuk HTTP dengan mock urlopen."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.reason = "OK"
        mock_response.geturl.return_value = "http://example.com/target"
        mock_response.headers = {
            "Content-Type": "text/html; charset=UTF-8",
            "Content-Length": "1234",
            "Server": "nginx",
        }
        mock_response.__enter__.return_value = mock_response

        with patch("urllib.request.urlopen", return_value=mock_response):
            res = inspect_url("http://example.com")

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["http_code"], 200)
        self.assertEqual(res["http_reason"], "OK")
        self.assertEqual(res["final_url"], "http://example.com/target")
        self.assertTrue(res["redirected"])
        self.assertEqual(res["content_length"], 1234)
        self.assertIsNone(res["ssl_info"], "HTTP tidak boleh memicu ssl_info")

    def test_inspect_url_http_error(self):
        """Verifikasi inspect_url menangani HTTPError."""
        err = urllib.error.HTTPError(
            url="http://example.com/404",
            code=404,
            msg="Not Found",
            hdrs=MagicMock(),
            fp=None,
        )
        with patch("urllib.request.urlopen", side_effect=err):
            res = inspect_url("http://example.com/404")

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["http_code"], 404)
        self.assertEqual(res["http_reason"], "Not Found")

    def test_inspect_url_network_failure(self):
        """Verifikasi inspect_url menangani URLError umum."""
        err = urllib.error.URLError("Connection refused")
        with patch("urllib.request.urlopen", side_effect=err):
            res = inspect_url("http://unreachable.local")

        self.assertEqual(res["status"], "error")
        self.assertIn("Gagal terhubung", res["message"])

    def test_inspect_ssl_mock_valid(self):
        """Verifikasi _inspect_ssl dengan sertifikat aktif yang valid."""
        mock_ssock = MagicMock()
        mock_ssock.cipher.return_value = ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)
        mock_ssock.version.return_value = "TLSv1.3"
        mock_ssock.getpeercert.return_value = {
            "subject": ((("commonName", "valid.example.com"),), (("organizationName", "Org Inc"),)),
            "issuer": ((("commonName", "Trusted CA"),),),
            "notBefore": "Jan 01 00:00:00 2026 GMT",
            "notAfter": "Dec 31 23:59:59 2026 GMT",
            "subjectAltName": (("DNS", "valid.example.com"), ("DNS", "www.valid.example.com")),
        }
        mock_ssock.__enter__.return_value = mock_ssock

        mock_sock = MagicMock()
        mock_sock.__enter__.return_value = mock_sock

        with patch("socket.create_connection", return_value=mock_sock), \
             patch("ssl.create_default_context") as mock_ctx:
            mock_ctx.return_value.wrap_socket.return_value = mock_ssock
            ssl_info = _inspect_ssl("valid.example.com", 443)

        self.assertTrue(ssl_info["valid"])
        self.assertEqual(ssl_info["subject_cn"], "valid.example.com")
        self.assertEqual(ssl_info["subject_org"], "Org Inc")
        self.assertEqual(ssl_info["issuer_cn"], "Trusted CA")
        self.assertIn("valid.example.com", ssl_info["alt_names"])
        self.assertIn("www.valid.example.com", ssl_info["alt_names"])
        self.assertFalse(ssl_info["is_expired"])
        self.assertGreater(ssl_info["days_remaining"], 0)

    def test_inspect_ssl_mock_expired(self):
        """
        Verifikasi _inspect_ssl dengan sertifikat yang masa berlakunya sudah habis.
        Harus menghasilkan is_expired=True dan days_remaining < 0.
        """
        mock_ssock = MagicMock()
        mock_ssock.cipher.return_value = ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)
        mock_ssock.version.return_value = "TLSv1.3"
        mock_ssock.getpeercert.return_value = {
            "subject": ((("commonName", "expired.example.com"),),),
            "issuer": ((("commonName", "Old CA"),),),
            "notBefore": "Jan 01 00:00:00 2020 GMT",
            "notAfter": "Jan 01 00:00:00 2022 GMT",
            "subjectAltName": (("DNS", "expired.example.com"),),
        }
        mock_ssock.__enter__.return_value = mock_ssock

        mock_sock = MagicMock()
        mock_sock.__enter__.return_value = mock_sock

        with patch("socket.create_connection", return_value=mock_sock), \
             patch("ssl.create_default_context") as mock_ctx:
            mock_ctx.return_value.wrap_socket.return_value = mock_ssock
            ssl_info = _inspect_ssl("expired.example.com", 443)

        self.assertTrue(ssl_info["valid"])
        self.assertTrue(ssl_info["is_expired"])
        self.assertLess(ssl_info["days_remaining"], 0)

    def test_inspect_ssl_mock_ssl_error(self):
        """Verifikasi _inspect_ssl menangani ssl.SSLError."""
        mock_sock = MagicMock()
        mock_sock.__enter__.return_value = mock_sock

        with patch("socket.create_connection", return_value=mock_sock), \
             patch("ssl.create_default_context") as mock_ctx:
            mock_ctx.return_value.wrap_socket.side_effect = ssl.SSLCertVerificationError("certificate verify failed")
            ssl_info = _inspect_ssl("untrusted.example.com", 443)

        self.assertFalse(ssl_info["valid"])
        self.assertIn("certificate verify failed", ssl_info["error"])


if __name__ == "__main__":
    unittest.main()

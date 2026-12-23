from __future__ import annotations

import os
import unittest
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request
from unittest.mock import MagicMock, patch

import system_logic.commands.xray.modules.osint as osint
from system_logic.commands.xray.modules.osint import (
    _hibp_lookup,
    _email,
    _ip,
    _domain,
    _web,
    run,
)


class MockHttpResponse:
    def __init__(self, data: bytes, status: int = 200, headers: dict[str, str] | None = None):
        self._data = data
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._data

    def geturl(self) -> str:
        return "https://example.com"

    def __enter__(self) -> MockHttpResponse:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        pass


class TestOsintHibpLookup(unittest.TestCase):
    """Pengujian fungsi _hibp_lookup dengan mock penuh (dilarang network call)."""

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_fix_stage2_email_with_plus_sign_is_url_encoded(self, mock_urlopen: MagicMock) -> None:
        """
        Verifikasi Fix Stage 2:
        Email yang mengandung tanda '+' (sub-addressing e.g. user+tag@domain.com)
        WAJIB di-encode dengan urllib.parse.quote sehingga tidak menghasilkan malformed URL.
        """
        email_with_plus = "user+tag123@example.com"
        mock_urlopen.return_value = MockHttpResponse(
            b'[{"Name": "ServiceBreach", "Domain": "service.com", "BreachDate": "2022-01-01", "DataClasses": ["Email"]}]'
        )

        ok, result, warning = _hibp_lookup(email_with_plus, api_key="dummy_api_key", timeout=5)

        self.assertTrue(ok)
        self.assertIsNone(warning)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["breaches_count"], 1)
        self.assertEqual(result["breaches"][0]["name"], "ServiceBreach")

        # Verifikasi Request URL yang dikirim ke urlopen
        self.assertTrue(mock_urlopen.called)
        sent_req = mock_urlopen.call_args[0][0]
        self.assertIsInstance(sent_req, Request)

        # Karakter '+' harus di-encode menjadi '%2B' dan '@' menjadi '%40'
        self.assertIn("user%2Btag123%40example.com", sent_req.full_url)
        self.assertNotIn("user+tag123", sent_req.full_url)
        self.assertEqual(sent_req.headers.get("Hibp-api-key"), "dummy_api_key")
        self.assertEqual(sent_req.headers.get("User-agent"), "ai-term-xray")

    def _make_http_error(self, url: str, code: int, msg: str) -> HTTPError:
        import io
        err = HTTPError(url=url, code=code, msg=msg, hdrs={}, fp=io.BytesIO(b""))  # type: ignore[arg-type]
        err.close()
        return err

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_not_pwned_404_response(self, mock_urlopen: MagicMock) -> None:
        """Kasus 404 (Not Found): akun bersih tidak pernah bocor, return True dengan breaches kosong."""
        mock_urlopen.side_effect = self._make_http_error(
            "https://haveibeenpwned.com/api/v3/breachedaccount/safe%40test.com",
            404,
            "Not Found",
        )

        ok, result, warning = _hibp_lookup("safe@test.com", api_key="dummy_api_key", timeout=5)
        self.assertTrue(ok)
        self.assertIsNone(warning)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["breaches_count"], 0)
        self.assertEqual(result["breaches"], [])

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_unauthorized_401_response(self, mock_urlopen: MagicMock) -> None:
        """Kasus 401 Unauthorized: API key invalid atau kadaluarsa."""
        mock_urlopen.side_effect = self._make_http_error(
            "https://haveibeenpwned.com/api/v3/breachedaccount/user%40test.com",
            401,
            "Unauthorized",
        )

        ok, result, warning = _hibp_lookup("user@test.com", api_key="bad_key", timeout=5)
        self.assertFalse(ok)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["http_code"], 401)
        self.assertIn("HTTP 401", str(warning))

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_rate_limited_429_response(self, mock_urlopen: MagicMock) -> None:
        """Kasus 429 Too Many Requests."""
        mock_urlopen.side_effect = self._make_http_error(
            "https://haveibeenpwned.com/api/v3/breachedaccount/user%40test.com",
            429,
            "Too Many Requests",
        )

        ok, result, warning = _hibp_lookup("user@test.com", api_key="key", timeout=5)
        self.assertFalse(ok)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["http_code"], 429)
        self.assertIn("HTTP 429", str(warning))

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_network_url_error(self, mock_urlopen: MagicMock) -> None:
        """Kasus kegagalan jaringan URLError."""
        mock_urlopen.side_effect = URLError("DNS resolution failed")

        ok, result, warning = _hibp_lookup("user@test.com", api_key="key", timeout=5)
        self.assertFalse(ok)
        self.assertEqual(result["status"], "failed")
        self.assertIn("DNS resolution failed", str(warning))

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_timeout_error(self, mock_urlopen: MagicMock) -> None:
        """Kasus timeout koneksi."""
        mock_urlopen.side_effect = TimeoutError("Connection timed out")

        ok, result, warning = _hibp_lookup("user@test.com", api_key="key", timeout=5)
        self.assertFalse(ok)
        self.assertEqual(result["status"], "failed")
        self.assertIn("Connection timed out", str(warning))

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_malformed_json_response(self, mock_urlopen: MagicMock) -> None:
        """Kasus response bukan berupa list (format JSON tidak sesuai)."""
        mock_urlopen.return_value = MockHttpResponse(b'{"statusCode": 200, "message": "Unexpected object"}')

        ok, result, warning = _hibp_lookup("user@test.com", api_key="key", timeout=5)
        self.assertFalse(ok)
        self.assertEqual(result["status"], "unexpected_response")
        self.assertIn("tidak sesuai format", str(warning))

    @patch("system_logic.commands.xray.modules.osint.urlopen")
    def test_hibp_lookup_empty_body(self, mock_urlopen: MagicMock) -> None:
        """Kasus response body kosong."""
        mock_urlopen.return_value = MockHttpResponse(b"")

        ok, result, warning = _hibp_lookup("user@test.com", api_key="key", timeout=5)
        self.assertTrue(ok)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["breaches_count"], 0)


class TestOsintEmailSubcommand(unittest.TestCase):
    """Pengujian subcommand email dengan mock external DNS dan API."""

    def test_email_missing_argument(self) -> None:
        result = run("email", [], {}, {})
        self.assertEqual(result["status"], "error")
        self.assertIn("Email belum diisi", result["title"])

    def test_email_invalid_formats(self) -> None:
        for invalid in ["notanemail", "@missinglocal.com", "missingdomain@", "plain text"]:
            result = run("email", [invalid], {}, {})
            self.assertEqual(result["status"], "error")
            self.assertIn("Email tidak valid", result["title"])

    @patch("system_logic.commands.xray.modules.osint._dns_records")
    def test_email_without_api_key(self, mock_dns: MagicMock) -> None:
        """Jika env HIBP_API_KEY tidak ada, breach lookup dilewati tanpa error fatal."""
        mock_dns.return_value = ({"MX": ["mail.example.com"]}, [])
        with patch.dict(os.environ, {}, clear=True):
            result = run("email", ["test+alias@example.com"], {}, {})

        self.assertEqual(result["status"], "warn")
        findings = result["findings"]
        self.assertEqual(findings["email"], "test+alias@example.com")
        self.assertEqual(findings["domain"], "example.com")
        self.assertEqual(findings["mx_records"], ["mail.example.com"])
        self.assertEqual(findings["breach_lookup"]["status"], "not_run")
        self.assertEqual(findings["breach_lookup"]["reason"], "missing_api_key")
        self.assertTrue(any("HIBP breach lookup tidak dijalankan" in w for w in result["warnings"]))

    @patch("system_logic.commands.xray.modules.osint._hibp_lookup")
    @patch("system_logic.commands.xray.modules.osint._dns_records")
    def test_email_with_api_key_and_breach_detected(
        self, mock_dns: MagicMock, mock_hibp: MagicMock
    ) -> None:
        """Jika breach terdeteksi, warning sensitivitas ditambahkan ke laporan."""
        mock_dns.return_value = ({"MX": ["mail.victim.com"]}, [])
        mock_hibp.return_value = (
            True,
            {
                "status": "ok",
                "breaches_count": 2,
                "breaches": [
                    {"name": "BreachA", "domain": "a.com", "breach_date": "2021-01-01", "data_classes": []},
                    {"name": "BreachB", "domain": "b.com", "breach_date": "2022-01-01", "data_classes": []},
                ],
            },
            None,
        )

        with patch.dict(os.environ, {"HIBP_API_KEY": "valid_token"}):
            result = run("email", ["target+audit@victim.com"], {}, {})

        self.assertEqual(result["status"], "warn")
        self.assertEqual(result["findings"]["breach_lookup"]["breaches_count"], 2)
        mock_hibp.assert_called_once_with("target+audit@victim.com", "valid_token", timeout=12)
        self.assertTrue(any("Email muncul di hasil breach HIBP" in w for w in result["warnings"]))

    @patch("system_logic.commands.xray.modules.osint._hibp_lookup")
    @patch("system_logic.commands.xray.modules.osint._dns_records")
    def test_email_with_custom_env_name(self, mock_dns: MagicMock, mock_hibp: MagicMock) -> None:
        """Mendukung kustomisasi nama env key HIBP via konfigurasi cfg."""
        mock_dns.return_value = ({"MX": []}, [])
        mock_hibp.return_value = (True, {"status": "ok", "breaches_count": 0, "breaches": []}, None)

        cfg = {"xray": {"hibp_api_key_env": "CUSTOM_HIBP_ENV_VAR", "timeout_seconds": 8}}
        with patch.dict(os.environ, {"CUSTOM_HIBP_ENV_VAR": "secret_xyz"}):
            result = run("email", ["admin@example.org"], cfg, {})

        self.assertEqual(result["status"], "ok")
        mock_hibp.assert_called_once_with("admin@example.org", "secret_xyz", timeout=8)


class TestOsintOtherSubcommands(unittest.TestCase):
    """Pengujian subcommand OSINT lainnya dengan mock lengkap."""

    def test_unknown_subcommand(self) -> None:
        result = run("invalid_subcommand", [], {}, {})
        self.assertEqual(result["status"], "error")
        self.assertIn("Subcommand OSINT tidak dikenal", result["title"])

    def test_ip_subcommand_validation(self) -> None:
        res_empty = run("ip", [], {}, {})
        self.assertEqual(res_empty["status"], "error")
        self.assertIn("Alamat IP belum diisi", res_empty["title"])

        res_invalid = run("ip", ["999.888.777.666"], {}, {})
        self.assertEqual(res_invalid["status"], "error")
        self.assertIn("Alamat IP tidak valid", res_invalid["title"])

    @patch("system_logic.commands.xray.modules.osint.http_json")
    def test_ip_subcommand_private_and_global(self, mock_http_json: MagicMock) -> None:
        # Private IP tidak boleh melakukan HTTP lookup ke ip-api
        res_private = run("ip", ["192.168.1.1"], {}, {})
        self.assertEqual(res_private["status"], "warn")
        self.assertTrue(res_private["findings"]["is_private"])
        mock_http_json.assert_not_called()

        # Public IP memanggil http_json
        mock_http_json.return_value = {
            "status": "success",
            "country": "United States",
            "city": "Mountain View",
            "isp": "Google LLC",
        }
        res_public = run("ip", ["8.8.8.8"], {}, {})
        self.assertEqual(res_public["status"], "ok")
        self.assertEqual(res_public["findings"]["public_geo"]["country"], "United States")

    @patch("system_logic.commands.xray.modules.osint._whois_summary")
    @patch("system_logic.commands.xray.modules.osint._dns_records")
    @patch("socket.getaddrinfo")
    def test_domain_subcommand_mocked(
        self, mock_getaddrinfo: MagicMock, mock_dns: MagicMock, mock_whois: MagicMock
    ) -> None:
        mock_getaddrinfo.return_value = [(None, None, None, None, ("93.184.216.34", 80))]
        mock_dns.return_value = ({"A": ["93.184.216.34"]}, [])
        mock_whois.return_value = ({"registrar": "MarkMonitor Inc."}, None)

        res = run("domain", ["example.com"], {}, {})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["findings"]["domain"], "example.com")
        self.assertIn("93.184.216.34", res["findings"]["addresses"])
        self.assertEqual(res["findings"]["whois"]["registrar"], "MarkMonitor Inc.")

    def test_web_subcommand_validation(self) -> None:
        res_empty = run("web", [], {}, {})
        self.assertEqual(res_empty["status"], "error")
        self.assertIn("URL belum diisi", res_empty["title"])

        res_invalid = run("web", ["ftp://not-supported-scheme.com"], {}, {})
        self.assertEqual(res_invalid["status"], "error")
        self.assertIn("URL tidak valid", res_invalid["title"])

    @patch("system_logic.commands.xray.modules.osint._fetch_headers")
    def test_web_subcommand_mocked(self, mock_fetch: MagicMock) -> None:
        mock_fetch.return_value = (
            200,
            "https://example.com",
            {
                "Server": "nginx/1.18.0",
                "Strict-Transport-Security": "max-age=31536000",
                "X-Frame-Options": "DENY",
            },
        )
        res = run("web", ["https://example.com"], {}, {})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["findings"]["status_code"], 200)
        self.assertEqual(res["findings"]["security_headers"]["strict-transport-security"], "present")
        self.assertEqual(res["findings"]["security_headers"]["content-security-policy"], "missing")
        self.assertIn("nginx", res["findings"]["technology_hints"])


if __name__ == "__main__":
    unittest.main()

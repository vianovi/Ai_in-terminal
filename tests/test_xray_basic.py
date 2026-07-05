from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from system_logic.commands.xray.command import _parse_global_options
from system_logic.commands.xray.modules import file_forensics, net


class XrayBasicTests(unittest.TestCase):
    def test_parse_export_txt_path(self) -> None:
        args, opts, err = _parse_global_options(
            ["file", "hash", "sample.bin", "--export", "report.txt"]
        )
        self.assertIsNone(err)
        self.assertEqual(args, ["file", "hash", "sample.bin"])
        self.assertTrue(opts.export_requested)
        self.assertEqual(opts.export_path, "report.txt")

    def test_file_hash_static_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.txt"
            data = b"hello xray\n"
            path.write_bytes(data)

            result = file_forensics.run("hash", [str(path)], {}, {})

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["findings"]["sha256"], hashlib.sha256(data).hexdigest())

    def test_net_scan_rejects_broad_cidr(self) -> None:
        result = net.run("scan", ["192.168.1.0/24"], {}, {})

        self.assertEqual(result["status"], "error")
        self.assertIn("single-host", result["summary"])


if __name__ == "__main__":
    unittest.main()

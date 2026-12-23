from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from system_logic.commands.xray import command, export
from system_logic.commands.xray.command import _parse_global_options
from system_logic.commands.xray.modules import file_forensics, net


class XrayBasicTests(unittest.TestCase):
    def test_export_entry_points_remain_available_from_command(self) -> None:
        self.assertIs(command.XrayOptions, export.XrayOptions)
        self.assertIs(command._export_result, export._export_result)
        self.assertIs(command._resolve_export_format, export._resolve_export_format)
        self.assertIs(command._resolve_export_path, export._resolve_export_path)

    def test_export_format_and_path_resolution(self) -> None:
        opts = command.XrayOptions(export_path="~/report.txt", export_format="html")
        self.assertEqual(command._resolve_export_format(opts), "txt")
        self.assertEqual(command._resolve_export_path({}, opts, "txt"), Path.home() / "report.txt")
        opts.export_path = "report.unknown"
        self.assertEqual(command._resolve_export_path({}, opts, "html"), Path("report.unknown.html"))
        opts.export_path = None
        opts.export_format = None
        self.assertEqual(command._resolve_export_format(opts), "json")
        with patch.object(export, "XRAY_EXPORT_DIR", Path("/tmp/xray-reports")):
            path = command._resolve_export_path({"module": "file", "subcommand": "hash"}, opts, "json")
        self.assertEqual(path.parent, Path("/tmp/xray-reports"))
        self.assertTrue(path.name.endswith("_file_hash.json"))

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
        self.assertIn("satu host", result["summary"])


if __name__ == "__main__":
    unittest.main()

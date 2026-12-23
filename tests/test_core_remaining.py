import os
import unittest
from unittest.mock import patch, MagicMock

from system_logic.core import last_error, memory, exec as core_exec, storage, utils

class TestCoreRemaining(unittest.TestCase):
    @patch("system_logic.core.last_error.atomic_write_json")
    @patch("system_logic.core.last_error.ensure_dir")
    def test_record_last_error(self, mock_ensure_dir, mock_write):
        last_error.record_last_error("stage1", "backend1", "error detail")
        mock_ensure_dir.assert_called_once()
        mock_write.assert_called_once()

    @patch("system_logic.core.last_error.read_json_safe")
    def test_read_last_error(self, mock_read):
        mock_read.return_value = {"stage": "stage1"}
        res = last_error.read_last_error()
        self.assertEqual(res["stage"], "stage1")

        mock_read.return_value = ["not a dict"]
        res2 = last_error.read_last_error()
        self.assertIsNone(res2)

    @patch("system_logic.core.memory.atomic_write_json")
    @patch("system_logic.core.memory.read_json_safe")
    def test_memory_crud(self, mock_read, mock_write):
        mock_read.return_value = {"summary": "val"}
        res = memory.load_memory({})
        self.assertEqual(res.get("summary"), "val")

        memory.save_memory("new_val", {})
        mock_write.assert_called()

        txt = memory.mem_context_text({})
        self.assertIsInstance(txt, str)

    @patch("subprocess.run")
    def test_exec_run_shell(self, mock_run):
        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "hello"
        mock_result.stderr = ""
        mock_run.return_value = mock_result
        
        proc = core_exec.run_shell_command("echo hello", cfg={})
        self.assertEqual(proc.returncode, 0)
        
        proc2 = core_exec.run_argv(["echo", "hello"])
        self.assertEqual(proc2.returncode, 0)

    @patch("urllib.request.urlopen")
    def test_utils_http_json(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"status": "ok"}'
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = utils.http_json("GET", "http://example.com")
        self.assertEqual(res["status"], "ok")
        
        # Test HTTPError
        import urllib.error
        from io import BytesIO
        err = urllib.error.HTTPError("http://example.com", 404, "Not Found", {}, BytesIO(b"error body"))
        mock_urlopen.side_effect = err
        with self.assertRaises(RuntimeError) as ctx:
            utils.http_json("GET", "http://example.com")
        self.assertIn("HTTP 404", str(ctx.exception))

    def test_utils_helpers(self):
        self.assertTrue(utils.looks_like_conn_refused(Exception("Connection refused")))
        self.assertFalse(utils.looks_like_conn_refused(Exception("Timeout")))
        
        self.assertEqual(utils.normalize_model_id("models/gpt-4"), "gpt-4")
        self.assertEqual(utils.normalize_model_id("gpt-4"), "gpt-4")

if __name__ == "__main__":
    unittest.main()

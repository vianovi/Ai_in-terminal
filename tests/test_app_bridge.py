import importlib.machinery
import importlib.util
import io
from contextlib import redirect_stderr
from pathlib import Path
import unittest
from unittest.mock import patch

import system_logic.app.bridge as target_module


def _load_entrypoint_module():
    root = Path(__file__).resolve().parents[1]
    script_path = root / "ai-term"
    loader = importlib.machinery.SourceFileLoader("ai_term_entry", str(script_path))
    spec = importlib.util.spec_from_loader("ai_term_entry", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Test_app_bridge(unittest.TestCase):
    def test_basic_import(self):
        self.assertIsNotNone(target_module)

    def test_root_gate_allows_normal_user(self):
        with patch.object(target_module.os, "geteuid", return_value=1000):
            self.assertIsNone(target_module.check_root_invocation(["ai", "mon", "disk"]))

    def test_root_gate_blocks_disk_with_dolphin_style_message(self):
        err = io.StringIO()
        with patch.object(target_module.os, "geteuid", return_value=0), redirect_stderr(err):
            rc = target_module.dispatch(["ai", "mon", "disk"], {})
        self.assertEqual(rc, 1)
        out = err.getvalue()
        self.assertIn('Running "ai mon disk" with sudo is discouraged.', out)
        self.assertIn('Please run "ai mon disk --sudo" instead.', out)

    def test_root_gate_blocks_batt_even_if_flag_already_present(self):
        err = io.StringIO()
        with patch.object(target_module.os, "geteuid", return_value=0), redirect_stderr(err):
            rc = target_module.dispatch(["ai", "mon", "batt", "--sudo"], {})
        self.assertEqual(rc, 1)
        out = err.getvalue()
        self.assertIn('Running "ai mon batt" with sudo is discouraged.', out)
        self.assertIn('Please run "ai mon batt --sudo" instead.', out)

    def test_root_gate_blocks_other_commands_dynamically_without_sudo(self):
        err = io.StringIO()
        with patch.object(target_module.os, "geteuid", return_value=0), redirect_stderr(err):
            rc = target_module.dispatch(["ai", "mon"], {})
        self.assertEqual(rc, 1)
        out = err.getvalue()
        self.assertIn('Running "ai mon" with sudo is discouraged.', out)
        self.assertIn('Please run "ai mon" without sudo instead.', out)

    def test_entrypoint_main_blocks_before_loading_config(self):
        entry = _load_entrypoint_module()
        err = io.StringIO()
        with (
            patch.object(target_module.os, "geteuid", return_value=0),
            patch.object(entry, "load_config") as mock_load_cfg,
            redirect_stderr(err),
        ):
            rc = entry.main(["ai", "mon", "disk"])
        self.assertEqual(rc, 1)
        mock_load_cfg.assert_not_called()
        self.assertIn('Running "ai mon disk" with sudo is discouraged.', err.getvalue())

    def test_wrapper_env_triggers_gate_without_root(self):
        err = io.StringIO()
        with (
            patch.object(target_module.os, "geteuid", return_value=1000),
            patch.dict(target_module.os.environ, {"AI_TERM_SUDO_WRAPPER": "1"}),
            redirect_stderr(err),
        ):
            rc = target_module.dispatch(["ai", "status"], {})
        self.assertEqual(rc, 1)
        out = err.getvalue()
        self.assertIn('Running "ai status" with sudo is discouraged.', out)
        self.assertIn('Please run "ai status" without sudo instead.', out)


if __name__ == '__main__':
    unittest.main()

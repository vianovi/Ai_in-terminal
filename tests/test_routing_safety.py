from __future__ import annotations

import unittest
from unittest.mock import patch

from system_logic.core.routing import (
    RouteInfo,
    api_active_model_raw,
    api_provider,
    backend_mode,
    route_info,
)
from system_logic.core.safety import (
    SafetyDecision,
    SafetyPolicy,
    default_policy,
    evaluate_command,
    extend_policy,
    is_denied,
    is_risky,
)


class TestRoutingSafety(unittest.TestCase):
    # ============================================================
    # Routing Tests
    # ============================================================
    def test_backend_mode(self) -> None:
        self.assertEqual(backend_mode({"backend_mode": "local"}), "local")
        self.assertEqual(backend_mode({"backend_mode": "API"}), "api")
        self.assertEqual(backend_mode({}), "local")

    def test_api_provider(self) -> None:
        self.assertEqual(api_provider({"api": {"provider": "gemini"}}), "gemini")
        self.assertEqual(api_provider({}), "gemini")

    def test_api_active_model_raw(self) -> None:
        self.assertEqual(api_active_model_raw({"api": {"active_model": "gemini-2.5-flash"}}), "gemini-2.5-flash")
        self.assertEqual(api_active_model_raw({}), "")

    def test_route_info_local(self) -> None:
        cfg = {
            "backend_mode": "local",
            "ollama": {"active_model_ask": "llama3:8b", "active_model_cmd": "codellama"},
        }
        route_ask = route_info(cfg, "ask")
        self.assertEqual(route_ask.backend, "local")
        self.assertEqual(route_ask.model, "llama3:8b")
        self.assertIn("LOCAL • llama3:8b", route_ask.label)

        route_cmd = route_info(cfg, "cmd")
        self.assertEqual(route_cmd.model, "codellama")

    def test_route_info_api(self) -> None:
        cfg = {
            "backend_mode": "api",
            "api": {"provider": "gemini", "active_model": "gemini-2.5-flash"},
        }
        route = route_info(cfg, "ask")
        self.assertEqual(route.backend, "api")
        self.assertEqual(route.provider, "gemini")
        self.assertEqual(route.model, "gemini-2.5-flash")
        self.assertIn("API(gemini) • gemini-2.5-flash", route.label)

    @patch("system_logic.backends.api_gemini.validate_api_config")
    def test_route_info_auto_success(self, mock_validate) -> None:
        mock_validate.return_value = (True, "API siap", "Valid")
        cfg = {
            "backend_mode": "auto",
            "api": {"provider": "gemini", "active_model": "gemini-2.5-flash"},
        }
        route = route_info(cfg, "ask")
        self.assertEqual(route.backend, "api")
        self.assertEqual(route.mode, "auto")
        self.assertEqual(route.note, "auto_api")
        self.assertIn("AUTO→API(gemini) • gemini-2.5-flash (auto_api)", route.label)

    @patch("system_logic.backends.api_gemini.validate_api_config")
    def test_route_info_auto_fallback_local(self, mock_validate) -> None:
        mock_validate.return_value = (False, "No key", "Env missing")
        cfg = {
            "backend_mode": "auto",
            "api": {"provider": "gemini"},
            "ollama": {"active_model_ask": "llama3:8b"},
        }
        route = route_info(cfg, "ask")
        self.assertEqual(route.backend, "local")
        self.assertEqual(route.mode, "auto")
        self.assertEqual(route.note, "auto_local")

    # ============================================================
    # Safety Tests
    # ============================================================
    def test_safety_evaluate_empty(self) -> None:
        res = evaluate_command("")
        self.assertTrue(res.blocked)
        self.assertEqual(res.reasons, ("empty",))

    def test_safety_evaluate_multiline(self) -> None:
        res = evaluate_command("ls\nrm -rf /")
        self.assertTrue(res.blocked)
        self.assertEqual(res.reasons, ("multiline",))

    def test_safety_evaluate_deny_substrings(self) -> None:
        self.assertTrue(is_denied("rm -rf /"))
        self.assertTrue(is_denied("sudo mkfs /dev/sda"))
        self.assertTrue(is_denied(":(){:|:&};:"))
        self.assertTrue(is_denied("poweroff"))

    def test_safety_evaluate_risky_patterns(self) -> None:
        self.assertFalse(is_denied("rm -rf ./tmp_dir"))
        self.assertTrue(is_risky("rm -rf ./tmp_dir"))
        self.assertTrue(is_risky("systemctl disable nginx"))

    def test_safety_evaluate_shell_meta(self) -> None:
        res = evaluate_command("echo hello > file.txt")
        self.assertFalse(res.blocked)
        self.assertTrue(res.needs_confirm)
        self.assertIn("meta", res.flags)

    def test_safety_evaluate_sudo(self) -> None:
        res = evaluate_command("sudo systemctl status nginx")
        self.assertFalse(res.blocked)
        self.assertTrue(res.needs_confirm)
        self.assertIn("sudo", res.flags)

    def test_extend_policy(self) -> None:
        custom_policy = extend_policy(deny_add=["custom_danger"], risky_add=[r"\bcustom_warn\b"])
        self.assertTrue(is_denied("custom_danger", policy=custom_policy))
        self.assertTrue(is_risky("custom_warn", policy=custom_policy))


if __name__ == "__main__":
    unittest.main()

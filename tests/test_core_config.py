from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from system_logic.core import config
from system_logic.core.paths import APP_DIR, CONFIG_PATH


class TestCoreConfig(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        # Patch paths
        self.orig_app_dir = config.APP_DIR
        self.orig_config_path = config.CONFIG_PATH
        config.APP_DIR = self.tmp_path / "ai-term"
        config.CONFIG_PATH = config.APP_DIR / "config.json"

    def tearDown(self) -> None:
        config.APP_DIR = self.orig_app_dir
        config.CONFIG_PATH = self.orig_config_path
        self.tmp_dir.cleanup()

    def test_load_config_fresh_creates_default(self) -> None:
        """Loading config when non-existent should create default config file and return merged defaults."""
        self.assertFalse(config.CONFIG_PATH.exists())
        cfg = config.load_config()
        self.assertTrue(config.CONFIG_PATH.exists())
        self.assertEqual(cfg["backend_mode"], "auto")
        self.assertIn("ollama", cfg)
        self.assertIn("api", cfg)
        self.assertIn("exec", cfg)
        self.assertIn("ui", cfg)
        self.assertIn("xray", cfg)

    def test_load_config_deep_merge_fallback(self) -> None:
        """Existing partial config should be deep-merged with DEFAULT_CONFIG without losing user fields."""
        config.APP_DIR.mkdir(parents=True, exist_ok=True)
        custom = {
            "backend_mode": "local",
            "ollama": {
                "host": "http://custom-host:11434",
            },
            "user_custom_key": "custom_val",
        }
        config.CONFIG_PATH.write_text(json.dumps(custom), encoding="utf-8")

        cfg = config.load_config()
        # Custom values preserved
        self.assertEqual(cfg["backend_mode"], "local")
        self.assertEqual(cfg["ollama"]["host"], "http://custom-host:11434")
        self.assertEqual(cfg["user_custom_key"], "custom_val")
        # Missing default nested values merged
        self.assertEqual(cfg["ollama"]["active_model_ask"], "llama3.1:8b")
        self.assertEqual(cfg["api"]["provider"], "gemini")
        self.assertEqual(cfg["exec"]["shell"], "fish")

    def test_saving_config_atomic(self) -> None:
        """Test saving config atomically using atomic_write_json."""
        config.load_config()
        cfg = config.load_config()
        cfg["backend_mode"] = "api"
        config.atomic_write_json(config.CONFIG_PATH, cfg)

        reloaded = config.load_config()
        self.assertEqual(reloaded["backend_mode"], "api")


if __name__ == "__main__":
    unittest.main()

"""Tests for the read-only 9Router image model probe."""
from __future__ import annotations

import pytest

from image_probe import checker


BASE = "http://localhost:20128/v1"


def test_settings_uses_env_key_name_from_config(monkeypatch):
    monkeypatch.delenv("NINEROUTER_URL", raising=False)
    monkeypatch.setenv("CUSTOM_IMAGE_KEY", "secret-from-env")
    settings = checker.ProbeSettings.from_config({"image": {"api_key_env": "CUSTOM_IMAGE_KEY"}})
    assert settings.base_url == BASE
    assert settings.api_key == "secret-from-env"
    assert settings.api_key_env == "CUSTOM_IMAGE_KEY"
    assert "secret-from-env" not in repr(settings)


def test_url_env_overrides_config_and_requires_https_remote(monkeypatch):
    monkeypatch.setenv("NINEROUTER_URL", "https://router.example/api/v1/")
    settings = checker.ProbeSettings.from_config({"image": {"base_url": "http://localhost:20128"}})
    assert settings.base_url == "https://router.example/api/v1"
    monkeypatch.delenv("NINEROUTER_URL", raising=False)
    with pytest.raises(checker.ProbeConfigError):
        checker.ProbeSettings.from_config({"image": {"base_url": "http://remote.example"}})


def test_inspect_reads_capabilities_without_post(monkeypatch):
    calls = []

    def fake_http_json(method, url, payload, timeout, headers):
        calls.append((method, url, payload))
        if url.endswith("/models/image"):
            return {"data": [{"id": "img-1"}, {"id": "chat-1"}]}
        if "/models/info?" in url:
            return {
                "id": "img-1", "kind": "image",
                "endpoint": "/v1/images/generations",
                "capabilities": ["text2img", "edit"],
            }
        raise AssertionError(url)

    monkeypatch.setattr(checker, "http_json", fake_http_json)
    model = checker.ImageModelProbe(checker.ProbeSettings(BASE)).inspect("img-1")[0]
    assert model.as_dict() == {
        "id": "img-1", "endpoint": "/v1/images/generations",
        "capabilities": ["edit", "text2img"],
        "can_text_to_image": True, "can_edit": True, "can_multi_image": False,
    }
    assert all(method == "GET" and payload is None for method, _, payload in calls)


def test_inspect_all_catalog_models(monkeypatch):
    def fake_http_json(method, url, payload, timeout, headers):
        if url.endswith("/models/image"):
            return {"data": [{"id": "a"}, {"id": "b"}]}
        if "id=a" in url:
            return {"id": "a", "kind": "image", "endpoint": "/v1/images/generations", "capabilities": ["text2img"]}
        if "id=b" in url:
            return {"id": "b", "kind": "image", "endpoint": "/v1/images/generations", "capabilities": ["edit", "multiImage"]}
        raise AssertionError(url)

    monkeypatch.setattr(checker, "http_json", fake_http_json)
    models = checker.ImageModelProbe(checker.ProbeSettings(BASE)).inspect()
    assert [(m.id, m.can_text_to_image, m.can_edit) for m in models] == [
        ("a", True, False), ("b", False, True),
    ]


def test_rejects_chat_model_and_wrong_endpoint(monkeypatch):
    def fake_http_json(method, url, payload, timeout, headers):
        if url.endswith("/models/image"):
            return {"data": [{"id": "chat-1"}]}
        return {"id": "chat-1", "kind": "chat", "endpoint": "/v1/chat/completions", "capabilities": []}

    monkeypatch.setattr(checker, "http_json", fake_http_json)
    with pytest.raises(RuntimeError, match="Metadata"):
        checker.ImageModelProbe(checker.ProbeSettings(BASE)).inspect("chat-1")


def test_secret_fallback_from_fish_file(monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.fish"
    secrets.write_text("# comment\nset -gx OTHER_KEY nope\nset -gx NINEROUTER_KEY 'file-secret'\n")
    monkeypatch.delenv("NINEROUTER_KEY", raising=False)
    settings = checker.ProbeSettings.from_config({"image": {}})
    monkeypatch.setattr(checker, "SECRETS_FILE", secrets)
    settings = checker.ProbeSettings.from_config({"image": {}})
    assert settings.api_key == "file-secret"
    assert "file-secret" not in repr(settings)


def test_environment_key_wins_over_fish_file(monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.fish"
    secrets.write_text("set -gx NINEROUTER_KEY file-secret\n")
    monkeypatch.setattr(checker, "SECRETS_FILE", secrets)
    monkeypatch.setenv("NINEROUTER_KEY", "env-secret")
    settings = checker.ProbeSettings.from_config({"image": {}})
    assert settings.api_key == "env-secret"


def test_main_reports_empty_catalog(monkeypatch, capsys):
    def fake_http_json(method, url, payload, timeout, headers):
        if url.endswith("/models/image"):
            return {"data": []}
        raise AssertionError(url)

    monkeypatch.setattr(checker, "http_json", fake_http_json)
    monkeypatch.setattr(checker.ImageModelProbe, "__init__", lambda self, settings=None: setattr(self, "settings", checker.ProbeSettings(BASE)))
    checker.main()
    out = capsys.readouterr().out
    assert "Tidak ada model image" in out
    assert "Aktifkan provider image" in out

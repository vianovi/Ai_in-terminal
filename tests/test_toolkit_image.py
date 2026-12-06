"""Image API contract and real file roundtrips; transport never leaves the process."""
import base64
from io import BytesIO
from http.client import IncompleteRead
import json
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from system_logic.backends import api_image as api
from system_logic.commands.toolkit import image_command as cli


MODEL = "fixture/image-model"
INFO = {"id": MODEL, "kind": "image", "endpoint": "/v1/images/generations",
        "capabilities": ["text2img", "edit", "multiImage"]}
CONFIG = {"image": {"base_url": "http://localhost:20128", "model": MODEL}}


@pytest.fixture(autouse=True)
def isolated_image_env(monkeypatch):
    monkeypatch.delenv("NINEROUTER_URL", raising=False)
    monkeypatch.delenv("NINEROUTER_KEY", raising=False)


@pytest.fixture
def png():
    Image = pytest.importorskip("PIL.Image")
    stream = BytesIO()
    Image.new("RGB", (12, 8), "teal").save(stream, "PNG")
    return stream.getvalue()


@pytest.fixture
def photo(tmp_path, png):
    path = tmp_path / "foto lama.png"
    path.write_bytes(png)
    return path


@pytest.fixture
def transport(monkeypatch, png):
    requests = []

    def open_request(request, timeout):
        requests.append(request)
        assert timeout > 0
        if request.full_url.endswith("/models/image"):
            data = {"data": [{"id": MODEL}]}
        elif "/models/info?" in request.full_url:
            data = INFO
        elif request.full_url.endswith("/images/generations"):
            data = {"data": [{"b64_json": base64.b64encode(png).decode()}]}
        else:
            pytest.fail("Unexpected endpoint")
        return BytesIO(json.dumps(data).encode())

    monkeypatch.setattr(api, "build_opener", lambda *args: Mock(open=open_request))
    return requests


def inputs(monkeypatch, values):
    answers = iter(values)
    monkeypatch.setattr(cli, "prompt_text", lambda _: next(answers))


def test_settings_env_precedence_and_key_redaction(monkeypatch):
    monkeypatch.setenv("NINEROUTER_URL", "https://router.example/proxy/v1/")
    monkeypatch.setenv("NINEROUTER_KEY", "secret-fixture")
    settings = api.ImageSettings.from_config(CONFIG)
    assert settings.base_url == "https://router.example/proxy/v1"
    assert settings.api_key == "secret-fixture"
    assert "secret-fixture" not in repr(settings)


@pytest.mark.parametrize("url", ["", "file:///tmp/x", "http://remote.example", "https://a:secret@host", "https://host?key=secret", "https://host#token", "https://host:bad", "https://host/\nfoo"])
def test_bad_config_url(url):
    with pytest.raises(api.ImageError):
        api.ImageSettings.from_config({"image": {"base_url": url}})


@pytest.mark.parametrize("timeout", [0, -1, "bad", None, float("inf"), float("nan"), 1801])
def test_timeout_validation(timeout):
    with pytest.raises(api.ImageError):
        api.ImageSettings.from_config({"image": {"base_url": "https://router.example", "timeout_seconds": timeout}})


def test_relative_source_and_no_local_path_in_payload(monkeypatch, photo, png, transport):
    monkeypatch.chdir(photo.parent)
    refs = api.load_attachments([photo.name])
    assert refs[0].path == photo
    assert (refs[0].width, refs[0].height) == (12, 8)
    assert "data:image" not in repr(refs[0])
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    assert client.models()[0]["id"] == MODEL
    result = client.generate(client.model_info(MODEL), "restore", refs)
    assert result == [(png, ".png")]
    request = transport[-1]
    body = json.loads(request.data)
    assert request.get_header("Accept") == "application/json"
    assert body["images"] == ["data:image/png;base64," + base64.b64encode(png).decode()]
    assert str(photo) not in request.data.decode()
    assert photo.name not in request.data.decode()
    assert body["response_format"] == "b64_json"


def test_single_reference_model_uses_image(photo, transport):
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    info = dict(INFO, capabilities=["edit"])
    client.generate(info, "restore", api.load_attachments([str(photo)]))
    body = json.loads(transport[-1].data)
    assert body["image"].startswith("data:image/png;base64,")
    assert "images" not in body


def test_multiple_references(photo, transport):
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    client.generate(INFO, "combine", api.load_attachments([str(photo)] * 2))
    assert len(json.loads(transport[-1].data)["images"]) == 2


def test_generation_has_no_attachment_fields(transport):
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    client.generate(INFO, "new image", [])
    assert set(json.loads(transport[-1].data)) == {"model", "prompt", "response_format"}


@pytest.mark.parametrize("caps,count", [([], 1), (["edit"], 2), (["multiImage"], 1), ("edit", 1), (["edit"], 0)])
def test_unsupported_edit_rejected_before_request(monkeypatch, caps, count):
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    request = Mock()
    monkeypatch.setattr(client, "_request", request)
    with pytest.raises(api.ImageError):
        client.generate(dict(INFO, capabilities=caps), "test", [None] * count)
    request.assert_not_called()


def test_dotenv_and_symlink_never_opened(tmp_path, monkeypatch):
    link = tmp_path / "photo.png"
    link.symlink_to(tmp_path / ".env")
    opened = Mock(side_effect=AssertionError("Must not read dotenv"))
    monkeypatch.setattr(Path, "open", opened)
    for path in [tmp_path / ".env", tmp_path / ".env.local", link]:
        with pytest.raises(api.ImageError, match=".env"):
            api.load_attachments([str(path)])
    opened.assert_not_called()


def test_invalid_image_never_uploaded(tmp_path):
    path = tmp_path / "bad.png"
    path.write_bytes(b"not an image")
    with pytest.raises(api.ImageError, match="gambar"):
        api.load_attachments([str(path)])


def test_image_limits(monkeypatch, photo):
    with pytest.raises(api.ImageError, match="8 gambar"):
        api.load_attachments([str(photo)] * 9)
    monkeypatch.setattr(api, "MAX_IMAGE_BYTES", 1)
    with pytest.raises(api.ImageError, match="Batas lampiran"):
        api.load_attachments([str(photo)])


@pytest.mark.parametrize("fmt,extension", [("PNG", ".png"), ("JPEG", ".jpg"), ("WEBP", ".webp")])
def test_actual_decoded_format_determines_extension(fmt, extension):
    Image = pytest.importorskip("PIL.Image")
    stream = BytesIO()
    Image.new("RGB", (4, 4)).save(stream, fmt)
    encoded = base64.b64encode(stream.getvalue()).decode()
    assert api.decode_images({"data": [{"url": "data:image/png;base64," + encoded}]})[0][1] == extension


@pytest.mark.parametrize("response", [{}, {"data": []}, {"data": [None]}, {"data": [{}]},
    {"data": [{"b64_json": "!!invalid!!"}]}, {"data": [{"url": "https://host/image.png"}]},
    {"data": [{"url": "data:image/png,abc"}]}, {"data": [{"b64_json": "bm90LWFuLWltYWdl"}]}])
def test_bad_responses(response):
    with pytest.raises(api.ImageError):
        api.decode_images(response)


@pytest.mark.parametrize("code", [302, 400, 401, 403, 404, 429, 500])
def test_http_errors_redacted_no_retry(monkeypatch, code):
    opener = Mock()
    opener.open.side_effect = HTTPError("https://secret.example", code, "secret", {}, BytesIO(b"secret body"))
    monkeypatch.setattr(api, "build_opener", lambda *a: opener)
    with pytest.raises(api.ImageError) as caught:
        api.ImageClient(api.ImageSettings.from_config(CONFIG)).generate(INFO, "prompt", [])
    assert "secret" not in str(caught.value)
    assert str(code) in str(caught.value)
    assert opener.open.call_count == 1


def test_transport_timeout_redacted(monkeypatch):
    opener = Mock()
    opener.open.side_effect = URLError("secret")
    monkeypatch.setattr(api, "build_opener", lambda *a: opener)
    with pytest.raises(api.ImageError, match="timeout") as caught:
        api.ImageClient(api.ImageSettings.from_config(CONFIG)).models()
    assert "secret" not in str(caught.value)


def test_incomplete_http_response_is_friendly(monkeypatch):
    opener = Mock()
    opener.open.side_effect = IncompleteRead(b"secret-partial-body")
    monkeypatch.setattr(api, "build_opener", lambda *a: opener)
    with pytest.raises(api.ImageError) as caught:
        api.ImageClient(api.ImageSettings.from_config(CONFIG)).models()
    assert "secret" not in str(caught.value)


def test_response_limit(monkeypatch):
    monkeypatch.setattr(api, "MAX_RESPONSE_BYTES", 2)
    monkeypatch.setattr(api, "build_opener", lambda *a: Mock(open=lambda *a, **k: BytesIO(b"long")))
    with pytest.raises(api.ImageError, match="64 MiB"):
        api.ImageClient(api.ImageSettings.from_config(CONFIG)).models()


@pytest.mark.parametrize("result", [b"not-json", b'[]', b'{"error":"secret"}', b'{"data":{}}', b'{"data":[]}'])
def test_malformed_catalog(monkeypatch, result):
    monkeypatch.setattr(api, "build_opener", lambda *a: Mock(open=lambda *a, **k: BytesIO(result)))
    with pytest.raises(api.ImageError):
        api.ImageClient(api.ImageSettings.from_config(CONFIG)).models()


def test_model_endpoint_not_trusted(monkeypatch):
    client = api.ImageClient(api.ImageSettings.from_config(CONFIG))
    monkeypatch.setattr(client, "_request", lambda *a: dict(INFO, endpoint="https://other.example"))
    with pytest.raises(api.ImageError, match="Metadata"):
        client.model_info(MODEL)


def test_save_never_overwrites_source(photo, png):
    saved = api.save_images([(png, ".png")], photo.parent, photo.stem)
    assert saved == [photo.with_name("foto lama-1.png")]
    assert photo.read_bytes() == png
    assert saved[0].read_bytes() == png


@pytest.mark.parametrize("name", ["", ".", "..", "../outside", "/tmp/file", ".env", "a\\b", "a\nname", "a" * 181])
def test_bad_output_name(name):
    with pytest.raises(api.ImageError):
        api.validate_output_name(name)


def test_wizard_roundtrip_default_output(monkeypatch, tmp_path, photo, png, transport, capsys):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    inputs(monkeypatch, ["", "Perjelas", "", "", "1"])
    assert cli.handle([photo.name], CONFIG) == 0
    result = tmp_path / "Pictures" / "ai-astnt_images" / photo.name
    assert result.read_bytes() == png
    body = json.loads(transport[-1].data)
    assert body["prompt"].startswith(cli.PRESERVE_PROMPT)
    output = capsys.readouterr().out
    assert "ONLINE" in output and "pixel-perfect" in output and str(result) in output


def test_wizard_custom_output_multiple_refs(monkeypatch, tmp_path, photo, transport):
    out = tmp_path / "custom"
    inputs(monkeypatch, ["2", "baru", str(out), "1"])
    assert cli.handle([str(photo), str(photo), "--model", MODEL, "--prompt", "combine"], CONFIG) == 0
    assert (out / "baru.png").exists()
    body = json.loads(transport[-1].data)
    assert body["prompt"] == "combine"
    assert len(body["images"]) == 2


def test_wizard_generation_model_selection(monkeypatch, tmp_path, transport):
    inputs(monkeypatch, ["", "Lukis gunung", "invalid", "1", "gunung", str(tmp_path), "1"])
    assert cli.handle([], {"image": {"base_url": "http://localhost:20128"}}) == 0
    assert (tmp_path / "gunung.png").exists()


def test_cancel_before_upload(monkeypatch, photo, transport, tmp_path):
    out = tmp_path / "cancelled"
    inputs(monkeypatch, ["", "restore", "", str(out), ""])
    assert cli.handle([str(photo)], CONFIG) == 0
    assert len(transport) == 2
    assert all(r.data is None for r in transport)
    assert not out.exists()


def test_ctrl_c_no_traceback(monkeypatch, capsys):
    monkeypatch.setattr(cli, "prompt_text", Mock(side_effect=KeyboardInterrupt))
    assert cli.handle([], CONFIG) == 130
    assert "Traceback" not in capsys.readouterr().out


def test_help_needs_no_config_or_network(capsys):
    from system_logic.commands.toolkit.command import handle
    assert handle(["image", "--help"], {}) == 0
    output = capsys.readouterr().out
    assert "toolkit image" in output and "NINEROUTER_URL" in output


@pytest.mark.parametrize("args", [["--out", "x"], ["--model"], ["--prompt="], ["--model", "x", "--model", "y"]])
def test_bad_cli_args(args, capsys):
    assert cli.handle(args, {}) == 2
    assert "Traceback" not in capsys.readouterr().out


def test_api_key_only_in_header(monkeypatch, transport):
    monkeypatch.setenv("NINEROUTER_KEY", "secret-fixture")
    api.ImageClient(api.ImageSettings.from_config(CONFIG)).generate(INFO, "new", [])
    request = transport[-1]
    assert request.get_header("Authorization") == "Bearer secret-fixture"
    assert b"secret-fixture" not in request.data


def test_redirects_are_disabled():
    assert api._NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://elsewhere") is None

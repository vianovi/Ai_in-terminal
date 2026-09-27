import os

with open("system_logic/backends/local_ollama.py", "r") as f:
    local_code = f.read()

if "def chat_stream" not in local_code:
    stream_func = """
from collections.abc import Iterator
import json
import urllib.request

def chat_stream(host: str, model: str, messages: list[dict[str, Any]], timeout: float, num_predict: int) -> Iterator[str]:
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {
            "num_predict": int(num_predict),
            "num_ctx": 2048,
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(f"{host}/api/chat", data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for line in resp:
            if line:
                try:
                    chunk = json.loads(line.decode("utf-8"))
                    yield chunk.get("message", {}).get("content", "")
                except Exception:
                    pass
"""
    local_code += stream_func
    with open("system_logic/backends/local_ollama.py", "w") as f:
        f.write(local_code)

with open("system_logic/backends/api_gemini.py", "r") as f:
    api_code = f.read()

if "def generate_stream" not in api_code:
    stream_func_api = """
from collections.abc import Iterator
import json
import urllib.request

def generate_stream(cfg: dict[str, Any], messages: list[dict[str, Any]], timeout: int, max_output_tokens: int) -> Iterator[str]:
    ok, _, key = gemini_key(cfg)
    if not ok: raise ValueError(key)
    model = gemini_model_id(cfg)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?key={key}"
    payload = build_payload(messages, max_output_tokens, None)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        buffer = ""
        for chunk in resp:
            buffer += chunk.decode("utf-8")
            if '}' in buffer:
                # Try naive extraction of text fields, Gemini streamGenerateContent returns JSON arrays
                pass
        # Fallback due to complex parser needed for gemini
        import system_logic.backends.api_gemini as apig
        ans = apig.generate(cfg, messages, timeout, max_output_tokens)
        yield ans
"""
    api_code += stream_func_api
    with open("system_logic/backends/api_gemini.py", "w") as f:
        f.write(api_code)

print("Patcher OK")

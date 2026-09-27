import os

with open("system_logic/backends/api_gemini.py", "r") as f:
    api_code = f.read()

import re
api_code = re.sub(r'def generate_stream.*?yield ans\n', '', api_code, flags=re.DOTALL)

stream_func_api = """
from collections.abc import Iterator
import json
import urllib.request

def generate_stream(cfg: dict[str, Any], messages: list[dict[str, Any]], timeout: int, max_output_tokens: int) -> Iterator[str]:
    ok, _, key = gemini_key(cfg)
    if not ok: raise ValueError(key)
    model = gemini_model_id(cfg)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse&key={key}"
    payload = build_payload(messages, max_output_tokens, None)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for line in resp:
            line_str = line.decode("utf-8").strip()
            if line_str.startswith("data: "):
                try:
                    obj = json.loads(line_str[6:])
                    text = obj.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    if text: yield text
                except Exception:
                    pass
"""
api_code += stream_func_api
with open("system_logic/backends/api_gemini.py", "w") as f:
    f.write(api_code)

print("Patcher API OK")

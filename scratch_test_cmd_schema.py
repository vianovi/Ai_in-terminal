import json, os
from system_logic.core.storage import read_json_safe
from system_logic.backends.api_gemini import generate
from system_logic.core.paths import CONFIG_PATH
from system_logic.commands.cmd.command import JSON_SCHEMA

cfg = read_json_safe(CONFIG_PATH)

messages = [{"role": "user", "content": "command buat hapus branch di CLI baik origin maupun tidak"}]

try:
    ans = generate(cfg, messages, timeout=30, max_output_tokens=300, json_schema=JSON_SCHEMA)
    print("SUCCESS")
    print(ans)
except Exception as e:
    print("ERROR:", e)

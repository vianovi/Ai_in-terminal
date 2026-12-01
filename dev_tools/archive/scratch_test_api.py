import json, os
from system_logic.core.storage import read_json_safe
from system_logic.backends.api_gemini import generate
from system_logic.core.paths import CONFIG_PATH

cfg = read_json_safe(CONFIG_PATH)
try:
    ans = generate(cfg, [{"role": "user", "content": "Hello"}], timeout=30, max_output_tokens=100)
    print("SUCCESS")
except Exception as e:
    print("ERROR:")
    print(e)

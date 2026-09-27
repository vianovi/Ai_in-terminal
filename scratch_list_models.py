from system_logic.core.paths import CONFIG_PATH
from system_logic.core.storage import read_json_safe
from system_logic.backends.local_ollama import list_models as ollama_models
from system_logic.backends.api_gemini import list_models as gemini_models

cfg = read_json_safe(CONFIG_PATH)

print("LOCAL:")
try:
    print(ollama_models("http://localhost:11434"))
except Exception as e:
    print(e)

print("\nAPI:")
try:
    print(gemini_models(cfg)[:3])  # just show 3
except Exception as e:
    print(e)

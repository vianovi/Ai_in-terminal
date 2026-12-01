import re

# 1. Fix local_ollama.py
with open("system_logic/backends/local_ollama.py", "r") as f:
    local_code = f.read()

old_local_stream = """    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for line in resp:
            if line:
                try:
                    chunk = json.loads(line.decode("utf-8"))
                    yield chunk.get("message", {}).get("content", "")
                except Exception:
                    pass"""

new_local_stream = """    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            line = resp.readline()
            if not line:
                break
            try:
                chunk = json.loads(line.decode("utf-8"))
                content = chunk.get("message", {}).get("content", "")
                if content:
                    yield content
            except Exception:
                pass"""

local_code = local_code.replace(old_local_stream, new_local_stream)
with open("system_logic/backends/local_ollama.py", "w") as f:
    f.write(local_code)

# 2. Fix api_gemini.py
with open("system_logic/backends/api_gemini.py", "r") as f:
    api_code = f.read()

old_api_stream = """    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for line in resp:
            line_str = line.decode("utf-8").strip()"""

new_api_stream = """    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            line = resp.readline()
            if not line:
                break
            line_str = line.decode("utf-8").strip()"""

api_code = api_code.replace(old_api_stream, new_api_stream)
with open("system_logic/backends/api_gemini.py", "w") as f:
    f.write(api_code)

# 3. Fix ask/command.py oneshot streaming
with open("system_logic/commands/ask/command.py", "r") as f:
    ask_code = f.read()

# Replace API oneshot non-streaming with streaming
old_ask_api_oneshot = """            try:
                with Spinner("Sili Pinter 💍 lagi nyusun jawaban..."):
                    ans = gemini_generate(
                        cfg, messages, timeout=60, max_output_tokens=api_tokens_oneshot()
                    )
                flush_stdin()
                _render_oneshot(cfg, user_text=text, backend="api", answer=ans, plain=plain)
                return 0"""

new_ask_api_oneshot = """            try:
                stream_it = gemini_generate_stream(
                    cfg, messages, timeout=60, max_output_tokens=api_tokens_oneshot()
                )
                label, _ = ask_ui.persona_label("api")
                ans = ask_ui.print_chat_turn_stream(label, "api", stream_it, plain)
                flush_stdin()
                return 0"""

ask_code = ask_code.replace(old_ask_api_oneshot, new_ask_api_oneshot)

# Replace LOCAL oneshot non-streaming with streaming
old_ask_local_oneshot = """        with Spinner("Sili AI 🌿 lagi nyusun jawaban..."):
            ans = ollama_chat(host, model, messages, timeout=220, num_predict=tok)
        flush_stdin()
        _render_oneshot(
            cfg,
            user_text=text,
            backend="local",
            answer=_sanitize_paragraph(ans),
            plain=plain,
        )"""

new_ask_local_oneshot = """        stream_it = ollama_chat_stream(
            host, model, messages, timeout=220, num_predict=tok
        )
        label, _ = ask_ui.persona_label("local")
        ans = ask_ui.print_chat_turn_stream(label, "local", stream_it, plain)
        flush_stdin()"""

ask_code = ask_code.replace(old_ask_local_oneshot, new_ask_local_oneshot)

with open("system_logic/commands/ask/command.py", "w") as f:
    f.write(ask_code)

print("Streaming Fixes Applied Successfully!")

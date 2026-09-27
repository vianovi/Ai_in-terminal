import os, re

# Update ui.py
with open("system_logic/commands/ask/ui.py", "r") as f:
    ui_code = f.read()

if "print_chat_turn_stream" not in ui_code:
    stream_ui = """
import sys
def print_chat_turn_stream(label: str, backend: str, stream_iter, plain: bool) -> str:
    cols, _ = term_size()
    if not plain:
        _, emo = persona_label(backend)
        print(f"{c_dim()}{hr(width=min(cols, 56))}{c_reset()}")
        sys.stdout.write(f"{c_bold()}{emo} {label}:{c_reset()} ")
    else:
        sys.stdout.write(f"{label}: ")
        
    sys.stdout.flush()
    
    full_answer = ""
    # Very basic streaming print, ignoring word wrap for realtime feel
    for chunk in stream_iter:
        sys.stdout.write(chunk)
        sys.stdout.flush()
        full_answer += chunk
    
    print("\\n")
    return full_answer
"""
    ui_code += stream_ui
    with open("system_logic/commands/ask/ui.py", "w") as f:
        f.write(ui_code)

# Update command.py
with open("system_logic/commands/ask/command.py", "r") as f:
    cmd_code = f.read()

cmd_code = cmd_code.replace(
    "from system_logic.backends.api_gemini import (",
    "from system_logic.backends.api_gemini import (\n    generate_stream as gemini_generate_stream,"
)
cmd_code = cmd_code.replace(
    "from system_logic.backends.local_ollama import chat as ollama_chat",
    "from system_logic.backends.local_ollama import chat as ollama_chat, chat_stream as ollama_chat_stream"
)

# API streaming replacement
api_old = """                        with ChatSpinner("Sili Pinter 💍 lagi mikir..."):
                            answer = gemini_generate(
                                cfg, history, timeout=90, max_output_tokens=api_tokens_chat()
                            )
                        flush_stdin()
                        used_api_at_least_once = True
                        history.append({"role": "assistant", "content": answer})
                        ask_ui.print_chat_turn(
                            label, backend="api", answer=answer, plain=plain
                        )"""
api_new = """                        stream_it = gemini_generate_stream(
                            cfg, history, timeout=90, max_output_tokens=api_tokens_chat()
                        )
                        answer = ask_ui.print_chat_turn_stream(label, "api", stream_it, plain)
                        flush_stdin()
                        used_api_at_least_once = True
                        history.append({"role": "assistant", "content": answer})"""
cmd_code = cmd_code.replace(api_old, api_new)

# Local streaming replacement
local_old = """                with ChatSpinner("Sili AI 🌿 lagi mikir..."):
                    answer = ollama_chat(
                        host, model, history, timeout=260, num_predict=tok
                    )
                flush_stdin()
                history.append({"role": "assistant", "content": answer})
                ask_ui.print_chat_turn(
                    label, backend="local", answer=answer, plain=plain
                )"""
local_new = """                stream_it = ollama_chat_stream(
                    host, model, history, timeout=260, num_predict=tok
                )
                answer = ask_ui.print_chat_turn_stream(label, "local", stream_it, plain)
                flush_stdin()
                history.append({"role": "assistant", "content": answer})"""
cmd_code = cmd_code.replace(local_old, local_new)

with open("system_logic/commands/ask/command.py", "w") as f:
    f.write(cmd_code)
print("Patch Ask OK")

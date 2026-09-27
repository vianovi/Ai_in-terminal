with open("system_logic/commands/ask/command.py", "r") as f:
    cmd_code = f.read()

oneshot_api_old = """                    with ChatSpinner("Sili Pinter 💍 lagi mikir..."):
                        ans = gemini_generate(
                            cfg, messages, timeout=120, max_output_tokens=api_tokens_oneshot()
                        )
                    if not plain:
                        print(ask_ui.format_answer_block("api", ans), end="")
                    else:
                        print(ans)"""
oneshot_api_new = """                    stream_it = gemini_generate_stream(
                        cfg, messages, timeout=120, max_output_tokens=api_tokens_oneshot()
                    )
                    ans = ask_ui.print_chat_turn_stream(label, "api", stream_it, plain)"""
cmd_code = cmd_code.replace(oneshot_api_old, oneshot_api_new)

oneshot_local_old = """            with ChatSpinner("Sili AI 🌿 lagi mikir..."):
                ans = ollama_chat(
                    host, model, messages, timeout=300, num_predict=tok
                )
            if not plain:
                print(ask_ui.format_answer_block("local", ans), end="")
            else:
                print(ans)"""
oneshot_local_new = """            stream_it = ollama_chat_stream(
                host, model, messages, timeout=300, num_predict=tok
            )
            ans = ask_ui.print_chat_turn_stream(label, "local", stream_it, plain)"""
cmd_code = cmd_code.replace(oneshot_local_old, oneshot_local_new)

with open("system_logic/commands/ask/command.py", "w") as f:
    f.write(cmd_code)
print("Patch Oneshot OK")

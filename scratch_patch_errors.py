import re

# 1. Update utils for error translation
with open("system_logic/core/utils.py", "r") as f:
    utils_code = f.read()

if "translate_api_error" not in utils_code:
    err_func = """
def translate_api_error(ex: Exception) -> str:
    msg = str(ex).lower()
    if "429" in msg or "quota" in msg or "exhausted" in msg:
        return "Limit kuota API tercapai"
    if "400" in msg or "api key not valid" in msg or "invalid_argument" in msg:
        return "Kunci API tidak valid"
    if "503" in msg or "unavailable" in msg or "overloaded" in msg:
        return "Server AI sedang penuh/sibuk"
    if "404" in msg or "not found" in msg:
        return "Model tidak ditemukan"
    if "timeout" in msg:
        return "Koneksi timeout"
    return "Gangguan koneksi/sistem"
"""
    utils_code += err_func
    with open("system_logic/core/utils.py", "w") as f:
        f.write(utils_code)

# 2. Patch ask/command.py
with open("system_logic/commands/ask/command.py", "r") as f:
    ask_code = f.read()

ask_code = ask_code.replace(
    "from system_logic.core.utils import is_internet_available",
    "from system_logic.core.utils import is_internet_available, translate_api_error"
)

# Patching _chat_loop exception
ask_code = re.sub(
    r'except Exception as ex:\n\s+record_last_error\("ask_chat", "api", str\(ex\)\)\n\s+if not plain:\n\s+print_system\("😿 API error. Fallback ke LOCAL."\)',
    r'except Exception as ex:\n                        record_last_error("ask_chat", "api", str(ex))\n                        if not plain:\n                            reason = translate_api_error(ex)\n                            print_system(f"😿 API error ({reason}). Fallback ke LOCAL.")',
    ask_code
)

# Patching _oneshot exception
ask_code = re.sub(
    r'except Exception as ex:\n\s+record_last_error\("ask_oneshot", "api", str\(ex\)\)\n\s+if not plain:\n\s+print_system\("😿 API error. Fallback ke LOCAL."\)',
    r'except Exception as ex:\n                    record_last_error("ask_oneshot", "api", str(ex))\n                    if not plain:\n                        reason = translate_api_error(ex)\n                        print_system(f"😿 API error ({reason}). Fallback ke LOCAL.")',
    ask_code
)

with open("system_logic/commands/ask/command.py", "w") as f:
    f.write(ask_code)


# 3. Patch cmd/command.py
with open("system_logic/commands/cmd/command.py", "r") as f:
    cmd_code = f.read()

cmd_code = cmd_code.replace(
    "from system_logic.core.utils import is_internet_available",
    "from system_logic.core.utils import is_internet_available, translate_api_error"
)

# Patching _generate_api exception usage in handle
cmd_code = re.sub(
    r'except Exception as ex:\n\s+record_last_error\("cmd_generate", "api", str\(ex\)\)\n\s+flush_stdin\(\)\n\s+print_system\("😿 API error. Fallback ke LOCAL."\)',
    r'except Exception as ex:\n                record_last_error("cmd_generate", "api", str(ex))\n                flush_stdin()\n                reason = translate_api_error(ex)\n                print_system(f"😿 API error ({reason}). Fallback ke LOCAL.")',
    cmd_code
)

with open("system_logic/commands/cmd/command.py", "w") as f:
    f.write(cmd_code)

print("Patch Error Translation OK")

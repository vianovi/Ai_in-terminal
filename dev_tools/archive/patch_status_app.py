from pathlib import Path
p = Path("system_logic/commands/ai/subcommands/status/app.py")
c = p.read_text(encoding="utf-8")

new_section = """
    # Available Tools (Control Panel Hint)
    print(ui.section("Available Tools & Modules"))
    print(ui.clamp(f"- {ui.c_cyan()}ask{ui.c_reset()}       : AI Assistant (Chat / One-Shot)", cols))
    print(ui.clamp(f"- {ui.c_cyan()}cmd{ui.c_reset()}       : Generate bash commands", cols))
    print(ui.clamp(f"- {ui.c_cyan()}mon{ui.c_reset()}       : Real-time System Monitor", cols))
    print(ui.clamp(f"- {ui.c_cyan()}toolkit{ui.c_reset()}   : Downloader, Speedtest, URL Inspector", cols))
    print(ui.clamp(f"- {ui.c_cyan()}xray{ui.c_reset()}      : Security OSINT, File Entropy, Net Scanner", cols))
    print(ui.clamp(f"- {ui.c_cyan()}gitx{ui.c_reset()}      : AI Git Assistant (auto-commit)", cols))
    print("")

    # Conclusion
"""
import re
c = re.sub(r'(\n\s+)# Conclusion', new_section, c)
p.write_text(c, encoding="utf-8")

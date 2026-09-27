from pathlib import Path
p = Path("system_logic/commands/ai/subcommands/status/app.py")
c = p.read_text(encoding="utf-8")
if "from typing import Any" not in c:
    c = "from typing import Any\n" + c
p.write_text(c, encoding="utf-8")

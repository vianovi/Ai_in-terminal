import re
from pathlib import Path

def fix(p):
    c = p.read_text(encoding="utf-8")
    # match except ImportError: and following empty lines until next non-empty line
    lines = c.split("\n")
    for i in range(len(lines)-1):
        if "except ImportError:" in lines[i]:
            # count leading spaces
            spaces = len(lines[i]) - len(lines[i].lstrip())
            # check next line
            next_line = lines[i+1].strip()
            if next_line == "" or not next_line.startswith("pass"):
                lines[i] = lines[i] + "\n" + " " * (spaces + 4) + "pass"
    c = "\n".join(lines)
    # also remove double passes if they exist
    c = re.sub(r'(\s+)pass\n\1pass', r'\1pass', c)
    p.write_text(c, encoding="utf-8")

for p in Path("system_logic").rglob("*.py"):
    fix(p)

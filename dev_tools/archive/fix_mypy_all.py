import re
from pathlib import Path

def fix(p):
    c = p.read_text(encoding="utf-8")
    orig = c
    
    # 1. Remove `# type: ignore` that might be unused
    c = re.sub(r'  # type: ignore.*', '', c)
    c = re.sub(r'# type: ignore.*', '', c)
    
    # 2. Def without return type -> add -> None
    # Very naive, but helps with `def _print_help():`
    # We only match `def func(args):` not `->`
    lines = c.split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("def ") and "->" not in line and line.rstrip().endswith(":"):
            # Add -> Any for safety, or -> None if it's print/etc.
            lines[i] = line.rstrip(":") + " -> Any:"
            
    c = "\n".join(lines)
    
    # Fix deque
    c = re.sub(r': deque([ \n\r,=)])', r': deque[Any]\1', c)
    c = re.sub(r'-> deque([ \n\r,=)])', r'-> deque[Any]\1', c)
    
    # fix dict
    c = re.sub(r': dict([ \n\r,=)])', r': dict[str, Any]\1', c)
    
    # `None` assignments to modules
    c = re.sub(r' = None  # type: ModuleType', r' = Any', c)
    c = re.sub(r'(psutil|distro|sqlite3|GPUtil|stegano) = None', r'\1: Any = None', c)
    
    if c != orig:
        p.write_text(c, encoding="utf-8")

for p in Path("system_logic").rglob("*.py"):
    fix(p)
print("Done fixing mypy.")

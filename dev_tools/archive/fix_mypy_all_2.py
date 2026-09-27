import re
from pathlib import Path

def fix(p):
    c = p.read_text(encoding="utf-8")
    orig = c
    
    # dict -> Dict
    c = re.sub(r': Dict([ \n\r,=)])', r': Dict[str, Any]\1', c)
    c = re.sub(r'-> Dict:', r'-> Dict[str, Any]:', c)
    
    # __init__ -> None
    c = re.sub(r'def __init__\([^)]*\) -> Any:', lambda m: m.group(0).replace('-> Any:', '-> None:'), c)
    
    # psutil = None redefinition
    c = re.sub(r'(psutil|distro|sqlite3|GPUtil|stegano): Any = None\n', r'', c)
    
    # deque without type args
    c = re.sub(r': Deque([ \n\r,=)])', r': Deque[Any]\1', c)
    
    if c != orig:
        p.write_text(c, encoding="utf-8")

for p in Path("system_logic").rglob("*.py"):
    fix(p)
print("Done fixing mypy 2.")

import re
from pathlib import Path

def fix(p):
    c = p.read_text(encoding="utf-8")
    orig = c

    c = re.sub(r': dict([ \n\r,=)])', r': dict[Any, Any]\1', c)
    c = re.sub(r'-> dict:', r'-> dict[Any, Any]:', c)
    
    c = re.sub(r': set([ \n\r,=)])', r': set[Any]\1', c)
    c = re.sub(r'-> set:', r'-> set[Any]:', c)
    
    c = re.sub(r': deque([ \n\r,=)])', r': deque[Any]\1', c)
    
    # CompletedProcess -> CompletedProcess[Any]
    c = re.sub(r': CompletedProcess([ \n\r,=)])', r': CompletedProcess[Any]\1', c)
    c = re.sub(r'-> CompletedProcess:', r'-> CompletedProcess[Any]:', c)

    c = re.sub(r'def _print_help\(\):', r'def _print_help() -> None:', c)
    c = re.sub(r'def _print_help\(\) -> Any:', r'def _print_help() -> None:', c)

    # Incompatible module assignment (psutil = None) -> psutil: Any = None
    c = re.sub(r'\n(\s*)(psutil|distro|sqlite3|GPUtil|stegano) = None', r'\n\1\2: Any = None', c)
    
    c = re.sub(r'# type: ignore.*', '', c)
    
    if c != orig:
        p.write_text(c, encoding="utf-8")

for p in Path("system_logic").rglob("*.py"):
    fix(p)

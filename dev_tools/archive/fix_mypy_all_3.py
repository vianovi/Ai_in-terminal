import re
from pathlib import Path

def fix(p):
    c = p.read_text(encoding="utf-8")
    orig = c
    
    # Fix empty except block
    c = re.sub(r'except ImportError:\s*\n(\s*\n)*(\s*)# =================', r'except ImportError:\n    pass\n\n\2# =================', c)
    c = re.sub(r'except ImportError:\s*\n(\s*\n)*(\s*)class ', r'except ImportError:\n    pass\n\n\2class ', c)
    c = re.sub(r'except ImportError:\s*\n(\s*\n)*(\s*)def ', r'except ImportError:\n    pass\n\n\2def ', c)
    c = re.sub(r'except ImportError:\s*\n(\s*\n)*(\s*)@', r'except ImportError:\n    pass\n\n\2@', c)
    
    if c != orig:
        p.write_text(c, encoding="utf-8")

for p in Path("system_logic").rglob("*.py"):
    fix(p)

import re
import sys
from pathlib import Path

def fix_file(filepath):
    content = filepath.read_text(encoding="utf-8")
    original = content

    # 1. Add from typing import Any if needed
    if "from typing import" not in content and "import typing" not in content:
        # insert after from __future__ import annotations if it exists
        if "from __future__ import annotations" in content:
            content = content.replace("from __future__ import annotations", "from __future__ import annotations\n\nfrom typing import Any")
        else:
            content = "from typing import Any\n" + content
    elif "from typing import Any" not in content:
        content = re.sub(r'from typing import (.*)', r'from typing import Any, \1', content)

    # 2. Fix missing type args for common generics
    # Avoid replacing dict() calls, only type hints.
    # A naive approach: replace `: dict` with `: dict[str, Any]` and `-> dict:` with `-> dict[str, Any]:`
    content = re.sub(r': dict([ \n\r,=)])', r': dict[str, Any]\1', content)
    content = re.sub(r'-> dict:', r'-> dict[str, Any]:', content)
    
    content = re.sub(r': list([ \n\r,=)])', r': list[Any]\1', content)
    content = re.sub(r'-> list:', r'-> list[Any]:', content)

    content = re.sub(r': set([ \n\r,=)])', r': set[Any]\1', content)
    content = re.sub(r'-> set:', r'-> set[Any]:', content)

    content = re.sub(r': tuple([ \n\r,=)])', r': tuple[Any, ...]\1', content)
    content = re.sub(r'-> tuple:', r'-> tuple[Any, ...]:', content)
    
    content = re.sub(r': deque([ \n\r,=)])', r': deque[Any]\1', content)
    
    # 3. Remove unused `# type: ignore` and `# type: ignore[arg-type]`
    # Actually it's better to just remove them based on the mypy output, but a blanket remove of unused ones is hard.
    # Let's just remove them all and re-add where strictly necessary? No, just the ones reported.

    if content != original:
        filepath.write_text(content, encoding="utf-8")
        return True
    return False

if __name__ == "__main__":
    count = 0
    for p in Path("system_logic").rglob("*.py"):
        if fix_file(p):
            count += 1
    print(f"Fixed types in {count} files.")

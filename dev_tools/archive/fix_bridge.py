from pathlib import Path
p = Path("system_logic/app/bridge.py")
c = p.read_text(encoding="utf-8")
c = c.replace('print(f"  {c_cyan()}{prog} ask{c_reset()} "..."', 'print(f"  {c_cyan()}{prog} ask{c_reset()} \\"...\\" ')
c = c.replace('print(f"  {c_cyan()}{prog} cmd{c_reset()} "..."', 'print(f"  {c_cyan()}{prog} cmd{c_reset()} \\"...\\" ')
c = c.replace('print("\\nFish tip:")', 'print("\\nFish tip:")')
c = c.replace('print("\nFish tip:")', 'print("\\nFish tip:")')
p.write_text(c, encoding="utf-8")

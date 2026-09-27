from pathlib import Path
p = Path("system_logic/app/bridge.py")
c = p.read_text(encoding="utf-8")
new_help = """def _root_help() -> None:
    prog = _prog_name()
    print_info("Format penggunaan & Modul Tersedia:")
    print(f"  {c_cyan()}{prog} ask{c_reset()} \"...\"            {c_dim()}# Bertanya langsung pada AI (one-shot){c_reset()}")
    print(f"  {c_cyan()}{prog} ask --chat{c_reset()}           {c_dim()}# Buka sesi percakapan interaktif{c_reset()}")
    print(f"  {c_cyan()}{prog} cmd{c_reset()} \"...\"            {c_dim()}# Generate perintah shell berdasarkan prompt{c_reset()}")
    print(f"  {c_cyan()}{prog} ai status{c_reset()}            {c_dim()}# Buka Dashboard / Control Panel Sistem{c_reset()}")
    print(f"  {c_cyan()}{prog} ai mon{c_reset()}               {c_dim()}# Buka System Monitor (CPU, RAM, Net, HW){c_reset()}")
    print(f"  {c_cyan()}{prog} toolkit help{c_reset()}         {c_dim()}# Alat jaringan (Download chunk, inspect, speedtest){c_reset()}")
    print(f"  {c_cyan()}{prog} xray --help{c_reset()}          {c_dim()}# Security & Analysis Scanner (OSINT, Steg, Net, File){c_reset()}")
    print(f"  {c_cyan()}{prog} gitx help{c_reset()}            {c_dim()}# Toolkit spesifik Git & AI Commit{c_reset()}")
    print("\\nFish tip:")
    print("  Kamu bisa pakai fungsi fish langsung: ask / cmd / ai / toolkit / xray / mon / gitx")"""
import re
c = re.sub(r'def _root_help\(\) -> None:.*?print\("  Kamu bisa pakai fungsi fish[^"]+"\)', new_help, c, flags=re.DOTALL)
p.write_text(c, encoding="utf-8")

"""
MON Command Router.
Entry point untuk semua subcommand 'ai mon'.
"""

from typing import List, Any
from system_logic.terminal import ansi
# REMOVED: from . import const  # ← Circular import!
from .fan import handle_fan_command
from .ui import (
    run_live_dashboard,
    run_net_live_dashboard,
    run_battery_report,
    run_disk_report,
    run_network_diag,
    run_sensors_dump
)


def handle(argv: List[str], cfg: dict[str, Any]) -> int:
    """
    Main router untuk 'ai mon' command.

    Args:
        argv: Command line arguments setelah 'ai mon'
        cfg: Global config dict

    Returns:
        Exit code (0 = success)

    Supported commands:
        - live [args]
        - sensors
        - batt [args]
        - disk [args]
        - net [args]
        - net live [args]
        - help
    """
    # Check psutil availability
    try:
        import psutil
        HAS_PSUTIL = True
    except ImportError:
        HAS_PSUTIL = False

    if not argv:
        mode = "live"
        rest = []
    else:
        mode = (argv[0] or "").strip().lower()
        rest = argv[1:]

    # Help command
    if mode in ("help", "-h", "--help"):
        _print_help()
        return 0

    # Sensors dump (no psutil check needed for partial info)
    if mode in ("sensors", "probe", "inventory"):
        return run_sensors_dump()

    # Check psutil for other commands
    if not HAS_PSUTIL:
        ansi.print_brief_error("Monitoring features require 'psutil' library.")
        print("Install (Fedora): sudo dnf install python3-psutil")
        return 1

    # Route to appropriate handler
    if mode in ("live", "dashboard", "now"):
        return run_live_dashboard(rest)

    elif mode in ("batt", "battery", "power"):
        return run_battery_report(rest)

    elif mode in ("disk", "storage", "smart"):
        return run_disk_report(rest)

    elif mode in ("fan", "cooling", "profile"):
        return handle_fan_command(rest)

    elif mode in ("net", "wifi", "ping", "network"):
        # Check for 'net live' subcommand
        if rest and rest[0].lower() == "live":
            return _run_net_live(rest[1:])
        return run_network_diag(rest)

    else:
        ansi.print_brief_error(f"Unknown mode: '{mode}'")
        print("Try: live | sensors | batt | disk | net | help")
        return 2


def _print_help() -> None:
    """Print help text."""
    ansi.print_info("AI Monitor (MON) — System Cockpit & Intelligence")
    print()

    print(f"{ansi.c_bold()}USAGE{ansi.c_reset()}")
    print("  ai mon live [--interval N] [--compact] [--target HOST] [--no-disks] [--maxwidth N] [--sudo]")
    print("  ai mon sensors")
    print("  ai mon batt  [--history] [--compare TARGET] [--full] [--sudo] [--json]")
    print("  ai mon disk  [--sudo|--deep] [--only DEV] [--history] [--compare TARGET] [--full] [--json]")
    print("  ai mon fan   [quiet|balanced|performance|boost [DURASI]|auto]")
    print("  ai mon net   [target]")
    print("  ai mon net live [target] [--interval N] [--window N]")
    print()

    print(f"{ansi.c_bold()}COMMANDS{ansi.c_reset()}")
    print("  live      : Real-time HUD (CPU, RAM, Net, Thermal, Power/TDP, Sentinel)")
    print("  sensors   : Dump all available sensors")
    print("  batt      : Battery health + history")
    print("  disk      : SMART data + TBW/health history")
    print("  fan       : Tombol cepat profil BIOS & Fan Boost (auto-revert)")
    print("  net       : Network diagnostics (ping, DNS, WiFi)")
    print("  net live  : Live ping graph")
    print()

    print(f"{ansi.c_bold()}EXAMPLES{ansi.c_reset()}")
    print("  ai mon live --interval 0.5 --target 1.1.1.1")
    print("  ai mon batt")
    print("  ai mon disk --sudo        # Full SMART data")
    print("  ai mon net google.com")
    print("  ai mon net live 8.8.8.8 --window 60")
    print()

    print(f"{ansi.c_bold()}DEPENDENCIES{ansi.c_reset()}")
    print("  Required: python3-psutil")
    print("  Optional: lm_sensors smartmontools iw iproute pciutils")
    print()
    print("  Install (Fedora):")
    print("    sudo dnf install python3-psutil")
    print("    sudo dnf install lm_sensors smartmontools iw iproute")
    print()

    # Import const hanya di sini, bukan di top-level (avoid circular import)
    try:
        from . import const
        print(f"{ansi.c_dim()}History DB:{ansi.c_reset()} {const.MON_HISTORY_PATH}")
    except ImportError:
        pass
        # Fallback jika const error
        print(f"{ansi.c_dim()}History DB:{ansi.c_reset()} ~/.config/ai-term/mon_data/history.db")


def _run_net_live(args: List[str]) -> int:
    """
    Run live ping graph (alternate screen, non-scrolling).
    DNS resolve sekali di awal via PingSampler — mekanisme selaras
    dengan ai mon live. Ping loop berikutnya langsung ke IP.

    Usage: ai mon net live [target] [--interval N] [--window N]
    """
    return run_net_live_dashboard(args)
import re

with open("system_logic/commands/ai/subcommands/run/const.py", "r") as f:
    content = f.read()

content = content.replace(
    "from system_logic.core.paths import RUN_PROFILE_PATH, DENY_SUBSTRINGS, RISKY_PATTERNS",
    "from system_logic.core.paths import RUN_PROFILE_PATH\n    from system_logic.core.safety import DEFAULT_DENY_SUBSTRINGS as DENY_SUBSTRINGS, DEFAULT_RISKY_PATTERNS as RISKY_PATTERNS"
)

with open("system_logic/commands/ai/subcommands/run/const.py", "w") as f:
    f.write(content)

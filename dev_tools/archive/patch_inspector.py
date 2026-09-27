import re

with open("system_logic/commands/toolkit/inspector.py", "r") as f:
    content = f.read()

content = content.replace(
    "cert = ssock.getpeercert()",
    "cert = dict(ssock.getpeercert() or {})\n                if not cert: return {\"valid\": False, \"error\": \"No certificate returned.\"}"
)
content = content.replace(
    "def _dict_from_ssl_dn(dn_tuple: tuple) -> dict[str, str]:",
    "def _dict_from_ssl_dn(dn_tuple: tuple[Any, ...]) -> dict[str, str]:"
)

with open("system_logic/commands/toolkit/inspector.py", "w") as f:
    f.write(content)

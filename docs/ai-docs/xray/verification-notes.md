# XRAY Verification Notes

Verified locally during implementation:

- `./ai-term xray --help`
- `./ai-term xray file hash /tmp/xray-safe-sample.txt`
- `./ai-term xray file strings /tmp/xray-safe-sample.txt`
- `./ai-term xray osint phone '+6281234567890'`
- `./ai-term xray steg meta /tmp/xray-safe-image.png`
- `./ai-term xray steg embed /tmp/xray-safe-image.png 'ctf flag test'`
- `./ai-term xray steg extract /tmp/xray-safe-image.xray-steg.png`
- `./ai-term xray net lookup localhost`
- `./ai-term xray net scan 127.0.0.1 --ports 22,80`
- `./ai-term xray file hash /tmp/xray-safe-sample.txt --export /tmp/xray-report.json`
- `./ai-term xray file hash /tmp/xray-safe-sample.txt --export /tmp/xray-report.txt`
- `env -u GEMINI_API_KEY ./ai-term xray file hash /tmp/xray-safe-sample.txt --ai`
- `./ai-term xray osint ip 8.8.8.8`
- `./ai-term xray osint web https://example.com`
- `./ai-term xray osint domain example.com`

Regression checks:

- `./ai-term --help` prints root help and returns exit code 2, matching existing dispatcher behavior.
- `./ai-term ask --help` returns 0.
- `./ai-term cmd --help` returns 0.
- `./ai-term ai help` returns 0.

Pre-existing unrelated issue:

- `./ai-term toolkit help` raises `ModuleNotFoundError` because `system_logic.commands.toolkit` is absent in the current tree. XRAY does not modify toolkit.

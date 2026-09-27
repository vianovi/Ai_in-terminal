# Phase 1: Architectural Deep Dive
- Circular Imports: 0 file-level cycles.
- God Nodes: `run_live_dashboard` (62 edges), `c_reset` (52 edges), `print_brief_error` (38 edges).
- Bottlenecks: `run_live_dashboard`, `SentinelEngine`.

## Refactoring Plan
- `run_live_dashboard`: Will refactor by extracting state management out of the UI rendering loop.
- Cross-cutting concerns (`print_brief_error`, `c_*`): Ensure they remain isolated in `system_logic/terminal/ansi.py` and `ui.py` utilities without importing business logic back.
- Toolkit & XRAY Exporter: Will design `system_logic/commands/toolkit` and `system_logic/commands/xray/html_exporter.py` as pure decoupled consumers of `terminal` utilities.

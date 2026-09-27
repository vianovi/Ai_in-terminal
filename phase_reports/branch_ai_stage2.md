# Branch `ai` Stage 2: Deep Audit & Fix

## Findings

1. **Bug / Inconsistency: `argv` type hint in `run/command.py`**
   - **File:** `system_logic/commands/ai/subcommands/run/command.py`
   - **Root Cause:** Typing for `argv` was incorrectly defined as `list[Any]` instead of `list[str]`, inconsistent with `command.py` in other subcommands.
   - **Patch:** Changed `def handle(argv: list[Any], cfg: dict[str, Any]) -> int:` to `def handle(argv: list[str], cfg: dict[str, Any]) -> int:`.
   - **Status:** `fixed`
   
2. **Code Smell: Circular Import Workaround in `mon/command.py`**
   - **File:** `system_logic/commands/ai/subcommands/mon/command.py`
   - **Root Cause:** The `const.py` module causes circular imports because the modules reference each other at the module level. A try/except dynamic import is used in `_print_help()` to bypass this.
   - **Patch:** N/A (Requires larger refactoring of `mon` structure)
   - **Status:** `deferred (Membutuhkan restrukturisasi lebih lanjut pada modul mon)`

3. **Inconsistency: Inconsistent Flag Parsing in `gitx/command.py`**
   - **File:** `system_logic/commands/ai/subcommands/gitx/command.py`
   - **Root Cause:** `raw_args = [a for a in argv if a and not a.startswith("--")]` only filters flags starting with `--`, which fails to exclude single-dash flags like `-n`.
   - **Patch:** N/A (Might affect current expected behavior in gitx)
   - **Status:** `needs-human-decision (Perlu diputuskan apakah gitx harus menggunakan parser argument standar atau mempertahankan ad-hoc parser)`

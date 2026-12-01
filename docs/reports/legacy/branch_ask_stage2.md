# Stage 2: Deep Audit & Fix - Branch: ask

## Audit Findings & Fixes

### 1. Hardcoded Prompts in Command Logic (Code Smell)
*   **Root Cause**: In `command.py`, `_compact_api_answer` and `_try_save_memory` were using hardcoded system prompts directly in the logic, violating the separation of concerns since all other prompts are centralized in `prompts.py`.
*   **Fix Applied**: Moved the hardcoded strings into `prompt_api_compact()` and `prompt_api_summarize()` in `prompts.py`. Imported and used these new functions in `command.py`.
*   **Status**: `fixed`

### 2. Blocking Exit on KeyboardInterrupt (Logic Inconsistency / Bug)
*   **Root Cause**: In `_chat_loop` (`command.py`), if the user pressed `Ctrl+C` while the model was generating, it set `interrupted = True` and broke out of the loop. However, the `finally` flow then proceeded to unconditionally call `_try_save_memory()`. Since `_try_save_memory` calls the Gemini API synchronously to summarize the chat, this would block the immediate exit the user expects when pressing Ctrl+C.
*   **Fix Applied**: Wrapped `_try_save_memory` inside an `if not interrupted:` check in `command.py`.
*   **Status**: `fixed`

### 3. Inline Import in UI Module (Code Smell)
*   **Root Cause**: In `ui.py`, `clear_screen` was imported inside the `print_chat_header` function. Since `ui.py` already imports from `system_logic.terminal.ansi` at the module level without circular dependency issues, the inline import is unnecessary and messy.
*   **Fix Applied**: Moved `clear_screen` to the top-level import list in `ui.py`.
*   **Status**: `fixed`

## Overall Architecture Assessment
The architectural flow in branch `ask` is solid. It correctly decouples the UI from the command logic, handles fallbacks (API to Local) gracefully by re-building histories, and manages context properly. The fixes applied improve consistency and user experience (exiting immediately on Ctrl+C). No other major refactoring is needed at this stage.

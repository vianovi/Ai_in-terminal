# Stage 1: Structural Scan - Branch: ask

## 1. Directory Structure

```text
system_logic/commands/ask/
├── __init__.py
├── command.py
├── prompts.py
└── ui.py
```

## 2. Dependency Graph

*   `__init__.py`
    *   Imports: `handle` from `system_logic.commands.ask.command`
*   `command.py`
    *   Imports core: `backend_mode`, `route_info` (`system_logic.core.routing`), `mem_context_text`, `save_memory` (`system_logic.core.memory`), `record_last_error` (`system_logic.core.last_error`)
    *   Imports terminal UI: `ChatSpinner`, `Spinner`, `alt_screen_enter`, `alt_screen_exit`, `cursor_hide`, `cursor_show`, `flush_stdin`, `print_brief_error`, `print_meta_line`, `print_system`, `prompt_text`, `print_goodbye` (`system_logic.terminal.ansi`)
    *   Imports prompts: `api_tokens_chat`, `api_tokens_oneshot`, `local_tokens_for_ask`, `local_tokens_for_chat`, `prompt_api_chat`, `prompt_api_oneshot`, `prompt_local_chat`, `prompt_local_oneshot` (`system_logic.commands.ask.prompts`)
    *   Imports UI: `system_logic.commands.ask.ui` as `ask_ui`
    *   Imports backends: `chat`, `ollama_host`, `local_model_for` (`system_logic.backends.local_ollama`), `generate`, `validate_api_config`, `gemini_model_id` (`system_logic.backends.api_gemini`)
*   `prompts.py`
    *   Imports terminal UI: `term_size` (`system_logic.terminal.ansi`)
*   `ui.py`
    *   Imports terminal UI: `c_bold`, `c_cyan`, `c_dim`, `c_reset`, `c_yellow`, `hr`, `print_info`, `tag`, `term_size`, `wrap`, `clear_screen` (`system_logic.terminal.ansi`)

## 3. Call Flow (Entrypoint to Backend)

1.  **Entrypoint (`handle` in `command.py`)**:
    *   Parses argv for `--help`, `--chat`, `--plain`.
    *   If `--help`, calls `ask_ui.print_help()`.
    *   If `--chat` or user says `hello`/`halo` (and magic is enabled via env), delegates to `_chat_loop()`.
    *   Otherwise, delegates to `_oneshot()`.
2.  **`_oneshot` Mode (`command.py`)**:
    *   Determines backend via `route_info`. Retrieves memory context.
    *   **API Path**: Validates API config. Builds messages via `_build_messages`. Calls `gemini_generate`. Fallback to LOCAL on error. Uses `_compact_api_answer` if answer is too long.
    *   **LOCAL Path (Primary/Fallback)**: Rebuilds messages with `prompt_local_oneshot`. Calls `ollama_chat`. Uses `_sanitize_paragraph` for output formatting.
    *   Renders output using `ask_ui.format_answer_block` or `print`.
3.  **`_chat_loop` Mode (`command.py`)**:
    *   Enters alternate screen. Toggles cursor. Prints header and greeting.
    *   Starts infinite loop: reads user input via `prompt_text`. Checks for `exit` commands.
    *   **API Path**: Generates via `gemini_generate`. On exception or invalid config, falls back to LOCAL by updating `history[0]` (system prompt) and changes backend flag.
    *   **LOCAL Path**: Generates via `ollama_chat`. Updates history.
    *   Renders turns via `ask_ui.print_chat_turn`.
    *   On exit, calls `_try_save_memory` to summarize the chat via Gemini if API was used. Exits alt screen and calls `print_goodbye`.
4.  **Helper Flows**:
    *   `_try_save_memory`: Checks if API was used, extracts last 18 turns, invokes `gemini_generate` to summarize, redacts credentials, saves via `save_memory`.

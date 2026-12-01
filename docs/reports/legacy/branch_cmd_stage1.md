# Stage 1: Structural Scan - Branch `cmd`

## Directory Structure
`system_logic/commands/cmd/`
- `__init__.py`: Public entry-point, exports `handle`.
- `command.py`: Core logic for command generation, parsing, validation, and execution.
- `prompts.py`: System prompt builders and output schemas (API and Local).
- `ui.py`: CLI display and rendering layer.

## Dependency Graph
- `__init__.py` depends on:
  - `command.py` (`handle`)
- `command.py` depends on:
  - `system_logic.core.routing` (`route_info`)
  - `system_logic.core.memory` (`mem_context_text`)
  - `system_logic.core.last_error` (`record_last_error`)
  - `system_logic.core.safety` (`evaluate_command`, `SafetyPolicy`)
  - `system_logic.core.exec` (`run_shell_command`)
  - `system_logic.terminal.ansi` (various styling/terminal utilities)
  - `prompts.py` (`JSON_SCHEMA`, `prompt_cmd_api`, `prompt_cmd_local`)
  - `ui.py` (`print_help`, `render_blocks`)
  - `system_logic.backends.local_ollama` (`chat`, `ollama_host`, `local_model_for`)
  - `system_logic.backends.api_gemini` (`generate`, `validate_api_config`, `gemini_model_id`)
- `prompts.py` has no internal dependencies.
- `ui.py` depends on:
  - `system_logic.terminal.ansi`

## Call Flow (`handle(argv, cfg)`)
1. **Argv Parse**: Checks for `-h` or empty input, calling `cmd_ui.print_help()` if so.
2. **Routing**: Uses `route_info` to determine the active backend (`api` or `local`).
3. **Prompting**: Gathers context (`mem_context_text`, `os.getcwd()`), builds system messages using `prompt_cmd_api` or `prompt_cmd_local`, combining them into `_build_messages`.
4. **Generation**:
   - `api`: Calls `_generate_api()` enforcing `JSON_SCHEMA`. Fallbacks to `local` on failure.
   - `local`: Calls `_generate_local()` using Ollama logic.
5. **Parsing**: Parses raw model output to `CmdResult`. (API uses direct `json.loads` natively, Local uses `_parse_model_output` heuristic parsing).
6. **Guard - Empty**: Checks if parsed command string is empty.
7. **Rendering**: `cmd_ui.render_blocks()` displays purpose, command, and risk.
8. **Guard - Safety**: Evaluates safety via `_check_safety(command)` using `evaluate_command`.
   - Rejects if `blocked`.
   - Prompts confirmation if `needs_confirm` via `_confirm_risky()`.
9. **Action Loop**: Wait for user prompt (run, copy, edit, cancel).
   - If edited, re-evaluates safety rules.
   - If executed, runs `run_shell_command(command, cfg)`.

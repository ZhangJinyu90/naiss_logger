# Log Schema

The central artifact is `agent-logs/full_log.jsonl`.

Each line is one JSON object. Keeping the log in JSONL makes it stream-friendly, easy to append during a long run, and easy to inspect with `jq`, Python, pandas, or the Streamlit viewer.

## Row Types

### `start`

Written once at the beginning of a run.

Common fields:

- `type`: always `start`.
- `source`: `litellm_logging_agent` or `codex_cli`.
- `model`: model name when available.
- `instruction`: original Terminal-Bench task instruction.
- `input`: full prompt for Codex CLI runs when available.
- `codex_events_path`: raw Codex event path for Codex CLI runs.
- `time`: Unix timestamp.
- `ts_iso`: UTC ISO timestamp.

### `step`

Written once per agent action.

Common fields:

- `type`: always `step`.
- `source`: logger backend.
- `step`: zero-based step index.
- `input`: prompt sent to the model, or the initial Codex prompt.
- `assistant`: raw assistant text.
- `assistant_sections`: parsed `State Analysis`, `Explanation`, and `Commands`.
- `tokens`: prompt/completion token counts. Codex CLI reports aggregate usage in `end`.
- `command`: parsed shell command.
- `command_mode`: `line`, `multiline`, `none`, or backend-specific modes.
- `shell_output`: command output observed by the logger.
- `shell_timed_out`: whether command execution timed out.
- `terminal_pane_before_llm`: optional tmux snapshot before the model call.
- `llm_latency_ms`: API-call latency for API-key logger runs.
- `command_started_at`, `command_completed_at`: UTC timestamps.
- `command_duration_ms`: command wall-clock duration when measured.
- `output_visible_at`, `output_wait_ms`: when output became visible to the logger.
- `codex_event_id`, `codex_exit_code`, `codex_status`: Codex CLI metadata.

### `end`

Written once at the end of a run.

Common fields:

- `type`: always `end`.
- `source`: logger backend.
- `total_input_tokens`: aggregate input tokens.
- `total_cached_input_tokens`: aggregate cached input tokens when available.
- `total_output_tokens`: aggregate output tokens.
- `total_steps`: number of normalized steps.
- `usage_details`: raw usage rows for Codex CLI runs.
- `final_messages`: final assistant messages for Codex CLI runs.
- `time`, `ts_iso`: end timestamps.

## Related Files

Codex CLI runs can also write:

- `codex_events.jsonl`: raw Codex `--json` event stream enriched with receive timestamps.
- `bash_inner_command_timings.jsonl`: Bash simple-command timing rows captured through `BASH_ENV`.
- `process_exec_strace.log`: process-level timing from `strace` when available.

## Why Normalize Codex And API Runs?

OpenRouter/API agents and Codex CLI expose different native telemetry. The repo normalizes both into `full_log.jsonl`, so downstream analysis and the viewer do not need to care which backend produced the run.

# How It Works

The logger follows a simple loop:

1. Capture the current terminal pane.
2. Build a prompt from the task instruction, terminal state, and recent command history.
3. Ask the model for a structured next step.
4. Parse the command from either `COMMAND: ...` or a fenced Bash block.
5. Execute the command in the Terminal-Bench tmux session.
6. Append a JSON object to `full_log.jsonl`.

The important design choice is that the log is written as the run proceeds. If a run fails, times out, or is interrupted, the partial trajectory is still useful.

## API-key logger

`LiteLLMLoggingAgent` calls OpenRouter directly for `openrouter/...` models and uses LiteLLM for other model strings. It records model latency and token usage from the chat-completion response.

## Codex CLI logger

Codex CLI already emits structured events through `codex exec --json`. The logger adds receive timestamps because the raw events may not include enough wall-clock timing data for Terminal-Bench analysis.

The conversion step maps Codex events into `step` rows:

- `item.started` + `command_execution` becomes command start metadata.
- `item.completed` + `command_execution` becomes command output and duration.
- `item.completed` + `agent_message` becomes assistant text.
- `turn.completed` contributes aggregate token usage.

## Visualization

The Streamlit app intentionally reads only `full_log.jsonl`. This keeps the viewer backend-agnostic:

- API-key traces show terminal snapshots and per-step model latency.
- Codex traces show command event timings and aggregate token usage.

Both appear in the same left/right layout.

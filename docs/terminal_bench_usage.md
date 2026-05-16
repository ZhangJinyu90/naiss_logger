# Terminal-Bench Usage

This logger is designed to plug into Terminal-Bench with `--agent-import-path`.

## API-key / OpenRouter backend

```bash
export OPENROUTER_API_KEY="..."
export TB_AGENT_MODEL="openrouter/qwen/qwen-2.5-72b-instruct"
export TB_PROMPT_TBENCH_STYLE=1
export TB_LOG_TERMINAL_SNAPSHOT=1

tb run \
  -d terminal-bench-core==0.1.1 \
  -t hello-world \
  -m "$TB_AGENT_MODEL" \
  --agent-import-path "naiss_logger.agents.litellm_logging_agent:LiteLLMLoggingAgent" \
  --output-path logs/hello-openrouter
```

Useful environment variables:

- `TB_AGENT_MODEL`: model passed to the backend.
- `OPENROUTER_API_KEY` or provider-specific API key.
- `TB_AGENT_MAX_STEPS`: default `12`.
- `TB_CMD_BLOCK_TIMEOUT_SEC`: default `75`.
- `TB_LLM_TIMEOUT_SEC`: default `90`.
- `TB_LLM_RETRIES`: default `2`.
- `TB_PROMPT_TBENCH_STYLE=1`: asks the model to emit sections parsed by the viewer.
- `TB_LOG_TERMINAL_SNAPSHOT=1`: stores the tmux pane before each model call.
- `TB_VERBOSE_LLM_LOG=1`: stores additional response metadata.

## Codex CLI backend

```bash
codex login

tb run \
  -d terminal-bench-core==0.1.1 \
  -t hello-world \
  -m gpt-5.4-mini \
  --agent-import-path "naiss_logger.agents.host_auth_codex_agent:HostAuthCodexAgent" \
  --agent-kwarg "version=0.124.0" \
  --agent-kwarg "inner_command_timing=true" \
  --output-path logs/hello-codex \
  --no-cleanup
```

How it works:

1. The host `~/.codex/auth.json` is base64-encoded and passed into the container.
2. The setup script installs Node, installs `@openai/codex`, and restores `auth.json`.
3. The agent runs `codex exec --json`.
4. `codex_json_capture.py` timestamps and saves every raw event.
5. `codex_json_to_full_log.py` converts events into viewer-compatible `full_log.jsonl`.

## Matrix runs

```bash
python scripts/run_tbench_matrix.py \
  --tasks-csv configs/tasks.example.csv \
  --models-file configs/openrouter_models.example.txt \
  --output-root logs/openrouter-matrix-demo \
  --backend litellm
```

For Codex:

```bash
python scripts/run_tbench_matrix.py \
  --tasks-csv configs/tasks.example.csv \
  --models-file configs/codex_cli_models.example.txt \
  --output-root logs/codex-matrix-demo \
  --backend codex \
  --agent-kwarg "version=0.124.0" \
  --agent-kwarg "inner_command_timing=true" \
  --no-cleanup
```

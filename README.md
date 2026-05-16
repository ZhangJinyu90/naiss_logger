# NAISS Terminal Agent Logger

This repository packages the trace logger used for the Terminal-Bench agent runs in the NAISS experiments. It gives other people two things:

1. A reusable `full_log.jsonl` format for step-by-step agent traces.
2. A Streamlit viewer for inspecting each terminal state, agent explanation, command, shell output, tokens, and timing metadata.

The repo supports both logger paths from the original experiments:

- **API-key / OpenRouter / LiteLLM agents**: a Terminal-Bench agent calls a chat model, executes one command per step, and writes `agent-logs/full_log.jsonl` directly.
- **Codex CLI / gptpro agents**: Codex CLI is run with `--json`; raw events are captured as `codex_events.jsonl` and converted into the same `full_log.jsonl` schema.

## Quick Start: View An Existing Log

```bash
cd /home/zhangjinyu90/naiss_logger
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[viewer]"

naiss-view-log --path "/home/zhangjinyu90/Apr 11/tbench_research/logs/retry-three-v10-2026-04-23/conda-env-conflict-resolution/2026-04-23__02-47-01/conda-env-conflict-resolution/conda-env-conflict-resolution.1-of-1.2026-04-23__02-47-01/agent-logs/full_log.jsonl"
```

The viewer opens at `http://localhost:8501` by default. You can also upload a `.jsonl` file in the sidebar.

## Quick Start: Run A New OpenRouter/API Logger

```bash
cd /home/zhangjinyu90/naiss_logger
source .venv/bin/activate
pip install -e ".[all]"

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

After the run, find the trace:

```bash
naiss-find-logs logs/hello-openrouter
naiss-view-log --path "$(naiss-find-logs logs/hello-openrouter | head -n 1)"
```

## Quick Start: Run A New Codex CLI Logger

This path uses your host Codex login and passes it into the Terminal-Bench task container.

```bash
codex login

cd /home/zhangjinyu90/naiss_logger
source .venv/bin/activate
pip install -e ".[all]"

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

The Codex path writes:

- `agent-logs/codex_events.jsonl`: raw Codex CLI event stream with receive timestamps.
- `agent-logs/full_log.jsonl`: viewer-compatible normalized trace.
- `agent-logs/bash_inner_command_timings.jsonl`: optional inner Bash simple-command timings when `inner_command_timing=true`.

## Local vs Server

On a local laptop, run Streamlit normally:

```bash
naiss-view-log --path /absolute/path/to/full_log.jsonl
```

On a remote server, bind Streamlit to the server and forward the port:

```bash
# On the server
naiss-view-log --path /absolute/path/to/full_log.jsonl --server.address 0.0.0.0 --server.port 8501

# On your laptop
ssh -L 8501:localhost:8501 USER@SERVER
```

Then open `http://localhost:8501` on your laptop.

## Repository Map

- `src/naiss_logger/streamlit_app.py`: the visualizer shown in the screenshot.
- `src/naiss_logger/agents/litellm_logging_agent.py`: API-key/OpenRouter Terminal-Bench logger.
- `src/naiss_logger/agents/host_auth_codex_agent.py`: Codex CLI Terminal-Bench logger.
- `src/naiss_logger/codex/`: Codex JSON capture, conversion, and inner shell timing helpers.
- `scripts/run_tbench_matrix.py`: small task x model matrix runner.
- `docs/`: setup, schema, server workflow, and troubleshooting notes.
- `examples/sample_full_log.jsonl`: tiny log for testing the viewer without Terminal-Bench.

Useful docs:

- [Local setup](docs/local_setup.md)
- [Server setup](docs/server_setup.md)
- [Terminal-Bench usage](docs/terminal_bench_usage.md)
- [Log schema](docs/log_schema.md)
- [Notes for sharing with a professor](docs/share_with_professor.md)
- [Publishing to GitHub](docs/publishing_to_github.md)

## What The Logger Captures

Each run is a JSONL file with three row types:

- `start`: task instruction, model/backend metadata, start time.
- `step`: prompt/input, assistant text, parsed command, shell output, token usage, latency, and optional terminal snapshot.
- `end`: aggregate tokens, total steps, final status metadata.

See [docs/log_schema.md](docs/log_schema.md) for the full schema.

## Notes Before Publishing

Before making the GitHub repository public, choose a license and remove any private logs or API keys. The `.gitignore` excludes `logs/` and `.env` by default, so large/private traces stay local unless you intentionally add them.

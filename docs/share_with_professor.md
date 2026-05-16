# Notes For Sharing With A Professor

Here is a concise way to describe the logger.

## One-sentence summary

I built a Terminal-Bench trace logger that records each agent step as structured JSONL, then visualizes the run as a synchronized view of terminal state, agent reasoning, commands, shell output, token usage, and timing.

## What problem it solves

Normal Terminal-Bench artifacts show whether a task passed, but they do not always make it easy to inspect how an agent reached that result. The logger turns an agent trajectory into a readable research artifact:

- What the agent saw before each model call.
- What the model said it was doing.
- What command was executed.
- What the shell returned.
- How many tokens were used.
- How long model calls and shell commands took.

## Two supported backends

### API-key backend

This backend is useful for OpenRouter, OpenAI-compatible APIs, and LiteLLM-supported models. It directly controls the think-act-observe loop and writes `full_log.jsonl` during the run.

### Codex CLI backend

This backend is useful when using a logged-in Codex/gptpro environment instead of an API key. It captures `codex exec --json` events, timestamps them, and converts them into the same `full_log.jsonl` format.

## Why the unified schema matters

Both backends produce the same normalized file:

```text
agent-logs/full_log.jsonl
```

That makes downstream tooling simple. The same Streamlit viewer, summary scripts, and timing analysis can work across local laptop runs, server runs, OpenRouter runs, and Codex CLI runs.

## How another researcher can use it

1. Clone the repo.
2. Install with `pip install -e ".[all]"`.
3. Run a Terminal-Bench task with one of the provided `--agent-import-path` values.
4. Open `full_log.jsonl` with `naiss-view-log`.
5. Share sanitized logs or screenshots for analysis.

## Suggested demo

First show a tiny trace:

```bash
naiss-view-log --path examples/sample_full_log.jsonl
```

Then show a real run from the original experiments:

```bash
naiss-view-log --path "/home/zhangjinyu90/Apr 11/tbench_research/logs/retry-three-v10-2026-04-23/conda-env-conflict-resolution/2026-04-23__02-47-01/conda-env-conflict-resolution/conda-env-conflict-resolution.1-of-1.2026-04-23__02-47-01/agent-logs/full_log.jsonl"
```

The important point to emphasize is that the logger is not just a UI. It is a reproducible format and workflow for studying terminal-agent behavior.

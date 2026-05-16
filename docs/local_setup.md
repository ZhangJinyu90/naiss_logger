# Local Setup

Use this path when you are working on your laptop or desktop and want to run the viewer or small Terminal-Bench experiments locally.

## 1. Create an environment

```bash
cd /home/zhangjinyu90/naiss_logger
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all]"
```

If you only want the viewer:

```bash
pip install -e ".[viewer]"
```

## 2. View an existing trace

```bash
naiss-view-log --path "/absolute/path/to/agent-logs/full_log.jsonl"
```

For example:

```bash
naiss-view-log --path "/home/zhangjinyu90/Apr 11/tbench_research/logs/retry-three-v10-2026-04-23/conda-env-conflict-resolution/2026-04-23__02-47-01/conda-env-conflict-resolution/conda-env-conflict-resolution.1-of-1.2026-04-23__02-47-01/agent-logs/full_log.jsonl"
```

## 3. Run a small API-key logger experiment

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
  --output-path logs/local-hello-openrouter
```

## 4. Find and summarize logs

```bash
naiss-find-logs logs/local-hello-openrouter
naiss-summarize-log "$(naiss-find-logs logs/local-hello-openrouter | head -n 1)" --pretty
```

## 5. Common local notes

- Always quote paths containing spaces, such as `"/home/zhangjinyu90/Apr 11/..."`.
- Keep `.env` and `logs/` private unless you intentionally publish a small sanitized example.
- If Streamlit does not open automatically, visit `http://localhost:8501`.

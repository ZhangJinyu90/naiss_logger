# Local Setup

Use this path when you are working on your laptop or desktop and want to run the viewer or small Terminal-Bench experiments locally.

## 1. Create an environment

```bash
git clone https://github.com/<your-user-or-org>/naiss_logger.git
cd naiss_logger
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
naiss-view-log --path examples/sample_full_log.jsonl
```

To view your own run, pass the `full_log.jsonl` generated under that run's
`agent-logs` directory:

```bash
naiss-view-log --path "/path/to/your/terminal-bench-run/.../agent-logs/full_log.jsonl"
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

- Always quote paths containing spaces, such as `"/path/with spaces/run/.../full_log.jsonl"`.
- Keep `.env` and `logs/` private unless you intentionally publish a small sanitized example.
- If Streamlit does not open automatically, visit `http://localhost:8501`.

# Troubleshooting

## `File does not exist`

Use an absolute path and quote paths with spaces:

```bash
naiss-view-log --path "/home/zhangjinyu90/Apr 11/.../agent-logs/full_log.jsonl"
```

## Streamlit starts but my browser cannot connect on the server

Use SSH port forwarding:

```bash
# server
naiss-view-log --path /path/to/full_log.jsonl --server.address 0.0.0.0 --server.port 8501

# laptop
ssh -L 8501:localhost:8501 USER@SERVER
```

Then open `http://localhost:8501` on the laptop.

## OpenRouter 401 or 403

- Check that `OPENROUTER_API_KEY` is set in the same shell where you run `tb`.
- Avoid mixing unrelated OpenAI organization/project environment variables with OpenRouter runs.
- Some upstream providers reject certain automated evaluation prompts. Switch to a different OpenRouter model if the key is valid but a provider blocks the request.

## Codex auth not found

Run this on the host:

```bash
codex login
ls -l ~/.codex/auth.json
```

If you use a custom Codex home:

```bash
export CODEX_HOME=/path/to/codex-home
```

## `strace` is unavailable

`inner_command_timing=true` tries to install `strace` inside the task container. If the task image cannot install it, the run still proceeds and writes `INNER_TIMING_STRACE_UNAVAILABLE`; Bash-level timing may still be available.

## The model repeats the same command

The generic logger intentionally stays simple. For difficult tasks, lower-level guardrails can be added in `LiteLLMLoggingAgent._extract_command` or around command execution. The original research version included a few task-specific overrides, but this public repo keeps the default agent generic and easier to understand.

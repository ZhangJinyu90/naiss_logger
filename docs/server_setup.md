# Server Setup

Use this path for long runs on a research-group server, GPU/CPU machine, or remote Docker host.

## 1. Clone and install

```bash
git clone <your-github-url> naiss_logger
cd naiss_logger
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all]"
```

If the server already has a Terminal-Bench environment, you can also install this repo into that environment:

```bash
source /path/to/tbench_research/venv_linux/bin/activate
cd /path/to/naiss_logger
pip install -e ".[all]"
```

## 2. Run in tmux

Long Terminal-Bench runs should survive SSH disconnects:

```bash
tmux new -s naiss-logger
source .venv/bin/activate

python scripts/run_tbench_matrix.py \
  --tasks-csv configs/tasks.example.csv \
  --models-file configs/codex_cli_models.example.txt \
  --output-root logs/server-codex-demo \
  --backend codex \
  --agent-kwarg "version=0.124.0" \
  --agent-kwarg "inner_command_timing=true" \
  --no-cleanup
```

Detach with `Ctrl-b d`, then reattach:

```bash
tmux attach -t naiss-logger
```

## 3. View remote logs from your laptop

On the server:

```bash
naiss-view-log --path /absolute/path/to/full_log.jsonl --server.address 0.0.0.0 --server.port 8501
```

On your laptop:

```bash
ssh -L 8501:localhost:8501 USER@SERVER
```

Open `http://localhost:8501` locally.

## 4. Server hygiene

- Put large runs under `logs/<run-name>/`; the repo ignores `logs/` by default.
- Keep one run root per experiment, such as `logs/codex_cli_80tasks_4models_inner_timing_YYYY-MM-DD_HH-MM-SS`.
- Save `matrix_manifest.json`; it is the easiest way to see which jobs finished or failed.
- For Codex CLI runs, run `codex login` on the host before starting Terminal-Bench.

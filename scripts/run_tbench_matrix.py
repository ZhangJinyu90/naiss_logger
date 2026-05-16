#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path


def _sanitize_model_name(model: str) -> str:
    return model.replace("/", "__").replace(":", "_")


def _load_models(path: Path) -> list[str]:
    models: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            models.append(line)
    if not models:
        raise RuntimeError(f"No models found in {path}")
    return models


def _load_tasks(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            task_id = row.get("task_id", "").strip()
            if not task_id:
                continue
            rows.append(
                {
                    "task_id": task_id,
                    "category": row.get("category", "unknown").strip() or "unknown",
                    "difficulty": row.get("difficulty", "").strip(),
                }
            )
    if not rows:
        raise RuntimeError(f"No tasks found in {path}")
    return rows


def _has_finished_run(model_dir: Path) -> bool:
    return any(model_dir.glob("*/results.json"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a Terminal-Bench task x model matrix.")
    parser.add_argument("--tb-bin", default="tb", help="Path to the tb executable.")
    parser.add_argument("--dataset", default="terminal-bench-core==0.1.1")
    parser.add_argument("--tasks-csv", required=True)
    parser.add_argument("--models-file", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument(
        "--backend",
        choices=["litellm", "codex"],
        default="litellm",
        help="Logger backend to run.",
    )
    parser.add_argument("--agent-import-path", default="")
    parser.add_argument("--agent-kwarg", action="append", default=[])
    parser.add_argument("--n-concurrent", type=int, default=1)
    parser.add_argument("--max-tasks", type=int, default=0)
    parser.add_argument("--max-models", type=int, default=0)
    parser.add_argument("--no-cleanup", action="store_true")
    parser.add_argument("--no-rebuild", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tasks_csv = Path(args.tasks_csv).expanduser().resolve()
    models_file = Path(args.models_file).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    tasks = _load_tasks(tasks_csv)
    models = _load_models(models_file)
    if args.max_tasks > 0:
        tasks = tasks[: args.max_tasks]
    if args.max_models > 0:
        models = models[: args.max_models]

    if args.agent_import_path:
        agent_import_path = args.agent_import_path
    elif args.backend == "codex":
        agent_import_path = "naiss_logger.agents.host_auth_codex_agent:HostAuthCodexAgent"
    else:
        agent_import_path = "naiss_logger.agents.litellm_logging_agent:LiteLLMLoggingAgent"

    manifest: list[dict[str, object]] = []
    print(f"Started: {datetime.now().isoformat(timespec='seconds')}")
    print(f"Tasks={len(tasks)} Models={len(models)} Backend={args.backend}")

    for task in tasks:
        task_dir = output_root / f"{task['task_id']}__{task['category']}"
        task_dir.mkdir(parents=True, exist_ok=True)
        for model in models:
            model_dir = task_dir / _sanitize_model_name(model)
            model_dir.mkdir(parents=True, exist_ok=True)
            if _has_finished_run(model_dir):
                print(f"[SKIP] {task['task_id']} | {model}")
                manifest.append(
                    {
                        "task_id": task["task_id"],
                        "model": model,
                        "status": "skipped_existing",
                        "output_dir": str(model_dir),
                    }
                )
                continue

            cmd = [
                args.tb_bin,
                "run",
                "-d",
                args.dataset,
                "-m",
                model,
                "-t",
                task["task_id"],
                "--n-concurrent",
                str(args.n_concurrent),
                "--output-path",
                str(model_dir),
                "--agent-import-path",
                agent_import_path,
            ]
            if args.no_cleanup:
                cmd.append("--no-cleanup")
            if args.no_rebuild:
                cmd.append("--no-rebuild")
            for kwarg in args.agent_kwarg:
                cmd.extend(["--agent-kwarg", kwarg])

            env = os.environ.copy()
            env["TB_AGENT_MODEL"] = model
            env.setdefault("TB_PROMPT_TBENCH_STYLE", "1")
            env.setdefault("TB_LOG_TERMINAL_SNAPSHOT", "1")
            repo_root = Path(__file__).resolve().parents[1]
            env["PYTHONPATH"] = str(repo_root / "src") + ":" + env.get("PYTHONPATH", "")

            print(f"[RUN] {task['task_id']} | {model}")
            print("      " + " ".join(cmd))
            return_code = None
            status = "dry_run"
            if not args.dry_run:
                proc = subprocess.run(cmd, env=env, check=False)
                return_code = proc.returncode
                status = "ok" if proc.returncode == 0 else "failed"

            manifest.append(
                {
                    "task_id": task["task_id"],
                    "model": model,
                    "status": status,
                    "return_code": return_code,
                    "output_dir": str(model_dir),
                }
            )

    manifest_path = output_root / "matrix_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {manifest_path}")


if __name__ == "__main__":
    main()

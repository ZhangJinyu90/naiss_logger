from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    """Load a JSONL trace file, skipping blank lines."""
    trace_path = Path(path).expanduser()
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(
        trace_path.read_text(encoding="utf-8", errors="replace").splitlines(),
        start=1,
    ):
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{trace_path}:{line_number}: invalid JSONL row: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"{trace_path}:{line_number}: JSONL row must be an object")
        rows.append(row)
    return rows


def dump_jsonl(rows: Iterable[dict[str, Any]], path: str | Path) -> None:
    """Write JSON objects as UTF-8 JSONL."""
    output_path = Path(path).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_jsonl_text(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"uploaded text:{line_number}: invalid JSONL row: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"uploaded text:{line_number}: JSONL row must be an object")
        rows.append(row)
    return rows


def find_full_logs(root: str | Path) -> list[Path]:
    """Return all Terminal-Bench full_log.jsonl files below a root directory."""
    root_path = Path(root).expanduser()
    if root_path.is_file() and root_path.name == "full_log.jsonl":
        return [root_path]
    return sorted(root_path.rglob("agent-logs/full_log.jsonl"))


def summarize_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    step_rows = [row for row in rows if row.get("type") == "step"]
    start = next((row for row in rows if row.get("type") == "start"), {})
    end = next((row for row in reversed(rows) if row.get("type") == "end"), {})
    source = start.get("source") or (step_rows[0].get("source") if step_rows else None)

    prompt_tokens = 0
    completion_tokens = 0
    for row in step_rows:
        tokens = row.get("tokens") or {}
        prompt_tokens += int(tokens.get("prompt") or 0)
        completion_tokens += int(tokens.get("completion") or 0)

    command_durations = [
        float(row["command_duration_ms"])
        for row in step_rows
        if row.get("command_duration_ms") is not None
    ]

    return {
        "source": source or "logging_agent",
        "row_count": len(rows),
        "steps": len(step_rows),
        "has_start": bool(start),
        "has_end": bool(end),
        "total_input_tokens": end.get("total_input_tokens", prompt_tokens),
        "total_cached_input_tokens": end.get("total_cached_input_tokens"),
        "total_output_tokens": end.get("total_output_tokens", completion_tokens),
        "timed_steps": len(command_durations),
        "total_command_duration_ms": round(sum(command_durations), 3),
        "max_command_duration_ms": round(max(command_durations), 3)
        if command_durations
        else None,
        "instruction_preview": str(start.get("instruction") or "")[:240],
    }


def summarize_file(path: str | Path) -> dict[str, Any]:
    return summarize_rows(load_jsonl(path))


def find_logs_cli() -> None:
    parser = argparse.ArgumentParser(description="Find agent-logs/full_log.jsonl files.")
    parser.add_argument("root", nargs="?", default=".", help="Root directory to search.")
    args = parser.parse_args()
    for path in find_full_logs(args.root):
        print(path)


def summarize_cli() -> None:
    parser = argparse.ArgumentParser(description="Summarize one full_log.jsonl file.")
    parser.add_argument("path", help="Path to full_log.jsonl.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    args = parser.parse_args()
    summary = summarize_file(args.path)
    if args.pretty:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(summary, ensure_ascii=False))

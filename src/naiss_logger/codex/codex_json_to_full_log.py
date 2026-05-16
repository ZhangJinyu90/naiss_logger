#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _wall_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso_from_wall_time(value: Any) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    return datetime.fromtimestamp(float(value), timezone.utc).isoformat()


def _event_wall_time(event: dict[str, Any]) -> float | None:
    value = event.get("tb_wall_time")
    return float(value) if isinstance(value, (int, float)) else None


def _event_monotonic(event: dict[str, Any]) -> float | None:
    value = event.get("tb_monotonic")
    return float(value) if isinstance(value, (int, float)) else None


def _event_iso(event: dict[str, Any]) -> str | None:
    value = event.get("tb_ts_iso")
    if isinstance(value, str) and value:
        return value
    return _iso_from_wall_time(_event_wall_time(event))


def _elapsed_ms(start: float | None, end: float | None) -> float | None:
    if start is None or end is None:
        return None
    return round(max(0.0, end - start) * 1000.0, 3)


def _load_events(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    events: list[dict[str, Any]] = []
    non_json: list[str] = []
    if not path.exists():
        return events, [f"missing events file: {path}"]
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            non_json.append(raw)
            continue
        if isinstance(row, dict):
            events.append(row)
        else:
            non_json.append(raw)
    return events, non_json


def _instruction_from_prompt(prompt: str) -> str:
    marker = "\n\nTask:\n"
    if marker in prompt:
        return prompt.split(marker, 1)[1].strip()
    return prompt.strip()


def _message_text(item: dict[str, Any]) -> str:
    text = item.get("text")
    if isinstance(text, str):
        return text.strip()
    return json.dumps(item, ensure_ascii=False, indent=2)


def _sections_for_step(
    assistant: str,
    command: str | None,
    final: str | None = None,
) -> dict[str, str]:
    sections = {
        "state_analysis": "Codex CLI internal state is represented by the event stream.",
        "explanation": assistant.strip() or "Codex executed the command shown below.",
    }
    if command:
        sections["commands"] = f"```bash\n{command}\n```"
        sections["command_line"] = command
    if final:
        sections["final_response"] = final.strip()
    return sections


def convert(events_path: Path, output_path: Path, prompt_path: Path | None = None) -> None:
    prompt = ""
    if prompt_path and prompt_path.exists():
        prompt = prompt_path.read_text(encoding="utf-8", errors="replace")
    instruction = _instruction_from_prompt(prompt)
    events, non_json_lines = _load_events(events_path)

    rows: list[dict[str, Any]] = [
        {
            "type": "start",
            "source": "codex_cli",
            "instruction": instruction,
            "input": prompt,
            "codex_events_path": str(events_path),
            "time": time.time(),
            "ts_iso": _wall_iso(),
        }
    ]

    pending_messages: list[str] = []
    final_messages: list[str] = []
    steps: list[dict[str, Any]] = []
    usage_totals = {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
    }
    usage_details: list[dict[str, Any]] = []
    started_commands: dict[str, dict[str, Any]] = {}
    thread_id = None

    for event in events:
        event_type = event.get("type")
        if event_type == "non_json_line":
            line = event.get("line")
            if isinstance(line, str):
                non_json_lines.append(line)
            continue
        if event_type == "thread.started":
            thread_id = event.get("thread_id")
            continue
        if event_type == "turn.completed":
            usage = event.get("usage") or {}
            if isinstance(usage, dict):
                usage_details.append(usage)
                for key in usage_totals:
                    value = usage.get(key)
                    if isinstance(value, int):
                        usage_totals[key] += value
            continue

        item = event.get("item") or {}
        item_type = item.get("type")
        if event_type == "item.started" and item_type == "command_execution":
            item_id = str(item.get("id") or "")
            if item_id:
                started_commands[item_id] = {
                    "command": item.get("command"),
                    "wall_time": _event_wall_time(event),
                    "monotonic": _event_monotonic(event),
                    "ts_iso": _event_iso(event),
                    "seq": event.get("tb_seq"),
                }
            continue

        if event_type == "item.completed" and item_type == "agent_message":
            text = _message_text(item)
            if text:
                pending_messages.append(text)
                final_messages.append(text)
            continue

        if event_type == "item.completed" and item_type == "command_execution":
            item_id = str(item.get("id") or "")
            started = started_commands.pop(item_id, {})
            command = str(item.get("command") or "")
            output = str(item.get("aggregated_output") or "")
            assistant = "\n\n".join(pending_messages).strip()
            pending_messages.clear()

            completed_wall = _event_wall_time(event)
            completed_mono = _event_monotonic(event)
            started_wall = started.get("wall_time")
            started_mono = started.get("monotonic")
            duration_ms = _elapsed_ms(started_mono, completed_mono)
            if duration_ms is None:
                duration_ms = _elapsed_ms(started_wall, completed_wall)
            completed_iso = _event_iso(event)

            steps.append(
                {
                    "type": "step",
                    "source": "codex_cli",
                    "step": len(steps),
                    "input": prompt if not steps else "",
                    "assistant": assistant,
                    "assistant_sections": _sections_for_step(assistant, command),
                    "tokens": {
                        "prompt": 0,
                        "completion": 0,
                        "note": "Codex CLI reports aggregate token usage in the end row.",
                    },
                    "command": command or None,
                    "command_mode": "multiline" if "\n" in command else "line",
                    "shell_output": output,
                    "shell_timed_out": False,
                    "command_started_at": started.get("ts_iso"),
                    "command_started_wall_time": started_wall,
                    "command_started_monotonic": started_mono,
                    "command_started_seq": started.get("seq"),
                    "command_completed_at": completed_iso,
                    "command_completed_wall_time": completed_wall,
                    "command_completed_monotonic": completed_mono,
                    "command_completed_seq": event.get("tb_seq"),
                    "command_duration_ms": duration_ms,
                    "output_visible_at": completed_iso if output else None,
                    "output_wait_ms": duration_ms if output else None,
                    "timing_source": "codex_json_capture"
                    if started_wall is not None or completed_wall is not None
                    else "unavailable",
                    "codex_event_id": item.get("id"),
                    "codex_exit_code": item.get("exit_code"),
                    "codex_status": item.get("status"),
                    "time": completed_wall if completed_wall is not None else time.time(),
                    "ts_iso": completed_iso or _wall_iso(),
                    "llm_latency_ms": None,
                }
            )

    if pending_messages:
        final_text = "\n\n".join(pending_messages).strip()
        if steps:
            previous = steps[-1].get("assistant", "")
            steps[-1]["assistant"] = (previous + "\n\n### Final Response\n" + final_text).strip()
            steps[-1]["assistant_sections"] = _sections_for_step(
                previous,
                steps[-1].get("command"),
                final_text,
            )
        else:
            steps.append(
                {
                    "type": "step",
                    "source": "codex_cli",
                    "step": 0,
                    "input": prompt,
                    "assistant": final_text,
                    "assistant_sections": _sections_for_step(final_text, None),
                    "tokens": {
                        "prompt": 0,
                        "completion": 0,
                        "note": "Codex CLI reports aggregate token usage in the end row.",
                    },
                    "command": None,
                    "command_mode": "none",
                    "shell_output": None,
                    "shell_timed_out": False,
                    "time": time.time(),
                    "ts_iso": _wall_iso(),
                    "llm_latency_ms": None,
                }
            )

    rows.extend(steps)
    rows.append(
        {
            "type": "end",
            "source": "codex_cli",
            "thread_id": thread_id,
            "total_input_tokens": usage_totals["input_tokens"],
            "total_cached_input_tokens": usage_totals["cached_input_tokens"],
            "total_output_tokens": usage_totals["output_tokens"],
            "usage_details": usage_details,
            "total_steps": len(steps),
            "final_messages": final_messages,
            "non_json_event_lines": non_json_lines[:50],
            "non_json_event_line_count": len(non_json_lines),
            "time": time.time(),
            "ts_iso": _wall_iso(),
        }
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(
            "usage: naiss-convert-codex-json <codex_events.jsonl> <full_log.jsonl> "
            "[input_prompt.txt]"
        )
    events_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    prompt_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    convert(events_path, output_path, prompt_path)


if __name__ == "__main__":
    main()

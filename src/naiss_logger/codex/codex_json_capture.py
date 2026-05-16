#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now_fields(seq: int) -> dict[str, Any]:
    return {
        "tb_seq": seq,
        "tb_wall_time": time.time(),
        "tb_ts_iso": datetime.now(timezone.utc).isoformat(),
        "tb_monotonic": time.monotonic(),
    }


def _print_block(title: str, body: str = "", ts_iso: str | None = None) -> None:
    prefix = f"[{ts_iso}] " if ts_iso else ""
    print(f"\n=== {prefix}{title} ===", flush=True)
    if body:
        print(body.rstrip(), flush=True)


def _pretty_print(event: dict[str, Any]) -> None:
    event_type = event.get("type", "")
    ts_iso = event.get("tb_ts_iso")

    if event_type == "non_json_line":
        print(event.get("line", ""), flush=True)
        return
    if event_type == "thread.started":
        _print_block("Codex thread", event.get("thread_id", ""), ts_iso)
        return
    if event_type == "turn.started":
        _print_block("Codex turn started", ts_iso=ts_iso)
        return
    if event_type == "turn.completed":
        _print_block("Codex turn completed", json.dumps(event.get("usage", {}), indent=2), ts_iso)
        return

    item = event.get("item") or {}
    item_type = item.get("type", "")
    if event_type == "item.started" and item_type == "command_execution":
        _print_block("Command started", item.get("command", ""), ts_iso)
    elif event_type == "item.completed" and item_type == "command_execution":
        body = item.get("command", "")
        output = item.get("aggregated_output") or ""
        if output:
            body += "\n\n--- output ---\n" + output.rstrip()
        body += f"\n\nexit_code={item.get('exit_code')} status={item.get('status')}"
        _print_block("Command completed", body, ts_iso)
    elif event_type == "item.completed" and item_type == "agent_message":
        _print_block("Codex message", item.get("text", ""), ts_iso)
    elif item:
        _print_block(
            f"{event_type} {item_type}",
            json.dumps(item, ensure_ascii=False, indent=2),
            ts_iso,
        )
    else:
        _print_block(
            event_type or "event",
            json.dumps(event, ensure_ascii=False, indent=2),
            ts_iso,
        )


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: naiss-capture-codex-json <output-events.jsonl>")

    output_path = Path(sys.argv[1])
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as output:
        for seq, raw in enumerate(sys.stdin):
            line = raw.rstrip("\n")
            if not line:
                continue

            try:
                event = json.loads(line)
                if not isinstance(event, dict):
                    event = {"type": "non_json_line", "line": line}
            except json.JSONDecodeError:
                event = {"type": "non_json_line", "line": line}

            event.update(_now_fields(seq))
            output.write(json.dumps(event, ensure_ascii=False) + "\n")
            output.flush()
            _pretty_print(event)


if __name__ == "__main__":
    main()

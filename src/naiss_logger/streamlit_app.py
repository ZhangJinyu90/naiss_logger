from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Any

from naiss_logger.log_io import load_jsonl, load_jsonl_text, summarize_rows

_MAX_PREVIEW = 12000
_SOURCE_EXAMPLE_LOG = Path(__file__).resolve().parents[2] / "examples" / "sample_full_log.jsonl"
_CWD_EXAMPLE_LOG = Path.cwd() / "examples" / "sample_full_log.jsonl"
_EXAMPLE_LOG = str(_SOURCE_EXAMPLE_LOG if _SOURCE_EXAMPLE_LOG.exists() else _CWD_EXAMPLE_LOG)


def _format_ms(value: Any) -> str:
    if value is None:
        return "-"
    try:
        n = float(value)
    except (TypeError, ValueError):
        return "-"
    if n < 1000:
        return f"{n:.1f} ms"
    return f"{n / 1000:.3f} s"


def _truncate(text: str | None, limit: int = _MAX_PREVIEW) -> tuple[str, bool]:
    if not text:
        return "", False
    if len(text) <= limit:
        return text, False
    return text[:limit] + f"\n\n... [truncated preview: {len(text)} characters total]", True


def _arg_default_path() -> str:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--path", default="")
    args, _ = parser.parse_known_args(sys.argv[1:])
    return args.path


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="NAISS Agent Trace Logger", layout="wide")
    st.title("NAISS Terminal Agent Logger")
    st.caption(
        "Inspect Terminal-Bench agent traces: terminal state, assistant reasoning, commands, "
        "shell output, token usage, and timing metadata."
    )

    try:
        default_from_url = str(st.query_params.get("path", "") or "")
    except Exception:
        default_from_url = ""
    default_from_cli = _arg_default_path()
    default_path = default_from_url or default_from_cli

    if "naiss_log_path" not in st.session_state:
        st.session_state.naiss_log_path = default_path

    st.sidebar.markdown("**Open a trace**")
    st.sidebar.text_input(
        "full_log.jsonl absolute path",
        key="naiss_log_path",
        placeholder=_EXAMPLE_LOG,
    )
    if st.sidebar.button("Use bundled sample"):
        st.session_state.naiss_log_path = _EXAMPLE_LOG
        st.rerun()

    uploaded = st.sidebar.file_uploader(
        "or upload full_log.jsonl",
        type=["jsonl", "txt", "json"],
        accept_multiple_files=False,
    )

    rows: list[dict[str, Any]] | None = None
    source_label = ""

    if uploaded is not None:
        raw = uploaded.read().decode("utf-8", errors="replace")
        rows = load_jsonl_text(raw)
        source_label = uploaded.name
    elif st.session_state.naiss_log_path.strip():
        path = Path(st.session_state.naiss_log_path.strip()).expanduser()
        if not path.is_file():
            st.error(f"File does not exist: {path}")
            return
        rows = load_jsonl(path)
        source_label = str(path)
        try:
            st.sidebar.caption(f"Size: {path.stat().st_size / 1024 / 1024:.2f} MB")
        except OSError:
            pass

    if not rows:
        st.info("Enter a `full_log.jsonl` path in the sidebar, or upload the file.")
        st.code("naiss-view-log --path /absolute/path/to/full_log.jsonl", language="bash")
        return

    step_rows = [row for row in rows if row.get("type") == "step"]
    start = next((row for row in rows if row.get("type") == "start"), None)
    end = next((row for row in reversed(rows) if row.get("type") == "end"), None)
    summary = summarize_rows(rows)

    st.success(
        f"Loaded {source_label} | source={summary['source']} | "
        f"{summary['row_count']} JSON rows | {summary['steps']} steps"
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("steps", summary["steps"])
    m2.metric("input tokens", summary["total_input_tokens"] or "-")
    m3.metric("output tokens", summary["total_output_tokens"] or "-")
    m4.metric("timed command steps", summary["timed_steps"])

    if start:
        with st.expander("Task instruction"):
            st.text(start.get("instruction", ""))
            if start.get("codex_events_path"):
                st.caption(f"Codex raw events: {start.get('codex_events_path')}")

    if not step_rows:
        st.warning("No `type=step` rows were found.")
        return

    selected = 0
    if len(step_rows) > 1:
        selected = st.sidebar.slider(
            "step",
            min_value=0,
            max_value=len(step_rows) - 1,
            value=0,
            step=1,
        )
    else:
        st.sidebar.caption("This trace has one step.")
    row = step_rows[int(selected)]

    left, right = st.columns([1, 1], gap="large")

    with left:
        st.subheader("Terminal / Environment")
        pane = row.get("terminal_pane_before_llm")
        if pane:
            preview, cut = _truncate(pane)
            st.code(preview, language="bash")
            if cut:
                with st.expander("Full terminal snapshot"):
                    st.code(pane, language="bash")
        else:
            st.caption(
                "No terminal snapshot in this row. Enable `TB_LOG_TERMINAL_SNAPSHOT=1` "
                "for API-key logger runs. Codex CLI traces usually rely on command output."
            )

        st.markdown("**Command**")
        if row.get("command_mode"):
            st.caption(f"mode: {row.get('command_mode')}")
        st.code(row.get("command") or "(no command)", language="bash")

        st.markdown("**Command timeline**")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("started", row.get("command_started_at") or "-")
        c2.metric("completed", row.get("command_completed_at") or "-")
        c3.metric("duration", _format_ms(row.get("command_duration_ms")))
        c4.metric("start to output", _format_ms(row.get("output_wait_ms")))
        if row.get("timing_source"):
            st.caption(f"timing_source: {row.get('timing_source')}")

        st.markdown("**Shell output**")
        output = row.get("shell_output")
        if output:
            preview, cut = _truncate(output, 8000)
            st.code(preview, language="bash")
            if cut:
                with st.expander("Full shell output"):
                    st.code(output, language="bash")
        else:
            st.caption("(empty)")

        prompt = row.get("input")
        if prompt:
            preview, cut = _truncate(prompt, 6000)
            with st.expander("LLM input preview"):
                st.code(preview, language="text")
            if cut:
                with st.expander("Full LLM input"):
                    st.code(prompt, language="text")

    with right:
        st.subheader("Agent Output")
        sections = row.get("assistant_sections") or {}
        if sections:
            for title, body in sections.items():
                label = str(title).replace("_", " ").title()
                st.markdown(f"**{label}**")
                text = str(body or "")
                if title == "commands" or "```" in text:
                    st.code(text, language="markdown")
                else:
                    st.markdown(text)
        else:
            st.markdown(row.get("assistant") or "")

        st.divider()
        st.markdown("**Metadata**")
        tokens = row.get("tokens") or {}
        t1, t2 = st.columns(2)
        t1.metric("prompt tokens", tokens.get("prompt", "-"))
        t2.metric("completion tokens", tokens.get("completion", "-"))
        st.json(
            {
                "step": row.get("step"),
                "source": row.get("source"),
                "ts_iso": row.get("ts_iso"),
                "llm_latency_ms": row.get("llm_latency_ms"),
                "command_duration_ms": row.get("command_duration_ms"),
                "output_wait_ms": row.get("output_wait_ms"),
                "shell_timed_out": row.get("shell_timed_out"),
                "codex_event_id": row.get("codex_event_id"),
                "codex_exit_code": row.get("codex_exit_code"),
                "codex_status": row.get("codex_status"),
            }
        )

    if end:
        with st.expander("Run summary row"):
            st.json(end)


def run_cli() -> None:
    script = Path(__file__).resolve()
    cmd = [sys.executable, "-m", "streamlit", "run", str(script), "--"]
    cmd.extend(sys.argv[1:])
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()

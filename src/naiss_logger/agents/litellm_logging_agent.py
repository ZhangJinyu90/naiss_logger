from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import litellm
from terminal_bench.agents import BaseAgent
from terminal_bench.agents.base_agent import AgentResult
from terminal_bench.terminal.tmux_session import TmuxSession


def _wall_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_text(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    keep_head = max_chars // 2
    keep_tail = max_chars - keep_head
    return text[:keep_head] + "\n...[truncated]...\n" + text[-keep_tail:]


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, SimpleNamespace):
        return {key: _jsonable(value) for key, value in vars(obj).items()}
    if isinstance(obj, dict):
        return {key: _jsonable(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(value) for value in obj]
    return obj


def _json_to_namespace(obj: Any) -> Any:
    if isinstance(obj, dict):
        return SimpleNamespace(**{key: _json_to_namespace(value) for key, value in obj.items()})
    if isinstance(obj, list):
        return [_json_to_namespace(value) for value in obj]
    return obj


def _compact_history(history: list[dict[str, str]]) -> list[dict[str, str]]:
    max_items = int(os.environ.get("TB_PROMPT_MAX_HISTORY_ITEMS", "8"))
    max_cmd = int(os.environ.get("TB_PROMPT_MAX_CMD_CHARS", "600"))
    max_out = int(os.environ.get("TB_PROMPT_MAX_OUTPUT_CHARS", "1500"))
    compact: list[dict[str, str]] = []
    for item in history[-max_items:]:
        compact.append(
            {
                "command": _trim_text(item.get("command", ""), max_cmd),
                "output": _trim_text(item.get("output", ""), max_out),
                "assistant": _trim_text(item.get("assistant", ""), max_out),
            }
        )
    return compact


def _parse_sections(text: str) -> dict[str, str]:
    raw = (text or "").strip()
    if not raw:
        return {}
    sections: dict[str, str] = {}
    pattern = re.compile(r"^###\s*(.+?)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(raw))
    for i, match in enumerate(matches):
        title = match.group(1).strip().lower().replace(" ", "_")
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        sections[title] = raw[start:end].strip()

    command_match = re.search(r"(?im)^COMMAND:\s*(.+)$", raw)
    if command_match:
        sections["command_line"] = command_match.group(1).strip()
    for key in ("explanation", "state_analysis"):
        if key in sections:
            sections[key] = re.sub(r"(?m)^\s*COMMAND:\s*.+$", "", sections[key]).strip()
    return sections


def _extract_message(response: Any) -> tuple[str, Any]:
    choices = getattr(response, "choices", None)
    if not choices:
        err = getattr(response, "error", None)
        if err:
            raise RuntimeError(f"LLM returned error payload: {err}")
        raise RuntimeError("LLM response missing choices")
    message = getattr(choices[0], "message", None)
    if message is None:
        raise RuntimeError("LLM response missing choices[0].message")
    content = getattr(message, "content", "")
    if isinstance(content, list):
        content = json.dumps(content, ensure_ascii=False)
    return str(content or "").strip(), message


def _message_extra(message: Any) -> dict[str, str]:
    extra: dict[str, str] = {}
    if message is None:
        return extra
    for name in ("reasoning", "reasoning_content", "thinking", "refusal"):
        value = getattr(message, name, None)
        if not value:
            continue
        if isinstance(value, str):
            extra[name] = value
        elif hasattr(value, "model_dump"):
            extra[name] = json.dumps(value.model_dump(mode="json"), ensure_ascii=False)
        else:
            extra[name] = str(value)
    return extra


def _response_snapshot(response: Any) -> dict[str, Any]:
    if response is None:
        return {}
    snap: dict[str, Any] = {}
    for attr in ("id", "model", "created"):
        value = getattr(response, attr, None)
        if value is not None:
            snap[attr] = value
    usage = getattr(response, "usage", None)
    if usage is not None:
        snap["usage"] = _jsonable(usage)
    try:
        choice = response.choices[0]
        snap["finish_reason"] = getattr(choice, "finish_reason", None)
    except Exception:
        pass
    return snap


def _openrouter_completion(
    *,
    api_key: str,
    api_base: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
) -> Any:
    openrouter_model_id = model.removeprefix("openrouter/").lstrip("/")
    payload = {
        "model": openrouter_model_id,
        "messages": messages,
        "temperature": temperature,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": os.environ.get(
            "OR_SITE_URL", "https://github.com/naiss-lab/naiss-logger"
        ),
        "X-Title": os.environ.get("OR_APP_NAME", "naiss-terminal-agent-logger"),
    }
    timeout = float(os.environ.get("TB_LLM_HTTP_TIMEOUT_SEC", "120"))
    url = f"{api_base.rstrip('/')}/chat/completions"
    with httpx.Client(timeout=timeout) as client:
        response = client.post(url, headers=headers, json=payload)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = response.text[:800]
            raise RuntimeError(f"OpenRouter HTTP {response.status_code}: {detail}") from exc
        return _json_to_namespace(response.json())


class LiteLLMLoggingAgent(BaseAgent):
    """Terminal-Bench agent that writes one JSONL trace row per agent step."""

    @staticmethod
    def name() -> str:
        return "naiss-litellm-logging-agent"

    def perform_task(
        self,
        instruction: str,
        session: TmuxSession,
        logging_dir: Path | None = None,
    ) -> AgentResult:
        model = os.environ.get("TB_AGENT_MODEL", "openrouter/qwen/qwen-2.5-72b-instruct")
        max_steps = int(os.environ.get("TB_AGENT_MAX_STEPS", "12"))
        command_timeout = float(os.environ.get("TB_CMD_BLOCK_TIMEOUT_SEC", "75"))
        llm_timeout = float(os.environ.get("TB_LLM_TIMEOUT_SEC", "90"))
        llm_retries = int(os.environ.get("TB_LLM_RETRIES", "2"))
        temperature = float(os.environ.get("TB_LLM_TEMPERATURE", "0.1"))

        log_file = None
        if logging_dir is not None:
            logging_dir.mkdir(parents=True, exist_ok=True)
            log_file = logging_dir / "full_log.jsonl"
            self._log(
                log_file,
                {
                    "type": "start",
                    "source": "litellm_logging_agent",
                    "model": model,
                    "instruction": instruction,
                    "time": time.time(),
                    "ts_iso": _wall_iso(),
                },
            )

        history: list[dict[str, str]] = []
        total_input_tokens = 0
        total_output_tokens = 0

        for step in range(max_steps):
            terminal_snapshot = session.capture_pane()
            prompt = self._build_prompt(instruction, history, terminal_snapshot)
            messages = [{"role": "user", "content": prompt}]

            llm_started = time.perf_counter()
            response = None
            assistant = ""
            message = None
            llm_error = None
            for attempt in range(llm_retries + 1):
                try:
                    if model.startswith("openrouter/"):
                        api_key = (
                            os.environ.get("OPENROUTER_API_KEY")
                            or os.environ.get("OR_API_KEY")
                            or ""
                        ).strip()
                        if not api_key:
                            raise RuntimeError("OPENROUTER_API_KEY is required for OpenRouter models")
                        response = _openrouter_completion(
                            api_key=api_key,
                            api_base=os.environ.get(
                                "OPENROUTER_API_BASE", "https://openrouter.ai/api/v1"
                            ),
                            model=model,
                            messages=messages,
                            temperature=temperature,
                        )
                    else:
                        response = litellm.completion(
                            model=model,
                            messages=messages,
                            temperature=temperature,
                            timeout=llm_timeout,
                            metadata={
                                "generation_name": f"naiss-logger-step-{step}",
                                "tags": ["terminal-bench", "naiss-logger"],
                                "logging_dir": str(logging_dir) if logging_dir else "",
                            },
                        )
                    assistant, message = _extract_message(response)
                    llm_error = None
                    break
                except Exception as exc:
                    llm_error = f"{type(exc).__name__}: {exc}"
                    if attempt < llm_retries:
                        time.sleep(1.0 + attempt * 1.5)
            llm_latency_ms = round((time.perf_counter() - llm_started) * 1000.0, 2)

            if llm_error:
                assistant = (
                    "### State Analysis\n"
                    f"LLM call failed: {llm_error}\n\n"
                    "### Explanation\nStop this run to avoid repeated failed API calls.\n\n"
                    "### Commands\nCOMMAND: "
                )

            usage = getattr(response, "usage", None) if response is not None else None
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            total_input_tokens += prompt_tokens
            total_output_tokens += completion_tokens

            raw_command = self._extract_command(assistant)
            command = raw_command
            command_mode = "none"
            shell_output = None
            shell_timed_out = False
            command_started_at = None
            command_completed_at = None
            command_duration_ms = None

            if command:
                command_mode = "multiline" if "\n" in command else "line"
                started = time.perf_counter()
                command_started_at = _wall_iso()
                try:
                    session.send_keys(
                        [command, "Enter"],
                        block=True,
                        max_timeout_sec=command_timeout,
                    )
                    shell_output = session.get_incremental_output()
                except TimeoutError:
                    shell_timed_out = True
                    shell_output = f"[shell timeout after {command_timeout}s]"
                command_completed_at = _wall_iso()
                command_duration_ms = round((time.perf_counter() - started) * 1000.0, 3)

            if log_file is not None:
                row: dict[str, Any] = {
                    "type": "step",
                    "source": "litellm_logging_agent",
                    "step": step,
                    "input": prompt,
                    "assistant": assistant,
                    "assistant_sections": _parse_sections(assistant),
                    "assistant_extra": _message_extra(message),
                    "tokens": {
                        "prompt": prompt_tokens,
                        "completion": completion_tokens,
                    },
                    "command": command,
                    "command_mode": command_mode,
                    "shell_output": shell_output,
                    "shell_timed_out": shell_timed_out,
                    "command_started_at": command_started_at,
                    "command_completed_at": command_completed_at,
                    "command_duration_ms": command_duration_ms,
                    "output_visible_at": command_completed_at if shell_output else None,
                    "output_wait_ms": command_duration_ms if shell_output else None,
                    "time": time.time(),
                    "ts_iso": _wall_iso(),
                    "llm_latency_ms": llm_latency_ms,
                }
                if os.environ.get("TB_LOG_TERMINAL_SNAPSHOT") == "1":
                    row["terminal_pane_before_llm"] = terminal_snapshot
                if os.environ.get("TB_VERBOSE_LLM_LOG") == "1":
                    row["llm_verbose"] = _response_snapshot(response)
                self._log(log_file, row)

            if not command:
                break
            history.append(
                {
                    "command": command,
                    "output": shell_output or "",
                    "assistant": assistant,
                }
            )
            if self._looks_done(shell_output or ""):
                break

        if log_file is not None:
            self._log(
                log_file,
                {
                    "type": "end",
                    "source": "litellm_logging_agent",
                    "model": model,
                    "total_input_tokens": total_input_tokens,
                    "total_output_tokens": total_output_tokens,
                    "total_steps": len(history),
                    "time": time.time(),
                    "ts_iso": _wall_iso(),
                },
            )

        return AgentResult(
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
        )

    def _build_prompt(
        self,
        instruction: str,
        history: list[dict[str, str]],
        terminal_snapshot: str,
    ) -> str:
        screen = _trim_text(
            terminal_snapshot,
            int(os.environ.get("TB_PROMPT_MAX_SCREEN_CHARS", "5000")),
        )
        hist = json.dumps(_compact_history(history), ensure_ascii=False, indent=2)
        if os.environ.get("TB_PROMPT_TBENCH_STYLE", "1") == "1":
            return f"""You are a terminal agent solving a Terminal-Bench task.

Task:
{instruction}

Current terminal screen:
{screen}

Previous commands and outputs:
{hist}

Write your next step using exactly these sections:

### State Analysis
Briefly describe the current terminal state and what you learned.

### Explanation
Briefly explain the next action. Do not put executable shell commands here.

### Commands
Provide one non-interactive shell action. Use either:
- one final line: COMMAND: <single bash command>
- or one fenced block starting with ```bash for a multiline script.

Rules:
1. Use non-interactive commands only.
2. If a previous command timed out, change strategy instead of repeating it.
3. When creating required files, verify they exist before moving on.
4. When creating executable scripts, run them once if practical.
"""
        return f"""You are a terminal agent solving this task:
{instruction}

Current terminal screen:
{screen}

Previous commands and outputs:
{hist}

First explain your next step briefly. Then put exactly one command on a final line:
COMMAND: <single non-interactive bash command>
"""

    def _extract_command(self, text: str) -> str | None:
        raw = (text or "").strip()
        if not raw:
            return None
        fence = re.search(r"```(?:bash|sh|shell)?\s*\n([\s\S]*?)```", raw, re.IGNORECASE)
        if fence:
            block = fence.group(1).strip()
            return block or None
        for line in raw.splitlines():
            match = re.match(r"^COMMAND:\s*(.+)$", line.strip(), re.IGNORECASE)
            if match:
                command = match.group(1).strip().strip("`")
                return command or None
        return None

    def _looks_done(self, output: str) -> bool:
        if os.environ.get("TB_AGENT_HEURISTIC_DONE") != "1":
            return False
        lower = output.lower()
        return any(marker in lower for marker in ("success", "completed", "all tests passed"))

    def _log(self, path: Path, row: dict[str, Any]) -> None:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

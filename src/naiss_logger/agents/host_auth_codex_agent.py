from __future__ import annotations

import base64
import io
import os
import shlex
import tarfile
from pathlib import Path

from terminal_bench.agents.base_agent import AgentResult
from terminal_bench.agents.installed_agents.abstract_installed_agent import (
    AbstractInstalledAgent,
)
from terminal_bench.terminal.models import TerminalCommand
from terminal_bench.terminal.tmux_session import TmuxSession


class HostAuthCodexAgent(AbstractInstalledAgent):
    """Run Codex CLI inside a Terminal-Bench task container using host auth."""

    @staticmethod
    def name() -> str:
        return "naiss-host-auth-codex"

    def __init__(
        self,
        model_name: str = "gpt-5.4-mini",
        inner_command_timing: bool | str = False,
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self._model_name = model_name.split("/")[-1]
        self._version = kwargs.get("version", "0.124.0")
        if isinstance(inner_command_timing, str):
            self._inner_command_timing = inner_command_timing.lower() in {
                "1",
                "true",
                "yes",
                "on",
            }
        else:
            self._inner_command_timing = bool(inner_command_timing)

    @property
    def _env(self) -> dict[str, str]:
        codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        auth_path = codex_home / "auth.json"
        if not auth_path.exists():
            raise FileNotFoundError(
                f"Codex auth file not found at {auth_path}. Run `codex login` first."
            )
        return {
            "CODEX_AUTH_JSON_B64": base64.b64encode(auth_path.read_bytes()).decode("ascii")
        }

    @property
    def _install_agent_script_path(self) -> Path:
        return self._get_templated_script_path("codex-host-auth-setup.sh.j2")

    def perform_task(
        self,
        instruction: str,
        session: TmuxSession,
        logging_dir: Path | None = None,
    ) -> AgentResult:
        codex_dir = Path(__file__).resolve().parents[1] / "codex"
        session.copy_to_container(
            codex_dir / "codex_json_capture.py",
            container_dir="/installed-agent",
            container_filename="codex-json-capture.py",
        )
        session.copy_to_container(
            codex_dir / "codex_json_to_full_log.py",
            container_dir="/installed-agent",
            container_filename="codex-json-to-full-log.py",
        )
        if self._inner_command_timing:
            session.copy_to_container(
                codex_dir / "bash_inner_command_timing.bash",
                container_dir="/installed-agent",
                container_filename="bash-inner-command-timing.bash",
            )

        result = super().perform_task(instruction, session, logging_dir)
        if logging_dir is not None:
            self._copy_agent_logs(session, logging_dir)
        return result

    def _copy_agent_logs(self, session: TmuxSession, logging_dir: Path) -> None:
        logging_dir.mkdir(parents=True, exist_ok=True)
        try:
            chunks, _ = session.container.get_archive("/agent-logs")
            data = b"".join(chunks)
        except Exception as exc:
            (logging_dir / "codex_agent_log_copy_error.txt").write_text(
                f"Failed to copy /agent-logs from container: {type(exc).__name__}: {exc}\n",
                encoding="utf-8",
            )
            return

        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                name = Path(member.name).name
                if not name or name in {".", ".."}:
                    continue
                extracted = tar.extractfile(member)
                if extracted is not None:
                    (logging_dir / name).write_bytes(extracted.read())

    def _run_agent_commands(self, instruction: str) -> list[TerminalCommand]:
        task_prompt = (
            "You are running inside an isolated Terminal-Bench task container. "
            "Solve the task completely by inspecting and modifying the local filesystem. "
            "Use non-interactive commands. When the task is complete, stop.\n\n"
            f"Task:\n{instruction}"
        )
        escaped_prompt = shlex.quote(task_prompt)
        codex_command = (
            "codex exec --json "
            "--dangerously-bypass-approvals-and-sandbox "
            "--skip-git-repo-check "
            f"--model {shlex.quote(self._model_name)} "
            "-- "
            f"{escaped_prompt}"
        )

        if self._inner_command_timing:
            codex_command = (
                "if command -v strace >/dev/null 2>&1; then "
                "strace -f -ttt -s 4096 "
                "-o /agent-logs/process_exec_strace.log "
                "-e trace=process "
                f"{codex_command}; "
                "else "
                "echo 'INNER_TIMING_STRACE_UNAVAILABLE' >&2; "
                f"{codex_command}; "
                "fi"
            )

        instrumentation = ""
        if self._inner_command_timing:
            instrumentation = (
                "if ! command -v strace >/dev/null 2>&1; then\n"
                "  apt-get update >/tmp/codex_strace_apt_update.log 2>&1 || true\n"
                "  apt-get install -y strace >/tmp/codex_strace_apt_install.log 2>&1 || true\n"
                "fi\n"
                "if ! command -v strace >/dev/null 2>&1; then\n"
                "  echo 'INNER_TIMING_STRACE_UNAVAILABLE' >&2\n"
                "fi\n"
                "export CODEX_BASH_INNER_TIMING_LOG=/agent-logs/bash_inner_command_timings.jsonl\n"
                "export BASH_ENV=/installed-agent/bash-inner-command-timing.bash\n"
                ": > /agent-logs/bash_inner_command_timings.jsonl\n"
                ": > /agent-logs/process_exec_strace.log\n"
            )

        inner_script = (
            "mkdir -p /agent-logs\n"
            f"printf '%s' {escaped_prompt} > /agent-logs/input_prompt.txt\n"
            f"{instrumentation}"
            "set -o pipefail\n"
            f"{codex_command} "
            "2>&1 | python3 /installed-agent/codex-json-capture.py "
            "/agent-logs/codex_events.jsonl\n"
            "pipe_status=(\"${PIPESTATUS[@]}\")\n"
            "status=${pipe_status[0]}\n"
            "capture_status=${pipe_status[1]}\n"
            "python3 /installed-agent/codex-json-to-full-log.py "
            "/agent-logs/codex_events.jsonl "
            "/agent-logs/full_log.jsonl "
            "/agent-logs/input_prompt.txt\n"
            "if [ \"$status\" -eq 0 ] && [ \"$capture_status\" -ne 0 ]; then\n"
            "  exit \"$capture_status\"\n"
            "fi\n"
            "exit \"$status\""
        )
        return [
            TerminalCommand(
                command="bash -lc " + shlex.quote(inner_script),
                min_timeout_sec=0.0,
                max_timeout_sec=float("inf"),
                block=True,
                append_enter=True,
            )
        ]

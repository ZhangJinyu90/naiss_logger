# Sourced through BASH_ENV by non-interactive bash processes launched by Codex.
# It records Bash simple-command timing. External process timings can be collected
# separately with strace by HostAuthCodexAgent.

if [[ -n "${__CODEX_BASH_INNER_TIMING_LOADED:-}" ]]; then
  return 0
fi
__CODEX_BASH_INNER_TIMING_LOADED=1

: "${CODEX_BASH_INNER_TIMING_LOG:=/agent-logs/bash_inner_command_timings.jsonl}"

__codex_timing_seq=0
__codex_timing_current_command=""
__codex_timing_current_start_us=""
__codex_timing_in_trap=0
__codex_timing_shell_id="${BASHPID:-$$}-${RANDOM}-${RANDOM}"

__codex_timing_now_us() {
  if [[ -n "${EPOCHREALTIME:-}" ]]; then
    local sec="${EPOCHREALTIME%.*}"
    local usec="${EPOCHREALTIME#*.}"
    usec="${usec:0:6}"
    while ((${#usec} < 6)); do
      usec="${usec}0"
    done
    printf '%s%s' "$sec" "$usec"
  else
    local ns
    ns="$(date +%s%N 2>/dev/null || printf '0')"
    printf '%s' "$((ns / 1000))"
  fi
}

__codex_timing_json_escape() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  value="${value//$'\n'/\\n}"
  value="${value//$'\r'/\\r}"
  value="${value//$'\t'/\\t}"
  printf '%s' "$value"
}

__codex_timing_emit_current() {
  local end_us="$1"
  local exit_status="$2"
  if [[ -z "${__codex_timing_current_command:-}" || -z "${__codex_timing_current_start_us:-}" ]]; then
    return 0
  fi

  local duration_us=$((end_us - __codex_timing_current_start_us))
  if ((duration_us < 0)); then
    duration_us=0
  fi
  local duration_ms
  duration_ms="$(printf '%d.%03d' "$((duration_us / 1000))" "$((duration_us % 1000))")"
  local command_escaped pwd_escaped
  command_escaped="$(__codex_timing_json_escape "$__codex_timing_current_command")"
  pwd_escaped="$(__codex_timing_json_escape "$PWD")"

  printf '{"type":"bash_simple_command","shell_id":"%s","shell_pid":%s,"shell_ppid":%s,"seq":%s,"start_epoch_us":%s,"end_epoch_us":%s,"duration_ms":%s,"exit_status":%s,"command":"%s","pwd":"%s"}\n' \
    "$__codex_timing_shell_id" \
    "${BASHPID:-$$}" \
    "$PPID" \
    "$__codex_timing_seq" \
    "$__codex_timing_current_start_us" \
    "$end_us" \
    "$duration_ms" \
    "$exit_status" \
    "$command_escaped" \
    "$pwd_escaped" >> "$CODEX_BASH_INNER_TIMING_LOG"
}

__codex_timing_debug_trap() {
  local previous_status=$?
  if [[ "${__codex_timing_in_trap:-0}" == "1" ]]; then
    return 0
  fi
  __codex_timing_in_trap=1

  local now_us
  now_us="$(__codex_timing_now_us)"
  __codex_timing_emit_current "$now_us" "$previous_status"

  __codex_timing_seq=$((__codex_timing_seq + 1))
  __codex_timing_current_command="$BASH_COMMAND"
  __codex_timing_current_start_us="$now_us"

  __codex_timing_in_trap=0
  return 0
}

__codex_timing_exit_trap() {
  local exit_status=$?
  if [[ "${__codex_timing_in_trap:-0}" == "1" ]]; then
    return "$exit_status"
  fi
  __codex_timing_in_trap=1
  local now_us
  now_us="$(__codex_timing_now_us)"
  __codex_timing_emit_current "$now_us" "$exit_status"
  __codex_timing_in_trap=0
  return "$exit_status"
}

trap '__codex_timing_debug_trap' DEBUG
trap '__codex_timing_exit_trap' EXIT

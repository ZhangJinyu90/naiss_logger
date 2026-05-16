#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "usage: scripts/launch_viewer.sh /absolute/path/to/full_log.jsonl [streamlit args...]" >&2
  exit 2
fi

LOG_PATH="$1"
shift

export PYTHONPATH="$PWD/src:${PYTHONPATH:-}"
python -m streamlit run src/naiss_logger/streamlit_app.py -- --path "$LOG_PATH" "$@"

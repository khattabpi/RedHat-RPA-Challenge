#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${PROJECT_DIR}/.venv"
PYTHON_BIN="${VENV_DIR}/bin/python"

usage() {
  cat <<EOF
Usage: ./run.sh [OPTIONS] [-- EXTRA_ARGS...]

Options:
  --setup       Create .venv, install Python dependencies, and install Chromium.
  --test        Run the automated pytest suite.
  --headless    Run automation in headless Chromium (default).
  --headed      Run automation in headed Chromium (requires DISPLAY/Wayland).
  -h, --help    Show this help message.

Any additional flags (e.g., --skip-download, --input-file data/challenge.xlsx)
are passed directly to 'python -m src.main'.
EOF
}

ensure_venv() {
  if [[ ! -x "${PYTHON_BIN}" ]]; then
    echo "[run.sh] Creating Python virtual environment at ${VENV_DIR}..."
    python3 -m venv "${VENV_DIR}"
    "${VENV_DIR}/bin/pip" install --upgrade pip
    "${VENV_DIR}/bin/pip" install -r "${PROJECT_DIR}/requirements.txt"
    "${VENV_DIR}/bin/playwright" install chromium
  fi
}

MODE="run"
PASSTHROUGH_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --setup)
      MODE="setup"
      shift
      ;;
    --test)
      MODE="test"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      PASSTHROUGH_ARGS+=("$@")
      break
      ;;
    *)
      PASSTHROUGH_ARGS+=("$1")
      shift
      ;;
  esac
done

cd "${PROJECT_DIR}"

if [[ "${MODE}" == "setup" ]]; then
  ensure_venv
  echo "[run.sh] Setup completed successfully."
  exit 0
fi

ensure_venv

if [[ "${MODE}" == "test" ]]; then
  exec "${VENV_DIR}/bin/pytest" -v "${PASSTHROUGH_ARGS[@]}"
fi

exec "${PYTHON_BIN}" -m src.main "${PASSTHROUGH_ARGS[@]}"

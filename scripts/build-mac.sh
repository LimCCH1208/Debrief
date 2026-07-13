#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP_EXECUTABLE="$PWD/dist/debrief.app/Contents/MacOS/debrief"

if [[ -z "${DEBRIEF_BUILD_NUMBER:-}" ]]; then
  DEBRIEF_BUILD_NUMBER="$(git rev-list --count HEAD)"
fi
[[ "$DEBRIEF_BUILD_NUMBER" =~ ^[0-9]+([.][0-9]+)*$ ]] \
  || { printf 'build error: DEBRIEF_BUILD_NUMBER must contain digits and dots\n' >&2; exit 1; }
export DEBRIEF_BUILD_NUMBER

if command -v lsof >/dev/null 2>&1; then
  RUNNING_PIDS="$(lsof -t -a -c debrief 2>/dev/null || true)"
  if [[ -n "$RUNNING_PIDS" ]]; then
    printf 'build error: dist/debrief.app is running (pid: %s). Quit that app before rebuilding.\n' \
      "$(printf '%s' "$RUNNING_PIDS" | tr '\n' ' ')" >&2
    exit 1
  fi
fi

mkdir -p build
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/build/uv-cache}"
export PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$PWD/build/pyinstaller-cache}"

if [[ ! -x .venv/bin/python ]]; then
  uv venv --python 3.11 .venv
fi

if ! .venv/bin/python -c "import PySide6, litellm, loguru, pygments, PIL, pytest, PyInstaller" 2>/dev/null; then
  uv pip install -e . pytest pyinstaller
fi
.venv/bin/python -m pytest tests -q
.venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm --clean

DEBRIEF_DATA_DIR="$PWD/build/smoke-data" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE"

echo "Built: dist/debrief.app"

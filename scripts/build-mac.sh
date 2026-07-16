#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP_EXECUTABLE="$PWD/dist/debrief.app/Contents/MacOS/debrief"

DEBRIEF_BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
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
export LITELLM_LOCAL_MODEL_COST_MAP=True

if [[ ! -x .venv/bin/python ]]; then
  uv venv --python 3.11 .venv
fi

uv sync --frozen --group dev
.venv/bin/python -m pytest tests -q
.venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm --clean

DEBRIEF_DATA_DIR="$PWD/build/smoke-data" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE"

DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE" --product-flow-smoke

scripts/run-live-model-flow-smoke.sh "$APP_EXECUTABLE"

echo "Built: dist/debrief.app"

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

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
"$PWD/dist/debrief.app/Contents/MacOS/debrief"

echo "Built: dist/debrief.app"

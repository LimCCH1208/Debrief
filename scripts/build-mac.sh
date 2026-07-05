#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -x .venv/bin/python ]]; then
  uv venv --python /Users/a1-6/.local/bin/python3.11 .venv
fi

uv pip install -e . pytest pyinstaller
.venv/bin/python -m pytest tests -q
.venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm --clean

echo "Built: dist/debrief.app"

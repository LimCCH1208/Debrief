#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP_EXECUTABLE="$PWD/dist/debrief.app/Contents/MacOS/debrief"
CRASH_GATE_MARKER="$PWD/build/native-crash-gate.marker"
CRASH_GATE_REPORT="$PWD/build/native-crash-gate.json"
SMOKE_DATA_ROOT="$PWD/build/app-smoke-data"

DEBRIEF_BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
export DEBRIEF_BUILD_NUMBER

if [[ "$(uname -s)" == "Darwin" && -z "${DEBRIEF_CODESIGN_IDENTITY:-}" ]]; then
  export DEBRIEF_LOCAL_QA_SIGNING=1
fi

if command -v lsof >/dev/null 2>&1; then
  RUNNING_PIDS="$(
    while IFS= read -r pid; do
      [[ -n "$pid" ]] || continue
      PROCESS_COMMAND="$(ps -p "$pid" -o command= 2>/dev/null || true)"
      if [[ "$PROCESS_COMMAND" == "$APP_EXECUTABLE" \
        || "$PROCESS_COMMAND" == "$APP_EXECUTABLE "* ]]; then
        printf '%s\n' "$pid"
      fi
    done < <(lsof -t -a -c debrief 2>/dev/null || true)
  )"
  if [[ -n "$RUNNING_PIDS" ]]; then
    printf 'build error: dist/debrief.app is running (pid: %s). Quit that app before rebuilding.\n' \
      "$(printf '%s' "$RUNNING_PIDS" | tr '\n' ' ')" >&2
    exit 1
  fi
fi

mkdir -p build
rm -f "$CRASH_GATE_REPORT"
rm -rf "$SMOKE_DATA_ROOT"
printf 'build=%s\n' "$DEBRIEF_BUILD_NUMBER" > "$CRASH_GATE_MARKER"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/build/uv-cache}"
export PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$PWD/build/pyinstaller-cache}"
export LITELLM_LOCAL_MODEL_COST_MAP=True

if [[ ! -x .venv/bin/python ]]; then
  uv venv --python 3.11 .venv
fi

uv sync --frozen --group dev
.venv/bin/python -m pytest tests -q
.venv/bin/python -m PyInstaller installer/debrief.spec --noconfirm --clean

[[ -f "$PWD/dist/debrief.app/Contents/Frameworks/litellm/integrations/generic_api/generic_api_compatible_callbacks.json" ]] || {
  printf 'build error: frozen LiteLLM generic API callback catalog is missing\n' >&2
  exit 1
}

if [[ "${DEBRIEF_LOCAL_QA_SIGNING:-}" == "1" ]]; then
  codesign \
    --force \
    --sign - \
    --identifier ai.debrief.app \
    --requirements '=designated => identifier "ai.debrief.app"' \
    --entitlements installer/debrief-local-qa.entitlements \
    "$PWD/dist/debrief.app"
fi

DEBRIEF_DATA_DIR="$SMOKE_DATA_ROOT/launch" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_USE_KEYCHAIN=0 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE"

DEBRIEF_DATA_DIR="$SMOKE_DATA_ROOT/product-flow" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE" --product-flow-smoke

scripts/run-live-model-flow-smoke.sh "$APP_EXECUTABLE"

.venv/bin/python scripts/check-new-macos-crashes.py \
  --marker "$CRASH_GATE_MARKER" \
  --process debrief \
  --process debrief-exercise-worker \
  --expected-build "$DEBRIEF_BUILD_NUMBER" \
  --output "$CRASH_GATE_REPORT"

echo "Built: dist/debrief.app"

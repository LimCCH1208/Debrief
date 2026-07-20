#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP_EXECUTABLE="$PWD/dist/debrief.app/Contents/MacOS/debrief"
CRASH_GATE_MARKER="$PWD/build/native-crash-gate.marker"
CRASH_GATE_REPORT="$PWD/build/native-crash-gate.json"

DEBRIEF_BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"
export DEBRIEF_BUILD_NUMBER

ORIGINAL_KEYCHAINS=()
restore_keychain_search_list() {
  if [[ "${#ORIGINAL_KEYCHAINS[@]}" -gt 0 ]]; then
    security list-keychains -d user -s "${ORIGINAL_KEYCHAINS[@]}" >/dev/null
  fi
}

if [[ "$(uname -s)" == "Darwin" && -z "${DEBRIEF_CODESIGN_IDENTITY:-}" ]]; then
  LOCAL_SIGNING_KEYCHAIN="$(scripts/ensure-mac-local-signing-identity.sh)"
  while IFS= read -r line; do
    keychain="${line#*\"}"
    keychain="${keychain%\"*}"
    [[ -n "$keychain" ]] && ORIGINAL_KEYCHAINS+=("$keychain")
  done < <(security list-keychains -d user)
  security unlock-keychain \
    -p "$(cat "$PWD/build/local-signing/keychain-password")" \
    "$LOCAL_SIGNING_KEYCHAIN"
  security list-keychains -d user -s \
    "$LOCAL_SIGNING_KEYCHAIN" \
    "${ORIGINAL_KEYCHAINS[@]}" >/dev/null
  trap restore_keychain_search_list EXIT
  export DEBRIEF_CODESIGN_IDENTITY="debrief Local QA"
fi

if command -v lsof >/dev/null 2>&1; then
  RUNNING_PIDS="$(lsof -t -a -c debrief 2>/dev/null || true)"
  if [[ -n "$RUNNING_PIDS" ]]; then
    printf 'build error: dist/debrief.app is running (pid: %s). Quit that app before rebuilding.\n' \
      "$(printf '%s' "$RUNNING_PIDS" | tr '\n' ' ')" >&2
    exit 1
  fi
fi

mkdir -p build
rm -f "$CRASH_GATE_REPORT"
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

DEBRIEF_DATA_DIR="$PWD/build/smoke-data" \
DEBRIEF_REDUCE_MOTION=1 \
DEBRIEF_USE_KEYCHAIN=0 \
DEBRIEF_SMOKE_EXIT_MS=1200 \
QT_QPA_PLATFORM=offscreen \
"$APP_EXECUTABLE"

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

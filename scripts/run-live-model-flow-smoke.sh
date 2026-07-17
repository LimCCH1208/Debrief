#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

APP="${1:-}"
[[ -x "$APP" ]] || {
  printf 'live model flow smoke error: executable not found: %s\n' "$APP" >&2
  exit 1
}

TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/debrief-live-model.XXXXXX")"
READY_FILE="$TMP_ROOT/ready.json"
REQUEST_LOG="$TMP_ROOT/requests.jsonl"
RELAY_LOG="$TMP_ROOT/relay.log"
FAILURE_FILE="$TMP_ROOT/fail-next-chat.txt"
API_KEY="sk-debrief-local-qa"
RELAY_PID=""

cleanup() {
  if [[ -n "$RELAY_PID" ]] && kill -0 "$RELAY_PID" 2>/dev/null; then
    kill "$RELAY_PID" 2>/dev/null || true
    wait "$RELAY_PID" 2>/dev/null || true
  fi
  rm -rf "$TMP_ROOT"
}
trap cleanup EXIT

.venv/bin/python tools/qa_openai_relay.py \
  --port 0 \
  --api-key "$API_KEY" \
  --request-log "$REQUEST_LOG" \
  --ready-file "$READY_FILE" \
  --failure-control-file "$FAILURE_FILE" \
  >"$RELAY_LOG" 2>&1 &
RELAY_PID=$!

for _ in {1..100}; do
  [[ -s "$READY_FILE" ]] && break
  kill -0 "$RELAY_PID" 2>/dev/null || {
    cat "$RELAY_LOG" >&2
    exit 1
  }
  sleep 0.05
done
[[ -s "$READY_FILE" ]] || {
  printf 'live model flow smoke error: relay did not become ready\n' >&2
  cat "$RELAY_LOG" >&2
  exit 1
}

PORT="$(.venv/bin/python -c 'import json,sys; print(json.load(open(sys.argv[1]))["port"])' "$READY_FILE")"
DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-smoke

.venv/bin/python - "$REQUEST_LOG" <<'PY'
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()]
gets = [row for row in rows if row.get("method") == "GET" and row.get("path") == "/v1/models"]
posts = [row for row in rows if row.get("method") == "POST" and row.get("path") == "/v1/chat/completions"]
if not gets:
    raise SystemExit("live model flow smoke did not discover models")
if len(posts) < 12:
    raise SystemExit(f"live model flow smoke expected at least 12 streamed model calls, got {len(posts)}")
if any(row.get("model") != "debrief-qa-learning" for row in posts):
    raise SystemExit("live model flow smoke changed the selected model")
if any(row.get("stream") is not True or int(row.get("message_count") or 0) < 1 for row in posts):
    raise SystemExit("live model flow smoke did not exercise SSE messages")
if sum(row.get("status") == 503 for row in posts) != 6:
    raise SystemExit("live model flow smoke did not exhaust both visible retry paths")
successful_repairs = [
    row for row in posts
    if row.get("retry_request") and row.get("status") == 200
]
if not successful_repairs:
    raise SystemExit("live model flow smoke did not request an adaptive repair exercise")
if not any(row.get("runtime_evidence") for row in successful_repairs):
    raise SystemExit("adaptive repair request did not carry sandbox runtime evidence")
print("live model relay evidence passed")
PY

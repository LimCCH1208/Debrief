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
SCREENSHOT_DIR="$TMP_ROOT/screenshots"
JOURNEY_REPORT="$TMP_ROOT/journey.json"
DRAFT_REPORT="$TMP_ROOT/draft-resume.json"
DRAFT_DATA_DIR="$TMP_ROOT/draft-data"
AUDIT_DIR="${DEBRIEF_QA_AUDIT_DIR:-}"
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
DEBRIEF_QA_DRAFT_REPORT="$DRAFT_REPORT" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_DATA_DIR="$DRAFT_DATA_DIR" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
"$APP" --lesson-draft-save-smoke

DEBRIEF_QA_DRAFT_REPORT="$DRAFT_REPORT" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_DATA_DIR="$DRAFT_DATA_DIR" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
"$APP" --lesson-draft-resume-smoke

DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_QA_JOURNEY_REPORT="$JOURNEY_REPORT" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-smoke

[[ -s "$JOURNEY_REPORT" ]] || {
  printf 'live model flow smoke error: quest journey report was not written\n' >&2
  exit 1
}

DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_QA_JOURNEY_REPORT="$JOURNEY_REPORT" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-resume-smoke

DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_QA_JOURNEY_REPORT="$JOURNEY_REPORT" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-resume-smoke

DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_QA_JOURNEY_REPORT="$JOURNEY_REPORT" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-resume-smoke

DEBRIEF_QA_RELAY_BASE="http://127.0.0.1:$PORT/v1" \
DEBRIEF_QA_RELAY_KEY="$API_KEY" \
DEBRIEF_QA_FAILURE_FILE="$FAILURE_FILE" \
DEBRIEF_QA_SCREENSHOT_DIR="$SCREENSHOT_DIR" \
DEBRIEF_QA_JOURNEY_REPORT="$JOURNEY_REPORT" \
DEBRIEF_DATA_DIR="$TMP_ROOT/data" \
DEBRIEF_REDUCE_MOTION=1 \
QT_QPA_PLATFORM=offscreen \
LITELLM_LOCAL_MODEL_COST_MAP=True \
"$APP" --live-model-flow-resume-smoke

.venv/bin/python - "$REQUEST_LOG" "$JOURNEY_REPORT" "$SCREENSHOT_DIR" "$DRAFT_REPORT" <<'PY'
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
if sum(row.get("status") == 503 for row in posts) != 9:
    raise SystemExit("live model flow smoke did not exhaust the three HTTP retry paths")
if sum(row.get("status") == 429 for row in posts) != 3:
    raise SystemExit("live model flow smoke did not exhaust the rate-limit retry path")
if sum(
    row.get("status") == 0
    and row.get("failure_mode") == "timeout"
    for row in posts
) != 6:
    raise SystemExit("live model flow smoke did not exhaust both timeout retry paths")
if sum(
    row.get("failure_mode") == "timeout"
    and not row.get("retry_request")
    for row in posts
) != 3:
    raise SystemExit("live model flow smoke did not exhaust the grade-timeout retry path")
if sum(
    row.get("failure_mode") == "timeout"
    and row.get("retry_request")
    for row in posts
) != 3:
    raise SystemExit("live model flow smoke did not exhaust the repair-timeout retry path")
if sum(row.get("status") == 401 for row in posts) != 2:
    raise SystemExit("live model flow smoke did not verify both authentication recovery paths")
if sum(
    row.get("status") == 200
    and row.get("failure_mode") == "partial_stream"
    for row in posts
) != 1:
    raise SystemExit("live model flow smoke did not interrupt one partial course stream")
if sum(
    row.get("status") == 200
    and row.get("failure_mode") == "truncated_success"
    for row in posts
) != 1:
    raise SystemExit(
        "live model flow smoke did not repair one completed but truncated lesson response"
    )
successful_repairs = [
    row for row in posts
    if row.get("retry_request") and row.get("status") == 200
]
if not successful_repairs:
    raise SystemExit("live model flow smoke did not request an adaptive repair exercise")
if not any(row.get("runtime_evidence") for row in successful_repairs):
    raise SystemExit("adaptive repair request did not carry sandbox runtime evidence")
report = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
if any(
    row.get("synthetic_source_secret_present")
    or row.get("synthetic_history_secret_present")
    for row in posts
):
    raise SystemExit("live model flow sent an unredacted synthetic secret")
if (
    not report.get("real_project")
    and not any(row.get("synthetic_source_secret_redacted") for row in posts)
):
    raise SystemExit("live model flow did not redact synthetic project source")
if not any(row.get("synthetic_history_secret_redacted") for row in posts):
    raise SystemExit("live model flow did not redact synthetic Agent history")
draft_report = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8"))
if not all(
    draft_report.get(key)
    for key in (
        "writer_process_completed",
        "reader_process_completed",
        "draft_separate_process_restart_verified",
        "draft_teaching_gate_preserved",
    )
):
    raise SystemExit("unsubmitted draft did not survive a separate process restart")
if (
    draft_report.get("text_draft_restored") != draft_report.get("text_draft")
    or draft_report.get("choice_draft_restored") != draft_report.get("choice_draft")
):
    raise SystemExit("separate process restart changed the visible draft")
if report.get("settlement_stage_labels") != ["EVIDENCE", "MASTERY", "NEXT ROUTE"]:
    raise SystemExit("live model flow did not preserve a mastery receipt")
if not report.get("first_course_partial_stream_recovery_verified"):
    raise SystemExit("live model flow did not verify partial course stream recovery")
if not report.get("nested_course_evidence_return_verified"):
    raise SystemExit("live model flow dropped the active lesson across concept evidence")
if not report.get("existing_replay_course_return_verified"):
    raise SystemExit("live model flow dropped the course return for existing replay context")
if not report.get("first_lesson_truncated_json_recovery_verified"):
    raise SystemExit("live model flow did not verify truncated lesson JSON recovery")
if not report.get("transfer_verified") or not report.get("transfer_scenario"):
    raise SystemExit("live model flow did not persist verified transfer evidence")
if not report.get("same_process_restart_verified"):
    raise SystemExit("live model flow did not verify same-process window recovery")
if not report.get("restart_resume_entry_verified"):
    raise SystemExit("live model flow skipped the explicit restart resume entry")
if not report.get("model_key_recovery_verified"):
    raise SystemExit("live model flow did not restore a waiting grade through the real model picker")
if not all(
    report.get(key)
    for key in (
        "grade_rate_limit_recovery_verified",
        "grade_timeout_recovery_verified",
        "grade_authentication_recovery_verified",
        "retry_authentication_recovery_verified",
    )
):
    raise SystemExit("live model flow skipped a classified model recovery path")
if not report.get("first_course_generation_recovery_verified"):
    raise SystemExit("live model flow skipped first-course generation failure recovery")
if not report.get("mastery_schedule_restart_verified"):
    raise SystemExit("live model flow lost mastery or review schedule across restart")
if int(report.get("mastery_concept_count") or 0) < 1:
    raise SystemExit("live model flow did not persist concept mastery evidence")
if not report.get("repair_receipt_restart_verified"):
    raise SystemExit("live model flow lost the repair receipt across restart")
if not report.get("separate_process_restart_verified"):
    raise SystemExit("live model flow did not verify a separate-process restart")
if not report.get("next_quest_entered"):
    raise SystemExit("live model flow did not enter the unlocked next quest")
if not report.get("course_evidence_context_verified"):
    raise SystemExit("live model flow did not bind the visible course evidence to replay context")
if report.get("next_quest_checkpoint_roles") != ["understanding", "transfer"]:
    raise SystemExit("unlocked next quest did not preserve its checkpoint contract")
if report.get("prefetch_suppressed") != [] or not report.get("failed_prefetch_not_repeated"):
    raise SystemExit("repaired lesson prefetch did not persist across restart")
if not report.get("background_prefetch_status_scoped"):
    raise SystemExit("background lesson prefetch was not visibly scoped")
if not report.get("background_prefetch_status_settled"):
    raise SystemExit("background lesson prefetch status did not settle")
if (
    not report.get("full_course_completed")
    or int(report.get("completed_lesson_count") or 0) != 5
    or len(report.get("completed_lesson_ids") or []) != 5
):
    raise SystemExit("live model flow did not complete all five quests")
if (
    not report.get("course_complete_settlement_verified")
    or not report.get("course_complete_map_verified")
    or not report.get("course_complete_separate_restart_verified")
    or not report.get("course_complete_route_closed_verified")
):
    raise SystemExit("completed course did not survive a separate-process restart")
if (
    int(report.get("course_total_xp") or 0) < 150
    or int(report.get("course_mastery_concept_count") or 0) < 5
    or not report.get("course_review_schedule_verified")
):
    raise SystemExit("completed course lost XP, mastery, or review schedule evidence")
if (
    not report.get("spaced_review_completed")
    or not report.get("spaced_review_restart_verified")
):
    raise SystemExit("spaced review did not survive a separate-process restart")
if (
    not report.get("course_refresh_history_created")
    or not report.get("course_refresh_progress_preserved")
    or not report.get("course_refresh_history_restart_verified")
    or not report.get("course_refresh_history_detail_verified")
):
    raise SystemExit("retired learner work did not survive course regeneration")
screenshots = Path(sys.argv[3])
expected = {
    "00c-course-stream-recovered.png",
    "01-course-map.png",
    "01b-lesson-generation-recovery.png",
    "01b2-lesson-json-recovered.png",
    "01b2a-existing-replay-course-return.png",
    "01b3-nested-course-return.png",
    "01e-unsubmitted-draft-saved.png",
    "01f-draft-restored-after-process-restart.png",
    "02a-rate-limit-retry.png",
    "02b-timeout-retry.png",
    "02c-model-key-recovery.png",
    "02d-model-key-revalidated.png",
    "02e-repair-timeout-retry.png",
    "02f-repair-restored-after-process-restart.png",
    "02e-repair-model-revalidated.png",
    "03-repair-route.png",
    "04-settlement.png",
    "05a-restart-resume-entry.png",
    "07b0-day-summary-generating.png",
    "07b1-day-summary-generated.png",
    "07b2-day-summary-reopened.png",
    "08-process-restarted-course-map.png",
    "09-process-restarted-next-quest.png",
    "10-process-restarted-next-lesson.png",
    "11-part-complete-celebration.png",
    "12-lesson-02-settlement.png",
    "13-course-complete-celebration.png",
    "14-course-complete-settlement.png",
    "14a-complete-course-map.png",
    "15-process-restarted-complete-course.png",
    "16-spaced-review-due-map.png",
    "17-spaced-review-passed.png",
    "17a-spaced-review-complete-map.png",
    "18-process-restarted-reviewed-course.png",
    "19-course-refresh-history.png",
    "20-course-refresh-history-restarted.png",
    "21-course-refresh-history-detail.png",
}
missing = sorted(name for name in expected if not (screenshots / name).is_file())
if missing:
    raise SystemExit(f"live model flow missed screenshot evidence: {missing}")
print("live model relay evidence passed")
PY

if [[ -n "$AUDIT_DIR" ]]; then
  rm -rf "$AUDIT_DIR"
  mkdir -p "$AUDIT_DIR"
  cp "$JOURNEY_REPORT" "$AUDIT_DIR/journey.json"
  cp "$DRAFT_REPORT" "$AUDIT_DIR/draft-resume.json"
  cp "$REQUEST_LOG" "$AUDIT_DIR/requests.jsonl"
  cp "$RELAY_LOG" "$AUDIT_DIR/relay.log"
  cp -R "$SCREENSHOT_DIR" "$AUDIT_DIR/screenshots"
fi

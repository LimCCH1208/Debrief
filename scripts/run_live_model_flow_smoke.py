#!/usr/bin/env python3
"""Run the provider-neutral teaching journey against a frozen desktop bundle."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

try:
    from scripts.audit_real_project_flow import fingerprint_project
except ModuleNotFoundError:  # Direct `python scripts/...` execution.
    from audit_real_project_flow import fingerprint_project


ROOT = Path(__file__).resolve().parents[1]
_API_KEY = "sk-debrief-local-qa"
_EXPECTED_SCREENSHOTS = {
    "00-model-picker-ready.png",
    "00-official-provider-ready.png",
    "00a-agent-empty-state.png",
    "00b-agent-project-entry.png",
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
    "07b-replay-trail.png",
    "07b0-day-summary-generating.png",
    "07b1-day-summary-generated.png",
    "07b2-day-summary-reopened.png",
    "07c-agent-return.png",
    "07d-project-switch-course.png",
    "07e-original-project-restored.png",
    "08-process-restarted-course-map.png",
    "08a-in-progress-course-refreshed.png",
    "09-process-restarted-next-quest.png",
    "10-process-restarted-next-lesson.png",
    "10a-teaching-checkpoint-restored.png",
    "11-part-complete-celebration.png",
    "12-lesson-02-settlement.png",
    "12a-semantic-await-grade.png",
    "12b-checkpoint-clear-feedback.png",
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


def _validate_repair_runtime_evidence(
    successful_repairs: list[dict],
    *,
    runtime_expected: bool,
) -> None:
    has_runtime_evidence = any(
        row.get("runtime_evidence") for row in successful_repairs
    )
    if runtime_expected and not has_runtime_evidence:
        raise RuntimeError(
            "adaptive repair request did not carry sandbox runtime evidence"
        )
    if not runtime_expected and has_runtime_evidence:
        raise RuntimeError(
            "adaptive repair request carried false sandbox runtime evidence"
        )


def validate_evidence(
    request_log: Path,
    journey_report: Path,
    screenshot_dir: Path,
) -> None:
    if not request_log.is_file():
        raise RuntimeError("live model flow did not write a request log")
    rows = [
        json.loads(line)
        for line in request_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    gets = [
        row
        for row in rows
        if row.get("method") == "GET" and row.get("path") == "/v1/models"
    ]
    posts = [
        row
        for row in rows
        if row.get("method") == "POST"
        and row.get("path") == "/v1/chat/completions"
    ]
    native_posts = [
        row
        for row in rows
        if row.get("method") == "POST"
        and row.get("native_generation")
    ]
    if len(gets) < 2:
        raise RuntimeError(
            "live model flow did not discover models through both backend and visible picker"
        )
    if sum(
        row.get("status") == 503
        and row.get("failure_mode") == "catalog_transient"
        for row in gets
    ) != 2:
        raise RuntimeError(
            "live model flow did not recover from both injected model catalog failures"
        )
    official_catalogs = {
        str(row.get("catalog_provider") or ""): str(row.get("auth_scheme") or "")
        for row in gets
        if row.get("catalog_provider")
    }
    if official_catalogs != {
        "openai": "bearer",
        "anthropic": "x-api-key",
        "gemini": "x-goog-api-key",
        "deepseek": "bearer",
    }:
        raise RuntimeError(
            "live model flow did not verify every official provider catalog protocol"
        )
    native_routes = {
        str(row.get("catalog_provider") or ""): str(row.get("model") or "")
        for row in native_posts
    }
    if native_routes != {
        "anthropic": "claude-sonnet-4-5",
        "gemini": "gemini-2.5-flash",
    }:
        raise RuntimeError(
            "live model flow did not generate courses through both native protocols"
        )
    if len(posts) < 12:
        raise RuntimeError(
            f"live model flow expected at least 12 streamed model calls, got {len(posts)}"
        )
    if any(row.get("model") != "debrief-qa-learning" for row in posts):
        raise RuntimeError("live model flow changed the selected model")
    if any(int(row.get("max_tokens") or 0) > 2048 for row in posts):
        raise RuntimeError("live model flow exceeded the discovered model output limit")
    if not any(int(row.get("max_tokens") or 0) == 2048 for row in posts):
        raise RuntimeError("live model flow did not apply the discovered model output limit")
    if any(
        row.get("stream") is not True or int(row.get("message_count") or 0) < 1
        for row in posts
    ):
        raise RuntimeError("live model flow did not exercise SSE messages")
    if sum(row.get("status") == 503 for row in posts) != 9:
        raise RuntimeError("live model flow did not exhaust the three HTTP retry paths")
    if sum(row.get("status") == 429 for row in posts) != 3:
        raise RuntimeError("live model flow did not exhaust the rate-limit retry path")
    if sum(
        row.get("status") == 0
        and row.get("failure_mode") == "timeout"
        for row in posts
    ) != 6:
        raise RuntimeError("live model flow did not exhaust both timeout retry paths")
    if sum(
        row.get("failure_mode") == "timeout"
        and not row.get("retry_request")
        for row in posts
    ) != 3:
        raise RuntimeError("live model flow did not exhaust the grade-timeout retry path")
    if sum(
        row.get("failure_mode") == "timeout"
        and row.get("retry_request")
        for row in posts
    ) != 3:
        raise RuntimeError("live model flow did not exhaust the repair-timeout retry path")
    if sum(row.get("status") == 401 for row in posts) != 2:
        raise RuntimeError("live model flow did not verify both authentication recovery paths")
    if sum(
        row.get("status") == 200
        and row.get("failure_mode") == "partial_stream"
        for row in posts
    ) != 1:
        raise RuntimeError("live model flow did not interrupt one partial course stream")
    if sum(
        row.get("status") == 200
        and row.get("failure_mode") == "truncated_success"
        for row in posts
    ) != 1:
        raise RuntimeError(
            "live model flow did not repair one completed but truncated lesson response"
        )
    successful_repairs = [
        row
        for row in posts
        if row.get("retry_request") and row.get("status") == 200
    ]
    if not successful_repairs:
        raise RuntimeError("live model flow did not request an adaptive repair exercise")

    if not journey_report.is_file():
        raise RuntimeError("live model flow did not write a quest journey report")
    report = json.loads(journey_report.read_text(encoding="utf-8"))
    if any(
        row.get("synthetic_source_secret_present")
        or row.get("synthetic_history_secret_present")
        for row in posts
    ):
        raise RuntimeError("live model flow sent an unredacted synthetic secret")
    if not any(row.get("synthetic_history_secret_redacted") for row in posts):
        raise RuntimeError("live model flow did not redact synthetic Agent history")
    if (
        not report.get("real_project")
        and not any(row.get("synthetic_source_secret_redacted") for row in posts)
    ):
        raise RuntimeError("live model flow did not redact synthetic project source")
    _validate_repair_runtime_evidence(
        successful_repairs,
        runtime_expected=bool(report.get("project_runtime_expected")),
    )
    if not report.get("initial_model_picker_verified"):
        raise RuntimeError("live model flow skipped the initial visible model picker")
    if not report.get("official_protocol_matrix_verified"):
        raise RuntimeError(
            "live model flow skipped the official provider protocol matrix"
        )
    if not report.get("compatible_endpoint_identity_verified"):
        raise RuntimeError(
            "live model flow mislabeled a compatible endpoint as official"
        )
    if report.get("official_protocol_models") != {
        "openai": "openai/gpt-5-mini",
        "anthropic": "anthropic/claude-sonnet-4-5",
        "gemini": "gemini/gemini-2.5-flash",
        "deepseek": "deepseek/deepseek-chat",
    }:
        raise RuntimeError(
            "live model flow did not preserve official provider model routing"
        )
    if not report.get("mastery_schedule_restart_verified"):
        raise RuntimeError("live model flow lost mastery or review schedule across restart")
    if int(report.get("mastery_concept_count") or 0) < 1:
        raise RuntimeError("live model flow did not persist concept mastery evidence")
    if not report.get("repair_receipt_restart_verified"):
        raise RuntimeError("live model flow lost the repair receipt across restart")
    if not report.get("first_course_partial_stream_recovery_verified"):
        raise RuntimeError("live model flow skipped partial course stream recovery")
    if not report.get("nested_course_evidence_return_verified"):
        raise RuntimeError(
            "live model flow dropped the active lesson across concept evidence"
        )
    if not report.get("existing_replay_course_return_verified"):
        raise RuntimeError(
            "live model flow dropped the course return for existing replay context"
        )
    if report.get("first_course_outline_source") != "model":
        raise RuntimeError(
            "partial course stream recovery did not preserve the selected model route"
        )
    if not report.get("first_lesson_truncated_json_recovery_verified"):
        raise RuntimeError("live model flow skipped truncated lesson JSON recovery")
    if int(report.get("initial_model_catalog_count") or 0) < 1:
        raise RuntimeError("live model flow model picker did not render a live catalog")
    if (
        report.get("initial_model_provider") != "relay"
        or report.get("initial_model") != "openai/debrief-qa-learning"
    ):
        raise RuntimeError("live model flow picker did not preserve its selected route")
    if int(report.get("initial_model_max_output_tokens") or 0) != 2048:
        raise RuntimeError("live model flow picker did not preserve the model output limit")
    if not report.get("first_course_generation_recovery_verified"):
        raise RuntimeError(
            "live model flow skipped first-course generation failure recovery"
        )
    if not report.get("empty_agent_state_verified"):
        raise RuntimeError("live model flow skipped the installed Agent empty state")
    if (
        not report.get("agent_project_entry_verified")
        or not report.get("agent_project_imported")
        or report.get("agent_project_entry_agent") != "codex"
    ):
        raise RuntimeError("live model flow skipped the Agent project course entry")
    if (
        not report.get("agent_return_verified")
        or not report.get("project_switch_verified")
        or not report.get("project_switch_isolated")
        or not report.get("switched_project_first_lesson_verified")
        or not report.get("original_project_progress_restored")
        or report.get("switched_project_name") != "switch-lab"
    ):
        raise RuntimeError("live model flow skipped the Agent project switch round trip")
    if report.get("settlement_stage_labels") != [
        "EVIDENCE",
        "MASTERY",
        "NEXT ROUTE",
    ]:
        raise RuntimeError("live model flow did not preserve a mastery receipt")
    if not report.get("transfer_verified") or not report.get("transfer_scenario"):
        raise RuntimeError("live model flow did not persist verified transfer evidence")
    if not report.get("same_process_restart_verified"):
        raise RuntimeError("live model flow did not verify same-process window recovery")
    if not report.get("restart_resume_entry_verified"):
        raise RuntimeError("live model flow skipped the explicit restart resume entry")
    if not report.get("model_key_recovery_verified"):
        raise RuntimeError(
            "live model flow did not restore a waiting grade through the real model picker"
        )
    if not all(
        report.get(key)
        for key in (
            "grade_rate_limit_recovery_verified",
            "grade_timeout_recovery_verified",
            "grade_authentication_recovery_verified",
            "retry_authentication_recovery_verified",
        )
    ):
        raise RuntimeError("live model flow skipped a classified model recovery path")
    if not report.get("separate_process_restart_verified"):
        raise RuntimeError("live model flow did not verify a separate-process restart")
    if (
        not report.get("partial_course_refresh_verified")
        or not report.get("partial_course_refresh_evidence_preserved")
    ):
        raise RuntimeError(
            "live model flow did not continue from a refreshed in-progress course"
        )
    if not report.get("next_quest_entered"):
        raise RuntimeError("live model flow did not enter the unlocked next quest")
    if not report.get("teaching_checkpoint_restart_verified"):
        raise RuntimeError(
            "live model flow did not restore the persisted teaching checkpoint"
        )
    if not report.get("course_evidence_context_verified"):
        raise RuntimeError(
            "live model flow did not bind the visible course evidence to replay context"
        )
    if not report.get("replay_trail_verified"):
        raise RuntimeError("live model flow did not verify the persisted replay trail")
    if not all(
        report.get(key)
        for key in (
            "daily_summary_generated_verified",
            "daily_summary_early_close_reused_worker",
            "daily_summary_restart_open_verified",
            "daily_summary_worker_retired",
        )
    ):
        raise RuntimeError(
            "live model flow did not generate, persist, and reopen one day summary"
        )
    if sum(bool(row.get("daily_summary_request")) for row in posts) != 1:
        raise RuntimeError(
            "live model flow did not keep persisted day summary reopening model-free"
        )
    dialogue_count = int(report.get("replay_trail_dialogue_count") or 0)
    exercise_count = int(report.get("replay_trail_exercise_count") or 0)
    learning_count = int(report.get("replay_trail_learning_count") or 0)
    if dialogue_count != 2:
        raise RuntimeError(
            "live model flow replay trail did not retain one complete exchange"
        )
    if learning_count < 1:
        raise RuntimeError(
            "live model flow replay trail did not retain course learning evidence"
        )
    if int(report.get("replay_trail_messages") or 0) != (
        dialogue_count + exercise_count + learning_count
    ):
        raise RuntimeError(
            "live model flow replay trail evidence counts are inconsistent"
        )
    if report.get("next_quest_checkpoint_roles") != ["understanding", "transfer"]:
        raise RuntimeError("unlocked next quest did not preserve its checkpoint contract")
    if report.get("prefetch_suppressed") != [] or not report.get(
        "failed_prefetch_not_repeated"
    ):
        raise RuntimeError("repaired lesson prefetch did not persist across restart")
    if not report.get("background_prefetch_status_scoped"):
        raise RuntimeError("background lesson prefetch was not visibly scoped")
    if not report.get("background_prefetch_status_settled"):
        raise RuntimeError("background lesson prefetch status did not settle")
    if (
        not report.get("full_course_completed")
        or int(report.get("completed_lesson_count") or 0) != 5
        or len(report.get("completed_lesson_ids") or []) != 5
    ):
        raise RuntimeError("live model flow did not complete all five quests")
    if not report.get("semantic_await_grade_verified"):
        raise RuntimeError(
            "live model flow did not accept the semantic await explanation"
        )
    if (
        not report.get("course_complete_settlement_verified")
        or not report.get("course_complete_map_verified")
        or not report.get("course_complete_results_entry_verified")
        or not report.get("course_complete_separate_restart_verified")
        or not report.get("course_complete_route_closed_verified")
    ):
        raise RuntimeError(
            "live model flow did not preserve the completed course across restart"
        )
    if (
        int(report.get("course_total_xp") or 0) < 150
        or int(report.get("course_mastery_concept_count") or 0) < 5
        or not report.get("course_review_schedule_verified")
    ):
        raise RuntimeError(
            "completed course lost XP, mastery, or review schedule evidence"
        )
    if (
        not report.get("spaced_review_completed")
        or not report.get("spaced_review_restart_verified")
        or not report.get("spaced_review_lesson_id")
        or not report.get("spaced_review_concept")
        or int(report.get("spaced_review_mastery_after") or 0)
        != min(3, int(report.get("spaced_review_mastery_before") or 0) + 1)
        or not report.get("spaced_review_next_due_at")
    ):
        raise RuntimeError(
            "live model flow did not complete and restart one due spaced review"
        )
    if (
        not report.get("course_refresh_history_created")
        or not str(report.get("course_refresh_history_key") or "").startswith(
            "unmapped:"
        )
        or not report.get("course_refresh_progress_preserved")
        or not report.get("course_refresh_history_restart_verified")
        or not report.get("course_refresh_history_detail_verified")
    ):
        raise RuntimeError(
            "live model flow did not preserve retired learner work across refresh"
        )
    missing = sorted(
        name for name in _EXPECTED_SCREENSHOTS if not (screenshot_dir / name).is_file()
    )
    if missing:
        raise RuntimeError(f"live model flow missed screenshot evidence: {missing}")


def validate_draft_resume(report_path: Path, screenshot_dir: Path) -> None:
    if not report_path.is_file():
        raise RuntimeError("lesson draft flow did not write its restart report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not all(
        report.get(key)
        for key in (
            "writer_process_completed",
            "reader_process_completed",
            "draft_separate_process_restart_verified",
            "draft_teaching_gate_preserved",
            "practice_draft_separate_process_restart_verified",
        )
    ):
        raise RuntimeError(
            "lesson draft did not survive a separate frozen-process restart"
        )
    if (
        report.get("text_draft_restored") != report.get("text_draft")
        or report.get("choice_draft_restored") != report.get("choice_draft")
        or report.get("practice_draft_restored") != report.get("practice_draft")
    ):
        raise RuntimeError("lesson draft restart changed the visible answers")
    if not (
        screenshot_dir / "01f-draft-restored-after-process-restart.png"
    ).is_file():
        raise RuntimeError("lesson draft restart did not capture UI evidence")
    if not (
        screenshot_dir / "01g-practice-draft-restored-after-process-restart.png"
    ).is_file():
        raise RuntimeError(
            "practice draft restart did not capture UI evidence"
        )


def validate_real_project_backend(
    report_path: Path,
    project_dir: Path,
    source_before: dict,
) -> dict:
    if not report_path.is_file():
        raise RuntimeError("real-project model flow did not write a backend report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not report.get("passed") or not report.get("real_project"):
        raise RuntimeError("real-project model flow did not complete its backend journey")
    if Path(str(report.get("project_path") or "")).resolve() != project_dir:
        raise RuntimeError("real-project model flow audited a different project")
    lesson_count = int(report.get("lesson_count") or 0)
    if lesson_count < 5:
        raise RuntimeError("real-project model flow generated fewer than five lessons")
    if int(report.get("evidence_lesson_count") or 0) != lesson_count:
        raise RuntimeError("real-project model flow left a lesson without source evidence")
    if int(report.get("evidence_reference_count") or 0) < lesson_count:
        raise RuntimeError("real-project model flow produced too few source references")
    if int(report.get("first_lesson_detail_reference_count") or 0) < 1:
        raise RuntimeError("real-project model lesson lost its source reference")
    if report.get("database_integrity") != "ok":
        raise RuntimeError("real-project model database failed integrity validation")
    if not report.get("restart_preserved_course") or not report.get(
        "restart_preserved_progress"
    ):
        raise RuntimeError("real-project model flow lost course progress after restart")
    source_after = fingerprint_project(project_dir)
    if source_after != source_before:
        raise RuntimeError("real-project model flow modified replayable project files")
    report.update({
        "source_fingerprint": source_before["sha256"],
        "source_unchanged": True,
    })
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def validate_real_project_ui(report_path: Path, project_dir: Path) -> dict:
    if not report_path.is_file():
        raise RuntimeError("real-project UI flow did not write a journey report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not report.get("real_project"):
        raise RuntimeError("real-project UI flow silently used a synthetic project")
    if Path(str(report.get("project_path") or "")).resolve() != project_dir:
        raise RuntimeError("real-project UI flow opened a different project")
    if not report.get("initial_model_picker_verified"):
        raise RuntimeError("real-project UI flow skipped the initial model picker")
    if int(report.get("initial_model_catalog_count") or 0) < 1:
        raise RuntimeError("real-project UI flow did not render a live model catalog")
    if (
        report.get("initial_model_provider") != "relay"
        or report.get("initial_model") != "openai/debrief-qa-learning"
    ):
        raise RuntimeError("real-project UI flow changed the model selected in the picker")
    if int(report.get("initial_model_max_output_tokens") or 0) != 2048:
        raise RuntimeError("real-project UI flow lost the selected model output limit")
    if not report.get("empty_agent_state_verified"):
        raise RuntimeError("real-project UI flow skipped the Agent empty state")
    if (
        not report.get("agent_project_entry_verified")
        or not report.get("agent_project_imported")
        or report.get("agent_project_entry_agent") != "codex"
        or report.get("agent_project_entry_name") != project_dir.name
    ):
        raise RuntimeError("real-project UI flow skipped its Agent project entry")
    if (
        not report.get("agent_return_verified")
        or not report.get("project_switch_verified")
        or not report.get("project_switch_isolated")
        or not report.get("switched_project_first_lesson_verified")
        or not report.get("original_project_progress_restored")
        or report.get("switched_project_name") != "switch-lab"
    ):
        raise RuntimeError("real-project UI flow skipped its project switch round trip")
    lesson_count = int(report.get("lesson_count") or 0)
    if lesson_count < 5:
        raise RuntimeError("real-project UI flow rendered fewer than five lessons")
    if int(report.get("evidence_lesson_count") or 0) != lesson_count:
        raise RuntimeError("real-project UI flow rendered a lesson without source evidence")
    if int(report.get("evidence_reference_count") or 0) < lesson_count:
        raise RuntimeError("real-project UI flow rendered too few source references")
    if int(report.get("first_lesson_detail_reference_count") or 0) < 1:
        raise RuntimeError("real-project UI lesson lost its source reference")
    runtime_attempt_count = int(report.get("project_runtime_attempt_count") or 0)
    runtime_lesson_ids = report.get("project_runtime_lesson_ids")
    if report.get("project_runtime_expected"):
        if (
            not report.get("project_runtime_attempts_verified")
            or runtime_attempt_count < 1
            or not isinstance(runtime_lesson_ids, list)
            or len(runtime_lesson_ids) != runtime_attempt_count
            or not all(str(lesson_id or "").strip() for lesson_id in runtime_lesson_ids)
        ):
            raise RuntimeError(
                "real-project UI flow did not retain project-and-lesson-owned runtime receipts"
            )
    elif (
        not report.get("project_runtime_not_applicable_verified")
        or runtime_attempt_count != 0
        or runtime_lesson_ids != []
    ):
        raise RuntimeError(
            "real-project UI flow did not prove that local runtime was inapplicable"
        )
    replay_file = str(report.get("replay_file") or "").strip()
    replay_line = int(report.get("replay_line") or 0)
    replay_source = (project_dir / replay_file).resolve()
    try:
        replay_source.relative_to(project_dir)
    except ValueError as error:
        raise RuntimeError("real-project UI replay escaped the project") from error
    if not replay_source.is_file():
        raise RuntimeError("real-project UI replay source is missing")
    line_count = len(
        replay_source.read_text(encoding="utf-8", errors="replace").splitlines()
    )
    if replay_line < 1 or replay_line > line_count:
        raise RuntimeError("real-project UI replay line is out of range")
    return report


def _wait_for_relay(process: subprocess.Popen[str], ready_file: Path, relay_log: Path) -> int:
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        if ready_file.is_file() and ready_file.stat().st_size:
            payload = json.loads(ready_file.read_text(encoding="utf-8"))
            return int(payload["port"])
        if process.poll() is not None:
            details = relay_log.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"QA relay exited before readiness\n{details}")
        time.sleep(0.05)
    raise RuntimeError("QA relay did not become ready within 10 seconds")


def _run_app(executable: Path, mode: str, env: dict[str, str]) -> None:
    result = subprocess.run(
        [str(executable), mode],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=300,
        check=False,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout)
        raise RuntimeError(f"{mode} failed with exit code {result.returncode}")


def run_live_model_flow_smoke(
    executable: Path,
    audit_dir: Path | None = None,
    project_dir: Path | None = None,
    *,
    use_native_credential_store: bool = False,
) -> None:
    executable = executable.resolve()
    if not executable.is_file():
        raise RuntimeError(f"frozen debrief executable is missing: {executable}")
    if os.name != "nt" and not os.access(executable, os.X_OK):
        raise RuntimeError(f"frozen debrief executable is not executable: {executable}")
    if use_native_credential_store and sys.platform != "darwin":
        raise RuntimeError("native GUI credential-store smoke requires macOS")

    with tempfile.TemporaryDirectory(prefix="debrief-live-model-") as temporary:
        temp_root = Path(temporary)
        ready_file = temp_root / "ready.json"
        request_log = temp_root / "requests.jsonl"
        relay_log = temp_root / "relay.log"
        failure_file = temp_root / "fail-next-chat.txt"
        screenshot_dir = temp_root / "screenshots"
        journey_report = temp_root / "journey.json"
        backend_report = temp_root / "backend-journey.json"
        draft_report = temp_root / "draft-resume.json"
        draft_data_dir = temp_root / "draft-data"
        data_dir = temp_root / "data"
        real_project = project_dir.expanduser().resolve() if project_dir is not None else None
        if real_project is not None and not real_project.is_dir():
            raise RuntimeError(f"real-project model smoke path is missing: {real_project}")
        source_before = fingerprint_project(real_project) if real_project is not None else None
        keychain_service = (
            f"com.debrief.qa.gui-flow.{os.getpid()}.{time.time_ns()}"
        )
        keychain_account = "model-picker"

        relay_command = [
            sys.executable,
            str(ROOT / "tools" / "qa_openai_relay.py"),
            "--port",
            "0",
            "--api-key",
            _API_KEY,
            "--request-log",
            str(request_log),
            "--ready-file",
            str(ready_file),
            "--failure-control-file",
            str(failure_file),
            "--catalog-failures",
            "2",
        ]
        with relay_log.open("w", encoding="utf-8") as relay_output:
            relay = subprocess.Popen(
                relay_command,
                cwd=ROOT,
                text=True,
                stdout=relay_output,
                stderr=subprocess.STDOUT,
            )
            try:
                port = _wait_for_relay(relay, ready_file, relay_log)
                env = dict(os.environ)
                env.update({
                    "DEBRIEF_QA_RELAY_BASE": f"http://127.0.0.1:{port}/v1",
                    "DEBRIEF_QA_RELAY_KEY": _API_KEY,
                    "DEBRIEF_QA_FAILURE_FILE": str(failure_file),
                    "DEBRIEF_QA_SCREENSHOT_DIR": str(screenshot_dir),
                    "DEBRIEF_QA_JOURNEY_REPORT": str(journey_report),
                    "DEBRIEF_QA_BACKEND_REPORT": str(backend_report),
                    "DEBRIEF_DATA_DIR": str(data_dir),
                    "DEBRIEF_LLM_TOTAL_TIMEOUT": "0.6",
                    "DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT": "0.6",
                    "DEBRIEF_LLM_IDLE_TIMEOUT": "0.6",
                    "DEBRIEF_LLM_RETRY_BASE_SECONDS": "0",
                    "DEBRIEF_REDUCE_MOTION": "1",
                    "DEBRIEF_USE_KEYCHAIN": (
                        "1" if use_native_credential_store else "0"
                    ),
                    "QT_QPA_PLATFORM": "offscreen",
                    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                    "HOME": (
                        str(Path.home())
                        if use_native_credential_store
                        else str(temp_root)
                    ),
                    "USERPROFILE": str(temp_root),
                    "APPDATA": str(temp_root / "AppData" / "Roaming"),
                    "LOCALAPPDATA": str(temp_root / "AppData" / "Local"),
                    "XDG_CONFIG_HOME": str(temp_root / ".config"),
                    "XDG_DATA_HOME": str(temp_root / ".local" / "share"),
                })
                if use_native_credential_store:
                    env.update({
                        "DEBRIEF_QA_USE_NATIVE_CREDENTIAL_STORE": "1",
                        "DEBRIEF_KEYCHAIN_SERVICE": keychain_service,
                        "DEBRIEF_KEYCHAIN_ACCOUNT": keychain_account,
                    })
                if real_project is not None:
                    env["DEBRIEF_QA_PROJECT_PATH"] = str(real_project)
                draft_env = dict(env)
                draft_env.update({
                    "DEBRIEF_DATA_DIR": str(draft_data_dir),
                    "DEBRIEF_QA_DRAFT_REPORT": str(draft_report),
                })
                _run_app(executable, "--lesson-draft-save-smoke", draft_env)
                _run_app(executable, "--lesson-draft-resume-smoke", draft_env)
                _run_app(executable, "--live-model-flow-smoke", env)
                _run_app(executable, "--live-model-flow-resume-smoke", env)
                _run_app(executable, "--live-model-flow-resume-smoke", env)
                _run_app(executable, "--live-model-flow-resume-smoke", env)
                _run_app(executable, "--live-model-flow-resume-smoke", env)
                validate_evidence(request_log, journey_report, screenshot_dir)
                validate_draft_resume(draft_report, screenshot_dir)
                journey = json.loads(journey_report.read_text(encoding="utf-8"))
                if use_native_credential_store and not (
                    journey.get("native_credential_store_requested")
                    and journey.get("native_credential_store_restart_verified")
                    and journey.get(
                        "native_credential_store_separate_process_verified"
                    )
                ):
                    raise RuntimeError(
                        "visible model picker credential did not survive both GUI restarts"
                    )
                if real_project is not None and source_before is not None:
                    validate_real_project_ui(journey_report, real_project)
                    validate_real_project_backend(
                        backend_report,
                        real_project,
                        source_before,
                    )
                if audit_dir is not None:
                    audit_dir = audit_dir.resolve()
                    if audit_dir.exists():
                        shutil.rmtree(audit_dir)
                    audit_dir.mkdir(parents=True)
                    for source, name in (
                        (journey_report, "journey.json"),
                        (backend_report, "backend-journey.json"),
                        (draft_report, "draft-resume.json"),
                        (request_log, "requests.jsonl"),
                    ):
                        if source.is_file():
                            shutil.copy2(source, audit_dir / name)
                    if screenshot_dir.is_dir():
                        shutil.copytree(screenshot_dir, audit_dir / "screenshots")
            finally:
                if relay.poll() is None:
                    relay.terminate()
                    try:
                        relay.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        relay.kill()
                        relay.wait(timeout=5)
                if use_native_credential_store:
                    cleanup_env = dict(os.environ)
                    cleanup_env.update({
                        "DEBRIEF_KEYCHAIN_SERVICE": keychain_service,
                        "DEBRIEF_KEYCHAIN_ACCOUNT": keychain_account,
                    })
                    cleanup = subprocess.run(
                        [str(executable), "--credential-store-smoke", "delete"],
                        cwd=ROOT,
                        env=cleanup_env,
                        text=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        timeout=30,
                        check=False,
                    )
                    if cleanup.returncode != 0:
                        raise RuntimeError(
                            "native GUI credential-store smoke could not clean its QA slot\n"
                            f"{cleanup.stdout}"
                        )

    print(f"cross-platform live model flow passed: {executable}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--project", type=Path)
    parser.add_argument("--native-credential-store", action="store_true")
    args = parser.parse_args(argv)
    audit_dir = args.audit_dir
    if audit_dir is None:
        configured = os.environ.get("DEBRIEF_QA_AUDIT_DIR", "").strip()
        audit_dir = Path(configured) if configured else None
    run_live_model_flow_smoke(
        args.executable,
        audit_dir,
        args.project,
        use_native_credential_store=args.native_credential_store,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

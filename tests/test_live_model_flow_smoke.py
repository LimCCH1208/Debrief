from __future__ import annotations

import json
from pathlib import Path
import threading
from http.server import ThreadingHTTPServer

import pytest

from debrief.core.live_model_flow_smoke import (
    _exercise_live_model_flow,
    _exercise_live_model_ui_quest,
    _qa_relay_base,
    run_packaged_lesson_draft_resume_smoke,
    run_packaged_lesson_draft_save_smoke,
    run_packaged_live_model_resume_smoke,
)
from debrief.engine.exercise_sandbox import exercise_runtime_support
from tools.qa_openai_relay import QAOpenAIHandler, _RequestLog, _response_for_payload


def test_qa_relay_returns_a_complete_anchor_replay() -> None:
    response = _response_for_payload({
        "messages": [{
            "role": "system",
            "content": "用户刚点击「复盘第 7 行」按钮. 这是「先看一眼锚点」阶段",
        }],
    })

    assert "💡" in response
    assert "🎯 你在第 7 行用了 async def" in response
    assert "💭" in response


def test_qa_relay_keeps_compound_async_function_symbol() -> None:
    response = _response_for_payload({
        "messages": [{
            "role": "system",
            "content": (
                "用户刚点击「复盘第 2 行」按钮. 这是「先看一眼锚点」阶段\n"
                "- 选中行内容: `async def build_route():`"
            ),
        }],
    })

    assert "🎯 你在第 2 行用了 async def build_route" in response


def test_qa_relay_prefers_await_over_assignment_target() -> None:
    response = _response_for_payload({
        "messages": [{
            "role": "system",
            "content": (
                "用户刚点击「复盘第 3 行」按钮. 这是「先看一眼锚点」阶段\n"
                "- 选中行内容: `trace = await agent.read_history(project)`"
            ),
        }],
    })

    assert "🎯 你在第 3 行用了 await" in response


def test_live_model_smoke_rejects_non_loopback_relays() -> None:
    with pytest.raises(RuntimeError, match="loopback"):
        _qa_relay_base("https://relay.example.com/v1")
    with pytest.raises(RuntimeError, match="end with /v1"):
        _qa_relay_base("http://127.0.0.1:18791/api")


def test_lesson_draft_survives_cache_reload_and_ui_rebuild(
    monkeypatch,
    tmp_path,
) -> None:
    data_dir = tmp_path / "draft-data"
    report = tmp_path / "draft-resume.json"
    screenshots = tmp_path / "screenshots"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    monkeypatch.setenv("DEBRIEF_QA_DRAFT_REPORT", str(report))
    monkeypatch.setenv("DEBRIEF_QA_SCREENSHOT_DIR", str(screenshots))
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    assert run_packaged_lesson_draft_save_smoke() == 0
    assert run_packaged_lesson_draft_resume_smoke() == 0

    evidence = json.loads(report.read_text(encoding="utf-8"))
    assert evidence["writer_process_completed"] is True
    assert evidence["reader_process_completed"] is True
    assert evidence["draft_separate_process_restart_verified"] is True
    assert evidence["draft_teaching_gate_preserved"] is True
    assert evidence["practice_draft_separate_process_restart_verified"] is True
    assert evidence["text_draft_restored"] == evidence["text_draft"]
    assert evidence["choice_draft_restored"] == evidence["choice_draft"]
    assert evidence["practice_draft_restored"] == evidence["practice_draft"]
    assert (
        screenshots / "01f-draft-restored-after-process-restart.png"
    ).is_file()
    assert (
        screenshots / "01g-practice-draft-restored-after-process-restart.png"
    ).is_file()


@pytest.mark.parametrize(
    "project_language",
    ["fixture", "python", "javascript", "typescript"],
)
def test_live_model_smoke_uses_real_discovery_sse_course_and_grading(
    monkeypatch,
    tmp_path,
    project_language,
) -> None:
    use_real_project = project_language != "fixture"
    request_log = tmp_path / "requests.jsonl"
    failure_file = tmp_path / "fail-next-chat.txt"
    api_key = "sk-live-model-test"
    server = ThreadingHTTPServer(("127.0.0.1", 0), QAOpenAIHandler)
    server.expected_key = api_key
    server.request_log = _RequestLog(request_log)
    server.failure_lock = threading.Lock()
    server.failure_control_file = failure_file
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    thread.start()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_QA_FAILURE_FILE", str(failure_file))
    monkeypatch.setenv("DEBRIEF_QA_RELAY_KEY", api_key)
    monkeypatch.setenv("DEBRIEF_LLM_TOTAL_TIMEOUT", "0.6")
    monkeypatch.setenv("DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", "0.6")
    monkeypatch.setenv("DEBRIEF_LLM_IDLE_TIMEOUT", "0.6")
    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    journey_report = tmp_path / "journey.json"
    backend_report = tmp_path / "backend-journey.json"
    real_project = tmp_path / "real-project"
    real_project.mkdir()
    replay_file = {
        "javascript": "main.js",
        "typescript": "main.ts",
    }.get(project_language, "app.py")
    replay_source = (
        (
            "const status: string = 'ready';\n"
            if project_language == "typescript"
            else "const status = 'ready';\n"
        )
        +
        "async function main() {\n"
        "  const trace = await readHistory();\n"
        "  return trace;\n"
        "}\n"
        "main();\n"
        if project_language in {"javascript", "typescript"}
        else (
            "status = 'ready'\n"
            "async def build_route(agent, project):\n"
            "    trace = await agent.read_history(project)\n"
            "    return trace\n"
            "def main():\n"
            "    return build_route\n"
        )
    )
    (real_project / replay_file).write_text(replay_source, encoding="utf-8")
    monkeypatch.setenv("DEBRIEF_QA_JOURNEY_REPORT", str(journey_report))
    monkeypatch.setenv("DEBRIEF_QA_BACKEND_REPORT", str(backend_report))
    if use_real_project:
        monkeypatch.setenv("DEBRIEF_QA_PROJECT_PATH", str(real_project))
    else:
        monkeypatch.delenv("DEBRIEF_QA_PROJECT_PATH", raising=False)
    try:
        import asyncio

        asyncio.run(
            _exercise_live_model_flow(
                f"http://127.0.0.1:{server.server_address[1]}/v1",
                api_key,
            )
        )
        _exercise_live_model_ui_quest(
            f"http://127.0.0.1:{server.server_address[1]}/v1",
            api_key,
        )
        assert run_packaged_live_model_resume_smoke() == 0
        assert run_packaged_live_model_resume_smoke() == 0
        assert run_packaged_live_model_resume_smoke() == 0
        assert run_packaged_live_model_resume_smoke() == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    rows = [json.loads(line) for line in request_log.read_text(encoding="utf-8").splitlines()]
    assert {"method": "GET", "path": "/v1/models"} in rows
    assert sum(
        row == {"method": "GET", "path": "/v1/models"}
        for row in rows
    ) >= 2
    official_catalogs = {
        row["catalog_provider"]: row["auth_scheme"]
        for row in rows
        if row.get("catalog_provider") and row.get("auth_scheme")
    }
    assert official_catalogs == {
        "openai": "bearer",
        "anthropic": "x-api-key",
        "gemini": "x-goog-api-key",
        "deepseek": "bearer",
    }
    posts = [
        row
        for row in rows
        if row["method"] == "POST"
        and row.get("path") == "/v1/chat/completions"
    ]
    native_posts = [
        row
        for row in rows
        if row["method"] == "POST"
        and row.get("native_generation")
    ]
    assert {
        row["catalog_provider"]: row["model"]
        for row in native_posts
    } == {
        "anthropic": "claude-sonnet-4-5",
        "gemini": "gemini-2.5-flash",
    }
    assert len(posts) >= 12
    assert {row["model"] for row in posts} == {"debrief-qa-learning"}
    assert all(row["stream"] is True and row["message_count"] >= 1 for row in posts)
    assert sum(row.get("status") == 503 for row in posts) == 9
    assert sum(row.get("status") == 429 for row in posts) == 3
    assert sum(
        row.get("status") == 0
        and row.get("failure_mode") == "timeout"
        for row in posts
    ) == 6
    assert sum(
        row.get("failure_mode") == "timeout"
        and not row.get("retry_request")
        for row in posts
    ) == 3
    assert sum(
        row.get("failure_mode") == "timeout"
        and row.get("retry_request")
        for row in posts
    ) == 3
    assert sum(row.get("status") == 401 for row in posts) == 2
    assert sum(
        row.get("status") == 200
        and row.get("failure_mode") == "partial_stream"
        for row in posts
    ) == 1
    assert sum(
        row.get("status") == 200
        and row.get("failure_mode") == "truncated_success"
        for row in posts
    ) == 1
    assert sum(
        row.get("status") == 200
        and row.get("failure_mode") == "delay_success"
        and row.get("daily_summary_request")
        for row in posts
    ) == 1
    assert sum(bool(row.get("daily_summary_request")) for row in posts) == 1
    assert any(row.get("status") == 200 for row in posts)
    assert not any(
        row.get("synthetic_source_secret_present")
        or row.get("synthetic_history_secret_present")
        for row in posts
    )
    if not use_real_project:
        assert any(row.get("synthetic_source_secret_redacted") for row in posts)
    assert any(row.get("synthetic_history_secret_redacted") for row in posts)
    repair_posts = [
        row for row in posts
        if row.get("retry_request") and row.get("status") == 200
    ]
    assert repair_posts
    runtime_expected = (
        project_language not in {"javascript", "typescript"}
        or exercise_runtime_support(
            "TypeScript" if project_language == "typescript" else "JavaScript"
        ).available
    )
    assert any(row.get("runtime_evidence") for row in repair_posts) is runtime_expected
    journey = json.loads(journey_report.read_text(encoding="utf-8"))
    backend = json.loads(backend_report.read_text(encoding="utf-8"))
    assert backend["native_generation_routes"] == {
        "anthropic": "anthropic/claude-sonnet-4-5",
        "gemini": "gemini/gemini-2.5-flash",
    }
    assert backend["real_project"] is use_real_project
    if use_real_project:
        assert backend["project_path"] == str(real_project)
        assert backend["lesson_count"] == backend["evidence_lesson_count"]
        assert backend["evidence_reference_count"] >= backend["lesson_count"]
    assert backend["first_lesson_detail_reference_count"] >= 1
    assert backend["database_integrity"] == "ok"
    assert backend["restart_preserved_course"] is True
    assert backend["restart_preserved_progress"] is True
    assert journey["settlement_stage_labels"] == [
        "EVIDENCE",
        "MASTERY",
        "NEXT ROUTE",
    ]
    assert journey["transfer_verified"] is True
    assert journey["mastery_schedule_restart_verified"] is True
    assert journey["mastery_concept_count"] >= 1
    assert journey["repair_receipt_restart_verified"] is True
    assert journey["restart_resume_entry_verified"] is True
    assert journey["restart_resume_direct_lesson_verified"] is True
    assert journey["same_process_restart_verified"] is True
    assert journey["model_key_recovery_verified"] is True
    assert journey["unsubmitted_draft_persisted_verified"] is True
    assert journey["grade_rate_limit_recovery_verified"] is True
    assert journey["grade_timeout_recovery_verified"] is True
    assert journey["grade_authentication_recovery_verified"] is True
    assert journey["retry_timeout_recovery_verified"] is True
    assert journey["retry_timeout_process_restart_verified"] is True
    assert journey["retry_authentication_recovery_verified"] is True
    assert journey["separate_process_restart_verified"] is True
    assert journey["partial_course_refresh_verified"] is True
    assert journey["partial_course_refresh_evidence_preserved"] is True
    assert journey["next_quest_entered"] is True
    assert journey["teaching_dock_verified"] is True
    assert journey["teaching_checkpoint_restart_verified"] is True
    assert journey["full_course_completed"] is True
    assert journey["completed_lesson_count"] == 5
    assert len(journey["completed_lesson_ids"]) == 5
    assert journey["semantic_await_grade_verified"] is True
    assert journey["course_complete_settlement_verified"] is True
    assert journey["course_complete_map_verified"] is True
    assert journey["course_complete_results_entry_verified"] is True
    assert journey["course_complete_separate_restart_verified"] is True
    assert journey["course_complete_route_closed_verified"] is True
    assert journey["course_total_xp"] >= 150
    assert journey["course_mastery_concept_count"] >= 5
    assert journey["course_review_schedule_verified"] is True
    assert journey["spaced_review_completed"] is True
    assert journey["spaced_review_restart_verified"] is True
    assert journey["spaced_review_lesson_id"]
    assert journey["spaced_review_concept"]
    assert journey["spaced_review_mastery_after"] == min(
        3,
        journey["spaced_review_mastery_before"] + 1,
    )
    assert journey["spaced_review_next_due_at"]
    assert journey["course_refresh_history_created"] is True
    assert journey["course_refresh_history_key"].startswith("unmapped:")
    assert journey["course_refresh_progress_preserved"] is True
    assert journey["course_refresh_history_restart_verified"] is True
    assert journey["course_refresh_history_detail_verified"] is True
    assert journey["course_evidence_context_verified"] is True
    assert journey["next_quest_checkpoint_roles"] == ["understanding", "transfer"]
    assert journey["replay_trail_verified"] is True
    assert journey["replay_trail_day"]
    assert journey["replay_trail_dialogue_count"] == 2
    assert journey["replay_trail_learning_count"] >= 1
    assert journey["replay_trail_messages"] == sum(
        (
            journey["replay_trail_dialogue_count"],
            journey["replay_trail_exercise_count"],
            journey["replay_trail_learning_count"],
        )
    )
    assert journey["daily_summary_generated_verified"] is True
    assert journey["daily_summary_early_close_reused_worker"] is True
    assert journey["daily_summary_restart_open_verified"] is True
    assert journey["daily_summary_worker_retired"] is True
    assert journey["prefetch_suppressed"] == []
    assert journey["failed_prefetch_not_repeated"] is True
    assert journey["initial_model_picker_verified"] is True
    assert journey["official_protocol_matrix_verified"] is True
    assert journey["compatible_endpoint_identity_verified"] is True
    assert journey["official_protocol_models"] == {
        "openai": "openai/gpt-5-mini",
        "anthropic": "anthropic/claude-sonnet-4-5",
        "gemini": "gemini/gemini-2.5-flash",
        "deepseek": "deepseek/deepseek-chat",
    }
    assert journey["initial_model_catalog_count"] >= 1
    assert journey["initial_model_provider"] == "relay"
    assert journey["initial_model"] == "openai/debrief-qa-learning"
    assert journey["first_course_generation_recovery_verified"] is True
    assert journey["first_course_partial_stream_recovery_verified"] is True
    assert journey["first_course_outline_source"] == "model"
    assert journey["first_lesson_truncated_json_recovery_verified"] is True
    assert journey["knowledge_evidence_return_to_course_verified"] is True
    assert journey["existing_replay_course_return_verified"] is True
    assert journey["nested_course_evidence_return_verified"] is True
    assert journey["knowledge_evidence_return_to_project_memory_verified"] is True
    assert journey["knowledge_evidence_return_to_replay_timeline_verified"] is True
    assert journey["native_credential_store_requested"] is False
    assert journey["native_credential_store_restart_verified"] is False
    assert journey["native_credential_store_separate_process_verified"] is False
    assert journey["empty_agent_state_verified"] is True
    assert journey["agent_project_entry_verified"] is True
    assert journey["agent_project_entry_agent"] == "codex"
    assert journey["agent_project_imported"] is True
    assert journey["agent_return_verified"] is True
    assert journey["project_switch_verified"] is True
    assert journey["switched_project_name"] == "switch-lab"
    assert journey["project_switch_isolated"] is True
    assert journey["switched_project_first_lesson_verified"] is True
    assert journey["original_project_progress_restored"] is True
    assert journey["real_project"] is use_real_project
    if use_real_project:
        assert journey["project_path"] == str(real_project)
        assert journey["lesson_count"] == journey["evidence_lesson_count"]
        assert journey["evidence_reference_count"] >= journey["lesson_count"]
    else:
        assert Path(journey["project_path"]).name == "async-lab"
    assert journey["first_lesson_detail_reference_count"] >= 1
    assert journey["replay_file"] == replay_file
    assert journey["replay_line"] >= 1
    assert journey["project_runtime_expected"] is runtime_expected
    assert journey["project_runtime_attempts_verified"] is runtime_expected
    assert journey["project_runtime_not_applicable_verified"] is not runtime_expected
    assert backend["runtime_expected"] is runtime_expected
    assert backend["runtime_not_applicable_verified"] is not runtime_expected

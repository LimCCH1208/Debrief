"""Frozen-app acceptance for the real provider-neutral teaching pipeline."""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
from datetime import datetime
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from shiboken6 import isValid

from .llm_router import LLMConfig, LLMRouter
from .model_catalog import (
    ModelCatalog,
    routing_model_name,
    runtime_api_base,
    validate_api_base,
)
from .outbound_privacy import CURRENT_REMOTE_DATA_CONSENT_VERSION, remote_data_scope


_QA_MODEL_ID = "debrief-qa-learning"
_QA_NATIVE_GENERATION_ROUTES = (
    (
        "anthropic",
        "sk-debrief-anthropic-qa",
        "anthropic/claude-sonnet-4-5",
    ),
    (
        "gemini",
        "sk-debrief-gemini-qa",
        "gemini/gemini-2.5-flash",
    ),
)
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_SYNTHETIC_SOURCE_SECRET = "-".join(
    ("sk", "proj", "debriefsyntheticsource1234567890")
)
_SYNTHETIC_HISTORY_SECRET = "_".join(
    ("ghp", "debriefsynthetichistory1234567890abcdef")
)


def _qa_relay_base(value: str) -> str:
    base = validate_api_base(value)
    parsed = urlparse(base)
    if (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS:
        raise RuntimeError("live model flow smoke only accepts a loopback relay")
    if parsed.path.rstrip("/") != "/v1":
        raise RuntimeError("live model flow smoke relay must end with /v1")
    return base


def _arm_qa_relay_failures(
    api_base: str,
    *,
    count: int,
    prompt_contains: str = "",
    mode: str = "http",
    status_code: int = 503,
    delay_seconds: float = 0.0,
) -> None:
    """Arm the loopback QA relay through its isolated local control file."""
    _qa_relay_base(api_base)
    control_value = os.environ.get("DEBRIEF_QA_FAILURE_FILE", "").strip()
    if not control_value:
        raise RuntimeError("DEBRIEF_QA_FAILURE_FILE is required for outage acceptance")
    control = Path(control_value).expanduser()
    control.parent.mkdir(parents=True, exist_ok=True)
    if prompt_contains or mode != "http" or status_code != 503 or delay_seconds:
        control.write_text(
            json.dumps(
                {
                    "remaining": count,
                    "prompt_contains": prompt_contains,
                    "mode": mode,
                    "status_code": status_code,
                    "delay_seconds": delay_seconds,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return
    control.write_text(str(count), encoding="ascii")


def _qa_uses_native_credential_store() -> bool:
    return os.environ.get(
        "DEBRIEF_QA_USE_NATIVE_CREDENTIAL_STORE", ""
    ).strip() == "1"


def _qa_config_manager(path: Path):
    from debrief.data.config_store import ConfigManager

    if _qa_uses_native_credential_store():
        return ConfigManager(path)
    return ConfigManager(path, secret_store=None)


async def _exercise_native_generation_protocols(
    api_base: str,
) -> dict[str, str]:
    """Prove native provider streams can produce structured course output."""
    _qa_relay_base(api_base)
    verified: dict[str, str] = {}
    for provider_id, api_key, model in _QA_NATIVE_GENERATION_ROUTES:
        router = LLMRouter(
            LLMConfig(
                model=model,
                api_key=api_key,
                provider=provider_id,
                api_base=runtime_api_base(provider_id, api_base),
                data_endpoint=api_base,
                remote_data_consent_version=(
                    CURRENT_REMOTE_DATA_CONSENT_VERSION
                ),
                remote_data_consent_scope=remote_data_scope(
                    provider_id,
                    api_base,
                ),
                max_tokens=4096,
                model_max_output_tokens=4096,
                temperature=0.0,
            )
        )
        content = ""
        async for chunk in router.ask_with_messages(
            [{
                "role": "user",
                "content": (
                    "你是 debrief 复盘路线规划器。"
                    "请返回包含 lessons 的课程地图 JSON。"
                ),
            }],
            json_mode=True,
        ):
            content += chunk
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"{provider_id} 原生协议没有返回课程 JSON"
            ) from exc
        lessons = payload.get("lessons")
        if not isinstance(lessons, list) or len(lessons) != 5:
            raise RuntimeError(
                f"{provider_id} 原生协议没有生成完整课程地图"
            )
        verified[provider_id] = model
    return verified


async def _exercise_live_model_flow(api_base: str, api_key: str) -> None:
    from debrief.data.db import DB
    from debrief.engine import concept_extractor, learning_progress, project_scanner
    from debrief.engine.curriculum_planner import (
        generate_lesson_detail,
        generate_retry_exercise,
        generate_skeleton,
        grade_exercise,
        reconcile_generated_curriculum_evidence,
        lesson_detail_quality_issues,
        load_curriculum,
        record_runtime_evidence,
        save_curriculum,
    )
    from debrief.engine.exercise_sandbox import run_exercise_code
    from debrief.engine.gameful_learning import (
        checkpoint_progress,
        checkpoint_runtime_required,
        current_quest_brief,
        micro_goal_for,
    )

    native_generation_routes = await _exercise_native_generation_protocols(
        api_base,
    )
    discovered = ModelCatalog().discover(
        "relay",
        api_base,
        api_key,
        consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        consent_scope=remote_data_scope("relay", api_base),
        timeout=5.0,
    )
    option = next(
        (candidate for candidate in discovered.models if candidate.model_id == _QA_MODEL_ID),
        None,
    )
    if option is None:
        raise RuntimeError("QA relay model discovery did not return the expected model")

    progress_events: list[dict] = []

    def uses_local_runtime(exercise) -> bool:
        return checkpoint_runtime_required(exercise)

    consent_scope = remote_data_scope(discovered.provider_id, api_base)
    router = LLMRouter(
        LLMConfig(
            model=option.routing_model,
            api_key=api_key,
            api_base=runtime_api_base(discovered.provider_id, api_base),
            data_endpoint=api_base,
            remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
            remote_data_consent_scope=consent_scope,
            max_tokens=16000,
            model_max_output_tokens=option.max_output_tokens,
            temperature=0.0,
        )
    )

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    if not data_root_value:
        raise RuntimeError("DEBRIEF_DATA_DIR is required for isolated live model smoke")
    data_root = Path(data_root_value).expanduser()
    configured_project = os.environ.get("DEBRIEF_QA_PROJECT_PATH", "").strip()
    project_context = (
        nullcontext(Path(configured_project).expanduser().resolve())
        if configured_project
        else tempfile.TemporaryDirectory(prefix="debrief-live-model-")
    )
    backend_report: dict[str, object] = {}

    with project_context as project_dir:
        project = Path(project_dir).resolve()
        if configured_project:
            if not project.is_dir():
                raise RuntimeError(f"real-project model smoke path is missing: {project}")
            project_files = project_scanner.list_code_files(project)
            extracted = concept_extractor.extract_all(project_files, project)
            concepts = concept_extractor.select_learning_concepts(extracted)
            if not project_files or not concepts:
                raise RuntimeError("real-project model smoke found no replayable code evidence")
        else:
            (project / "app.py").write_text(
                "async def build_route(agent, project):  "
                f"# api_key={_SYNTHETIC_SOURCE_SECRET}\n"
                "    trace = await agent.read_history(project)\n"
                "    return trace\n",
                encoding="utf-8",
            )
            project_files = [project / "app.py"]
            concepts = [
                {"name": "entry_point", "file": "app.py", "line": 1, "kind": "structure"},
                {"name": "async", "file": "app.py", "line": 1, "kind": "syntax"},
                {"name": "await", "file": "app.py", "line": 2, "kind": "syntax"},
            ]
        db_path = data_root / "temp" / "debrief.db"
        db = DB(db_path)
        if configured_project:
            project_id, _added, _history_items = db.import_project_snapshot(
                str(project), project.name, concepts, {},
            )
        else:
            project_id = db.upsert_project(str(project), project.name)
            db.add_concepts(project_id, concepts)
        try:
            curriculum = await generate_skeleton(
                router,
                project_id=project_id,
                project_path=str(project),
                concepts=concepts,
                progress=progress_events.append,
            )
        except BaseException:
            db.close()
            raise
        if curriculum is None or len(curriculum.skeleton) < 5:
            db.close()
            raise RuntimeError("live model flow did not generate a complete course map")
        reconcile_generated_curriculum_evidence(curriculum, concepts)
        evidence_specs = [spec for spec in curriculum.skeleton if spec.user_code_refs]
        if configured_project and len(evidence_specs) != len(curriculum.skeleton):
            db.close()
            raise RuntimeError("real-project model course left a lesson without code evidence")

        evidence_reference_count = 0
        for spec in curriculum.skeleton:
            for reference in spec.user_code_refs:
                source = project / reference.file
                if not project_scanner.is_safe_project_file(project, source):
                    db.close()
                    raise RuntimeError(
                        f"real-project model course produced unsafe evidence: {reference.file}"
                    )
                line_count = len(
                    source.read_text(encoding="utf-8", errors="replace").splitlines()
                )
                if not reference.lines or any(
                    int(line) < 1 or int(line) > line_count for line in reference.lines
                ):
                    db.close()
                    raise RuntimeError(
                        f"real-project model course produced invalid evidence lines: {reference.file}"
                    )
                evidence_reference_count += 1

        first = curriculum.skeleton[0]
        detail = await generate_lesson_detail(
            router,
            curriculum,
            first.id,
            progress=progress_events.append,
        )
        if detail is None or len(detail.exercises) < 2:
            db.close()
            raise RuntimeError("live model flow did not generate a complete first lesson")
        issues = lesson_detail_quality_issues(detail, first)
        if issues:
            db.close()
            raise RuntimeError(f"live model lesson failed quality gate: {'; '.join(issues)}")
        if configured_project and not detail.user_code_refs:
            db.close()
            raise RuntimeError("real-project model lesson lost its bound code evidence")

        first_grade, first_feedback = await grade_exercise(
            router,
            detail.exercises[0],
            detail.exercises[0].expected_output,
            progress=progress_events.append,
        )
        if first_grade != "correct" or not first_feedback.strip():
            db.close()
            raise RuntimeError("live model flow did not clear the first checkpoint")
        detail.exercises[0].user_answer = detail.exercises[0].expected_output
        detail.exercises[0].grade = first_grade
        detail.exercises[0].feedback = first_feedback
        if uses_local_runtime(detail.exercises[0]):
            first_runtime = run_exercise_code(
                detail.exercises[0].code,
                timeout=5.0,
                language=detail.exercises[0].language,
            )
            record_runtime_evidence(
                detail.exercises[0],
                stdout=first_runtime.stdout,
                stderr=first_runtime.stderr,
                exit_code=first_runtime.exit_code,
                elapsed_ms=first_runtime.elapsed_ms,
            )
            if detail.exercises[0].runtime_status != "passed":
                db.close()
                raise RuntimeError("live model flow did not validate the first checkpoint")

        missed = detail.exercises[1]
        wrong_answer = "__debrief_deliberately_wrong_answer__"
        wrong_grade, wrong_feedback = await grade_exercise(
            router,
            missed,
            wrong_answer,
            progress=progress_events.append,
        )
        if wrong_grade != "wrong" or not wrong_feedback.strip():
            db.close()
            raise RuntimeError("live model flow did not return a usable exercise grade")
        missed.user_answer = wrong_answer
        missed.grade = wrong_grade
        missed.feedback = wrong_feedback
        runtime_expected = uses_local_runtime(missed)
        if runtime_expected:
            runtime = run_exercise_code(
                missed.code,
                timeout=5.0,
                language=missed.language,
            )
            record_runtime_evidence(
                missed,
                stdout=runtime.stdout,
                stderr=runtime.stderr,
                exit_code=runtime.exit_code,
                elapsed_ms=runtime.elapsed_ms,
            )
            if missed.runtime_status != "passed" or missed.runtime_stdout != missed.expected_output:
                db.close()
                raise RuntimeError("live model flow did not capture the checkpoint's real stdout")
        elif missed.runtime_status:
            db.close()
            raise RuntimeError(
                "checkpoint without a supported runtime claimed a local receipt"
            )

        repair = await generate_retry_exercise(
            router,
            curriculum,
            first.id,
            missed,
            wrong_answer,
            wrong_feedback,
            progress=progress_events.append,
            retry_level=1,
        )
        if repair is None or repair.type != missed.type or repair.code == missed.code:
            db.close()
            raise RuntimeError("live model flow did not generate a distinct same-type repair")
        repair.repair_for = 1
        repair.checkpoint_role = "repair"
        detail.exercises.append(repair)

        repair_grade, repair_feedback = await grade_exercise(
            router,
            repair,
            repair.expected_output.casefold(),
            progress=progress_events.append,
        )
        if repair_grade != "correct" or not repair_feedback.strip():
            db.close()
            raise RuntimeError("live model flow did not clear the generated repair")
        repair.user_answer = repair.expected_output.casefold()
        repair.grade = repair_grade
        repair.feedback = repair_feedback
        if uses_local_runtime(repair):
            repair_runtime = run_exercise_code(
                repair.code,
                timeout=5.0,
                language=repair.language,
            )
            record_runtime_evidence(
                repair,
                stdout=repair_runtime.stdout,
                stderr=repair_runtime.stderr,
                exit_code=repair_runtime.exit_code,
                elapsed_ms=repair_runtime.elapsed_ms,
            )
            if repair.runtime_status != "passed":
                db.close()
                raise RuntimeError("live model flow did not validate the repair checkpoint")
        elif repair.runtime_status:
            db.close()
            raise RuntimeError(
                "repair without a supported runtime claimed a local receipt"
            )
        post_repair_issues = lesson_detail_quality_issues(detail, first)
        if post_repair_issues:
            db.close()
            raise RuntimeError(
                "runtime repair corrupted lesson topology: "
                + "; ".join(post_repair_issues)
            )
        if not checkpoint_progress(detail.exercises).complete:
            db.close()
            raise RuntimeError("live model flow did not resolve every required checkpoint")

        for index, spec in enumerate(curriculum.skeleton):
            state = "available" if index == 0 else "locked-risk"
            goal = micro_goal_for(state)
            db.upsert_learning_node_state(
                project_id=project_id,
                lesson_id=spec.id,
                part=spec.part,
                state=goal.state,
                micro_goal=goal.label,
            )
        learning_progress.record_grade(
            db, project_id=project_id, lesson_key=f"{first.id}#0", grade="correct",
        )
        learning_progress.record_grade(
            db, project_id=project_id, lesson_key=f"{first.id}#1", grade="wrong",
        )
        repaired_award = learning_progress.record_grade(
            db, project_id=project_id, lesson_key=f"{first.id}#2", grade="correct",
        )
        if not repaired_award.repaired:
            db.close()
            raise RuntimeError("live model flow did not award evidence-backed repair progress")

        first.status = "completed"
        curriculum.skeleton[1].status = "current"
        first_goal = micro_goal_for("archived")
        next_goal = micro_goal_for("available")
        db.upsert_learning_node_state(
            project_id=project_id,
            lesson_id=first.id,
            part=first.part,
            state=first_goal.state,
            checkpoint_index=3,
            micro_goal=first_goal.label,
        )
        db.upsert_learning_node_state(
            project_id=project_id,
            lesson_id=curriculum.skeleton[1].id,
            part=curriculum.skeleton[1].part,
            state=next_goal.state,
            micro_goal=next_goal.label,
        )
        db.upsert_learning_quest_run(
            project_id=project_id,
            lesson_id=first.id,
            beat="lesson_complete",
            checkpoint_index=3,
            correct_chain=1,
            best_chain=1,
            mistakes=1,
        )
        learning_progress.record_lesson_completed(
            db, project_id=project_id, lesson_id=first.id,
        )
        save_curriculum(curriculum)
        backend_report = {
            "schema_version": 1,
            "native_generation_routes": native_generation_routes,
            "project_name": project.name,
            "project_path": str(project),
            "real_project": bool(configured_project),
            "project_file_count": len(project_files),
            "concept_count": len(concepts),
            "lesson_count": len(curriculum.skeleton),
            "evidence_lesson_count": len(evidence_specs),
            "evidence_reference_count": evidence_reference_count,
            "first_lesson_detail_reference_count": len(detail.user_code_refs),
            "runtime_expected": runtime_expected,
            "runtime_verified": (
                missed.runtime_status == "passed" if runtime_expected else False
            ),
            "runtime_not_applicable_verified": (
                not runtime_expected and not missed.runtime_status
            ),
            "database_integrity": db._conn.execute("PRAGMA integrity_check").fetchone()[0],
        }
        db.close()

        reopened = DB(db_path)
        try:
            restored = load_curriculum(project_id)
            states = {
                str(row.get("lesson_id") or ""): row
                for row in reopened.list_learning_node_states(project_id)
            }
            run = reopened.get_learning_quest_run(project_id, first.id) or {}
            route = current_quest_brief(
                restored.skeleton if restored is not None else [],
                states,
            )
            restored_exercises = (
                restored.details.get(first.id).exercises
                if restored is not None and restored.details.get(first.id) is not None
                else []
            )
            if restored is None or restored.skeleton[0].status != "completed":
                raise RuntimeError("completed quest did not survive curriculum restart")
            if len(restored_exercises) < 3 or restored_exercises[2].grade != "correct":
                raise RuntimeError("repair checkpoint did not survive curriculum restart")
            if states.get(first.id, {}).get("state") != "archived":
                raise RuntimeError("completed quest did not remain archived after restart")
            if states.get(restored.skeleton[1].id, {}).get("state") != "available":
                raise RuntimeError("next quest did not remain unlocked after restart")
            if any(
                states.get(spec.id, {}).get("state") != "locked-risk"
                for spec in restored.skeleton[2:]
            ):
                raise RuntimeError("later quests unlocked out of order")
            if route is None or route.lesson_id != restored.skeleton[1].id:
                raise RuntimeError("restart did not recommend the single next quest")
            if run.get("beat") != "lesson_complete" or int(run.get("mistakes") or 0) != 1:
                raise RuntimeError("quest run did not preserve repair and settlement state")
            if int(reopened.get_learning_progress().get("total_xp") or 0) <= 0:
                raise RuntimeError("quest completion did not preserve learning progress")
            if not reopened.get_daily_quest_progress().get("done"):
                raise RuntimeError("quest completion did not close the daily goal")
            backend_report["restart_preserved_course"] = True
            backend_report["restart_preserved_progress"] = True
        finally:
            reopened.close()

    tasks = {str(event.get("task") or "") for event in progress_events}
    missing = {"skeleton", "lesson_detail", "grade", "retry"} - tasks
    if missing:
        raise RuntimeError(f"live model flow missed backend progress tasks: {sorted(missing)}")
    if not any(event.get("model") == option.routing_model for event in progress_events):
        raise RuntimeError("live model flow progress did not expose the active model")
    backend_report["progress_tasks"] = sorted(tasks)
    backend_report["passed"] = True
    report_value = os.environ.get("DEBRIEF_QA_BACKEND_REPORT", "").strip()
    if report_value:
        report_path = Path(report_value).expanduser()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(backend_report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def _exercise_live_model_ui_quest(api_base: str, api_key: str) -> None:
    """Complete one wrong-answer repair through the production Qt/controller path."""
    import time
    from unittest.mock import patch

    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QTimer, Qt
    from PySide6.QtGui import QFont, QMouseEvent
    from PySide6.QtWidgets import QApplication, QToolButton

    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo, AgentProject
    from debrief.engine import concept_extractor, curriculum_planner, project_scanner
    from debrief.engine.gameful_learning import (
        checkpoint_progress,
        current_quest_brief,
        transfer_checkpoint_evidence,
    )
    from debrief.ui.main_window import MainWindow
    from debrief.ui.calendar_panel import DaySummaryDialog
    from debrief.ui.model_picker_dialog import ModelPickerDialog
    from debrief.ui.onboarding_overlay import OnboardingOverlay, has_seen

    expected_routing_model = routing_model_name("relay", api_base, _QA_MODEL_ID)

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    if not data_root_value:
        raise RuntimeError("DEBRIEF_DATA_DIR is required for isolated UI quest smoke")
    data_root = Path(data_root_value).expanduser()
    ui_data_root = data_root / "ui-flow"
    screenshot_root_value = os.environ.get("DEBRIEF_QA_SCREENSHOT_DIR", "").strip()
    screenshot_root = Path(screenshot_root_value).expanduser() if screenshot_root_value else None
    if screenshot_root is not None:
        screenshot_root.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))

    def schedule_for(owner, delay_ms: int, callback) -> None:
        timer = QTimer(owner)
        timer.setSingleShot(True)
        timer.timeout.connect(callback)
        timer.timeout.connect(timer.deleteLater)
        timer.start(delay_ms)

    def wait_until(predicate, message: str, *, timeout_seconds: float = 30.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            if predicate():
                return
            time.sleep(0.01)
        raise RuntimeError(message)

    def capture(widget, name: str) -> None:
        if screenshot_root is None:
            return
        frame_deadline = time.monotonic() + 0.032
        while time.monotonic() < frame_deadline:
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.004)
        widget.window().repaint()
        app.processEvents()
        if not widget.grab().save(str(screenshot_root / name)):
            raise RuntimeError(f"failed to capture UI quest evidence: {name}")

    def visible_in_viewport(widget, viewport) -> bool:
        top = widget.mapTo(viewport, QPoint(0, 0)).y()
        return top < viewport.height() and top + widget.height() > 0

    def fully_visible_in_viewport(widget, viewport) -> bool:
        top = widget.mapTo(viewport, QPoint(0, 0)).y()
        return top >= 0 and top + widget.height() <= viewport.height()

    def mouse_click(widget) -> None:
        local_pos = QPointF(widget.rect().center())
        global_pos = QPointF(widget.mapToGlobal(widget.rect().center()))
        for event_type, buttons in (
            (QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
            (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton),
        ):
            QApplication.sendEvent(
                widget,
                QMouseEvent(
                    event_type,
                    local_pos,
                    global_pos,
                    Qt.MouseButton.LeftButton,
                    buttons,
                    Qt.KeyboardModifier.NoModifier,
                ),
            )
        app.processEvents()

    def visible_project_gate(agent_view, project_path: Path | str):
        expected_path = str(Path(project_path).resolve())
        return next(
            (
                button
                for button in agent_view.findChildren(QToolButton)
                if str(button.property("debriefProjectPath") or "") == expected_path
                and button.isVisible()
            ),
            None,
        )

    def require_generate_course_action(button, project_path: Path | str) -> None:
        label = str(button.text() or "").strip()
        accessible_name = str(button.accessibleName() or "").strip()
        title = accessible_name.partition(":")[2].strip()
        if (
            label != "生成课程"
            or not accessible_name.startswith("生成课程:")
            or not title
        ):
            raise RuntimeError(
                "fresh Agent project did not expose the generate-course action: "
                f"path={Path(project_path).name!r} label={label!r} "
                f"accessible_name={accessible_name!r}"
            )

    def submit(widget, answer: str) -> None:
        if widget._mcq_buttons:
            choice = answer.strip().upper()
            index = ord(choice[0]) - ord("A") if choice else -1
            if not (0 <= index < len(widget._mcq_buttons)):
                raise RuntimeError(f"invalid UI smoke MCQ answer: {answer}")
            widget._mcq_buttons[index].setChecked(True)
        else:
            if widget._answer_input is None:
                raise RuntimeError("UI smoke exercise has no answer control")
            widget._answer_input.setText(answer)
        widget._submit_btn.click()
        app.processEvents()

    with patch.dict(
        os.environ,
        {
            "APPDATA": str(ui_data_root / "appdata"),
            "DEBRIEF_DATA_DIR": str(ui_data_root),
            "DEBRIEF_LLM_TOTAL_TIMEOUT": "0.6",
            "DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT": "0.6",
            "DEBRIEF_LLM_IDLE_TIMEOUT": "0.6",
            "DEBRIEF_LLM_RETRY_BASE_SECONDS": "0",
        },
    ):
        configured_project = os.environ.get("DEBRIEF_QA_PROJECT_PATH", "").strip()
        if configured_project:
            project = Path(configured_project).expanduser().resolve()
            if not project.is_dir():
                raise RuntimeError(f"real-project UI smoke path is missing: {project}")
            project_files = project_scanner.list_code_files(project)
            concepts = []
            for project_file in project_files:
                concepts = concept_extractor.extract_from_file(project_file, project)
                if concepts:
                    break
            if not project_files or not concepts:
                raise RuntimeError("real-project UI smoke found no replayable code evidence")
        else:
            project = ui_data_root / "fixture-project" / "async-lab"
            project.mkdir(parents=True, exist_ok=True)
            (project / "app.py").write_text(
                "async def build_route(agent, project):  "
                f"# api_key={_SYNTHETIC_SOURCE_SECRET}\n"
                "    trace = await agent.read_history(project)\n"
                "    return trace\n",
                encoding="utf-8",
            )
            project_files = [project / "app.py"]
            concepts = [
                {"name": "entry_point", "file": "app.py", "line": 1, "kind": "structure"},
                {"name": "async", "file": "app.py", "line": 1, "kind": "syntax"},
                {"name": "await", "file": "app.py", "line": 2, "kind": "syntax"},
            ]
        switch_project = ui_data_root / "fixture-project" / "switch-lab"
        switch_project.mkdir(parents=True, exist_ok=True)
        (switch_project / "main.py").write_text(
            "def main():\n"
            "    message = 'switched project'\n"
            "    return message\n",
            encoding="utf-8",
        )
        config = _qa_config_manager(ui_data_root / "config.json")
        config.update({
            "provider": "auto",
            "model": "",
            "api_key": "",
            "api_base": "",
            "remote_data_consent_version": 0,
            "remote_data_consent_scope": "",
            "max_tokens": 16000,
            "temperature": 0.0,
        })
        db = DB(ui_data_root / "temp" / "debrief.db")

        original_refresh = MainWindow._refresh_agents
        MainWindow._refresh_agents = lambda self: None
        window = None
        try:
            window = MainWindow(config, db)
        except BaseException:
            db.close()
            raise
        finally:
            MainWindow._refresh_agents = original_refresh
        try:
            window.resize(1280, 820)
            window.show()

            picker_state: dict[str, object] = {
                "opened": False,
                "ready": False,
                "model_count": 0,
                "official_protocol_models": {},
                "compatible_endpoint_identity_verified": False,
                "error": "",
            }
            official_protocol_matrix = (
                ("openai", "sk-debrief-openai-qa", "gpt-5-mini", "openai/gpt-5-mini"),
                (
                    "anthropic",
                    "sk-debrief-anthropic-qa",
                    "claude-sonnet-4-5",
                    "anthropic/claude-sonnet-4-5",
                ),
                (
                    "gemini",
                    "sk-debrief-gemini-qa",
                    "gemini-2.5-flash",
                    "gemini/gemini-2.5-flash",
                ),
                (
                    "deepseek",
                    "sk-debrief-deepseek-qa",
                    "deepseek-chat",
                    "deepseek/deepseek-chat",
                ),
            )

            def finish_initial_model_picker(picker: ModelPickerDialog) -> None:
                if not isValid(picker) or not picker.isVisible():
                    return
                if picker._tasks or not picker._scan.isEnabled():
                    schedule_for(
                        picker,
                        10,
                        lambda: finish_initial_model_picker(picker),
                    )
                    return
                if not picker._model_list.count():
                    picker_state["error"] = (
                        picker._status.text() or "模型目录没有返回可用模型"
                    )
                    picker.reject()
                    return
                match = next(
                    (
                        index
                        for index in range(picker._model_list.count())
                        if picker._model_list.item(index).data(
                            Qt.ItemDataRole.UserRole
                        ) == _QA_MODEL_ID
                    ),
                    -1,
                )
                if match < 0:
                    picker_state["error"] = "模型目录没有返回指定 QA 模型"
                    picker.reject()
                    return
                picker._model_list.setCurrentRow(match)
                picker._privacy_consent.setChecked(True)
                app.processEvents()
                if not picker._use.isEnabled():
                    picker_state["error"] = picker._use.accessibleDescription()
                    picker.reject()
                    return
                picker_state["ready"] = True
                picker_state["model_count"] = picker._model_list.count()
                capture(picker, "00-model-picker-ready.png")
                picker._use.click()

            def configure_relay(picker: ModelPickerDialog) -> None:
                if not isValid(picker) or not picker.isVisible():
                    return
                relay_index = picker._provider.findData("relay")
                if relay_index < 0:
                    picker_state["error"] = "模型选择页缺少自定义中转站入口"
                    picker.reject()
                    return
                picker._provider.setCurrentIndex(relay_index)
                picker._api_base.setText(api_base)
                picker._api_key.setText(api_key)
                picker._privacy_consent.setChecked(True)
                picker._scan.click()
                schedule_for(
                    picker,
                    10,
                    lambda: finish_initial_model_picker(picker),
                )

            def finish_official_protocol(
                picker: ModelPickerDialog,
                matrix_index: int,
            ) -> None:
                if not isValid(picker) or not picker.isVisible():
                    return
                if picker._tasks or not picker._scan.isEnabled():
                    schedule_for(
                        picker,
                        10,
                        lambda: finish_official_protocol(picker, matrix_index),
                    )
                    return
                provider_id, _key, model_id, routing_model = (
                    official_protocol_matrix[matrix_index]
                )
                match = next(
                    (
                        index
                        for index in range(picker._model_list.count())
                        if picker._model_list.item(index).data(
                            Qt.ItemDataRole.UserRole
                        )
                        == model_id
                    ),
                    -1,
                )
                if match < 0:
                    picker_state["error"] = (
                        f"{provider_id} 官方协议没有返回指定 QA 模型："
                        f"{picker._status.text()}"
                    )
                    picker.reject()
                    return
                picker._model_list.setCurrentRow(match)
                picker._privacy_consent.setChecked(True)
                app.processEvents()
                selected = picker.selected_values()
                if (
                    selected.get("provider") != provider_id
                    or selected.get("model") != routing_model
                    or int(selected.get("model_max_output_tokens") or 0) != 4096
                ):
                    picker_state["error"] = (
                        f"{provider_id} 官方协议没有生成正确的模型路由"
                    )
                    picker.reject()
                    return
                protocol_models = picker_state["official_protocol_models"]
                assert isinstance(protocol_models, dict)
                protocol_models[provider_id] = routing_model
                if provider_id == "gemini":
                    route_provider = str(
                        picker._route.route_snapshot().get("provider") or ""
                    )
                    if (
                        route_provider != "Gemini 协议服务"
                        or "自定义服务地址" not in picker._provider_note.text()
                        or "官方直连" in picker._provider_note.text()
                    ):
                        picker_state["error"] = (
                            "自定义 Gemini 协议端点被误报为官方直连"
                        )
                        picker.reject()
                        return
                    picker_state["compatible_endpoint_identity_verified"] = True
                    capture(picker, "00-official-provider-ready.png")
                next_index = matrix_index + 1
                if next_index < len(official_protocol_matrix):
                    schedule_for(
                        picker,
                        0,
                        lambda: configure_official_protocol(picker, next_index),
                    )
                else:
                    schedule_for(picker, 0, lambda: configure_relay(picker))

            def configure_official_protocol(
                picker: ModelPickerDialog,
                matrix_index: int,
            ) -> None:
                if not isValid(picker) or not picker.isVisible():
                    return
                provider_id, key, _model_id, _routing_model = (
                    official_protocol_matrix[matrix_index]
                )
                provider_index = picker._provider.findData(provider_id)
                if provider_index < 0:
                    picker_state["error"] = (
                        f"模型选择页缺少 {provider_id} 官方入口"
                    )
                    picker.reject()
                    return
                picker._provider.setCurrentIndex(provider_index)
                picker._api_base.setText(api_base)
                picker._api_key.setText(key)
                picker._privacy_consent.setChecked(True)
                picker._scan.click()
                schedule_for(
                    picker,
                    10,
                    lambda: finish_official_protocol(picker, matrix_index),
                )

            def configure_initial_model_picker() -> None:
                if not isValid(window) or not window.isVisible():
                    return
                picker = next(
                    (
                        widget
                        for widget in app.topLevelWidgets()
                        if (
                            isinstance(widget, ModelPickerDialog)
                            and widget.isVisible()
                            and widget.parent() is window
                        )
                    ),
                    None,
                )
                if picker is None:
                    schedule_for(window, 10, configure_initial_model_picker)
                    return
                picker_state["opened"] = True
                configure_official_protocol(picker, 0)

            schedule_for(window, 0, configure_initial_model_picker)
            window._shell_commands._model_btn.click()
            if picker_state["error"]:
                raise RuntimeError(
                    f"initial model picker failed: {picker_state['error']}"
                )
            if not picker_state["opened"] or not picker_state["ready"]:
                raise RuntimeError("initial model picker did not complete its visible route")
            if (
                config.get("provider") != "relay"
                or config.get("model") != expected_routing_model
                or config.get("api_key") != api_key
                or str(config.get("api_base") or "").rstrip("/")
                != api_base.rstrip("/")
                or int(config.get("remote_data_consent_version") or 0)
                != CURRENT_REMOTE_DATA_CONSENT_VERSION
                or config.get("remote_data_consent_scope")
                != remote_data_scope("relay", api_base)
            ):
                raise RuntimeError("initial model picker did not persist the selected route")
            if (
                window._router.config.provider != "relay"
                or window._router.config.model != expected_routing_model
                or window._router.config.api_key != api_key
            ):
                raise RuntimeError("initial model picker did not refresh the live model router")
            if (
                _qa_uses_native_credential_store()
                and config.api_key_storage_label() != "macOS 钥匙串"
            ):
                raise RuntimeError(
                    "initial model picker did not save its credential to macOS Keychain"
                )

            window._agent_view.set_agents([
                AgentInfo(
                    id="gemini_cli",
                    name="Gemini CLI",
                    icon_path=None,
                    projects=[],
                )
            ])
            window._agent_view.open_agent("gemini_cli")
            app.processEvents()
            empty_state = window._agent_view._empty_state
            if empty_state._title.text() != "未发现 Gemini CLI 项目记忆":
                raise RuntimeError("installed Agent entry did not expose its empty state")
            if (
                "配置、会话记录和工作区数据" not in empty_state._body.text()
                or empty_state._detail.text()
                != "本机未发现开发记录 · 0 个项目 · 可直接选择文件夹"
            ):
                raise RuntimeError("installed Agent empty state did not explain its scan result")
            if "未发现本地开发记录" not in window._status_label.text():
                raise RuntimeError("installed Agent empty state was not announced in the shell")
            capture(window, "00a-agent-empty-state.png")

            project_record = AgentProject(
                path=str(project),
                name=project.name,
                last_active="2026-07-23T00:00:00",
                kind="folder",
            )
            window._agent_view.set_agents([
                AgentInfo(
                    id="codex",
                    name="Codex",
                    icon_path=None,
                    projects=[project_record],
                )
            ])
            window._agent_view.open_agent("codex")
            app.processEvents()
            wait_until(
                lambda: (
                    window._project_index_worker is None
                    and visible_project_gate(window._agent_view, project) is not None
                ),
                "opened Agent project memory index did not settle",
                timeout_seconds=10.0,
            )
            course_entry = visible_project_gate(window._agent_view, project)
            if course_entry is None or not course_entry.isEnabled():
                raise RuntimeError("installed Agent project did not expose its course entry")
            require_generate_course_action(course_entry, project)
            capture(window, "00b-agent-project-entry.png")
            _arm_qa_relay_failures(
                api_base,
                count=1,
                prompt_contains="你是 debrief 的课程地图生成引擎",
                mode="partial_stream",
            )
            course_entry.click()
            wait_until(
                lambda: (
                    window._project_id is not None
                    and window._project_root is not None
                    and window._project_root.resolve() == project.resolve()
                    and window._import_worker is None
                    and window._curriculum is not None
                    and len(window._curriculum.skeleton) >= 5
                    and (
                        window._curriculum_worker is None
                        or not window._curriculum_worker.isRunning()
                    )
                    and not window._curriculum_ctrl._pending_model_skeleton
                ),
                "partial course stream did not recover into a complete course map",
                timeout_seconds=150.0 if configured_project else 30.0,
            )
            capture(window, "00c-course-stream-recovered.png")
            if window._curriculum.outline_source != "model":
                raise RuntimeError(
                    "partial course stream silently downgraded to a local outline"
                )
            project_id = int(window._project_id)
            if db.get_project_by_path(str(project.resolve())) is None:
                raise RuntimeError("Agent project entry did not persist its local index")
            if window._stack.currentWidget() is not window._curriculum_view:
                raise RuntimeError("Agent project entry did not open the course map")
            onboarding = [
                overlay
                for overlay in window._curriculum_view.findChildren(OnboardingOverlay)
                if overlay.isVisible()
            ]
            if len(onboarding) != 1:
                raise RuntimeError(
                    f"UI quest expected one first-run guide, found {len(onboarding)}"
                )
            guide = onboarding[0]
            guide_finished: list[bool] = []
            guide.finished.connect(lambda: guide_finished.append(True))
            for expected_step in (1, 2):
                guide._tooltip._next_btn.click()
                wait_until(
                    lambda step=expected_step: guide._current == step,
                    f"UI quest onboarding did not reach step {expected_step + 1}",
                )
            guide._tooltip._next_btn.click()
            wait_until(
                lambda: bool(guide_finished),
                "UI quest onboarding did not finish through its visible action",
            )
            if not has_seen():
                raise RuntimeError("UI quest onboarding completion did not persist")
            if any(
                overlay.isVisible()
                for overlay in window._curriculum_view.findChildren(OnboardingOverlay)
            ):
                raise RuntimeError("UI quest onboarding still blocks the course map")
            initial_daily = db.get_daily_quest_progress()
            initial_progress = db.get_learning_progress()
            if initial_daily.get("done") or int(initial_daily.get("completed") or 0) != 0:
                raise RuntimeError("UI quest did not start from a clean daily goal")
            if int(initial_progress.get("total_xp") or 0) != 0:
                raise RuntimeError("UI quest did not start from zero isolated XP")
            first_id = window._curriculum.skeleton[0].id
            second_id = window._curriculum.skeleton[1].id
            evidence_specs = [
                spec for spec in window._curriculum.skeleton if spec.user_code_refs
            ]
            evidence_reference_count = 0
            for spec in window._curriculum.skeleton:
                for reference in spec.user_code_refs:
                    source = project / reference.file
                    if not project_scanner.is_safe_project_file(project, source):
                        raise RuntimeError(
                            f"real-project UI course produced unsafe evidence: {reference.file}"
                        )
                    line_count = len(
                        source.read_text(encoding="utf-8", errors="replace").splitlines()
                    )
                    if not reference.lines or any(
                        int(line) < 1 or int(line) > line_count
                        for line in reference.lines
                    ):
                        raise RuntimeError(
                            "real-project UI course produced invalid evidence lines: "
                            f"{reference.file}"
                        )
                    evidence_reference_count += 1
            if configured_project and len(evidence_specs) != len(window._curriculum.skeleton):
                raise RuntimeError("real-project UI course left a lesson without code evidence")
            wait_until(
                lambda: (
                    window._curriculum_view._body_stack.isVisible()
                    and window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                    and window._curriculum_view._quest_map.isVisible()
                    and all(
                        node.isVisible()
                        for node in window._curriculum_view._quest_map._nodes.values()
                    )
                ),
                "UI course map did not become visibly ready after onboarding",
            )
            capture(window, "01-course-map.png")
            course_page = window._curriculum_view
            window._app_nav._buttons["knowledge"].click()
            wait_until(
                lambda: (
                    window._stack.currentWidget()
                    is getattr(window, "_knowledge_tree_view", None)
                    and window._knowledge_tree_view._back_btn.text()
                    == "返回课程闯关"
                ),
                "concept ledger did not retain the course page as its return destination",
            )
            capture(window, "01a-concept-ledger-from-course.png")
            concept_action = (
                window._knowledge_tree_view._inspector._lens._action_button
            )
            if not concept_action.isEnabled():
                raise RuntimeError(
                    "concept ledger did not expose the selected concept evidence action"
                )
            concept_action.click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is window._split_view
                    and window._repair_ribbon._return_button.isVisible()
                    and window._repair_ribbon._return_button.text()
                    == "返回课程闯关"
                ),
                "concept evidence did not retain a visible return to the course map",
            )
            capture(window, "01a2-concept-evidence-return.png")
            window._repair_ribbon._return_button.click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is course_page
                    and window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                    and window._curriculum_view._active_lesson_id is None
                ),
                "concept evidence did not return to the same course map",
            )
            workspace_return_cases = (
                (
                    "agent",
                    lambda: window._agent_page,
                    "返回项目记忆",
                    "已返回项目记忆，保留刚才的浏览位置。",
                ),
                (
                    "calendar",
                    lambda: window._calendar_panel,
                    "返回复盘轨迹",
                    "已返回复盘轨迹，保留刚才的浏览位置。",
                ),
            )
            for (
                navigation_key,
                source_widget,
                return_text,
                status_text,
            ) in workspace_return_cases:
                window._app_nav._buttons[navigation_key].click()
                wait_until(
                    lambda source_widget=source_widget: (
                        source_widget() is not None
                        and window._stack.currentWidget() is source_widget()
                    ),
                    f"{navigation_key} page did not open before concept evidence",
                )
                source_page = source_widget()
                window._app_nav._buttons["knowledge"].click()
                wait_until(
                    lambda return_text=return_text: (
                        window._stack.currentWidget()
                        is window._knowledge_tree_view
                        and window._knowledge_tree_view._back_btn.text()
                        == return_text
                    ),
                    f"concept ledger did not retain {navigation_key} as its source",
                )
                concept_action = (
                    window._knowledge_tree_view._inspector._lens._action_button
                )
                if not concept_action.isEnabled():
                    raise RuntimeError(
                        f"concept evidence action became unavailable from {navigation_key}"
                    )
                concept_action.click()
                wait_until(
                    lambda return_text=return_text: (
                        window._stack.currentWidget() is window._split_view
                        and window._repair_ribbon._return_button.isVisible()
                        and window._repair_ribbon._return_button.text()
                        == return_text
                    ),
                    f"concept evidence lost its return to {navigation_key}",
                )
                window._repair_ribbon._return_button.click()
                wait_until(
                    lambda source_page=source_page, status_text=status_text: (
                        window._stack.currentWidget() is source_page
                        and window._status_label.text() == status_text
                    ),
                    f"concept evidence did not restore {navigation_key}",
                )
            window._app_nav._buttons["curriculum"].click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is course_page
                    and window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                ),
                "workspace return checks did not restore the course map",
            )

            first_row = window._curriculum_view._lesson_rows.get(first_id)
            if first_row is None:
                raise RuntimeError("UI course route did not expose its first lesson")
            wait_until(
                lambda: all(not worker.isRunning() for worker in window._lesson_workers.values()),
                "UI course route did not settle initial lesson generation",
            )
            window._curriculum.details.pop(first_id, None)
            curriculum_planner.save_curriculum(window._curriculum)
            _arm_qa_relay_failures(api_base, count=3)
            first_row.clicked.emit(first_id)
            wait_until(
                lambda: (
                    window._curriculum_view._beat_overlay.is_blocking_beat()
                    and window._curriculum_view._beat_overlay._continue_button.isVisible()
                ),
                "UI quest did not wait for explicit mission confirmation",
            )
            wait_until(
                lambda: (
                    window._curriculum_view._lesson_error_route is not None
                    and not window._lesson_workers[first_id].isRunning()
                ),
                "UI quest did not expose a recoverable lesson generation failure",
            )
            if first_id not in window._curriculum.prefetch_suppressed:
                raise RuntimeError("failed current lesson was not suppressed from prefetch")
            suppressed = curriculum_planner.load_curriculum(project_id)
            if suppressed is None or first_id not in suppressed.prefetch_suppressed:
                raise RuntimeError("failed current lesson suppression did not persist")
            window._curriculum_view._beat_overlay._continue_button.click()
            wait_until(
                lambda: window._curriculum_view._lesson_error_route.isVisible(),
                "UI quest did not reveal lesson recovery after its story beat",
            )
            capture(window, "01b-lesson-generation-recovery.png")
            _arm_qa_relay_failures(
                api_base,
                count=1,
                prompt_contains="content_md",
                mode="truncated_success",
            )
            window._curriculum_view._lesson_error_route._retry_btn.click()
            wait_until(
                lambda: (
                    first_id in window._curriculum.details
                    and window._curriculum_view._active_lesson_id == first_id
                    and len(window._curriculum_view._lesson_page._exercise_widgets) >= 2
                ),
                "UI quest did not recover the lesson after explicit retry",
            )
            if first_id in window._curriculum.prefetch_suppressed:
                raise RuntimeError("explicit lesson retry did not clear prefetch suppression")
            if (
                window._curriculum_view._lesson_error_route is not None
                and window._curriculum_view._lesson_error_route.isVisible()
            ):
                raise RuntimeError(
                    "truncated lesson JSON reopened recovery instead of repairing in place"
                )
            capture(window, "01b2-lesson-json-recovered.png")

            detail = window._curriculum.details[first_id]
            if configured_project and not detail.user_code_refs:
                raise RuntimeError("real-project UI lesson lost its source reference")
            replay_ref = detail.user_code_refs[0]
            replay_lines = list(replay_ref.lines or [])
            replay_line = replay_lines[0] if replay_lines else 1
            replay_source = project / replay_ref.file
            if window._code_panel.open_file(replay_source, line=replay_line) is None:
                raise RuntimeError(
                    "active lesson could not prepare its existing replay context"
                )
            window._chat_panel.add_user_replay_entry("保留此前的代码复盘线索")
            if not window._chat_panel.has_replay_context():
                raise RuntimeError(
                    "active lesson did not expose the prepared replay context"
                )
            replay_file_before_navigation = window._code_panel.current_file_rel()
            replay_line_before_navigation = (
                window._code_panel._code.current_line_number()
            )
            window._repair_ribbon.clear_course_return()
            window._app_nav._buttons["split"].click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is window._split_view
                    and window._repair_ribbon._return_button.isVisible()
                    and window._repair_ribbon._return_button.text()
                    == "返回当前关卡"
                ),
                "active lesson code evidence lost its course return",
            )
            if (
                window._code_panel.current_file_rel()
                != replay_file_before_navigation
                or window._code_panel._code.current_line_number()
                != replay_line_before_navigation
            ):
                raise RuntimeError(
                    "active lesson navigation replaced the existing replay context"
                )
            capture(window, "01b2a-existing-replay-course-return.png")
            window._app_nav._buttons["knowledge"].click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is window._knowledge_tree_view
                    and window._knowledge_tree_view._back_btn.text()
                    == "返回代码证据"
                ),
                "concept ledger did not retain lesson code evidence as its source",
            )
            concept_action = (
                window._knowledge_tree_view._inspector._lens._action_button
            )
            if not concept_action.isEnabled():
                raise RuntimeError(
                    "active lesson concept ledger did not expose evidence"
                )
            concept_action.click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is window._split_view
                    and window._repair_ribbon._return_button.isVisible()
                    and window._repair_ribbon._return_button.text()
                    == "返回当前关卡"
                ),
                "concept evidence dropped the nested active lesson return",
            )
            capture(window, "01b3-nested-course-return.png")
            window._repair_ribbon._return_button.click()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is course_page
                    and window._curriculum_view._active_lesson_id == first_id
                    and window._curriculum_view._body_stack.currentIndex() == 1
                ),
                "nested concept evidence did not restore the active lesson",
            )
            if [exercise.checkpoint_role for exercise in detail.exercises[:2]] != [
                "understanding",
                "transfer",
            ]:
                raise RuntimeError(
                    "UI quest did not preserve understanding and transfer checkpoint roles"
                )
            lesson_page = window._curriculum_view._lesson_page
            teaching_gate = lesson_page._teaching_gate
            teaching_dock = lesson_page._teaching_dock
            if (
                teaching_gate is None
                or not teaching_gate.isVisibleTo(lesson_page._content)
                or teaching_dock is None
                or not teaching_dock.isVisibleTo(lesson_page)
                or not teaching_dock._continue_button.isVisibleTo(lesson_page)
                or any(
                    widget.isVisibleTo(lesson_page._content)
                    for widget in lesson_page._exercise_widgets
                )
            ):
                raise RuntimeError(
                    "UI quest exposed an assessment before the generated teaching"
                )
            if lesson_page._cockpit._primary_button.text() != "从头学习":
                raise RuntimeError(
                    "UI quest did not present the teaching-first lesson action"
                )
            teaching_scroll = lesson_page._scroll.verticalScrollBar()
            teaching_scroll_start = teaching_scroll.value()
            mouse_click(lesson_page._cockpit._primary_button)
            wait_until(
                lambda: (
                    window._curriculum_view._body_stack.currentIndex() == 1
                    and teaching_scroll.value() > teaching_scroll_start
                    and visible_in_viewport(
                        lesson_page._stepper,
                        lesson_page._scroll.viewport(),
                    )
                    and fully_visible_in_viewport(
                        lesson_page._paragraph_widgets[0],
                        lesson_page._scroll.viewport(),
                    )
                ),
                "UI quest did not fit the first teaching paragraph into the lesson viewport",
            )
            capture(window, "01c-teaching-first.png")
            mouse_click(teaching_dock._continue_button)
            wait_until(
                lambda: (
                    lesson_page._exercise_widgets[0].isVisibleTo(
                        lesson_page._content
                    )
                    and lesson_page._teaching_complete
                    and not teaching_gate.isVisibleTo(lesson_page._content)
                    and not teaching_dock.isVisibleTo(lesson_page)
                    and lesson_page._exercise_widgets[0]._submit_btn.isEnabled()
                ),
                "UI quest persistent teaching handoff did not enter the first understanding check",
            )
            capture(window, "01d-validation-entry.png")
            wait_until(
                lambda: all(
                    not worker.isRunning()
                    for lesson_id, worker in window._lesson_workers.items()
                    if lesson_id != first_id
                ),
                "UI quest prefetch did not settle before grading recovery check",
            )
            first_widget = window._curriculum_view._lesson_page._exercise_widgets[0]
            if first_widget._mcq_buttons:
                draft_answer = "A"
                first_widget._mcq_buttons[0].setChecked(True)
            else:
                if first_widget._answer_input is None:
                    raise RuntimeError(
                        "UI quest first checkpoint has no draft input"
                    )
                draft_answer = "我先记下入口线索，暂时不提交"
                first_widget._answer_input.setText(draft_answer)
                first_widget._answer_input.textEdited.emit(draft_answer)

            def persisted_draft() -> bool:
                cached = curriculum_planner.load_curriculum(project_id)
                if cached is None:
                    return False
                cached_detail = cached.details.get(first_id)
                if cached_detail is None or not cached_detail.exercises:
                    return False
                exercise = cached_detail.exercises[0]
                return (
                    exercise.draft_answer == draft_answer
                    and not exercise.user_answer
                    and not exercise.grade
                )

            wait_until(
                persisted_draft,
                "UI quest did not persist the unsubmitted checkpoint draft",
            )
            if window._grade_workers:
                raise RuntimeError(
                    "unsubmitted checkpoint draft incorrectly started grading"
                )
            if int(db.get_learning_progress().get("total_xp") or 0) != 0:
                raise RuntimeError(
                    "unsubmitted checkpoint draft incorrectly awarded XP"
                )
            capture(window, "01e-unsubmitted-draft-saved.png")
            network_answer = f"{detail.exercises[0].expected_output}。"
            _arm_qa_relay_failures(api_base, count=3)
            submit(first_widget, network_answer)
            first_worker = window._grade_workers.get(f"{first_id}#0")
            if first_worker is None:
                raise RuntimeError(
                    "UI quest did not create a grade worker after the first submission"
                )
            wait_until(
                lambda: first_widget._submit_btn.text() == "重新判分",
                "UI quest did not expose a retry after model failures were exhausted",
            )
            if detail.exercises[0].grade:
                raise RuntimeError("transport failure was recorded as a learning grade")
            if detail.exercises[0].user_answer != network_answer:
                raise RuntimeError("UI quest lost the answer after model failure")
            if detail.exercises[0].draft_answer:
                raise RuntimeError("submitted checkpoint retained a stale draft")
            failed_state = db.get_learning_node_state(project_id, first_id) or {}
            if failed_state.get("state") != "predicting":
                raise RuntimeError("UI quest did not restore a retryable checkpoint state")
            if int(db.get_learning_progress().get("total_xp") or 0) != 0:
                raise RuntimeError("transport failure incorrectly awarded learning XP")
            if "当前答案已经保留" not in first_widget._feedback_view.toPlainText():
                raise RuntimeError("UI quest did not explain that the failed answer was preserved")
            capture(window, "02-network-retry.png")

            _arm_qa_relay_failures(
                api_base,
                count=3,
                prompt_contains="练习判分反馈",
                status_code=429,
            )
            submit(first_widget, network_answer)
            wait_until(
                lambda: (
                    first_widget._submit_btn.text() == "重新判分"
                    and "模型服务请求较多"
                    in first_widget._feedback_view.toPlainText()
                ),
                "UI quest did not expose a retryable rate-limit state",
            )
            if window._curriculum_view.needs_model_setup():
                raise RuntimeError("rate limiting incorrectly required model setup")
            capture(window, "02a-rate-limit-retry.png")

            _arm_qa_relay_failures(
                api_base,
                count=3,
                prompt_contains="练习判分反馈",
                mode="timeout",
                delay_seconds=1.2,
            )
            submit(first_widget, network_answer)
            wait_until(
                lambda: (
                    first_widget._submit_btn.text() == "重新判分"
                    and "模型响应超时"
                    in first_widget._feedback_view.toPlainText()
                ),
                "UI quest did not expose a retryable timeout state",
            )
            if window._curriculum_view.needs_model_setup():
                raise RuntimeError("model timeout incorrectly required model setup")
            capture(window, "02b-timeout-retry.png")

            # Exercise the installed-app authentication recovery route: a 401
            # preserves the answer and resumes it only after the model picker
            # has revalidated the selected route.
            _arm_qa_relay_failures(
                api_base,
                count=1,
                prompt_contains="练习判分反馈",
                status_code=401,
            )
            submit(first_widget, network_answer)
            wait_until(
                lambda: (
                    window._curriculum_view.needs_model_setup()
                    and window._curriculum_ctrl._pending_model_submission
                    == (f"{first_id}#0", network_answer)
                ),
                "UI quest did not preserve the answer after authentication failure",
            )
            waiting_run = db.get_learning_quest_run(project_id, first_id) or {}
            if waiting_run.get("beat") != "waiting_model_grade":
                raise RuntimeError("UI quest did not persist its waiting-model grade state")
            capture(window, "02c-model-key-recovery.png")

            revalidation_state = {"scan_started": False}

            def revalidate_model_key() -> None:
                if not isValid(window) or not window.isVisible():
                    return
                picker = next(
                    (
                        widget
                        for widget in app.topLevelWidgets()
                        if (
                            isinstance(widget, ModelPickerDialog)
                            and widget.isVisible()
                            and widget.parent() is window
                        )
                    ),
                    None,
                )
                if picker is None:
                    schedule_for(window, 10, revalidate_model_key)
                    return
                if not revalidation_state["scan_started"]:
                    if picker._api_key.text() != api_key:
                        raise RuntimeError(
                            "authentication recovery picker lost the existing API Key"
                        )
                    revalidation_state["scan_started"] = True
                    picker._scan.click()
                    schedule_for(picker, 10, revalidate_model_key)
                    return
                if picker._tasks or not picker._use.isEnabled():
                    schedule_for(picker, 10, revalidate_model_key)
                    return
                capture(picker, "02d-model-key-revalidated.png")
                picker._use.click()

            action = window._curriculum_view._lesson_page._state_action_button
            if action is None or action.text() != "重新验证 API Key":
                raise RuntimeError(
                    "UI quest did not expose an explicit API Key revalidation action"
                )
            schedule_for(window, 0, revalidate_model_key)
            action.click()
            wait_until(
                lambda: detail.exercises[0].grade == "correct",
                "UI quest did not resume the saved grade after API Key revalidation",
            )
            if window._curriculum_view.needs_model_setup():
                raise RuntimeError("UI quest remained stuck on model recovery after saving")
            if config.get("api_key") != api_key or window._router.config.api_key != api_key:
                raise RuntimeError("UI quest did not apply the restored credential to the router")
            first_widget = window._curriculum_view._lesson_page._exercise_widgets[0]
            first_trace = first_widget._execution_theatre._trace
            if (
                first_trace is None
                or first_trace.grade != "correct"
                or first_trace.prediction != network_answer
                or not first_widget._execution_theatre.isVisible()
                or not first_widget._execution_theatre.uses_backend_bound_trace()
            ):
                raise RuntimeError(
                    "UI quest did not bind the recovered backend grade to its execution trace"
                )
            first_widget._submit_btn.click()
            app.processEvents()

            missed = detail.exercises[1]
            second_widget = window._curriculum_view._lesson_page._exercise_widgets[1]
            runtime_expected = bool(second_widget._runtime_eligible)
            wrong_answer = "A" if missed.expected_output.strip().upper() != "A" else "B"
            _arm_qa_relay_failures(
                api_base,
                count=3,
                prompt_contains="错题再练",
                mode="timeout",
                delay_seconds=1.2,
            )
            submit(second_widget, wrong_answer)
            wait_until(
                lambda: (
                    missed.grade == "wrong"
                    and second_widget._execution_theatre._trace is not None
                    and (
                        (
                            missed.runtime_status == "passed"
                            and second_widget._execution_theatre._trace.runtime_status
                            == "passed"
                        )
                        if runtime_expected
                        else (
                            not missed.runtime_status
                            and not second_widget._execution_theatre._trace.runtime_status
                        )
                    )
                ),
                (
                    "UI quest did not join the wrong grade with its sandbox receipt"
                    if runtime_expected
                    else "UI quest invented a runtime receipt for a non-Python checkpoint"
                ),
            )
            missed_trace = second_widget._execution_theatre._trace
            if (
                missed_trace is None
                or missed_trace.grade != "wrong"
                or missed_trace.prediction != wrong_answer
                or "第 1 行第 1 个字符开始不同" not in missed_trace.divergence
            ):
                raise RuntimeError(
                    "UI quest did not bind the graded result to the repair divergence"
                )
            if runtime_expected and (
                missed_trace.runtime_status != "passed"
                or missed_trace.validated_result != missed.expected_output
                or missed.runtime_status != "passed"
                or missed.runtime_stdout != missed.expected_output
            ):
                raise RuntimeError("UI quest did not persist the sandbox runtime receipt")
            if not runtime_expected and (
                missed_trace.runtime_status
                or missed.runtime_status
                or missed.runtime_stdout
            ):
                raise RuntimeError("UI quest persisted a false non-Python runtime receipt")

            def current_repair_queue():
                widgets = window._curriculum_view._lesson_page._exercise_widgets
                if len(widgets) <= 1:
                    return None
                return widgets[1]._repair_queue

            wait_until(
                lambda: (
                    current_repair_queue() is not None
                    and not current_repair_queue()._retry_btn.isHidden()
                    and current_repair_queue()._retry_btn.isEnabled()
                    and "规定时间内完成修复题"
                    in current_repair_queue()._detail.text()
                    and window._curriculum_ctrl._pending_model_retry_key
                    == f"{first_id}#1"
                ),
                "UI quest did not expose a retryable repair timeout state",
            )
            if window._curriculum_view.needs_model_setup():
                raise RuntimeError("repair timeout incorrectly required model setup")
            capture(window, "02e-repair-timeout-retry.png")

            repair_state_before_restart = (
                db.get_learning_node_state(project_id, first_id) or {}
            )
            if repair_state_before_restart.get("state") != "repairing":
                raise RuntimeError(
                    "repair timeout did not persist its resumable learning state"
                )
            missed_snapshot = {
                "user_answer": missed.user_answer,
                "grade": missed.grade,
                "feedback": missed.feedback,
                "runtime_status": missed.runtime_status,
                "runtime_stdout": missed.runtime_stdout,
                "runtime_error": missed.runtime_error,
                "runtime_exit_code": missed.runtime_exit_code,
                "runtime_elapsed_ms": missed.runtime_elapsed_ms,
            }
            if not window.shutdown_startup_workers(wait_ms=30000):
                raise RuntimeError(
                    "repair timeout workers did not stop before process restart"
                )
            window.close()
            app.processEvents()
            if window.isVisible():
                raise RuntimeError(
                    "repair timeout window did not close before process restart"
                )
            db.close()

            repair_restart_config = _qa_config_manager(
                ui_data_root / "config.json"
            )
            if _qa_uses_native_credential_store():
                if repair_restart_config.get("api_key") != api_key:
                    raise RuntimeError(
                        "repair timeout restart lost its model credential"
                    )
            else:
                repair_restart_config.set("api_key", api_key, save=False)
            db = DB(ui_data_root / "temp" / "debrief.db")
            original_refresh = MainWindow._refresh_agents
            MainWindow._refresh_agents = lambda self: None
            try:
                window = MainWindow(repair_restart_config, db)
            finally:
                MainWindow._refresh_agents = original_refresh
            config = repair_restart_config
            window.resize(1280, 820)
            window.show()
            wait_until(
                lambda: (
                    window._stack.currentWidget() is window._agent_page
                    and window._agent_view.is_showing_overview()
                    and not window._agent_view._resume_course.isHidden()
                    and Path(
                        window._agent_view._resume_course._project_path
                    ).resolve()
                    == project.resolve()
                ),
                "repair timeout restart did not expose the persisted course",
            )
            _arm_qa_relay_failures(
                api_base,
                count=1,
                prompt_contains="错题再练",
                status_code=401,
            )
            window._agent_view._resume_course._button.click()
            wait_until(
                lambda: (
                    window._project_id == project_id
                    and window._project_root is not None
                    and window._project_root.resolve() == project.resolve()
                    and window._curriculum_view._active_lesson_id == first_id
                    and window._curriculum_view.needs_model_setup()
                    and window._curriculum_ctrl._pending_model_retry_key
                    == f"{first_id}#1"
                ),
                "restarted UI did not resume repair generation after authentication failure",
            )
            detail = window._curriculum.details[first_id]
            missed = detail.exercises[1]
            restored_snapshot = {
                "user_answer": missed.user_answer,
                "grade": missed.grade,
                "feedback": missed.feedback,
                "runtime_status": missed.runtime_status,
                "runtime_stdout": missed.runtime_stdout,
                "runtime_error": missed.runtime_error,
                "runtime_exit_code": missed.runtime_exit_code,
                "runtime_elapsed_ms": missed.runtime_elapsed_ms,
            }
            if restored_snapshot != missed_snapshot:
                raise RuntimeError(
                    "repair timeout restart changed the learner answer or runtime receipt"
                )
            repair_state_after_restart = (
                db.get_learning_node_state(project_id, first_id) or {}
            )
            if repair_state_after_restart.get("state") != "repairing":
                raise RuntimeError(
                    "repair timeout restart lost its repairing route position"
                )
            capture(window, "02f-repair-restored-after-process-restart.png")
            retry_action = window._curriculum_view._lesson_page._state_action_button
            if retry_action is None or retry_action.text() != "重新验证 API Key":
                raise RuntimeError(
                    "repair recovery did not expose API Key revalidation"
                )
            retry_revalidation_state = {"scan_started": False}

            def revalidate_retry_model_key() -> None:
                if not isValid(window) or not window.isVisible():
                    return
                picker = next(
                    (
                        widget
                        for widget in app.topLevelWidgets()
                        if (
                            isinstance(widget, ModelPickerDialog)
                            and widget.isVisible()
                            and widget.parent() is window
                        )
                    ),
                    None,
                )
                if picker is None:
                    schedule_for(window, 10, revalidate_retry_model_key)
                    return
                if not retry_revalidation_state["scan_started"]:
                    retry_revalidation_state["scan_started"] = True
                    picker._scan.click()
                    schedule_for(picker, 10, revalidate_retry_model_key)
                    return
                if picker._tasks or not picker._use.isEnabled():
                    schedule_for(picker, 10, revalidate_retry_model_key)
                    return
                capture(picker, "02e-repair-model-revalidated.png")
                picker._use.click()

            schedule_for(window, 0, revalidate_retry_model_key)
            retry_action.click()
            wait_until(
                lambda: (
                    len(detail.exercises) >= 3
                    and getattr(detail.exercises[-1], "repair_for", None) == 1
                    and len(window._curriculum_view._lesson_page._exercise_widgets) >= 3
                ),
                "UI quest did not append and render a same-type repair checkpoint",
            )
            repair = detail.exercises[-1]
            capture(window, "03-repair-route.png")

            repair_widget = window._curriculum_view._lesson_page._exercise_widgets[-1]
            submit(repair_widget, repair.expected_output)
            wait_until(
                lambda: (
                    repair.grade == "correct"
                    and checkpoint_progress(detail.exercises).complete
                    and window._curriculum_view._lesson_page._action_dock._next_btn.isEnabled()
                ),
                "UI quest did not clear the repair route or enable settlement",
            )
            progress = checkpoint_progress(detail.exercises)
            transfer_cue = transfer_checkpoint_evidence(detail.exercises)
            if not progress.transfer_required or not progress.transfer_verified:
                raise RuntimeError("UI quest completed without verified transfer evidence")
            if not transfer_cue:
                raise RuntimeError("UI quest did not retain the verified transfer scenario")
            window._curriculum_view._lesson_page._action_dock._next_btn.click()
            wait_until(
                lambda: (
                    window._curriculum.skeleton[0].status == "completed"
                    and window._curriculum_view._beat_overlay.is_blocking_beat()
                    and window._curriculum_view._beat_overlay._continue_button.isVisible()
                ),
                "UI quest did not expose its visible settlement beat",
            )
            settlement = window._curriculum_view._beat_overlay._beat
            if settlement is None or settlement.stage_labels != (
                "EVIDENCE",
                "MASTERY",
                "NEXT ROUTE",
            ):
                raise RuntimeError("UI quest settlement did not render a transfer receipt")
            if "新场景迁移通过" not in settlement.stage_details[1]:
                raise RuntimeError("UI quest transfer receipt did not confirm transfer mastery")
            if settlement.action_label != "继续下一关":
                raise RuntimeError("UI quest settlement did not expose a direct next action")
            if "新场景迁移通过" not in (
                window._curriculum_view._beat_overlay.accessibleDescription()
            ):
                raise RuntimeError("UI quest transfer receipt was missing from accessibility output")
            capture(window, "04-settlement.png")

            states = {
                str(row.get("lesson_id") or ""): row
                for row in db.list_learning_node_states(project_id)
            }
            if states.get(first_id, {}).get("state") != "archived":
                raise RuntimeError("UI quest settlement did not archive the completed lesson")
            if states.get(second_id, {}).get("state") != "available":
                raise RuntimeError("UI quest settlement did not unlock the next lesson")
            if any(
                states.get(spec.id, {}).get("state") != "locked-risk"
                for spec in window._curriculum.skeleton[2:]
            ):
                raise RuntimeError("UI quest settlement unlocked later lessons out of order")
            run = db.get_learning_quest_run(project_id, first_id) or {}
            if run.get("beat") != "lesson_complete" or int(run.get("mistakes") or 0) != 1:
                raise RuntimeError("UI quest did not persist repair and settlement evidence")
            if not db.get_daily_quest_progress().get("done"):
                raise RuntimeError("UI quest settlement did not complete the daily goal")
            if int(db.get_learning_progress().get("total_xp") or 0) <= 0:
                raise RuntimeError("UI quest settlement did not produce visible learning progress")
            first_concepts = list(dict.fromkeys(
                str(name or "").strip()
                for name in window._curriculum.skeleton[0].concept_refs
                if str(name or "").strip()
            ))
            knowledge_by_name = {
                str(row.get("concept_name") or ""): row
                for row in db.get_user_knowledge_for_tree()
            }
            mastery_snapshot: dict[str, dict[str, object]] = {}
            for concept_name in first_concepts:
                row = knowledge_by_name.get(concept_name)
                if row is None:
                    raise RuntimeError(
                        f"UI quest settlement lost mastery evidence for {concept_name}"
                    )
                practiced_at = str(row.get("last_practiced_at") or "")
                review_due_at = str(row.get("next_review_due_at") or "")
                mastery_level = int(row.get("mastery_level") or 0)
                if (
                    mastery_level <= 0
                    or not practiced_at
                    or not review_due_at
                    or datetime.fromisoformat(review_due_at)
                    <= datetime.fromisoformat(practiced_at)
                ):
                    raise RuntimeError(
                        f"UI quest settlement did not schedule a valid review for {concept_name}"
                    )
                mastery_snapshot[concept_name] = {
                    "mastery_level": mastery_level,
                    "last_practiced_at": practiced_at,
                    "next_review_due_at": review_due_at,
                }
            if first_concepts and len(mastery_snapshot) != len(first_concepts):
                raise RuntimeError("UI quest settlement did not persist all concept mastery")

            window._curriculum_view._beat_overlay._continue_button.click()
            wait_until(
                lambda: (
                    window._curriculum_view._active_lesson_id == second_id
                    and window._curriculum_view._body_stack.currentIndex() == 1
                    and window._curriculum_view._beat_overlay.is_blocking_beat()
                ),
                "UI quest settlement did not open the newly unlocked lesson",
            )
            route = current_quest_brief(window._curriculum.skeleton, states)
            if route is None or route.lesson_id != second_id:
                raise RuntimeError("UI quest route did not recommend the newly unlocked lesson")
            capture(window, "04a-next-quest-opened.png")
            next_story = window._curriculum_view._beat_overlay._beat
            if next_story is None or next_story.kind != "story_intro":
                raise RuntimeError("newly unlocked lesson skipped its first story")
            window._curriculum_view._beat_overlay._continue_button.click()
            wait_until(
                lambda: (
                    not window._curriculum_view._beat_overlay.isVisible()
                    and str(
                        (
                            db.get_learning_quest_run(project_id, second_id) or {}
                        ).get("beat")
                        or ""
                    )
                    == "lesson_opened"
                ),
                "next quest entry position was not persisted",
            )

            wait_until(
                lambda: all(not worker.isRunning() for worker in window._lesson_workers.values()),
                "UI quest background lesson prefetch did not settle",
            )
            if not window.shutdown_startup_workers(wait_ms=30000):
                raise RuntimeError("UI quest workers did not stop cleanly")
            window.close()
            app.processEvents()
            if window.isVisible():
                raise RuntimeError("UI quest window did not close cleanly")
            curriculum_planner.save_curriculum(window._curriculum)
        finally:
            if window is not None:
                window.shutdown_startup_workers(wait_ms=30000)
                if window.isVisible():
                    window.close()
                app.processEvents()
            db.close()

        restart_config = _qa_config_manager(ui_data_root / "config.json")
        native_credential_restart_verified = False
        if _qa_uses_native_credential_store():
            if restart_config.get("api_key") != api_key:
                raise RuntimeError(
                    "restarted GUI did not restore its model credential from macOS Keychain"
                )
            if restart_config.api_key_storage_label() != "macOS 钥匙串":
                raise RuntimeError(
                    "restarted GUI did not report macOS Keychain as its credential store"
                )
            native_credential_restart_verified = True
        else:
            restart_config.set("api_key", api_key, save=False)
        reopened = DB(ui_data_root / "temp" / "debrief.db")
        restart_window = None
        original_refresh = MainWindow._refresh_agents
        MainWindow._refresh_agents = lambda self: None
        try:
            restart_window = MainWindow(restart_config, reopened)
        except BaseException:
            reopened.close()
            raise
        finally:
            MainWindow._refresh_agents = original_refresh
        try:
            restart_window.resize(1280, 820)
            restart_window.show()
            wait_until(
                lambda: (
                    restart_window._stack.currentWidget() is restart_window._agent_page
                    and restart_window._agent_view.is_showing_overview()
                    and not restart_window._agent_view._resume_course.isHidden()
                    and Path(
                        restart_window._agent_view._resume_course._project_path
                    ).resolve()
                    == project.resolve()
                ),
                "restarted UI did not expose the last persisted course",
            )
            capture(restart_window, "05a-restart-resume-entry.png")
            restart_window._agent_view._resume_course._button.click()
            wait_until(
                lambda: (
                    restart_window._project_root is not None
                    and restart_window._project_root.resolve() == project.resolve()
                    and restart_window._project_id == project_id
                    and restart_window._curriculum is not None
                    and restart_window._curriculum_view._active_lesson_id == second_id
                    and restart_window._curriculum_view._body_stack.currentIndex() == 1
                ),
                "restarted resume entry did not open the exact persisted quest",
            )
            capture(restart_window, "05b-restart-resumed-quest.png")
            restart_window._curriculum_view._beat_overlay.dismiss()
            restart_window._curriculum_view.show_course_map()
            wait_until(
                lambda: (
                    restart_window._curriculum_view._body_stack.currentWidget()
                    is restart_window._curriculum_view._map_scroll
                    and restart_window._curriculum_view._active_lesson_id is None
                ),
                "restarted UI did not restore the complete course map",
            )
            restored = curriculum_planner.load_curriculum(project_id)
            restored_states = {
                str(row.get("lesson_id") or ""): row
                for row in reopened.list_learning_node_states(project_id)
            }
            if restored is None or restored.skeleton[0].status != "completed":
                raise RuntimeError("UI-completed quest did not survive restart")
            if restored_states.get(first_id, {}).get("state") != "archived":
                raise RuntimeError("UI-completed quest archive state did not survive restart")
            restored_second_state = str(restored_states.get(second_id, {}).get("state") or "")
            if restored_second_state not in {"available", "observing", "predicting"}:
                raise RuntimeError("UI-unlocked next quest did not survive restart")
            if any(
                overlay.isVisible()
                for overlay in restart_window._curriculum_view.findChildren(OnboardingOverlay)
            ):
                raise RuntimeError("completed onboarding reappeared after UI restart")
            rows = restart_window._curriculum_view._lesson_rows
            if rows.get(first_id) is None or rows[first_id]._game_state != "archived":
                raise RuntimeError("restarted course route did not render the archived first lesson")
            if rows.get(second_id) is None or rows[second_id]._game_state != restored_second_state:
                raise RuntimeError("restarted course route did not render the available next lesson")
            if any(
                rows[spec.id]._game_state != "locked-risk"
                for spec in restored.skeleton[2:]
            ):
                raise RuntimeError("restarted course route unlocked later lessons out of order")
            if int(restart_window._total_xp or 0) <= 0:
                raise RuntimeError("restarted shell lost the completed quest XP")
            restored_knowledge = {
                str(row.get("concept_name") or ""): row
                for row in reopened.get_user_knowledge_for_tree()
            }
            for concept_name, expected in mastery_snapshot.items():
                row = restored_knowledge.get(concept_name) or {}
                actual = {
                    "mastery_level": int(row.get("mastery_level") or 0),
                    "last_practiced_at": str(row.get("last_practiced_at") or ""),
                    "next_review_due_at": str(row.get("next_review_due_at") or ""),
                }
                if actual != expected:
                    raise RuntimeError(
                        f"restarted UI changed mastery or review schedule for {concept_name}"
                    )
            restored_run = reopened.get_learning_quest_run(project_id, first_id) or {}
            if (
                restored_run.get("beat") != "lesson_complete"
                or int(restored_run.get("mistakes") or 0) != 1
            ):
                raise RuntimeError(
                    "restarted UI lost the completed quest repair receipt: "
                    f"beat={restored_run.get('beat')!r} "
                    f"mistakes={restored_run.get('mistakes')!r}"
                )
            route = current_quest_brief(restored.skeleton, restored_states)
            if route is None or route.lesson_id != second_id:
                raise RuntimeError("restarted UI did not recommend the next available quest")
            capture(restart_window, "05-restarted-course-map.png")

            rows[second_id].clicked.emit(second_id)
            wait_until(
                lambda: restart_window._curriculum_view._active_lesson_id == second_id,
                "restarted course map did not open the selected next quest",
            )
            if restart_window._curriculum_view._beat_overlay.isVisible():
                raise RuntimeError("restarted lesson replayed its dismissed story")
            second_spec = restored.skeleton[1]
            second_refs = list(second_spec.user_code_refs or [])
            if not second_refs:
                raise RuntimeError("next quest did not retain project evidence")
            expected_replay_file = str(second_refs[0].file or "")
            expected_replay_lines = list(second_refs[0].lines or [])
            expected_replay_line = max(
                1,
                int(expected_replay_lines[0] if expected_replay_lines else 1),
            )
            lesson_review_calls: list[tuple[str, str]] = []
            original_send_to_llm = restart_window._chat_ctrl.send_to_llm
            restart_window._chat_ctrl.send_to_llm = (
                lambda question, *, mode="free", **_kwargs:
                lesson_review_calls.append((question, mode))
            )
            try:
                review_action = restart_window._curriculum_view._lesson_page._action_dock
                if review_action is None or not review_action._ask_btn.isEnabled():
                    raise RuntimeError("next quest did not expose its continue-review action")
                review_action._ask_btn.click()
                wait_until(
                    lambda: (
                        restart_window._stack.currentWidget()
                        is restart_window._split_view
                        and restart_window._current_ctx is not None
                        and bool(lesson_review_calls)
                    ),
                    "lesson continue-review action did not bind evidence and submit its cue",
                )
            finally:
                restart_window._chat_ctrl.send_to_llm = original_send_to_llm
            if (
                lesson_review_calls[0][1] != "free"
                or second_spec.title not in lesson_review_calls[0][0]
            ):
                raise RuntimeError(
                    "lesson continue-review action lost its current quest context"
                )
            capture(restart_window, "05b-lesson-review-action.png")
            wait_until(
                lambda: (
                    restart_window._stack.currentWidget() is restart_window._split_view
                    and restart_window._current_ctx is not None
                    and restart_window._chat_panel._quick_btn.isEnabled()
                ),
                "restarted UI did not bind current-lesson evidence for replay",
            )
            replay_context = restart_window._current_ctx
            if replay_context is None:
                raise RuntimeError("restarted UI lost its replay evidence context")
            replay_file = str(replay_context.file_rel)
            replay_line = int(replay_context.line)
            if (
                replay_file != expected_replay_file
                or replay_line != expected_replay_line
            ):
                raise RuntimeError(
                    "course evidence cursor and replay context selected different lines"
                )
            replay_expected_concept = next(
                (
                    str(row.get("name") or "")
                    for row in restart_window._concepts
                    if str(row.get("file_path") or "") == replay_file
                    and int(row.get("line") or 0) == replay_line
                    and str(row.get("name") or "")
                ),
                None,
            )
            replay_source = project / replay_file
            if not project_scanner.is_safe_project_file(project, replay_source):
                raise RuntimeError("restarted UI selected code outside the real project")
            reopened.replace_project_agent_history(
                project_id,
                {
                    "codex": [
                        {
                            "session_uuid": "qa-outbound-privacy",
                            "ts": datetime.now().astimezone().isoformat(
                                timespec="seconds"
                            ),
                            "role": "user",
                            "content": (
                                f"Review {Path(replay_file).stem}; "
                                f"GITHUB_TOKEN={_SYNTHETIC_HISTORY_SECRET}"
                            ),
                            "mentioned_files": [Path(replay_file).stem],
                        }
                    ]
                },
            )
            replay_lines = replay_source.read_text(
                encoding="utf-8", errors="replace"
            ).splitlines()
            if replay_line < 1 or replay_line > len(replay_lines):
                raise RuntimeError("restarted UI selected an invalid replay line")
            if str(replay_context.line_text) != replay_lines[replay_line - 1]:
                raise RuntimeError(
                    "course evidence replay context did not retain the selected line text"
                )
            replay_panel = restart_window._chat_panel
            wait_until(
                lambda: all(
                    not worker.isRunning()
                    for worker in restart_window._lesson_workers.values()
                ),
                "background prefetch did not settle before code replay outage isolation",
            )
            _arm_qa_relay_failures(api_base, count=3)
            replay_panel._quick_btn.click()
            wait_until(
                lambda: (
                    replay_panel._thread is None
                    and replay_panel._quick_btn.text() == "重试本次复盘"
                    and replay_panel._quick_btn.accessibleName()
                    == f"重新复盘第 {replay_line} 行"
                ),
                "code replay did not expose a visible retry after the relay outage",
            )
            session_id = restart_window._current_session_id
            if session_id is None:
                raise RuntimeError("failed code replay did not persist its review cue")
            failed_messages = reopened.list_messages(session_id)
            if [row.get("role") for row in failed_messages] != ["user"]:
                raise RuntimeError("failed code replay persisted an incomplete assistant answer")
            if restart_window._current_ctx.line != replay_line:
                raise RuntimeError("failed code replay lost the selected line")
            replay_text = replay_panel._view.toPlainText()
            if "AI 复盘中断" not in replay_text or "当前代码上下文已经保留" not in replay_text:
                raise RuntimeError("failed code replay did not explain its recoverable state")
            capture(restart_window, "06-code-replay-network-retry.png")

            replay_panel._quick_btn.click()
            wait_until(
                lambda: (
                    replay_panel._thread is None
                    and replay_panel._quick_btn.text() == f"复盘第 {replay_line} 行"
                    and any(
                        row.get("role") == "assistant"
                        for row in reopened.list_messages(session_id)
                    )
                ),
                "code replay did not recover after the relay returned",
            )
            recovered_messages = reopened.list_messages(session_id)
            if [row.get("role") for row in recovered_messages] != ["user", "assistant"]:
                raise RuntimeError("recovered code replay duplicated its persisted review cue")
            assistant_rows = [
                row for row in recovered_messages if row.get("role") == "assistant"
            ]
            if len(assistant_rows) != 1:
                raise RuntimeError("recovered code replay did not persist one complete answer")
            recovered_replay_text = replay_panel._view.toPlainText()
            if "AI 复盘中断" in recovered_replay_text or "LLM 调用失败" in recovered_replay_text:
                raise RuntimeError("recovered code replay kept the stale failed attempt visible")
            answer = str(assistant_rows[0].get("content") or "")
            if (
                "💡" not in answer
                or f"🎯 你在第 {replay_line} 行用了" not in answer
                or "💭" not in answer
            ):
                raise RuntimeError("recovered code replay did not return the three-part teaching anchor")
            if replay_panel._explanation_field is None:
                raise RuntimeError("recovered code replay did not expose its follow-up learning actions")
            concept_states = {
                str(row.get("name") or ""): str(row.get("status") or "")
                for row in reopened.list_concepts(project_id)
            }
            if (
                not configured_project
                and replay_expected_concept is not None
                and concept_states.get(replay_expected_concept) != "learning"
            ):
                raise RuntimeError("successful code replay did not update its mentioned concept")
            wait_until(
                lambda: not restart_window._shell_chrome_repaint_timer.isActive(),
                "code replay recovery did not settle the global shell repaint",
            )
            capture(restart_window, "07-code-replay-recovered.png")

            active_days = reopened.list_active_days(project_id)
            if len(active_days) != 1:
                raise RuntimeError("successful code replay did not create one active replay day")
            replay_day = active_days[0]
            if int(replay_day.get("sc") or 0) < 1:
                raise RuntimeError("successful code replay did not retain replay segments")
            if int(replay_day.get("chat_count") or 0) != 2:
                raise RuntimeError("successful code replay did not retain one complete exchange")
            if int(replay_day.get("learning_count") or 0) < 1:
                raise RuntimeError("completed course did not enter the replay trail")
            replay_evidence_count = sum(
                int(replay_day.get(key) or 0)
                for key in (
                    "chat_count",
                    "exercise_count",
                    "learning_count",
                )
            )
            if int(replay_day.get("mc") or 0) != replay_evidence_count:
                raise RuntimeError("replay trail evidence counts are inconsistent")
            replay_day_value = str(replay_day.get("d") or "")
            restart_window._open_calendar()
            wait_until(
                lambda: (
                    restart_window._calendar_panel is not None
                    and restart_window._stack.currentWidget()
                    is restart_window._calendar_panel
                    and restart_window._calendar_panel._trail_field.isVisible()
                    and not restart_window._calendar_panel._empty_trail.isVisible()
                ),
                "successful code replay did not open a populated replay trail",
            )
            calendar_panel = restart_window._calendar_panel
            if calendar_panel._selected_day != replay_day_value:
                raise RuntimeError("replay trail did not select the newly persisted day")
            if not calendar_panel._day_focus.isVisible():
                raise RuntimeError("replay trail did not expose the selected day evidence rail")
            day_evidence = calendar_panel._evidence_by_day.get(replay_day_value, [])
            if (
                len(day_evidence) != replay_evidence_count
                or sum(
                    1
                    for item in day_evidence
                    if item.get("evidence_type") == "dialogue"
                )
                != 2
                or not any(
                    item.get("evidence_type") == "learning"
                    for item in day_evidence
                )
            ):
                raise RuntimeError(
                    "replay trail did not bind dialogue and course evidence"
                )
            capture(restart_window, "07b-replay-trail.png")

            _arm_qa_relay_failures(
                api_base,
                count=1,
                prompt_contains=(
                    "今天持久化下来的代码对话、课程练习和学习事件"
                ),
                mode="delay_success",
                delay_seconds=0.12,
            )

            def close_day_summary_while_generating() -> None:
                outcome = {"closed": False, "error": ""}

                def inspect_dialog(attempt: int = 0) -> None:
                    modal = app.activeModalWidget()
                    if isinstance(modal, DaySummaryDialog):
                        if modal.summary_status() == "生成中":
                            try:
                                capture(
                                    modal,
                                    "07b0-day-summary-generating.png",
                                )
                                outcome["closed"] = True
                            except Exception as exc:
                                outcome["error"] = str(exc)
                            finally:
                                modal._close_btn.click()
                            return
                        if modal.summary_status() == "失败":
                            outcome["error"] = (
                                modal._summary_error_field._message.text()
                            )
                            modal._close_btn.click()
                            return
                    if attempt >= 400:
                        outcome["error"] = (
                            "单日复盘没有进入可见的生成中状态"
                        )
                        if isinstance(modal, DaySummaryDialog):
                            modal._close_btn.click()
                        return
                    schedule_for(
                        restart_window,
                        5,
                        lambda: inspect_dialog(attempt + 1),
                    )

                schedule_for(restart_window, 0, inspect_dialog)
                restart_window._show_day_summary(replay_day_value, restart_window)
                if outcome["error"]:
                    raise RuntimeError(
                        "single-day replay early close failed: "
                        f"{outcome['error']}"
                    )
                if not outcome["closed"]:
                    raise RuntimeError(
                        "single-day replay did not close while generating"
                    )

            def open_day_summary_and_capture(name: str) -> None:
                outcome = {"captured": False, "error": ""}

                def inspect_dialog(attempt: int = 0) -> None:
                    modal = app.activeModalWidget()
                    if isinstance(modal, DaySummaryDialog):
                        status = modal.summary_status()
                        if status == "已生成":
                            try:
                                capture(modal, name)
                                outcome["captured"] = True
                            except Exception as exc:
                                outcome["error"] = str(exc)
                            finally:
                                modal._close_btn.click()
                            return
                        if status == "失败":
                            outcome["error"] = (
                                modal._summary_error_field._message.text()
                            )
                            modal._close_btn.click()
                            return
                    if attempt >= 1200:
                        outcome["error"] = "单日复盘生成超时"
                        if isinstance(modal, DaySummaryDialog):
                            modal._close_btn.click()
                        return
                    schedule_for(
                        restart_window,
                        25,
                        lambda: inspect_dialog(attempt + 1),
                    )

                schedule_for(restart_window, 0, inspect_dialog)
                restart_window._show_day_summary(replay_day_value, restart_window)
                if outcome["error"]:
                    raise RuntimeError(
                        f"single-day replay summary failed: {outcome['error']}"
                    )
                if not outcome["captured"]:
                    raise RuntimeError(
                        "single-day replay summary closed without visible evidence"
                    )

            close_day_summary_while_generating()
            if len(restart_window._daily_workers) != 1:
                raise RuntimeError(
                    "closing a generating day summary retired its model worker"
                )
            open_day_summary_and_capture("07b1-day-summary-generated.png")
            wait_until(
                lambda: not restart_window._daily_workers,
                "single-day replay summary worker did not retire after completion",
            )
            daily_summary = reopened.get_daily_summary(
                project_id,
                replay_day_value,
            )
            if not str((daily_summary or {}).get("summary") or "").strip():
                raise RuntimeError(
                    "single-day replay summary did not persist its model result"
                )
            open_day_summary_and_capture("07b2-day-summary-reopened.png")
            if restart_window._daily_workers:
                raise RuntimeError(
                    "reopening a persisted day summary started another model worker"
                )

            restart_window._curriculum_ctrl.show_curriculum()
            wait_until(
                lambda: (
                    restart_window._curriculum_view._body_stack.currentWidget()
                    is not restart_window._curriculum_view._map_scroll
                    and restart_window._curriculum_view._active_lesson_id == second_id
                ),
                "code replay could not return to the active lesson",
            )
            if restart_window._curriculum_view._beat_overlay.isVisible():
                raise RuntimeError("restarted UI replayed the entered lesson story")
            resumed_run = reopened.get_learning_quest_run(project_id, second_id) or {}
            if str(resumed_run.get("beat") or "") != "lesson_opened":
                raise RuntimeError("restarted UI lost the entered lesson position")
            third_id = restart_window._curriculum.skeleton[2].id
            wait_until(
                lambda: (
                    third_id in restart_window._curriculum.details
                    and (
                        third_id not in restart_window._lesson_workers
                        or not restart_window._lesson_workers[third_id].isRunning()
                    )
                ),
                "next-quest prefetch did not settle",
            )
            if third_id not in restart_window._curriculum.details:
                raise RuntimeError("verified evidence repair did not preserve N+1 prefetch")
            if third_id in restart_window._curriculum.prefetch_suppressed:
                raise RuntimeError("repaired N+1 prefetch remained incorrectly suppressed")
            persisted_prefetch = curriculum_planner.load_curriculum(project_id)
            if (
                persisted_prefetch is None
                or third_id not in persisted_prefetch.details
                or third_id in persisted_prefetch.prefetch_suppressed
            ):
                raise RuntimeError("repaired N+1 prefetch was not persisted")
            resumed_second_state = str(
                (reopened.get_learning_node_state(project_id, second_id) or {}).get("state")
                or ""
            )
            if resumed_second_state not in {"available", "observing", "predicting"}:
                raise RuntimeError("next quest became unavailable after opening its mission")

            original_state = reopened.get_learning_node_state(project_id, first_id) or {}
            original_replay_days = reopened.list_active_days(project_id)
            restart_window._agent_view.set_agents([
                AgentInfo(
                    id="codex",
                    name="Codex",
                    icon_path=None,
                    projects=[
                        AgentProject(
                            path=str(project),
                            name=project.name,
                            last_active="2026-07-23T00:00:00",
                            kind="folder",
                        ),
                        AgentProject(
                            path=str(switch_project),
                            name=switch_project.name,
                            last_active="2026-07-22T00:00:00",
                            kind="folder",
                        ),
                    ],
                )
            ])
            restart_window._app_nav._buttons["agent"].click()
            wait_until(
                lambda: (
                    restart_window._stack.currentWidget() is restart_window._agent_page
                    and restart_window._agent_view.is_showing_overview()
                ),
                "course navigation did not return to the Agent project chooser",
            )
            capture(restart_window, "07c-agent-return.png")
            restart_window._agent_view.open_agent("codex")
            app.processEvents()
            switch_entry = visible_project_gate(
                restart_window._agent_view,
                switch_project,
            )
            if switch_entry is None or not switch_entry.isEnabled():
                raise RuntimeError("Agent chooser did not expose the second project")
            require_generate_course_action(switch_entry, switch_project)
            switch_entry.click()
            wait_until(
                lambda: (
                    restart_window._project_root is not None
                    and restart_window._project_root.resolve() == switch_project.resolve()
                    and restart_window._import_worker is None
                    and restart_window._curriculum is not None
                    and len(restart_window._curriculum.skeleton) >= 5
                    and (
                        restart_window._curriculum_worker is None
                        or not restart_window._curriculum_worker.isRunning()
                    )
                ),
                "Agent project switch did not import and open the second course",
            )
            switch_project_id = int(restart_window._project_id or 0)
            if switch_project_id <= 0 or switch_project_id == project_id:
                raise RuntimeError("Agent project switch reused the previous project identity")
            switch_first_state = reopened.get_learning_node_state(
                switch_project_id,
                restart_window._curriculum.skeleton[0].id,
            ) or {}
            switch_first_lesson_id = restart_window._curriculum.skeleton[0].id
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            if (
                str(switch_first_state.get("state") or "") == "archived"
                or reopened.list_active_days(switch_project_id)
                or restart_window._current_session_id is not None
                or restart_window._current_ctx is not None
            ):
                raise RuntimeError("Agent project switch leaked replay progress or code context")
            if (reopened.get_learning_node_state(project_id, first_id) or {}) != original_state:
                raise RuntimeError("Agent project switch changed the original course progress")
            if reopened.list_active_days(project_id) != original_replay_days:
                raise RuntimeError("Agent project switch changed the original replay trail")
            capture(restart_window, "07d-project-switch-course.png")
            switch_brief = restart_window._curriculum_view._quest_map._launch_dock._brief
            if (
                restart_window._curriculum_view._active_lesson_id is not None
                or (
                    restart_window._curriculum_view._body_stack.currentWidget()
                    is not restart_window._curriculum_view._map_scroll
                )
                or restart_window._curriculum_view._beat_overlay.isVisible()
                or switch_brief is None
                or switch_brief.lesson_id != switch_first_lesson_id
                or switch_brief.position != 1
            ):
                raise RuntimeError(
                    "fresh Agent project retained the previous course position: "
                    f"active={restart_window._curriculum_view._active_lesson_id!r}, "
                    f"overlay_visible={restart_window._curriculum_view._beat_overlay.isVisible()!r}, "
                    f"dock={getattr(switch_brief, 'lesson_id', None)!r}, "
                    f"states={restart_window._curriculum_view._quest_map._states!r}, "
                    f"statuses={[(item.id, item.status) for item in restart_window._curriculum.skeleton]!r}"
                )

            restart_window._app_nav._buttons["agent"].click()
            wait_until(
                lambda: restart_window._stack.currentWidget() is restart_window._agent_page,
                "second course did not return to the Agent project chooser",
            )
            restart_window._agent_view.open_agent("codex")
            app.processEvents()
            original_entry = visible_project_gate(
                restart_window._agent_view,
                project,
            )
            if original_entry is None or not original_entry.isEnabled():
                raise RuntimeError("Agent chooser lost the original project after switching")
            original_entry.click()
            wait_until(
                lambda: (
                    restart_window._project_root is not None
                    and restart_window._project_root.resolve() == project.resolve()
                    and restart_window._project_id == project_id
                    and restart_window._curriculum is not None
                    and restart_window._curriculum.skeleton[0].status == "completed"
                    and restart_window._stack.currentWidget()
                    is restart_window._curriculum_view
                ),
                "returning to the original Agent project did not restore its course",
            )
            if (
                (reopened.get_learning_node_state(project_id, first_id) or {})
                != original_state
                or reopened.list_active_days(project_id) != original_replay_days
            ):
                raise RuntimeError("returning to the original project lost its learning state")
            runtime_attempts = reopened.list_exercise_attempts_for_project(project_id)
            runtime_attempts_valid = bool(runtime_attempts) and all(
                int(attempt.get("project_id") or 0) == project_id
                and int(attempt.get("session_id") or 0) > 0
                and str(attempt.get("lesson_id") or "").strip()
                for attempt in runtime_attempts
            )
            if runtime_expected and not runtime_attempts_valid:
                raise RuntimeError(
                    "course runtime receipts lost their project or lesson owner"
                )
            if not runtime_expected and runtime_attempts:
                raise RuntimeError(
                    "non-Python course persisted an inapplicable runtime receipt"
                )
            capture(restart_window, "07e-original-project-restored.png")

            report_value = os.environ.get("DEBRIEF_QA_JOURNEY_REPORT", "").strip()
            if report_value:
                report_path = Path(report_value).expanduser()
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(
                    json.dumps(
                        {
                            "schema": 1,
                            "project_id": project_id,
                            "project_path": str(project),
                            "real_project": bool(configured_project),
                            "project_file_count": len(project_files),
                            "concept_count": len(reopened.list_concepts(project_id)),
                            "lesson_count": len(restart_window._curriculum.skeleton),
                            "evidence_lesson_count": len(evidence_specs),
                            "evidence_reference_count": evidence_reference_count,
                            "initial_model_picker_verified": True,
                            "official_protocol_matrix_verified": (
                                picker_state["official_protocol_models"]
                                == {
                                    provider_id: routing_model
                                    for (
                                        provider_id,
                                        _key,
                                        _model_id,
                                        routing_model,
                                    ) in official_protocol_matrix
                                }
                            ),
                            "compatible_endpoint_identity_verified": bool(
                                picker_state[
                                    "compatible_endpoint_identity_verified"
                                ]
                            ),
                            "official_protocol_models": dict(
                                picker_state["official_protocol_models"]
                            ),
                            "initial_model_catalog_count": int(
                                picker_state["model_count"]
                            ),
                            "initial_model_provider": str(config.get("provider") or ""),
                            "initial_model": str(config.get("model") or ""),
                            "initial_model_max_output_tokens": int(
                                config.get("model_max_output_tokens", 0) or 0
                            ),
                            "first_course_generation_recovery_verified": True,
                            "first_course_partial_stream_recovery_verified": True,
                            "first_course_outline_source": (
                                window._curriculum.outline_source
                            ),
                            "first_lesson_truncated_json_recovery_verified": True,
                            "unsubmitted_draft_persisted_verified": True,
                            "grade_rate_limit_recovery_verified": True,
                            "grade_timeout_recovery_verified": True,
                            "grade_authentication_recovery_verified": True,
                            "retry_timeout_recovery_verified": True,
                            "retry_timeout_process_restart_verified": True,
                            "retry_authentication_recovery_verified": True,
                            "knowledge_return_to_course_verified": True,
                            "knowledge_evidence_return_to_course_verified": True,
                            "existing_replay_course_return_verified": True,
                            "nested_course_evidence_return_verified": True,
                            "knowledge_evidence_return_to_project_memory_verified": True,
                            "knowledge_evidence_return_to_replay_timeline_verified": True,
                            "native_credential_store_requested": (
                                _qa_uses_native_credential_store()
                            ),
                            "native_credential_store_restart_verified": (
                                native_credential_restart_verified
                            ),
                            "empty_agent_state_verified": True,
                            "agent_project_entry_verified": True,
                            "agent_project_entry_agent": "codex",
                            "agent_project_entry_name": project.name,
                            "agent_project_imported": True,
                            "agent_return_verified": True,
                            "project_switch_verified": True,
                            "switched_project_name": switch_project.name,
                            "project_switch_isolated": True,
                            "switched_project_first_lesson_verified": True,
                            "original_project_progress_restored": True,
                            "first_lesson_detail_reference_count": len(
                                detail.user_code_refs
                            ),
                            "replay_file": replay_file,
                            "replay_line": replay_line,
                            "course_evidence_context_verified": True,
                            "lesson_review_action_verified": True,
                            "first_lesson_id": first_id,
                            "second_lesson_id": second_id,
                            "first_lesson_state": "archived",
                            "second_lesson_state": resumed_second_state,
                            "transfer_required": True,
                            "transfer_verified": True,
                            "teaching_dock_verified": True,
                            "transfer_scenario": transfer_cue,
                            "settlement_stage_labels": list(settlement.stage_labels),
                            "xp": int(restart_window._total_xp or 0),
                            "mastery_schedule_restart_verified": True,
                            "mastery_concept_count": len(mastery_snapshot),
                            "repair_receipt_restart_verified": True,
                            "replay_trail_verified": True,
                            "replay_trail_day": replay_day_value,
                            "replay_trail_messages": len(day_evidence),
                            "replay_trail_dialogue_count": int(
                                replay_day.get("chat_count") or 0
                            ),
                            "replay_trail_exercise_count": int(
                                replay_day.get("exercise_count") or 0
                            ),
                            "replay_trail_learning_count": int(
                                replay_day.get("learning_count") or 0
                            ),
                            "daily_summary_generated_verified": True,
                            "daily_summary_early_close_reused_worker": True,
                            "daily_summary_restart_open_verified": True,
                            "daily_summary_worker_retired": True,
                            "project_runtime_expected": runtime_expected,
                            "project_runtime_attempts_verified": (
                                runtime_attempts_valid if runtime_expected else False
                            ),
                            "project_runtime_not_applicable_verified": (
                                not runtime_expected and not runtime_attempts
                            ),
                            "project_runtime_attempt_count": len(runtime_attempts),
                            "project_runtime_lesson_ids": [
                                str(attempt["lesson_id"])
                                for attempt in runtime_attempts
                            ],
                            "prefetch_suppressed": list(
                                restart_window._curriculum.prefetch_suppressed
                            ),
                            "restart_resume_entry_verified": True,
                            "restart_resume_direct_lesson_verified": True,
                            "restart_resume_story_deduplicated_verified": True,
                            "same_process_restart_verified": True,
                            "model_key_recovery_verified": True,
                            "separate_process_restart_verified": False,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
        finally:
            if restart_window is not None:
                restart_window.shutdown_startup_workers(wait_ms=30000)
                if restart_window.isVisible():
                    restart_window.close()
                app.processEvents()
            reopened.close()


def run_packaged_live_model_resume_smoke() -> int:
    """Reopen the persisted quest in a second frozen process."""
    import time
    from unittest.mock import patch

    from PySide6.QtCore import QCoreApplication, QEvent, QTimer, Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QTextBrowser

    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.gameful_learning import (
        checkpoint_progress,
        current_quest_brief,
    )
    from debrief.ui.main_window import MainWindow
    from debrief.ui.onboarding_overlay import OnboardingOverlay

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    report_value = os.environ.get("DEBRIEF_QA_JOURNEY_REPORT", "").strip()
    if not data_root_value or not report_value:
        raise RuntimeError("resume smoke requires DEBRIEF_DATA_DIR and journey report")
    data_root = Path(data_root_value).expanduser()
    ui_data_root = data_root / "ui-flow"
    report_path = Path(report_value).expanduser()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("schema") != 1 or not report.get("transfer_verified"):
        raise RuntimeError("resume smoke received an incomplete quest journey report")

    screenshot_value = os.environ.get("DEBRIEF_QA_SCREENSHOT_DIR", "").strip()
    screenshot_root = Path(screenshot_value).expanduser() if screenshot_value else None
    if screenshot_root is not None:
        screenshot_root.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))

    def schedule_for(owner, delay_ms: int, callback) -> None:
        timer = QTimer(owner)
        timer.setSingleShot(True)
        timer.timeout.connect(callback)
        timer.timeout.connect(timer.deleteLater)
        timer.start(delay_ms)

    def wait_until(predicate, message: str, *, timeout_seconds: float = 30.0) -> None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            if predicate():
                return
            time.sleep(0.01)
        raise RuntimeError(message)

    def capture(window: MainWindow, name: str) -> None:
        if screenshot_root is None:
            return
        app.processEvents()
        if not window.grab().save(str(screenshot_root / name)):
            raise RuntimeError(f"failed to capture resumed UI quest evidence: {name}")

    def submit(widget, answer: str) -> None:
        if widget._mcq_buttons:
            choice = answer.strip().upper()
            index = ord(choice[0]) - ord("A") if choice else -1
            if not (0 <= index < len(widget._mcq_buttons)):
                raise RuntimeError(f"invalid resumed UI smoke MCQ answer: {answer}")
            widget._mcq_buttons[index].setChecked(True)
        else:
            if widget._answer_input is None:
                raise RuntimeError("resumed UI smoke exercise has no answer control")
            widget._answer_input.setText(answer)
        widget._submit_btn.click()
        app.processEvents()

    with patch.dict(
        os.environ,
        {
            "APPDATA": str(ui_data_root / "appdata"),
            "DEBRIEF_DATA_DIR": str(ui_data_root),
            "DEBRIEF_LLM_RETRY_BASE_SECONDS": "0.01",
        },
    ):
        project_id = int(report["project_id"])
        project = Path(str(report["project_path"]))
        first_id = str(report["first_lesson_id"])
        second_id = str(report["second_lesson_id"])
        if not project.is_dir():
            raise RuntimeError("resume smoke lost its persisted project")

        config = _qa_config_manager(ui_data_root / "config.json")
        resume_api_key = os.environ.get("DEBRIEF_QA_RELAY_KEY", "").strip()
        if _qa_uses_native_credential_store():
            if config.get("api_key") != resume_api_key:
                raise RuntimeError(
                    "separate process did not restore the GUI-saved macOS Keychain credential"
                )
            if config.api_key_storage_label() != "macOS 钥匙串":
                raise RuntimeError(
                    "separate process lost the macOS Keychain storage state"
                )
        elif resume_api_key:
            config.set("api_key", resume_api_key, save=False)
        db = DB(ui_data_root / "temp" / "debrief.db")
        window = None
        original_refresh = MainWindow._refresh_agents
        MainWindow._refresh_agents = lambda self: None
        try:
            window = MainWindow(config, db)
        except BaseException:
            db.close()
            raise
        finally:
            MainWindow._refresh_agents = original_refresh
        try:
            window._project_root = project
            window._project_id = project_id
            window._concepts = db.list_concepts(project_id)
            window._curriculum = None
            window.resize(1280, 820)
            window.show()
            window._curriculum_ctrl.show_curriculum()
            wait_until(
                lambda: (
                    window._curriculum is not None
                    and window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                    and window._curriculum_view._active_lesson_id is None
                ),
                "separate process did not restore the complete course map",
            )
            restored = curriculum_planner.load_curriculum(project_id)
            states = {
                str(row.get("lesson_id") or ""): row
                for row in db.list_learning_node_states(project_id)
            }
            if report.get("full_course_completed"):
                if restored is None or any(
                    spec.status != "completed" for spec in restored.skeleton
                ):
                    raise RuntimeError(
                        "separate process lost the completed five-quest course"
                    )
                if any(
                    states.get(spec.id, {}).get("state") != "archived"
                    for spec in restored.skeleton
                ):
                    raise RuntimeError(
                        "separate process lost an archived course node"
                    )
                if any(
                    overlay.isVisible()
                    for overlay in window._curriculum_view.findChildren(
                        OnboardingOverlay
                    )
                ):
                    raise RuntimeError(
                        "completed course repeated onboarding after restart"
                    )
                rows = window._curriculum_view._lesson_rows
                if any(
                    rows.get(spec.id) is None
                    or rows[spec.id]._game_state != "archived"
                    for spec in restored.skeleton
                ):
                    raise RuntimeError(
                        "separate process did not render the completed course map"
                    )
                if current_quest_brief(restored.skeleton, states) is not None:
                    raise RuntimeError(
                        "completed course still exposed an unfinished next route"
                    )
                persisted_xp = int(db.get_learning_progress().get("total_xp") or 0)
                expected_xp = int(
                    report.get("post_review_total_xp")
                    if report.get("spaced_review_completed")
                    else report.get("course_total_xp")
                    or 0
                )
                if persisted_xp != expected_xp:
                    raise RuntimeError(
                        "separate process changed the completed course XP"
                    )
                mastery_rows = {
                    str(row.get("concept_name") or ""): row
                    for row in db.get_user_knowledge_for_tree()
                }
                if len(mastery_rows) < int(
                    report.get("course_mastery_concept_count") or 0
                ):
                    raise RuntimeError(
                        "separate process lost completed course mastery"
                    )
                capture(window, "15-process-restarted-complete-course.png")
                report["course_complete_separate_restart_verified"] = True
                report["course_complete_route_closed_verified"] = True
                report["native_credential_store_separate_process_verified"] = (
                    _qa_uses_native_credential_store()
                )
                if report.get("spaced_review_completed"):
                    review_lesson_id = str(
                        report.get("spaced_review_lesson_id") or ""
                    )
                    review_concept = str(
                        report.get("spaced_review_concept") or ""
                    )
                    review_detail = restored.details.get(review_lesson_id)
                    review_exercises = (
                        review_detail.exercises
                        if review_detail is not None
                        else []
                    )
                    completed_reviews = [
                        exercise
                        for exercise in review_exercises
                        if getattr(exercise, "review", False)
                        and str(getattr(exercise, "grade", "") or "") == "correct"
                    ]
                    recovered_review_entries = [
                        entry.get("exercise")
                        for entry in restored.recovery_activity.get(
                            review_lesson_id,
                            [],
                        )
                        if isinstance(entry, dict)
                        and isinstance(entry.get("exercise"), dict)
                    ]
                    completed_reviews.extend(
                        exercise
                        for exercise in recovered_review_entries
                        if exercise.get("review")
                        and str(exercise.get("grade") or "") == "correct"
                    )
                    review_knowledge = mastery_rows.get(review_concept) or {}
                    next_review_due_at = str(
                        review_knowledge.get("next_review_due_at") or ""
                    )
                    if (
                        not review_lesson_id
                        or states.get(review_lesson_id, {}).get("state") != "archived"
                        or not completed_reviews
                        or int(review_knowledge.get("mastery_level") or 0)
                        != int(report.get("spaced_review_mastery_after") or 0)
                        or not next_review_due_at
                        or datetime.fromisoformat(next_review_due_at)
                        <= datetime.now()
                    ):
                        raise RuntimeError(
                            "separate process lost the completed spaced review"
                        )
                    if current_quest_brief(restored.skeleton, states) is not None:
                        raise RuntimeError(
                            "completed spaced review reopened an unfinished route"
                        )
                    capture(window, "18-process-restarted-reviewed-course.png")
                    report["spaced_review_restart_verified"] = True
                    if report.get("course_refresh_history_created"):
                        history_key = str(
                            report.get("course_refresh_history_key") or ""
                        )
                        history_entries = restored.recovery_activity.get(
                            history_key,
                            [],
                        )
                        if (
                            not history_key.startswith("unmapped:")
                            or len(history_entries) != 1
                            or not window._curriculum_view._quest_map
                            ._recovery_archive.isVisible()
                        ):
                            raise RuntimeError(
                                "course refresh history did not survive restart"
                            )
                        persisted_entry = history_entries[0]
                        persisted_exercise = persisted_entry.get("exercise")
                        if (
                            not isinstance(persisted_exercise, dict)
                            or persisted_entry.get("source_lesson_title")
                            != "已经退役的异步入口练习"
                            or persisted_exercise.get("intro")
                            != "原题：为什么入口函数必须等待异步任务？"
                            or persisted_exercise.get("code")
                            != "async def main():\n    await run_agent()"
                            or persisted_exercise.get("user_answer")
                            != "第一行：先进入事件循环。\n第二行：等待任务完成后再退出。"
                        ):
                            raise RuntimeError(
                                "course refresh history lost its original context"
                            )
                        if persisted_xp != int(
                            report.get("course_refresh_history_xp") or -1
                        ):
                            raise RuntimeError(
                                "course refresh history changed XP after restart"
                            )
                        mastery_signature = {
                            name: {
                                "mastery_level": int(
                                    row.get("mastery_level") or 0
                                ),
                                "last_practiced_at": str(
                                    row.get("last_practiced_at") or ""
                                ),
                                "next_review_due_at": str(
                                    row.get("next_review_due_at") or ""
                                ),
                            }
                            for name, row in mastery_rows.items()
                        }
                        if mastery_signature != report.get(
                            "course_refresh_history_mastery"
                        ):
                            raise RuntimeError(
                                "course refresh history changed mastery after restart"
                            )
                        history_scroll = (
                            window._curriculum_view._map_scroll.verticalScrollBar()
                        )
                        history_scroll.setValue(history_scroll.maximum())
                        app.processEvents()
                        capture(
                            window,
                            "20-course-refresh-history-restarted.png",
                        )
                        modal_result: dict[str, str] = {}

                        def inspect_history_dialog() -> None:
                            dialog = QApplication.activeModalWidget()
                            if dialog is None:
                                modal_result["error"] = (
                                    "course refresh history dialog did not open"
                                )
                                return
                            try:
                                browser = dialog.findChild(QTextBrowser)
                                text = browser.toPlainText() if browser is not None else ""
                                required = (
                                    "已经退役的异步入口练习",
                                    "原题：为什么入口函数必须等待异步任务？",
                                    "async def main():",
                                    "第一行：先进入事件循环。",
                                    "第二行：等待任务完成后再退出。",
                                    "证据与解释一致。",
                                )
                                if browser is None or any(
                                    value not in text for value in required
                                ):
                                    modal_result["error"] = (
                                        "course refresh history dialog hid original work"
                                    )
                                elif screenshot_root is not None and not dialog.grab().save(
                                    str(
                                        screenshot_root
                                        / "21-course-refresh-history-detail.png"
                                    )
                                ):
                                    modal_result["error"] = (
                                        "course refresh history dialog capture failed"
                                    )
                            finally:
                                dialog.close()

                        schedule_for(window, 80, inspect_history_dialog)
                        window._curriculum_view._quest_map._recovery_archive._open_archive()
                        if modal_result.get("error"):
                            raise RuntimeError(modal_result["error"])
                        report["course_refresh_history_restart_verified"] = True
                        report["course_refresh_history_detail_verified"] = True
                        report_path.write_text(
                            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8",
                        )
                        print("live model course-refresh history restart smoke passed")
                        return 0

                    retired_lesson_id = "qa-retired-async-entry"
                    retired_spec = curriculum_planner.LessonSpec(
                        id=retired_lesson_id,
                        title="已经退役的异步入口练习",
                        part=4,
                        status="completed",
                    )
                    retired_exercise = curriculum_planner.Exercise(
                        type="predict_output",
                        intro="原题：为什么入口函数必须等待异步任务？",
                        code="async def main():\n    await run_agent()",
                        expected_output="等待任务完成后再退出",
                        user_answer=(
                            "第一行：先进入事件循环。\n"
                            "第二行：等待任务完成后再退出。"
                        ),
                        grade="correct",
                        feedback="证据与解释一致。",
                        graded_at="2026-07-25T20:00:00",
                        checkpoint_role="transfer",
                    )
                    window._curriculum.skeleton.append(retired_spec)
                    window._curriculum.details[retired_lesson_id] = (
                        curriculum_planner.LessonDetail(
                            content_md="旧课程里已经完成、但新路线不再包含的练习。",
                            exercises=[retired_exercise],
                        )
                    )
                    mastery_before_refresh = {
                        name: {
                            "mastery_level": int(row.get("mastery_level") or 0),
                            "last_practiced_at": str(
                                row.get("last_practiced_at") or ""
                            ),
                            "next_review_due_at": str(
                                row.get("next_review_due_at") or ""
                            ),
                        }
                        for name, row in mastery_rows.items()
                    }
                    xp_before_refresh = persisted_xp
                    previous_curriculum = window._curriculum
                    regen_button = window._curriculum_view._regen_btn
                    if not regen_button.isEnabled():
                        raise RuntimeError(
                            "completed course did not expose route regeneration"
                        )
                    regen_button.click()
                    wait_until(
                        lambda: (
                            window._curriculum is not previous_curriculum
                            and not (
                                window._curriculum_worker
                                and window._curriculum_worker.isRunning()
                            )
                            and len(window._curriculum.skeleton) == 5
                            and len(
                                window._curriculum.recovery_activity.get(
                                    f"unmapped:{retired_lesson_id}",
                                    [],
                                )
                            )
                            == 1
                        ),
                        "course regeneration did not publish retired learner work",
                        timeout_seconds=60.0,
                    )
                    refreshed_xp = int(
                        db.get_learning_progress().get("total_xp") or 0
                    )
                    refreshed_mastery = {
                        str(row.get("concept_name") or ""): {
                            "mastery_level": int(row.get("mastery_level") or 0),
                            "last_practiced_at": str(
                                row.get("last_practiced_at") or ""
                            ),
                            "next_review_due_at": str(
                                row.get("next_review_due_at") or ""
                            ),
                        }
                        for row in db.get_user_knowledge_for_tree()
                    }
                    history_key = f"unmapped:{retired_lesson_id}"
                    if (
                        refreshed_xp != xp_before_refresh
                        or refreshed_mastery != mastery_before_refresh
                        or not window._curriculum_view._quest_map
                        ._recovery_archive.isVisible()
                    ):
                        raise RuntimeError(
                            "course regeneration changed progress or hid history"
                        )
                    history_scroll = (
                        window._curriculum_view._map_scroll.verticalScrollBar()
                    )
                    history_scroll.setValue(history_scroll.maximum())
                    app.processEvents()
                    capture(window, "19-course-refresh-history.png")
                    report["course_refresh_history_created"] = True
                    report["course_refresh_history_key"] = history_key
                    report["course_refresh_history_xp"] = refreshed_xp
                    report["course_refresh_history_mastery"] = refreshed_mastery
                    report["course_refresh_progress_preserved"] = True
                    report["course_refresh_history_restart_verified"] = False
                    report["course_refresh_history_detail_verified"] = False
                    report_path.write_text(
                        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    print("live model course-refresh history creation smoke passed")
                    return 0

                concept_occurrences: dict[str, int] = {}
                for spec in restored.skeleton:
                    for concept_name in spec.concept_refs:
                        concept_occurrences[concept_name] = (
                            concept_occurrences.get(concept_name, 0) + 1
                        )
                candidates = [
                    (concept_occurrences.get(concept_name, 0), spec, concept_name)
                    for spec in restored.skeleton
                    for concept_name in spec.concept_refs
                    if 0 < int(
                        (mastery_rows.get(concept_name) or {}).get(
                            "mastery_level"
                        )
                        or 0
                    ) < 3
                ]
                if not candidates:
                    raise RuntimeError(
                        "completed course did not retain a concept eligible for spaced review"
                    )
                _, review_spec, review_concept = min(
                    candidates,
                    key=lambda item: (item[0], restored.skeleton.index(item[1])),
                )
                mastery_before = int(
                    (mastery_rows.get(review_concept) or {}).get("mastery_level")
                    or 0
                )
                forced_due_at = db.schedule_concept_review(
                    project_id,
                    review_concept,
                    mastery_before,
                    practiced_at="2000-01-01T00:00:00",
                )
                if not forced_due_at:
                    raise RuntimeError("spaced review could not advance the QA clock")
                window._curriculum_ctrl._sync_game_states()
                app.processEvents()
                states = {
                    str(row.get("lesson_id") or ""): row
                    for row in db.list_learning_node_states(project_id)
                }
                route = current_quest_brief(restored.skeleton, states)
                review_row = rows.get(review_spec.id)
                if (
                    states.get(review_spec.id, {}).get("state") != "review_due"
                    or route is None
                    or route.lesson_id != review_spec.id
                    or route.state != "review_due"
                    or review_row is None
                    or review_row._game_state != "review_due"
                ):
                    raise RuntimeError(
                        "due concept did not reopen its course node for spaced review"
                    )
                capture(window, "16-spaced-review-due-map.png")

                review_row.clicked.emit(review_spec.id)
                wait_until(
                    lambda: (
                        window._curriculum_view._beat_overlay.is_blocking_beat()
                        and window._curriculum_view._beat_overlay._continue_button.isVisible()
                    ),
                    "spaced review did not open its persisted lesson",
                )
                window._curriculum_view._beat_overlay._continue_button.click()
                wait_until(
                    lambda: (
                        window._curriculum_view._active_lesson_id == review_spec.id
                        and review_spec.id in window._curriculum.details
                        and any(
                            getattr(exercise, "review", False)
                            and not str(getattr(exercise, "grade", "") or "")
                            for exercise in window._curriculum.details[
                                review_spec.id
                            ].exercises
                        )
                    ),
                    "spaced review did not append a delayed-recall checkpoint",
                )
                review_detail = window._curriculum.details[review_spec.id]
                review_index = next(
                    index
                    for index, exercise in enumerate(review_detail.exercises)
                    if getattr(exercise, "review", False)
                    and not str(getattr(exercise, "grade", "") or "")
                )
                review_exercise = review_detail.exercises[review_index]
                lesson_page = window._curriculum_view._lesson_page
                wait_until(
                    lambda: (
                        len(lesson_page._exercise_widgets) > review_index
                        and lesson_page._exercise_widgets[
                            review_index
                        ].isVisibleTo(lesson_page._content)
                        and lesson_page._exercise_widgets[
                            review_index
                        ]._submit_btn.isEnabled()
                    ),
                    "spaced review checkpoint was not actionable",
                )
                submit(
                    lesson_page._exercise_widgets[review_index],
                    review_exercise.expected_output,
                )
                wait_until(
                    lambda: (
                        str(review_exercise.grade or "") == "correct"
                        and db.get_learning_node_state(
                            project_id, review_spec.id
                        ).get("state")
                        == "archived"
                    ),
                    "spaced review did not archive after a correct recall",
                )
                updated_knowledge = {
                    str(row.get("concept_name") or ""): row
                    for row in db.get_user_knowledge_for_tree()
                }.get(review_concept) or {}
                mastery_after = int(
                    updated_knowledge.get("mastery_level") or 0
                )
                next_review_due_at = str(
                    updated_knowledge.get("next_review_due_at") or ""
                )
                if (
                    mastery_after != min(3, mastery_before + 1)
                    or not next_review_due_at
                    or datetime.fromisoformat(next_review_due_at)
                    <= datetime.now()
                ):
                    raise RuntimeError(
                        "spaced review did not schedule its next recall"
                    )
                wait_until(
                    lambda: (
                        window._curriculum_view._beat_overlay.isVisible()
                        and window._curriculum_view._beat_overlay.is_blocking_beat()
                        and getattr(
                            window._curriculum_view._beat_overlay._beat,
                            "kind",
                            "",
                        )
                        == "review_complete"
                        and window._curriculum_view._beat_overlay._continue_button.isVisible()
                    ),
                    "spaced review completion did not provide a clear return",
                )
                capture(window, "17-spaced-review-passed.png")
                window._curriculum_view._beat_overlay._continue_button.click()
                wait_until(
                    lambda: (
                        window._curriculum_view._body_stack.currentWidget()
                        is window._curriculum_view._map_scroll
                        and window._curriculum_view._active_lesson_id is None
                    ),
                    "spaced review did not provide a route back to the course map",
                )
                capture(window, "17a-spaced-review-complete-map.png")
                report["spaced_review_completed"] = True
                report["spaced_review_lesson_id"] = review_spec.id
                report["spaced_review_concept"] = review_concept
                report["spaced_review_mastery_before"] = mastery_before
                report["spaced_review_mastery_after"] = mastery_after
                report["spaced_review_next_due_at"] = next_review_due_at
                report["post_review_total_xp"] = int(
                    db.get_learning_progress().get("total_xp") or 0
                )
                report["spaced_review_restart_verified"] = False
                report_path.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                print("live model spaced-review completion smoke passed")
                return 0
            if restored is None or restored.skeleton[0].status != "completed":
                raise RuntimeError("separate process lost the completed first quest")
            expected_suppressed = {
                str(lesson_id) for lesson_id in report.get("prefetch_suppressed", [])
            }
            if set(restored.prefetch_suppressed) != expected_suppressed:
                raise RuntimeError("separate process lost failed prefetch suppression")
            if states.get(first_id, {}).get("state") != "archived":
                raise RuntimeError("separate process lost the archived first quest")
            second_state = str(states.get(second_id, {}).get("state") or "")
            if second_state != str(report.get("second_lesson_state") or ""):
                raise RuntimeError("separate process restored a different next-quest state")
            if second_state not in {"available", "observing", "predicting"}:
                raise RuntimeError("separate process lost the unlocked next quest")
            if any(
                overlay.isVisible()
                for overlay in window._curriculum_view.findChildren(OnboardingOverlay)
            ):
                raise RuntimeError("separate process repeated completed onboarding")
            rows = window._curriculum_view._lesson_rows
            if rows.get(first_id) is None or rows[first_id]._game_state != "archived":
                raise RuntimeError("separate process did not render the archived lesson")
            if rows.get(second_id) is None or rows[second_id]._game_state == "locked-risk":
                raise RuntimeError("separate process did not render an actionable next lesson")
            if any(rows[spec.id]._game_state != "locked-risk" for spec in restored.skeleton[2:]):
                raise RuntimeError("separate process unlocked later quests out of order")
            route = current_quest_brief(restored.skeleton, states)
            if route is None or route.lesson_id != second_id:
                raise RuntimeError("separate process did not restore the next route")
            if int(window._total_xp or 0) != int(report.get("xp") or 0):
                raise RuntimeError("separate process did not restore the earned XP")
            capture(window, "08-process-restarted-course-map.png")

            previous_curriculum = window._curriculum
            xp_before_refresh = int(db.get_learning_progress().get("total_xp") or 0)
            regen_button = window._curriculum_view._regen_btn
            if not regen_button.isEnabled():
                raise RuntimeError(
                    "in-progress course did not expose route regeneration"
                )
            regen_button.click()
            wait_until(
                lambda: (
                    window._curriculum is not previous_curriculum
                    and not (
                        window._curriculum_worker
                        and window._curriculum_worker.isRunning()
                    )
                    and len(window._curriculum.skeleton) == 5
                ),
                "in-progress course regeneration did not finish",
                timeout_seconds=60.0,
            )
            restored = window._curriculum
            states = {
                str(row.get("lesson_id") or ""): row
                for row in db.list_learning_node_states(project_id)
            }
            rows = window._curriculum_view._lesson_rows
            route = current_quest_brief(restored.skeleton, states)
            recovered_first_work = restored.recovery_activity.get(first_id, [])
            if (
                states.get(first_id, {}).get("state") != "archived"
                or states.get(second_id, {}).get("state")
                not in {"available", "observing", "predicting"}
                or any(
                    states.get(spec.id, {}).get("state") != "locked-risk"
                    for spec in restored.skeleton[2:]
                )
                or route is None
                or route.lesson_id != second_id
                or int(db.get_learning_progress().get("total_xp") or 0)
                != xp_before_refresh
                or rows.get(first_id) is None
                or rows[first_id]._game_state != "archived"
                or rows.get(second_id) is None
                or rows[second_id]._game_state == "locked-risk"
                or not any(
                    isinstance(entry, dict)
                    and isinstance(entry.get("exercise"), dict)
                    and str(entry["exercise"].get("grade") or "") == "correct"
                    for entry in recovered_first_work
                )
            ):
                raise RuntimeError(
                    "in-progress course regeneration lost progress, evidence, or next route"
                )
            if window._status_label.text() != (
                "课程已重新编排 · 学习进度和历史记录已保留"
            ):
                raise RuntimeError(
                    "in-progress course regeneration left an ambiguous status"
                )
            learning_cue = window._curriculum_view._learning_cue
            if (
                learning_cue._expression != "synced"
                or not learning_cue.accessibleDescription().startswith("已同步;")
            ):
                raise RuntimeError(
                    "course regeneration falsely presented route sync as mastery"
                )
            capture(window, "08a-in-progress-course-refreshed.png")
            report["partial_course_refresh_verified"] = True
            report["partial_course_refresh_evidence_preserved"] = True
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            rows[second_id].clicked.emit(second_id)
            wait_until(
                lambda: (
                    window._curriculum_view._active_lesson_id == second_id
                    and len(window._curriculum_view._lesson_page._exercise_widgets) >= 2
                ),
                "separate process could not restore the entered next quest",
            )
            if window._curriculum_view._beat_overlay.isVisible():
                raise RuntimeError("separate process replayed the entered lesson story")
            capture(window, "09-process-restarted-next-quest.png")
            visible_status = window._status_label.text()
            if not visible_status.startswith(
                ("后台准备「", "后台已准备「", "后台暂未准备「", "准备就绪。")
            ):
                raise RuntimeError(
                    "background lesson prefetch was presented as current-page work: "
                    f"{visible_status}"
                )
            next_detail = window._curriculum.details[second_id]
            if [exercise.checkpoint_role for exercise in next_detail.exercises[:2]] != [
                "understanding",
                "transfer",
            ]:
                raise RuntimeError("restored next quest lost its checkpoint contract")
            capture(window, "10-process-restarted-next-lesson.png")
            wait_until(
                lambda: all(
                    not worker.isRunning() for worker in window._lesson_workers.values()
                )
                and not window._status_label.text().startswith("后台准备「"),
                "separate-process lesson prefetch did not settle",
            )
            settled_status = window._status_label.text()
            if not settled_status.startswith(("后台已准备「", "后台暂未准备「", "准备就绪。")):
                raise RuntimeError(
                    "background lesson prefetch left a stale progress status: "
                    f"{settled_status}"
                )
            if any(
                lesson_id in expected_suppressed
                for lesson_id in window._lesson_workers
            ):
                raise RuntimeError("separate process repeated a suppressed lesson prefetch")

            completed_lesson_ids: list[str] = []
            semantic_await_grade_verified = False
            remaining_specs = list(window._curriculum.skeleton[1:])
            for lesson_position, spec in enumerate(remaining_specs, start=2):
                lesson_id = spec.id
                if lesson_position > 2:
                    wait_until(
                        lambda lesson_id=lesson_id: (
                            window._curriculum_view._active_lesson_id == lesson_id
                            and window._curriculum_view._beat_overlay.is_blocking_beat()
                            and window._curriculum_view._beat_overlay._continue_button.isVisible()
                        ),
                        f"course journey did not open lesson {lesson_position}",
                    )
                    beat = window._curriculum_view._beat_overlay._beat
                    if beat is None or beat.kind != "story_intro":
                        raise RuntimeError(
                            f"lesson {lesson_position} skipped its story introduction"
                        )
                    window._curriculum_view._beat_overlay._continue_button.click()
                wait_until(
                    lambda lesson_id=lesson_id: (
                        window._curriculum_view._active_lesson_id == lesson_id
                        and lesson_id in window._curriculum.details
                        and len(
                            window._curriculum_view._lesson_page._exercise_widgets
                        )
                        >= 2
                    ),
                    f"course journey could not enter lesson {lesson_position}",
                )
                detail = window._curriculum.details[lesson_id]
                if [
                    exercise.checkpoint_role for exercise in detail.exercises[:2]
                ] != ["understanding", "transfer"]:
                    raise RuntimeError(
                        f"lesson {lesson_position} lost its checkpoint contract"
                    )
                lesson_page = window._curriculum_view._lesson_page
                teaching_gate = lesson_page._teaching_gate
                if (
                    teaching_gate is None
                    or not teaching_gate.isVisibleTo(lesson_page._content)
                    or any(
                        widget.isVisibleTo(lesson_page._content)
                        for widget in lesson_page._exercise_widgets
                    )
                ):
                    raise RuntimeError(
                        f"lesson {lesson_position} exposed assessment before teaching"
                    )
                lesson_page._cockpit._primary_button.click()
                app.processEvents()
                teaching_gate._start_button.click()
                wait_until(
                    lambda: (
                        lesson_page._teaching_complete
                        and not teaching_gate.isVisibleTo(lesson_page._content)
                        and lesson_page._exercise_widgets[0].isVisibleTo(
                            lesson_page._content
                        )
                        and lesson_page._exercise_widgets[0]._submit_btn.isEnabled()
                    ),
                    f"lesson {lesson_position} did not finish its teaching gate",
                )
                if lesson_position == 2:
                    persisted_run = (
                        db.get_learning_quest_run(project_id, lesson_id) or {}
                    )
                    if persisted_run.get("beat") != "checkpoint_ready":
                        raise RuntimeError(
                            "teaching handoff was not persisted before recovery"
                        )
                    window._curriculum_view.set_game_states([])
                    window._curriculum_ctrl._sync_game_states()
                    window._curriculum_view.show_lesson(lesson_id)
                    lesson_page = window._curriculum_view._lesson_page
                    teaching_gate = lesson_page._teaching_gate
                    if (
                        not lesson_page._teaching_complete
                        or teaching_gate is None
                        or teaching_gate.isVisibleTo(lesson_page._content)
                        or not lesson_page._exercise_widgets[0].isVisibleTo(
                            lesson_page._content
                        )
                        or not lesson_page._exercise_widgets[0]._submit_btn.isEnabled()
                    ):
                        raise RuntimeError(
                            "persisted teaching handoff did not restore the first checkpoint"
                        )
                    capture(window, "10a-teaching-checkpoint-restored.png")
                    report["teaching_checkpoint_restart_verified"] = True
                    report_path.write_text(
                        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                for checkpoint_index, exercise in enumerate(
                    detail.exercises[:2]
                ):
                    widget = lesson_page._exercise_widgets[checkpoint_index]
                    answer = exercise.expected_output
                    if (
                        checkpoint_index == 0
                        and "await" in {
                            str(concept).strip().casefold()
                            for concept in spec.concept_refs
                        }
                    ):
                        answer = (
                            "await 会暂停当前异步任务，等右侧任务的结果回来"
                            "交给接收变量，再从下一步继续。"
                        )
                    submit(widget, answer)
                    wait_until(
                        lambda exercise=exercise, widget=widget: (
                            exercise.grade == "correct"
                            and widget._execution_theatre._trace is not None
                            and widget._execution_theatre._trace.grade == "correct"
                        ),
                        (
                            f"lesson {lesson_position} checkpoint "
                            f"{checkpoint_index + 1} did not pass"
                        ),
                    )
                    expected_next_action = (
                        "完成本关"
                        if checkpoint_index == len(detail.exercises[:2]) - 1
                        else "进入迁移验证"
                    )
                    if widget._submit_btn.text() != expected_next_action:
                        raise RuntimeError(
                            "UI quest did not name the next learning action: "
                            f"expected={expected_next_action!r}, "
                            f"actual={widget._submit_btn.text()!r}"
                        )
                    if lesson_position == 2 and checkpoint_index == 0:
                        wait_until(
                            lambda: (
                                window._curriculum_view._beat_overlay.isVisible()
                                and window._curriculum_view._beat_overlay
                                .uses_transient_feedback()
                                and window._curriculum_view._beat_overlay._progress >= 1.0
                                and window._curriculum_view._beat_overlay
                                ._auto_dismiss_timer.isActive()
                                and window._curriculum_view._beat_overlay.testAttribute(
                                    Qt.WidgetAttribute.WA_TransparentForMouseEvents
                                )
                                and getattr(
                                    window._curriculum_view._beat_overlay._beat,
                                    "kind",
                                    "",
                                )
                                in {"checkpoint_clear", "correct_chain", "repair_complete"}
                            ),
                            "UI quest did not show its non-blocking correct feedback",
                        )
                        capture(window, "12b-checkpoint-clear-feedback.png")
                    if answer != exercise.expected_output:
                        if exercise.user_answer != answer:
                            raise RuntimeError(
                                "semantic await answer was not preserved after grading"
                            )
                        semantic_await_grade_verified = True
                        capture(window, "12a-semantic-await-grade.png")
                    if checkpoint_index == 0:
                        widget._submit_btn.click()
                        wait_until(
                            lambda: (
                                lesson_page._exercise_widgets[1].isVisibleTo(
                                    lesson_page._content
                                )
                                and lesson_page._exercise_widgets[1]._submit_btn.isEnabled()
                            ),
                            (
                                f"lesson {lesson_position} did not advance "
                                "to its transfer checkpoint"
                            ),
                        )
                wait_until(
                    lambda: (
                        checkpoint_progress(detail.exercises).complete
                        and lesson_page._action_dock._next_btn.isEnabled()
                    ),
                    f"lesson {lesson_position} did not enable settlement",
                )
                lesson_page._action_dock._next_btn.click()
                wait_until(
                    lambda lesson_id=lesson_id: (
                        next(
                            item
                            for item in window._curriculum.skeleton
                            if item.id == lesson_id
                        ).status
                        == "completed"
                        and window._curriculum_view._beat_overlay.is_blocking_beat()
                        and window._curriculum_view._beat_overlay._continue_button.isVisible()
                    ),
                    f"lesson {lesson_position} did not expose settlement",
                )
                course_complete = lesson_position == len(
                    window._curriculum.skeleton
                )
                if window._quest_celebration.isVisible():
                    if lesson_position == 2:
                        capture(window, "11-part-complete-celebration.png")
                    elif course_complete:
                        capture(window, "13-course-complete-celebration.png")
                    window._quest_celebration.dismiss()
                    app.processEvents()
                settlement = window._curriculum_view._beat_overlay._beat
                expected_action = (
                    "查看完成路线" if course_complete else "继续下一关"
                )
                if (
                    settlement is None
                    or settlement.kind != "lesson_complete"
                    or settlement.action_label != expected_action
                ):
                    raise RuntimeError(
                        f"lesson {lesson_position} rendered the wrong settlement action"
                    )
                latest_states = {
                    str(row.get("lesson_id") or ""): row
                    for row in db.list_learning_node_states(project_id)
                }
                completed_prefix = window._curriculum.skeleton[:lesson_position]
                if any(
                    latest_states.get(item.id, {}).get("state") != "archived"
                    for item in completed_prefix
                ):
                    raise RuntimeError(
                        f"lesson {lesson_position} did not archive its completed prefix"
                    )
                later_specs = window._curriculum.skeleton[lesson_position:]
                if later_specs:
                    if (
                        latest_states.get(later_specs[0].id, {}).get("state")
                        != "available"
                    ):
                        raise RuntimeError(
                            f"lesson {lesson_position} did not unlock only its next node"
                        )
                    if any(
                        latest_states.get(item.id, {}).get("state")
                        != "locked-risk"
                        for item in later_specs[1:]
                    ):
                        raise RuntimeError(
                            f"lesson {lesson_position} unlocked later nodes out of order"
                        )
                quest_run = db.get_learning_quest_run(project_id, lesson_id) or {}
                if quest_run.get("beat") != "lesson_complete":
                    raise RuntimeError(
                        f"lesson {lesson_position} did not persist its completion receipt"
                    )
                if lesson_position == 2:
                    capture(window, "12-lesson-02-settlement.png")
                elif course_complete:
                    capture(window, "14-course-complete-settlement.png")
                completed_lesson_ids.append(lesson_id)
                window._curriculum_view._beat_overlay._continue_button.click()
                if course_complete:
                    wait_until(
                        lambda: (
                            window._curriculum_view._body_stack.currentWidget()
                            is window._curriculum_view._map_scroll
                            and window._curriculum_view._active_lesson_id is None
                            and all(
                                row._game_state == "archived"
                                for row in window._curriculum_view._lesson_rows.values()
                            )
                        ),
                        "completed course did not return to its archived map",
                    )
                    completion_dock = window._curriculum_view._quest_map._launch_dock
                    if (
                        completion_dock.isHidden()
                        or completion_dock._start_button.text()
                        != "查看复盘轨迹"
                        or "复习到期后" not in completion_dock._meta.text()
                    ):
                        raise RuntimeError(
                            "completed course did not expose its durable results handoff"
                        )
                    capture(window, "14a-complete-course-map.png")
                    completion_dock._start_button.click()
                    wait_until(
                        lambda: (
                            window._calendar_panel is not None
                            and window._stack.currentWidget()
                            is window._calendar_panel
                        ),
                        "completed course results handoff did not open replay history",
                    )
                    capture(window, "14b-course-results-handoff.png")
                    window._on_navigation_selected("curriculum")
                    wait_until(
                        lambda: (
                            window._stack.currentWidget()
                            is window._curriculum_view
                        ),
                        "course results handoff could not return to the course map",
                    )
                    report["course_complete_results_entry_verified"] = True

            final_curriculum = curriculum_planner.load_curriculum(project_id)
            final_states = {
                str(row.get("lesson_id") or ""): row
                for row in db.list_learning_node_states(project_id)
            }
            if final_curriculum is None or any(
                spec.status != "completed" for spec in final_curriculum.skeleton
            ):
                raise RuntimeError("five-quest journey did not persist course completion")
            if current_quest_brief(final_curriculum.skeleton, final_states) is not None:
                raise RuntimeError("completed five-quest journey retained a next route")
            if completed_lesson_ids != [
                spec.id for spec in final_curriculum.skeleton[1:]
            ]:
                raise RuntimeError("five-quest journey completed lessons out of order")
            course_concepts = list(dict.fromkeys(
                concept
                for spec in final_curriculum.skeleton
                for concept in spec.concept_refs
                if concept
            ))
            knowledge_by_name = {
                str(row.get("concept_name") or ""): row
                for row in db.get_user_knowledge_for_tree()
            }
            for concept_name in course_concepts:
                row = knowledge_by_name.get(concept_name)
                if (
                    row is None
                    or int(row.get("mastery_level") or 0) <= 0
                    or not str(row.get("last_practiced_at") or "")
                    or not str(row.get("next_review_due_at") or "")
                ):
                    raise RuntimeError(
                        f"completed course lost review evidence for {concept_name}"
                    )
            course_total_xp = int(
                db.get_learning_progress().get("total_xp") or 0
            )
            if course_total_xp < int(report.get("xp") or 0) + 120:
                raise RuntimeError("five-quest journey did not award each remaining quest")
            if int(window._total_xp or 0) != course_total_xp:
                raise RuntimeError("completed course UI and database XP diverged")
            if not window.shutdown_startup_workers(wait_ms=30000):
                raise RuntimeError("separate-process workers did not stop cleanly")

            report["separate_process_restart_verified"] = True
            report["next_quest_entered"] = True
            report["next_quest_checkpoint_roles"] = [
                exercise.checkpoint_role for exercise in next_detail.exercises[:2]
            ]
            report["failed_prefetch_not_repeated"] = True
            report["background_prefetch_status_scoped"] = True
            report["background_prefetch_status_settled"] = True
            report["native_credential_store_separate_process_verified"] = (
                _qa_uses_native_credential_store()
            )
            report["full_course_completed"] = True
            report["completed_lesson_ids"] = [
                spec.id for spec in final_curriculum.skeleton
            ]
            report["completed_lesson_count"] = len(final_curriculum.skeleton)
            report["course_complete_settlement_verified"] = True
            report["course_complete_map_verified"] = True
            report["course_complete_results_entry_verified"] = bool(
                report.get("course_complete_results_entry_verified")
            )
            report["course_total_xp"] = course_total_xp
            report["course_mastery_concept_count"] = len(course_concepts)
            report["course_review_schedule_verified"] = True
            report["semantic_await_grade_verified"] = (
                semantic_await_grade_verified
            )
            report["course_complete_separate_restart_verified"] = False
            report["course_complete_route_closed_verified"] = False
            report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        finally:
            if window is not None:
                window.shutdown_startup_workers(wait_ms=30000)
                if window.isVisible():
                    window.close()
                app.processEvents()
            db.close()

    print("live model separate-process resume smoke passed")
    return 0


def run_packaged_lesson_draft_save_smoke() -> int:
    """Write editable lesson drafts from one frozen process, then exit."""
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        save_curriculum,
    )

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    report_value = os.environ.get("DEBRIEF_QA_DRAFT_REPORT", "").strip()
    if not data_root_value or not report_value:
        raise RuntimeError(
            "draft save smoke requires DEBRIEF_DATA_DIR and "
            "DEBRIEF_QA_DRAFT_REPORT"
        )
    data_root = Path(data_root_value).expanduser()
    project = data_root / "draft-resume-project"
    project.mkdir(parents=True, exist_ok=True)
    (project / "app.py").write_text(
        "def main():\n    return 'ready'\n",
        encoding="utf-8",
    )
    db = DB(data_root / "temp" / "debrief.db")
    try:
        project_id = db.upsert_project(str(project), project.name)
        lesson_id = "lesson-draft-resume"
        text_draft = "先定位 main，再沿调用关系向下追踪"
        choice_draft = "B"
        practice_draft = (
            "def main():\n"
            "    route = ['memory', 'evidence', 'review']\n"
            "    return route\n"
        )
        curriculum = Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at=datetime.now().isoformat(),
            language="Python",
            skeleton=[
                LessonSpec(
                    id=lesson_id,
                    title="从程序入口理解执行顺序",
                    status="current",
                )
            ],
            details={
                lesson_id: LessonDetail(
                    content_md="先阅读项目入口证据，再进入两个检查点。",
                    exercises=[
                        Exercise(
                            type="describe_state",
                            intro="程序从哪里开始？",
                            draft_answer=text_draft,
                            checkpoint_role="understanding",
                        ),
                        Exercise(
                            type="mcq",
                            intro="哪一步发生在入口之后？",
                            options=["读取返回值", "调用下一层函数"],
                            draft_answer=choice_draft,
                            checkpoint_role="transfer",
                        ),
                    ],
                )
            },
        )
        if not save_curriculum(curriculum):
            raise RuntimeError("draft save smoke could not persist the course")
        db.upsert_practice_draft(project_id, "Python", practice_draft)
        report = {
            "schema": 1,
            "project_id": project_id,
            "project_path": str(project),
            "lesson_id": lesson_id,
            "text_draft": text_draft,
            "choice_draft": choice_draft,
            "practice_draft": practice_draft,
            "writer_process_completed": True,
            "reader_process_completed": False,
        }
        report_path = Path(report_value).expanduser()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    finally:
        db.close()
    print("lesson draft writer smoke passed")
    return 0


def run_packaged_lesson_draft_resume_smoke() -> int:
    """Restore editable drafts in a second frozen process and render the lesson."""
    import time

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.ui.main_window import MainWindow
    from debrief.ui.onboarding_overlay import mark_seen

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    report_value = os.environ.get("DEBRIEF_QA_DRAFT_REPORT", "").strip()
    if not data_root_value or not report_value:
        raise RuntimeError(
            "draft resume smoke requires DEBRIEF_DATA_DIR and "
            "DEBRIEF_QA_DRAFT_REPORT"
        )
    data_root = Path(data_root_value).expanduser()
    report_path = Path(report_value).expanduser()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("schema") != 1 or not report.get("writer_process_completed"):
        raise RuntimeError("draft resume smoke received an incomplete writer report")

    project_id = int(report["project_id"])
    project = Path(str(report["project_path"]))
    lesson_id = str(report["lesson_id"])
    text_draft = str(report["text_draft"])
    choice_draft = str(report["choice_draft"])
    practice_draft = str(report["practice_draft"])
    restored = curriculum_planner.load_curriculum(
        project_id,
        expected_project_path=project,
    )
    if restored is None:
        raise RuntimeError("draft resume smoke lost the persisted course")

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    config = _qa_config_manager(data_root / "config.json")
    db = DB(data_root / "temp" / "debrief.db")
    window = None
    original_refresh = MainWindow._refresh_agents
    MainWindow._refresh_agents = lambda self: None
    try:
        window = MainWindow(config, db, restore_workspace=False)
    except BaseException:
        db.close()
        raise
    finally:
        MainWindow._refresh_agents = original_refresh
    try:
        window._project_id = project_id
        window._project_root = project
        window._concepts = db.list_concepts(project_id)
        window._curriculum = restored
        window.resize(1280, 820)
        window.show()
        window._curriculum_view.set_project_context(project)
        mark_seen()
        window._curriculum_view.set_curriculum(restored)
        window._show_page(window._curriculum_view)
        window._curriculum_view.show_lesson(lesson_id)

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            page = window._curriculum_view._lesson_page
            if page._lesson_id == lesson_id and len(page._exercise_widgets) == 2:
                break
            time.sleep(0.01)
        else:
            raise RuntimeError("draft resume smoke did not render the lesson")

        page = window._curriculum_view._lesson_page
        text_widget, choice_widget = page._exercise_widgets
        text_value = (
            text_widget._answer_input.text()
            if text_widget._answer_input is not None
            else ""
        )
        selected_choice = next(
            (
                chr(ord("A") + index)
                for index, button in enumerate(choice_widget._mcq_buttons)
                if button.isChecked()
            ),
            "",
        )
        exercises = restored.details[lesson_id].exercises
        if text_value != text_draft or selected_choice != choice_draft:
            raise RuntimeError("draft resume smoke restored different visible answers")
        if (
            any(exercise.user_answer or exercise.grade for exercise in exercises)
            or text_widget._submitted_answer
            or choice_widget._submitted_answer
        ):
            raise RuntimeError("draft resume smoke changed a draft into a submission")
        if page._teaching_complete or page._teaching_gate is None:
            raise RuntimeError("draft resume smoke skipped the teaching gate")

        page._open_first_checkpoint()
        page._scroll_to_widget(text_widget, top_margin=18)
        for _ in range(20):
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.01)

        screenshot_value = os.environ.get(
            "DEBRIEF_QA_SCREENSHOT_DIR",
            "",
        ).strip()
        if screenshot_value:
            screenshot = (
                Path(screenshot_value).expanduser()
                / "01f-draft-restored-after-process-restart.png"
            )
            screenshot.parent.mkdir(parents=True, exist_ok=True)
            app.processEvents()
            if not window.grab().save(str(screenshot)):
                raise RuntimeError("draft resume smoke could not capture its UI")

        window._show_page(window._split_view)
        window._toggle_evidence_tool("practice")
        for _ in range(20):
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.01)
        practice_value = window._exercise.current_code()
        if practice_value != practice_draft:
            raise RuntimeError(
                "draft resume smoke restored different practice code"
            )
        if screenshot_value:
            practice_screenshot = (
                Path(screenshot_value).expanduser()
                / "01g-practice-draft-restored-after-process-restart.png"
            )
            app.processEvents()
            if not window.grab().save(str(practice_screenshot)):
                raise RuntimeError(
                    "draft resume smoke could not capture practice draft UI"
                )

        report["reader_process_completed"] = True
        report["draft_separate_process_restart_verified"] = True
        report["draft_teaching_gate_preserved"] = True
        report["practice_draft_separate_process_restart_verified"] = True
        report["text_draft_restored"] = text_value
        report["choice_draft_restored"] = selected_choice
        report["practice_draft_restored"] = practice_value
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    finally:
        if window is not None:
            window.shutdown_startup_workers(wait_ms=30000)
            if window.isVisible():
                window.close()
            app.processEvents()
        db.close()
    print("lesson draft reader smoke passed")
    return 0


def run_packaged_live_model_flow_smoke() -> int:
    """Run real model discovery, SSE generation, lesson, and grading in the bundle."""
    api_base = _qa_relay_base(os.environ.get("DEBRIEF_QA_RELAY_BASE", ""))
    api_key = os.environ.get("DEBRIEF_QA_RELAY_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DEBRIEF_QA_RELAY_KEY is required")
    asyncio.run(_exercise_live_model_flow(api_base, api_key))
    _exercise_live_model_ui_quest(api_base, api_key)
    print("live model flow smoke passed")
    return 0

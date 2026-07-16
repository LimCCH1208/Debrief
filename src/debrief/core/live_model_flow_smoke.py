"""Frozen-app acceptance for the real provider-neutral teaching pipeline."""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from .llm_router import LLMConfig, LLMRouter
from .model_catalog import ModelCatalog, runtime_api_base, validate_api_base


_QA_MODEL_ID = "debrief-qa-teacher"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _qa_relay_base(value: str) -> str:
    base = validate_api_base(value)
    parsed = urlparse(base)
    if (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS:
        raise RuntimeError("live model flow smoke only accepts a loopback relay")
    if parsed.path.rstrip("/") != "/v1":
        raise RuntimeError("live model flow smoke relay must end with /v1")
    return base


async def _exercise_live_model_flow(api_base: str, api_key: str) -> None:
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import (
        generate_lesson_detail,
        generate_retry_exercise,
        generate_skeleton,
        grade_exercise,
        lesson_detail_quality_issues,
        load_curriculum,
        save_curriculum,
    )
    from debrief.engine.gameful_learning import (
        checkpoint_progress,
        current_quest_brief,
        micro_goal_for,
    )

    discovered = ModelCatalog().discover("relay", api_base, api_key, timeout=5.0)
    option = next(
        (candidate for candidate in discovered.models if candidate.model_id == _QA_MODEL_ID),
        None,
    )
    if option is None:
        raise RuntimeError("QA relay model discovery did not return the expected model")

    progress_events: list[dict] = []
    router = LLMRouter(
        LLMConfig(
            model=option.routing_model,
            api_key=api_key,
            api_base=runtime_api_base(discovered.provider_id, api_base),
            max_tokens=16000,
            temperature=0.0,
        )
    )

    data_root_value = os.environ.get("DEBRIEF_DATA_DIR", "").strip()
    if not data_root_value:
        raise RuntimeError("DEBRIEF_DATA_DIR is required for isolated live model smoke")
    data_root = Path(data_root_value).expanduser()

    with tempfile.TemporaryDirectory(prefix="debrief-live-model-") as project_dir:
        project = Path(project_dir)
        (project / "app.py").write_text(
            "async def build_route(agent, project):\n"
            "    trace = await agent.read_history(project)\n"
            "    return trace\n",
            encoding="utf-8",
        )
        db_path = data_root / "temp" / "debrief.db"
        db = DB(db_path)
        project_id = db.upsert_project(str(project), project.name)
        try:
            curriculum = await generate_skeleton(
                router,
                project_id=project_id,
                project_path=str(project),
                concepts=[
                    {"name": "entry_point", "kind": "structure"},
                    {"name": "async", "kind": "syntax"},
                    {"name": "await", "kind": "syntax"},
                ],
                progress=progress_events.append,
            )
        except BaseException:
            db.close()
            raise
        if curriculum is None or len(curriculum.skeleton) < 5:
            db.close()
            raise RuntimeError("live model flow did not generate a complete course map")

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
        finally:
            reopened.close()

    tasks = {str(event.get("task") or "") for event in progress_events}
    missing = {"skeleton", "lesson_detail", "grade", "retry"} - tasks
    if missing:
        raise RuntimeError(f"live model flow missed backend progress tasks: {sorted(missing)}")
    if not any(event.get("model") == option.routing_model for event in progress_events):
        raise RuntimeError("live model flow progress did not expose the active model")


def run_packaged_live_model_flow_smoke() -> int:
    """Run real model discovery, SSE generation, lesson, and grading in the bundle."""
    api_base = _qa_relay_base(os.environ.get("DEBRIEF_QA_RELAY_BASE", ""))
    api_key = os.environ.get("DEBRIEF_QA_RELAY_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DEBRIEF_QA_RELAY_KEY is required")
    asyncio.run(_exercise_live_model_flow(api_base, api_key))
    print("live model flow smoke passed")
    return 0

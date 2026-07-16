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
    from debrief.engine.curriculum_planner import (
        generate_lesson_detail,
        generate_skeleton,
        grade_exercise,
        lesson_detail_quality_issues,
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

    with tempfile.TemporaryDirectory(prefix="debrief-live-model-") as project_dir:
        project = Path(project_dir)
        (project / "app.py").write_text(
            "async def build_route(agent, project):\n"
            "    trace = await agent.read_history(project)\n"
            "    return trace\n",
            encoding="utf-8",
        )
        curriculum = await generate_skeleton(
            router,
            project_id=871001,
            project_path=str(project),
            concepts=[
                {"name": "entry_point", "kind": "structure"},
                {"name": "async", "kind": "syntax"},
                {"name": "await", "kind": "syntax"},
            ],
            progress=progress_events.append,
        )
        if curriculum is None or len(curriculum.skeleton) < 5:
            raise RuntimeError("live model flow did not generate a complete course map")

        first = curriculum.skeleton[0]
        detail = await generate_lesson_detail(
            router,
            curriculum,
            first.id,
            progress=progress_events.append,
        )
        if detail is None or len(detail.exercises) < 2:
            raise RuntimeError("live model flow did not generate a complete first lesson")
        issues = lesson_detail_quality_issues(detail, first)
        if issues:
            raise RuntimeError(f"live model lesson failed quality gate: {'; '.join(issues)}")

        grade, feedback = await grade_exercise(
            router,
            detail.exercises[0],
            "__debrief_deliberately_wrong_answer__",
            progress=progress_events.append,
        )
        if grade != "wrong" or not feedback.strip():
            raise RuntimeError("live model flow did not return a usable exercise grade")

    tasks = {str(event.get("task") or "") for event in progress_events}
    missing = {"skeleton", "lesson_detail", "grade"} - tasks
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

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from debrief.app.chat_controller import (
    ChatController,
    _snapshot_task_router as snapshot_chat_router,
)
from debrief.app.workers import (
    CurriculumSkeletonWorker,
    DailySummaryWorker,
    DebtWorker,
    ExerciseRetryWorker,
    GradeWorker,
    LessonDetailWorker,
    TaglineWorker,
)
from debrief.core.llm_router import LLMConfig, LLMRouter
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)


def test_model_tasks_freeze_provider_configuration_at_construction() -> None:
    router = LLMRouter(LLMConfig(
        model="openai/original-model",
        api_key="original-key",
        api_base="https://relay.example/v1",
        max_tokens=4096,
        model_max_output_tokens=2048,
        temperature=0.2,
    ))
    workers = [
        TaglineWorker(router, []),
        DebtWorker(router, [], "project"),
        CurriculumSkeletonWorker(router, 1, "/project", [], None),
        LessonDetailWorker(router, None, "lesson-1", None),
        GradeWorker(router, "lesson-1#0", object(), "answer"),
        ExerciseRetryWorker(
            router,
            "lesson-1#0",
            None,
            "lesson-1",
            object(),
            "answer",
            "feedback",
        ),
        DailySummaryWorker(router, "2026-07-17", []),
    ]
    chat_router = snapshot_chat_router(router)

    router.update_config(LLMConfig(
        model="anthropic/new-model",
        api_key="new-key",
        api_base="https://api.anthropic.com",
    ))

    task_routers = [worker._router for worker in workers] + [chat_router]
    assert all(item is not router for item in task_routers)
    assert all(item.config.model == "openai/original-model" for item in task_routers)
    assert all(item.config.api_key == "original-key" for item in task_routers)
    assert all(item.config.api_base == "https://relay.example/v1" for item in task_routers)
    assert all(item.config.max_tokens == 4096 for item in task_routers)
    assert all(item.config.model_max_output_tokens == 2048 for item in task_routers)
    assert all(item.config.temperature == 0.2 for item in task_routers)


def test_router_snapshot_has_an_independent_config_object() -> None:
    router = LLMRouter(LLMConfig(model="openai/selected", api_key="secret"))
    snapshot = router.snapshot()

    assert snapshot is not router
    assert snapshot.config is not router.config
    router.config.model = "openai/changed"
    router.config.api_key = "changed-secret"

    assert snapshot.config.model == "openai/selected"
    assert snapshot.config.api_key == "secret"


def test_grade_worker_persists_result_receipt_before_emitting_success(tmp_path) -> None:
    from debrief.data.db import DB

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    router = LLMRouter(LLMConfig(
        model="openai/grade-model",
        provider="relay",
        api_key="secret",
        api_base="https://relay.example/v1",
    ))
    worker = GradeWorker(router, "lesson-1#0", object(), "answer")
    worker.configure_result_receipt(
        db,
        project_id=project_id,
        exercise_sha256="exercise-sha",
        answer_sha256="answer-sha",
    )
    observed: list[dict | None] = []
    worker.finished_ok.connect(
        lambda *_args: observed.append(
            db.get_grade_result_receipt(project_id, "lesson-1#0")
        )
    )

    worker._on_ok(("correct", "判断正确"))

    assert observed and observed[0] is not None
    assert observed[0]["grade"] == "correct"
    assert observed[0]["model_route"] == "relay:openai/grade-model"
    db.close()


def test_curriculum_workers_defer_cache_writes_to_the_controller(monkeypatch) -> None:
    from debrief.engine import curriculum_planner

    calls: list[tuple[str, object, dict]] = []

    async def generate_skeleton(*args, **kwargs):
        calls.append(("skeleton", None, kwargs))
        return object()

    async def generate_lesson_detail(_router, curriculum, *_args, **kwargs):
        calls.append(("lesson", curriculum, kwargs))
        return object()

    monkeypatch.setattr(
        curriculum_planner,
        "generate_skeleton",
        generate_skeleton,
    )
    monkeypatch.setattr(
        curriculum_planner,
        "generate_lesson_detail",
        generate_lesson_detail,
    )
    router = LLMRouter(LLMConfig(model="openai/model", api_key="secret"))
    curriculum = SimpleNamespace(details={})
    skeleton_worker = CurriculumSkeletonWorker(router, 1, "/project", [], None)
    lesson_worker = LessonDetailWorker(router, curriculum, "lesson-1", None)

    asyncio.run(skeleton_worker._work())
    asyncio.run(lesson_worker._work())

    assert calls[0][2]["persist"] is False
    assert calls[1][2]["persist"] is False
    assert calls[1][1] is not curriculum


def test_chat_stream_keeps_the_model_selected_when_the_stream_was_created(
    monkeypatch,
) -> None:
    captured_request: dict = {}

    async def fake_completion(**kwargs):
        captured_request.update(kwargs)

        async def chunks():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="完成"))]
            )

        return chunks()

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )

    class _ChatPanel:
        def set_stream_mode(self, mode: str) -> None:
            self.mode = mode

        def start_stream(self, builder, *, model: str) -> None:
            self.builder = builder
            self.model = model

    endpoint = "https://relay.example/v1"
    router = LLMRouter(LLMConfig(
        model="openai/original-model",
        api_key="original-key",
        api_base=endpoint,
        data_endpoint=endpoint,
        remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_consent_scope=remote_data_scope("relay", endpoint),
    ))
    chat_panel = _ChatPanel()
    mw = SimpleNamespace(
        _current_ctx=SimpleNamespace(file_rel="app.py", line=1, line_text="value = 1"),
        _chat_panel=chat_panel,
        _code_panel=SimpleNamespace(current_file_lines=lambda: ["value = 1"]),
        _db=SimpleNamespace(),
        _project_id=None,
        _current_session_id=None,
        _concepts=[],
        _cfg={
            "api_key": "original-key",
            "provider": "relay",
            "api_base": endpoint,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope("relay", endpoint),
        },
        _router=router,
    )

    ChatController(mw).send_to_llm("这一行做什么？")
    router.update_config(LLMConfig(
        model="anthropic/new-model",
        api_key="new-key",
        api_base="https://api.anthropic.com",
    ))

    async def consume() -> None:
        async for _ in chat_panel.builder(None):
            pass

    asyncio.run(consume())

    assert chat_panel.model == "openai/original-model"
    assert captured_request["model"] == "openai/original-model"
    assert captured_request["api_key"] == "original-key"
    assert captured_request["api_base"] == "https://relay.example/v1"

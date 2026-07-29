from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest


@dataclass
class _Config:
    model: str = "anthropic/claude-opus-4-6"


class _HTTPError(RuntimeError):
    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class _FailingRouter:
    def __init__(self, error: BaseException):
        self.config = _Config()
        self.error = error
        self.calls = 0

    async def ask_with_messages(self, *_args, **_kwargs):
        self.calls += 1
        raise self.error
        yield "never"


class _StreamingRouter:
    def __init__(self, chunks: list[str]):
        self.config = _Config()
        self.chunks = chunks
        self.calls = 0

    async def ask_with_messages(self, *_args, **_kwargs):
        self.calls += 1
        for chunk in self.chunks:
            yield chunk


def test_curriculum_keeps_the_selected_deepseek_model() -> None:
    from debrief.engine.curriculum_planner import _fast_model_for

    router = _StreamingRouter([])
    router.config.model = "deepseek/deepseek-v4-pro"

    assert _fast_model_for(router) == "deepseek/deepseek-v4-pro"


def test_skeleton_harness_rejects_unstable_route_topology() -> None:
    from debrief.engine.curriculum_planner import _skeleton_payload_issues

    issues = _skeleton_payload_issues({
        "lessons": [
            {
                "id": "lesson_01",
                "title": "入口",
                "part": 1,
                "prereqs": [],
            },
            {
                "id": "lesson_01",
                "title": "重复入口",
                "part": 2,
                "prereqs": ["lesson_03"],
            },
            {
                "id": "lesson_03",
                "title": "倒退的基础课",
                "part": 1,
                "prereqs": ["lesson_02"],
            },
        ]
    })

    assert any("id 重复" in issue for issue in issues)
    assert any("prereqs 必须只引用前面" in issue for issue in issues)
    assert any("part 倒退" in issue for issue in issues)


def test_skeleton_harness_rejects_route_that_overwhelms_the_first_season() -> None:
    from debrief.engine.curriculum_planner import _skeleton_payload_issues

    lessons = []
    for index in range(1, 18):
        lesson_id = f"lesson_{index:02d}"
        lessons.append({
            "id": lesson_id,
            "title": f"主线关卡 {index}",
            "part": min(4, ((index - 1) // 5) + 1),
            "prereqs": [] if index == 1 else [f"lesson_{index - 1:02d}"],
            "concept_refs": [f"concept-{index}"],
            "user_code_refs": [],
        })

    issues = _skeleton_payload_issues({"lessons": lessons})

    assert any("最多 16 关" in issue for issue in issues)
    assert any("实际生成 17 关" in issue for issue in issues)


@pytest.mark.parametrize(
    ("error", "message", "kind"),
    [
        (_HTTPError(401), "API Key 无效", "authentication"),
        (_HTTPError(429), "请求较多", "rate_limit"),
        (TimeoutError("secret transport details"), "响应超时", "timeout"),
    ],
)
def test_skeleton_transport_failure_does_not_enter_json_repair(
    tmp_path, error: BaseException, message: str, kind: str,
) -> None:
    from debrief.engine.curriculum_planner import CurriculumModelError, generate_skeleton

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('hello')\n", encoding="utf-8")
    router = _FailingRouter(error)

    with pytest.raises(CurriculumModelError, match=message) as captured:
        asyncio.run(
            generate_skeleton(
                router,
                project_id=1,
                project_path=str(project),
                concepts=[{"name": "print", "kind": "call"}],
            )
        )

    assert captured.value.kind == kind
    assert router.calls == 1
    assert "secret transport details" not in str(captured.value)


def test_grade_transport_failure_is_not_returned_as_wrong() -> None:
    from debrief.engine.curriculum_planner import (
        CurriculumModelError,
        Exercise,
        grade_exercise,
    )

    router = _FailingRouter(_HTTPError(503))

    with pytest.raises(CurriculumModelError, match="连接暂时不可用") as captured:
        asyncio.run(
            grade_exercise(
                router,
                Exercise(intro="输出是什么", expected_output="1"),
                "2",
            )
        )

    assert captured.value.kind == "connection"
    assert router.calls == 1


def test_grade_invalid_json_is_retryable_instead_of_wrong() -> None:
    from debrief.engine.curriculum_planner import (
        CurriculumModelError,
        Exercise,
        grade_exercise,
    )

    router = _StreamingRouter(["not json"])

    with pytest.raises(CurriculumModelError, match="返回格式不完整") as captured:
        asyncio.run(
            grade_exercise(
                router,
                Exercise(intro="输出是什么", expected_output="1"),
                "2",
            )
        )

    assert captured.value.kind == "invalid_response"
    assert router.calls == 1

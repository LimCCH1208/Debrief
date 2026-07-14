from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class _FakeConfig:
    model: str = "deepseek/deepseek-v4-pro"


class _StreamingRouter:
    def __init__(self, chunks: list[str], model: str = "deepseek/deepseek-v4-pro"):
        self.config = _FakeConfig(model=model)
        self._chunks = chunks
        self.calls: list[dict] = []

    async def ask_with_messages(self, *args, **kwargs):
        call = dict(kwargs)
        if args:
            call["messages"] = args[0]
        self.calls.append(call)
        for chunk in self._chunks:
            yield chunk


def test_generate_skeleton_emits_backend_progress(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "quant-lab"
    project.mkdir()
    (project / "app.py").write_text("value = 1\nprint(value)\n", encoding="utf-8")
    raw = (
        '{"lessons":['
        '{"id":"lesson_01","title":"变量入口","part":1,'
        '"concept_refs":["variable"],"estimated_minutes":5,'
        '"user_code_refs":[{"file":"app.py","lines":[1]}]}'
        ']}'
    )
    router = _StreamingRouter([raw[:36], raw[36:92], raw[92:]])
    events: list[dict] = []

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=42,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            progress=events.append,
        )
    )

    assert curriculum is not None
    assert curriculum.skeleton[0].title == "变量入口"
    assert [event["active_index"] for event in events[:3]] == [0, 1, 2]
    assert any(event["title"] == "DeepSeek V4 Flash 正在返回复盘路线" for event in events)
    assert any(event["title"] == "正在解析复盘路线 JSON" for event in events)
    assert events[-1]["title"] == "正在写入复盘路线缓存"
    assert events[-1]["queue"][-1] == {
        "code": "04",
        "label": "解析缓存",
        "state": "active",
    }


def test_generate_skeleton_exposes_router_reconnect_in_backend_progress(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "reconnect-lab"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    raw = (
        '{"lessons":['
        '{"id":"lesson_01","title":"变量入口","part":1,'
        '"concept_refs":["variable"],"estimated_minutes":5,"user_code_refs":[]}'
        "]}"
    )

    class _ReconnectRouter(_StreamingRouter):
        async def ask_with_messages(self, *args, **kwargs):
            callback = kwargs.get("retry_callback")
            assert callback is not None
            callback({
                "model": "deepseek/deepseek-v4-flash",
                "next_attempt": 2,
                "max_attempts": 3,
                "delay_seconds": 0.6,
                "kind": "rate_limit",
            })
            async for chunk in super().ask_with_messages(*args, **kwargs):
                yield chunk

    router = _ReconnectRouter([raw])
    events: list[dict] = []

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=46,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            progress=events.append,
        )
    )

    assert curriculum is not None
    reconnect = next(event for event in events if event["title"].startswith("正在重新连接"))
    assert reconnect["title"] == "正在重新连接 DeepSeek V4 Flash"
    assert reconnect["message"] == "请求较多，0.6 秒后进行第 2/3 次连接。"
    assert reconnect["queue"][1]["state"] == "active"


def test_external_model_route_never_calls_deepseek_fast_model(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "claude-lab"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    raw = (
        '{"lessons":['
        '{"id":"lesson_01","title":"变量入口","part":1,'
        '"concept_refs":["variable"],"estimated_minutes":5,"user_code_refs":[]}'
        ']}'
    )
    router = _StreamingRouter([raw], model="anthropic/claude-opus-4-6")
    events: list[dict] = []

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=43,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            progress=events.append,
        )
    )

    assert curriculum is not None
    assert [call.get("model") for call in router.calls] == ["anthropic/claude-opus-4-6"]
    assert any(event.get("model") == "anthropic/claude-opus-4-6" for event in events)
    assert any("Claude Opus 4.6" in event["title"] for event in events if "title" in event)
    assert all("deepseek" not in str(event).lower() for event in events)


def test_external_model_repairs_invalid_skeleton_on_the_selected_route(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "claude-repair-lab"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    outputs = [
        "I will explain first instead of returning JSON.",
        (
            '{"lessons":['
            '{"id":"lesson_01","title":"变量入口","part":1,'
            '"concept_refs":["variable"],"estimated_minutes":5,'
            '"user_code_refs":[]}'
            "]}"
        ),
    ]

    class _RepairRouter:
        config = _FakeConfig(model="anthropic/claude-opus-4-6")

        def __init__(self):
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            yield outputs.pop(0)

    router = _RepairRouter()

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=45,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
        )
    )

    assert curriculum is not None
    assert outputs == []
    assert [call["model"] for call in router.calls] == [
        "anthropic/claude-opus-4-6",
        "anthropic/claude-opus-4-6",
    ]
    assert "所有模型共享的教学契约" in router.calls[1]["messages"][0]["content"]
    assert "输出不是可解析的 JSON 对象" in router.calls[1]["messages"][1]["content"]


def test_external_model_grading_stays_on_selected_provider() -> None:
    from debrief.engine.curriculum_planner import Exercise, grade_exercise

    router = _StreamingRouter(
        ['{"grade":"partial","feedback":"再检查一次等待点。"}'],
        model="anthropic/claude-opus-4-6",
    )
    events: list[dict] = []

    grade, feedback = asyncio.run(
        grade_exercise(
            router,
            Exercise(code="print(1)", expected_output="1"),
            "2",
            progress=events.append,
            teacher_id="rowan",
        )
    )

    assert (grade, feedback) == ("partial", "再检查一次等待点。")
    assert [call.get("model") for call in router.calls] == ["anthropic/claude-opus-4-6"]
    assert all("deepseek" not in str(event).lower() for event in events)
    assert "主导师: Rowan / 代码教练" in router.calls[0]["messages"][0]["content"]


def test_external_model_retry_stays_on_selected_provider(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        generate_retry_exercise,
    )

    router = _StreamingRouter(
        [
            '{"type":"predict_output","intro":"再看一次等待点",'
            '"code":"print(2)","expected_output":"2","hint":"逐行读",'
            '"explanation":"输出是 2","options":[]}'
        ],
        model="anthropic/claude-opus-4-6",
    )
    lesson = LessonSpec(id="async-route", title="异步等待", concept_refs=["await"])
    curriculum = Curriculum(
        project_id=44,
        project_path=str(tmp_path),
        generated_at="2026-07-11T00:00:00",
        skeleton=[lesson],
        details={"async-route": LessonDetail(content_md="await 会让出控制权。")},
    )
    events: list[dict] = []

    exercise = asyncio.run(
        generate_retry_exercise(
            router,
            curriculum,
            "async-route",
            Exercise(code="print(1)", expected_output="1"),
            "2",
            "输出不一致",
            progress=events.append,
            retry_level=3,
        )
    )

    assert exercise is not None
    assert exercise.code == "print(2)"
    assert [call.get("model") for call in router.calls] == ["anthropic/claude-opus-4-6"]
    assert all("deepseek" not in str(event).lower() for event in events)
    assert "低挫败支持档位 3" in router.calls[0]["messages"][0]["content"]
    assert "缩短代码和问题范围" in router.calls[0]["messages"][0]["content"]

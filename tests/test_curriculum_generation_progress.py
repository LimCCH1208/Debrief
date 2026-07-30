from __future__ import annotations

import asyncio
import os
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


def test_model_parse_diagnostic_is_private_redacted_bounded_and_retained(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.engine import curriculum_planner

    secret = "sk-proj-" + "a" * 32
    raw = (
        f"API_KEY={secret}\n"
        "/Users/private-user/secret-project/app.py\n"
        + "x" * (curriculum_planner._MAX_DEBUG_DUMP_CHARS + 100)
    )
    created = [
        curriculum_planner._dump_raw_for_debug(
            "..\\skeleton/primary",
            "..\\..\\relay/model",
            raw,
        )
        for _ in range(curriculum_planner._MAX_DEBUG_DUMP_FILES + 2)
    ]

    assert all(path is not None for path in created)
    root = tmp_path / "data" / "curriculum"
    dumps = sorted(root.glob("dump_*.txt"))
    assert len(dumps) == curriculum_planner._MAX_DEBUG_DUMP_FILES
    assert all(path.parent == root for path in dumps)
    assert all("\\" not in path.name and "/" not in path.name for path in dumps)
    latest = max(dumps, key=lambda path: path.stat().st_mtime_ns)
    content = latest.read_text(encoding="utf-8")
    assert secret not in content
    assert "/Users/private-user" not in content
    assert "<redacted:" in content
    assert "truncated=true" in content
    assert "[diagnostic truncated at 16 KB]" in content
    assert len(content) < curriculum_planner._MAX_DEBUG_DUMP_CHARS + 500
    if os.name != "nt":
        assert latest.stat().st_mode & 0o777 == 0o600


def test_truncated_short_skeleton_is_repaired_before_it_can_be_persisted(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "partial-course"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    partial = (
        '{"lessons":['
        '{"id":"lesson_01","title":"入口","part":1,"concept_refs":[]},'
        '{"id":"lesson_02","title":"状态","part":1,"concept_refs":[]}'
    )
    repaired = (
        '{"lessons":['
        '{"id":"lesson_01","title":"入口","part":1,"concept_refs":[]},'
        '{"id":"lesson_02","title":"状态","part":1,"concept_refs":[]},'
        '{"id":"lesson_03","title":"路线","part":2,"concept_refs":[]}'
        "]}"
    )

    class _RepairRouter:
        config = _FakeConfig()

        def __init__(self) -> None:
            self.outputs = [partial, repaired]
            self.calls = 0

        async def ask_with_messages(self, *_args, **_kwargs):
            self.calls += 1
            yield self.outputs.pop(0)

    router = _RepairRouter()

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=41,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            persist=False,
        )
    )

    assert curriculum is not None
    assert router.calls == 2
    assert [lesson.id for lesson in curriculum.skeleton] == [
        "lesson_01",
        "lesson_02",
        "lesson_03",
    ]
    assert [lesson.prereqs for lesson in curriculum.skeleton] == [
        [],
        ["lesson_01"],
        ["lesson_02"],
    ]


def test_interrupted_skeleton_stream_is_rebuilt_by_the_selected_model(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    project = tmp_path / "interrupted-course"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    partial = (
        '{"lessons":['
        '{"id":"lesson_01","title":"BROKEN_SENTINEL","part":1'
    )
    repaired = (
        '{"lessons":['
        '{"id":"lesson_01","title":"入口","part":1,"concept_refs":[]},'
        '{"id":"lesson_02","title":"状态","part":1,"concept_refs":[]},'
        '{"id":"lesson_03","title":"路线","part":2,"concept_refs":[]}'
        "]}"
    )

    class _InterruptedRouter:
        config = _FakeConfig(model="anthropic/claude-opus-4-6")

        def __init__(self) -> None:
            self.calls: list[list[dict[str, str]]] = []

        async def ask_with_messages(self, messages, **_kwargs):
            self.calls.append(messages)
            if len(self.calls) == 1:
                yield partial
                raise ConnectionError("stream closed")
            yield repaired

    router = _InterruptedRouter()

    from debrief.engine.curriculum_planner import generate_skeleton

    curriculum = asyncio.run(
        generate_skeleton(
            router,
            project_id=47,
            project_path=str(project),
            concepts=[{"name": "variable", "kind": "syntax"}],
            persist=False,
        )
    )

    assert curriculum is not None
    assert curriculum.outline_source == "model"
    assert len(router.calls) == 2
    assert "课程地图流式输出中断" in router.calls[1][1]["content"]
    assert "BROKEN_SENTINEL" not in router.calls[1][1]["content"]
    assert [lesson.id for lesson in curriculum.skeleton] == [
        "lesson_01",
        "lesson_02",
        "lesson_03",
    ]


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
    assert any(event["title"] == "DeepSeek V4 Pro 正在返回复盘路线" for event in events)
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
                "model": "deepseek/deepseek-v4-pro",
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
    assert reconnect["title"] == "正在重新连接 DeepSeek V4 Pro"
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
        )
    )

    assert (grade, feedback) == ("partial", "再检查一次等待点。")
    assert [call.get("model") for call in router.calls] == ["anthropic/claude-opus-4-6"]
    assert all("deepseek" not in str(event).lower() for event in events)
    assert "debrief 教学引擎 / 练习判分反馈" in router.calls[0]["messages"][0]["content"]


def test_external_model_retry_stays_on_selected_provider(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        generate_retry_exercise,
    )

    responses = [
            '{"type":"predict_output","intro":"只观察 print 括号里的这一项",'
            '"code":"print(2)","expected_output":"2","hint":"逐行读",'
            '"explanation":"先找到 print 括号里的数字，再按原样输出，所以结果是数字 2。",'
            '"options":[],"concept_refs":["print"]}',
            '{"type":"predict_output","intro":"只观察：这里只定义函数，会不会立刻打印内容？",'
            '"code":"async def read_value(): return 2\\nasync def main(): return await read_value()",'
            '"expected_output":"无输出","hint":"先分清定义函数和调用函数",'
            '"explanation":"先看到两行都只是在定义异步函数，再确认代码没有调用 main，'
            '所以 await 尚未执行，屏幕不会输出内容。","options":[],"concept_refs":["await"]}',
    ]

    class _RetryRouter(_StreamingRouter):
        async def ask_with_messages(self, *args, **kwargs):
            call = dict(kwargs)
            if args:
                call["messages"] = args[0]
            self.calls.append(call)
            yield responses.pop(0)

    router = _RetryRouter([], model="anthropic/claude-opus-4-6")
    lesson = LessonSpec(id="async-route", title="异步等待", concept_refs=["await"])
    curriculum = Curriculum(
        project_id=44,
        project_path=str(tmp_path),
        generated_at="2026-07-11T00:00:00",
        skeleton=[lesson],
        details={"async-route": LessonDetail(content_md="await 会让出控制权。")},
    )
    events: list[dict] = []

    source_exercise = Exercise(
        code=(
            "async def main():\n"
            "    value = await load_value()\n"
            "    print(value)\n"
            "await main()"
        ),
        expected_output="1",
        concept_refs=["await"],
        user_answer="2",
        runtime_status="passed",
        runtime_stdout="1",
        runtime_exit_code=0,
        runtime_elapsed_ms=14,
    )
    exercise = asyncio.run(
        generate_retry_exercise(
            router,
            curriculum,
            "async-route",
            source_exercise,
            "2",
            "输出不一致",
            progress=events.append,
            retry_level=3,
        )
    )

    assert exercise is not None
    assert exercise.code == (
        "async def read_value(): return 2\n"
        "async def main(): return await read_value()"
    )
    assert exercise.concept_refs == ["await"]
    assert [call.get("model") for call in router.calls] == [
        "anthropic/claude-opus-4-6",
        None,
    ]
    assert all("deepseek" not in str(event).lower() for event in events)
    assert "错题修复练习生成引擎" in router.calls[0]["messages"][0]["content"]
    prompt = router.calls[0]["messages"][1]["content"]
    assert "低挫败支持档位 3" in prompt
    assert "缩短代码和问题范围" in prompt
    assert "同一个知识目标" in prompt
    assert "本次修复题必须继续验证的本关概念 token" in prompt
    assert "await" in prompt
    assert "来源：debrief 本地安全沙箱（事实优先于课程预设答案）" in prompt
    assert "真实 stdout：1" in prompt
    assert "第 1 行第 1 个字符开始不同" in prompt


def test_runtime_evidence_never_claims_unsupported_language_execution() -> None:
    from debrief.engine.curriculum_planner import Exercise, runtime_evidence_block

    exercise = Exercise(
        type="predict_output",
        language="Go",
        runtime_status="passed",
        runtime_stdout="invented",
    )

    evidence = runtime_evidence_block(exercise, "guess")

    assert evidence == "未执行：当前题型或项目语言没有启用本地安全运行验证。"
    assert "invented" not in evidence


def test_runtime_evidence_carries_typescript_stdout_into_repair_prompt() -> None:
    from debrief.engine.curriculum_planner import Exercise, runtime_evidence_block

    exercise = Exercise(
        type="predict_output",
        language="TypeScript",
        runtime_status="passed",
        runtime_stdout="4",
        runtime_elapsed_ms=12,
    )

    evidence = runtime_evidence_block(exercise, "3")

    assert "来源：debrief 本地安全沙箱" in evidence
    assert "真实 stdout：4" in evidence
    assert "第 1 行第 1 个字符开始不同" in evidence


def test_runtime_failure_is_attributed_to_the_generated_question() -> None:
    from debrief.engine.curriculum_planner import Exercise, runtime_evidence_block

    exercise = Exercise(
        runtime_status="failed",
        runtime_error="NameError: name 'value' is not defined",
        runtime_elapsed_ms=21,
    )

    evidence = runtime_evidence_block(exercise, "4")

    assert "NameError: name 'value' is not defined" in evidence
    assert "这不是学习者的错误" in evidence
    assert "不得据此责备学习者" in evidence


def test_describe_state_runtime_evidence_preserves_semantic_boundary() -> None:
    from debrief.engine.curriculum_planner import Exercise, runtime_evidence_block

    exercise = Exercise(
        type="describe_state",
        language="Python",
        code="value = 4",
        runtime_status="passed",
        runtime_stdout="",
        runtime_elapsed_ms=12,
    )

    evidence = runtime_evidence_block(exercise, "value 保存数字 4")

    assert "代码运行通过，12ms" in evidence
    assert "沙箱只证明代码能够执行" in evidence
    assert "对象状态的含义" in evidence


def test_retry_harness_repairs_parseable_but_unteachable_question(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        generate_retry_exercise,
    )

    responses = [
        {
            "type": "predict_output",
            "intro": "再做一次",
            "code": "print(1)",
            "expected_output": "1",
            "hint": "1",
            "explanation": "答案是 1",
            "options": [],
            "concept_refs": ["print"],
        },
        {
            "type": "predict_output",
            "intro": "只观察 print 括号里的数字，不需要考虑别的行为。",
            "code": "print(2)",
            "expected_output": "2",
            "hint": "先找括号里的字面量",
            "explanation": "先找到 print 接收的数字 2，再按 print 的规则输出，所以结果是 2。",
            "options": [],
            "concept_refs": ["print"],
        },
    ]

    class _RepairRouter:
        config = _FakeConfig(model="anthropic/claude-opus-4-6")

        def __init__(self):
            self.calls: list[dict] = []

        async def ask_with_messages(self, messages, **kwargs):
            self.calls.append({"messages": messages, **kwargs})
            import json

            yield json.dumps(responses.pop(0), ensure_ascii=False)

    router = _RepairRouter()
    curriculum = Curriculum(
        project_id=45,
        project_path=str(tmp_path),
        generated_at="2026-07-16T00:00:00",
        skeleton=[LessonSpec(id="print-route", title="看懂 print", concept_refs=["print"])],
        details={"print-route": LessonDetail(content_md="print 会显示括号里的内容。")},
    )
    events: list[dict] = []

    exercise = asyncio.run(
        generate_retry_exercise(
            router,
            curriculum,
            "print-route",
            Exercise(
                type="predict_output",
                intro="输出什么？",
                code="print(1)",
                expected_output="1",
            ),
            "2",
            "你把字面量看错了",
            progress=events.append,
            retry_level=2,
        )
    )

    assert exercise is not None and exercise.code == "print(2)"
    assert responses == []
    assert len(router.calls) == 2
    assert router.calls[0].get("model") == "anthropic/claude-opus-4-6"
    assert router.calls[1].get("model") is None
    assert "修复题重复了原题代码" in router.calls[1]["messages"][1]["content"]
    assert any(event["title"] == "Claude Opus 4.6 正在重做修复题" for event in events)

from __future__ import annotations

import json

from tools.qa_openai_relay import (
    DAILY_SUMMARY_RESPONSE,
    DEFAULT_RESPONSE,
    LESSON_RESPONSE,
    LESSON_RESPONSES,
    SKELETON_RESPONSE,
    _response_for_payload,
)


def test_qa_relay_returns_an_evidence_backed_daily_summary() -> None:
    response = _response_for_payload(
        {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "下面是今天持久化下来的代码对话、课程练习和学习事件"
                    ),
                },
                {
                    "role": "user",
                    "content": "[learning] [app.py:2] 已完成 await 迁移练习",
                },
            ]
        }
    )

    assert response == DAILY_SUMMARY_RESPONSE
    assert "`await`" in response
    assert len(response.splitlines()) == 4


def test_qa_relay_returns_a_valid_course_skeleton_without_logging_prompt_content() -> None:
    response = _response_for_payload(
        {
            "messages": [
                {"role": "user", "content": "你是【debrief 复盘路线规划器】"},
            ]
        }
    )

    payload = json.loads(response)
    assert len(payload["lessons"]) == 5
    assert all({"id", "title", "part"} <= set(lesson) for lesson in payload["lessons"])


def test_qa_relay_keeps_the_existing_code_review_response() -> None:
    response = _response_for_payload(
        {"messages": [{"role": "user", "content": "复盘这一行 await 代码"}]}
    )

    assert response == DEFAULT_RESPONSE


def test_qa_relay_follows_current_grading_and_repair_contracts() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    grade_response = _response_for_payload(
        {
            "messages": [{
                "role": "user",
                "content": (
                    "你是【debrief 练习校准伙伴】\n"
                    "预期答案: `B`\n\n【用户答案】\nA\n\n【练习校准铁律】"
                ),
            }]
        }
    )
    grade_payload = json.loads(grade_response)
    assert grade_payload["grade"] == "wrong"
    assert grade_payload["feedback"]

    old_exercise = Exercise(
        type="mcq",
        intro="一个项目依次读取设置并显示首页，哪个判断最准确？",
        options=["A. 同时", "B. 先读取", "C. 先显示", "D. 无顺序"],
        expected_output="B",
    )
    retry_response = _response_for_payload(
        {
            "messages": [{
                "role": "user",
                "content": (
                    "你是【debrief 复盘伙伴】\n"
                    "【低挫败支持档位 1】第一次再练。\n"
                    "你要围绕同一个知识目标换一份代码证据。\n"
                    'type = "mcq"'
                ),
            }]
        }
    )
    retry_payload = json.loads(retry_response)
    assert retry_exercise_quality_issues(
        retry_payload,
        old_exercise,
        expected_type="mcq",
        retry_level=1,
    ) == []


def test_qa_relay_accepts_a_semantically_correct_await_explanation() -> None:
    response = _response_for_payload(
        {
            "messages": [{
                "role": "user",
                "content": (
                    "你是【debrief 练习校准伙伴】\n"
                    "预期答案: `await 会等待任务结果，再从下一步继续`\n\n"
                    "【用户答案】\n"
                    "await 会暂停当前异步任务，等右侧任务的结果回来交给接收变量，"
                    "再从下一步继续。\n\n"
                    "【练习校准铁律】"
                ),
            }]
        }
    )

    payload = json.loads(response)
    assert payload["grade"] == "correct"


def test_qa_relay_retry_keeps_async_evidence_in_the_code() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    response = _response_for_payload(
        {
            "messages": [{
                "role": "user",
                "content": (
                    "你是【debrief 复盘伙伴】\n"
                    "【低挫败支持档位 1】第一次再练。\n"
                    "你要围绕同一个知识目标换一份代码证据。\n"
                    'type = "describe_state"\n'
                    "【本次修复题必须继续验证的本关概念 token】\n"
                    "async, await\n"
                ),
            }]
        }
    )

    payload = json.loads(response)
    assert retry_exercise_quality_issues(
        payload,
        Exercise(
            type="describe_state",
            intro="await 后程序从哪里继续？",
            code="trace = await read_history()",
            concept_refs=["async", "await"],
        ),
        expected_type="describe_state",
        retry_level=1,
        lesson_concepts=["async", "await"],
    ) == []


def test_qa_relay_lessons_pass_the_same_beginner_quality_gate_as_production() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    for lesson in SKELETON_RESPONSE["lessons"]:
        response = _response_for_payload(
            {
                "messages": [
                    {
                        "role": "user",
                        "content": (
                            "你是【debrief 复盘伙伴】\n"
                            f"【lesson 骨架】\n- id: {lesson['id']}"
                        ),
                    },
                ]
            }
        )

        payload = json.loads(response)
        assert payload == LESSON_RESPONSES[lesson["id"]]
        detail = _lesson_detail_from_data(payload)
        spec = LessonSpec(
            id=lesson["id"],
            title=lesson["title"],
            part=lesson["part"],
            concept_refs=lesson["concept_refs"],
        )
        assert lesson_detail_quality_issues(detail, spec) == []
        assert not any(
            marker in detail.content_md
            for marker in ("执行后，执行后", "先先", "再再")
        )

    assert LESSON_RESPONSES["lesson_01"] == LESSON_RESPONSE
    assert len({row["content_md"] for row in LESSON_RESPONSES.values()}) == 5


def test_qa_relay_follows_a_locally_repaired_lesson_contract() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    response = _response_for_payload(
        {
            "messages": [{
                "role": "user",
                "content": (
                    "你是【debrief 复盘伙伴】\n"
                    "【lesson 骨架】\n"
                    "- id: lesson_04\n"
                    "- 标题: 从 Python 项目入口读懂执行顺序\n"
                    "- 本课要新教的概念: main\n"
                ),
            }]
        }
    )

    payload = json.loads(response)
    assert all(
        exercise["concept_refs"] == ["main"]
        for exercise in payload["exercises"]
    )
    detail = _lesson_detail_from_data(payload)
    spec = LessonSpec(
        id="lesson_04",
        title="从 Python 项目入口读懂执行顺序",
        concept_refs=["main"],
    )
    assert lesson_detail_quality_issues(detail, spec) == []

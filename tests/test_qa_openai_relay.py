from __future__ import annotations

import json

from tools.qa_openai_relay import (
    DEFAULT_RESPONSE,
    LESSON_RESPONSE,
    _response_for_payload,
)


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


def test_qa_relay_lesson_passes_the_same_beginner_quality_gate_as_production() -> None:
    from debrief.engine.curriculum_planner import (
        LessonSpec,
        _lesson_detail_from_data,
        lesson_detail_quality_issues,
    )

    response = _response_for_payload(
        {
            "messages": [
                {"role": "user", "content": "你是【debrief 复盘伙伴】"},
            ]
        }
    )

    assert json.loads(response) == LESSON_RESPONSE
    detail = _lesson_detail_from_data(json.loads(response))
    spec = LessonSpec(
        id="lesson_01",
        title="程序从哪里开始运行",
        part=1,
        concept_refs=["entry_point"],
    )
    assert lesson_detail_quality_issues(detail, spec) == []

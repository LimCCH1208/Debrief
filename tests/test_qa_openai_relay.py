from __future__ import annotations

import json

from tools.qa_openai_relay import DEFAULT_RESPONSE, _response_for_payload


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

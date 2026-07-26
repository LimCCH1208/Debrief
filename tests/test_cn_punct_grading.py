"""中文输入法标点不能被自动判 correct 的回归测试."""
from __future__ import annotations

import asyncio

from debrief.engine.curriculum_planner import Exercise, grade_exercise


class _RouterShouldNotBeCalled:
    async def ask_with_messages(self, *args, **kwargs):
        raise AssertionError("early grading path should not call LLM")


def test_english_quotes_still_correct():
    exercise = Exercise(type="cloze", expected_output='"苹果"')
    grade, feedback = asyncio.run(
        grade_exercise(_RouterShouldNotBeCalled(), exercise, '"苹果"')
    )
    assert grade == "correct"
    assert "实际输出一致" in feedback


def test_chinese_quotes_are_wrong_with_syntaxerror_feedback():
    exercise = Exercise(type="cloze", expected_output='"苹果"')
    grade, feedback = asyncio.run(
        grade_exercise(_RouterShouldNotBeCalled(), exercise, "“苹果”")
    )
    assert grade == "wrong"
    assert "中文" in feedback
    assert "双引号" in feedback
    assert "SyntaxError" in feedback


def test_predict_output_accepts_documented_literal_newline_separator():
    exercise = Exercise(
        type="predict_output",
        expected_output="核验登机牌\n允许登机",
    )
    grade, feedback = asyncio.run(
        grade_exercise(
            _RouterShouldNotBeCalled(),
            exercise,
            "核验登机牌\\n允许登机",
        )
    )
    assert grade == "correct"
    assert "实际输出一致" in feedback

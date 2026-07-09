from __future__ import annotations


def test_lesson_detail_prompt_uses_replay_route_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_LESSON_DETAIL_PROMPT

    assert "debrief 复盘伙伴" in prompt
    assert "生成课程复盘路线" in prompt
    assert "课程复盘里的 + 例题里的" in prompt
    assert "## 2. 它是什么 (用类比复盘)" in prompt
    assert "课程复盘里已经演示过同款用法" in prompt
    assert "你是【AI 老师】" not in prompt
    assert "用类比讲" not in prompt
    assert "讲解里的" not in prompt
    assert "讲解里已经演示过" not in prompt


def test_retry_prompt_uses_replay_content_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.CURRICULUM_EXERCISE_RETRY_PROMPT

    assert "debrief 复盘伙伴" in prompt
    assert "课程复盘内容 (用户已看过)" in prompt
    assert "答案必须能从课程复盘里推出来" in prompt
    assert "课程复盘里同款用法的变体" in prompt
    assert "这节课的讲解内容" not in prompt
    assert "答案必须能从讲解里推出来" not in prompt

from __future__ import annotations


def test_code_replay_prompt_uses_replay_route_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.SYSTEM_PROMPT_TEMPLATE

    assert "代码「复盘伙伴」" in prompt
    assert "复盘他自己 ship 的代码" in prompt
    assert "代码复盘铁律" in prompt
    assert "代码后复盘" in prompt
    assert "复盘任何一行前" in prompt
    assert "复盘完一行" in prompt
    assert "讲解他自己 ship 的代码" not in prompt
    assert "教学铁律" not in prompt
    assert "代码后讲" not in prompt
    assert "讲完一行" not in prompt


def test_code_anchor_prompt_uses_replay_button_language() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.SYSTEM_PROMPT_ANCHOR_TEMPLATE

    assert "代码「复盘伙伴」" in prompt
    assert "复盘他自己 ship 的代码" in prompt
    assert "用户刚点击「复盘第 {line} 行」按钮" in prompt
    assert "代码复盘铁律" in prompt
    assert "复盘成体系" in prompt
    assert "解释第 {line} 行" not in prompt
    assert "教学铁律" not in prompt
    assert "教学成体系" not in prompt


def test_build_anchor_messages_send_replay_prompt() -> None:
    from debrief.engine import debrief_prompter

    messages = debrief_prompter.build_messages(
        file_path="src/debrief/app.py",
        line=12,
        selected_line="route = await build_debrief_route(memory)",
        code_context="   12 → route = await build_debrief_route(memory)",
        history_snippets=[],
        user_question="复盘第 12 行",
        mode="anchor",
        user_profile={"mastered": ["dict"], "learning": [], "pending": ["await"]},
        teacher_id="rowan",
    )

    assert messages[0]["role"] == "system"
    assert "复盘第 12 行" in messages[0]["content"]
    assert "代码复盘铁律" in messages[0]["content"]
    assert "解释第 12 行" not in messages[0]["content"]
    assert "主导师: Rowan / 代码教练" in messages[0]["content"]
    assert "混乱压缩者" in messages[0]["content"]
    assert "马上能执行的最小步骤" in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": "复盘第 12 行"}

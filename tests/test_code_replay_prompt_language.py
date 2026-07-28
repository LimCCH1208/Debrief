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
    )

    assert messages[0]["role"] == "system"
    assert "复盘第 12 行" in messages[0]["content"]
    assert "代码复盘铁律" in messages[0]["content"]
    assert "解释第 12 行" not in messages[0]["content"]
    assert "debrief 教学引擎" in messages[0]["content"]
    assert "真实代码证据" in messages[0]["content"]
    assert "角色扮演" in messages[0]["content"]
    assert messages[-1] == {"role": "user", "content": "复盘第 12 行"}


def test_javascript_replay_uses_the_file_language_without_python_curriculum() -> None:
    from debrief.engine import debrief_prompter

    messages = debrief_prompter.build_messages(
        file_path="src/main.js",
        line=2,
        selected_line="const result = await loadRoute();",
        code_context="    2 → const result = await loadRoute();",
        history_snippets=[],
        user_question="复盘第 2 行",
        mode="anchor",
    )

    prompt = messages[0]["content"]
    assert "语言: JavaScript" in prompt
    assert "```javascript" in prompt
    assert "严禁把当前代码偷换成 Python" in prompt
    assert "Python 12 章微教科书" not in prompt
    assert "任何 Python 关键字" not in prompt
    assert "ch11 异步" not in prompt


def test_unknown_config_replay_does_not_default_to_python_teaching() -> None:
    from debrief.engine import debrief_prompter

    messages = debrief_prompter.build_messages(
        file_path="config.yaml",
        line=1,
        selected_line="provider: relay",
        code_context="    1 → provider: relay",
        history_snippets=[],
        user_question="这一项做什么？",
    )

    prompt = messages[0]["content"]
    assert "语言: YAML 配置" in prompt
    assert "```text" in prompt
    assert "Python 12 章微教科书" not in prompt


def test_javascript_expansion_never_requests_python_examples() -> None:
    from debrief.engine import debrief_prompter

    prompt = debrief_prompter.expansion_prompt("alternatives", "src/main.js")

    assert prompt is not None
    assert "JavaScript 写法" in prompt
    assert "不要引入 Python 语法" in prompt
    assert "Python 紧凑写法" not in prompt

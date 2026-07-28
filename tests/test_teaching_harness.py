from __future__ import annotations


def test_profiles_cover_official_and_relay_model_names() -> None:
    from debrief.engine.teaching_harness import resolve_teaching_profile

    cases = {
        "deepseek/deepseek-v4-pro": "deepseek",
        "anthropic/claude-sonnet-4-5": "anthropic",
        "openai/claude-opus-4-6": "anthropic",
        "gemini/gemini-2.5-pro": "gemini",
        "openai/gpt-5.2": "openai",
        "openai/qoder-coder": "openai",
        "relay/custom-model": "generic",
    }

    assert {
        model: resolve_teaching_profile(model).family for model in cases
    } == cases


def test_every_profile_keeps_one_shared_teaching_contract() -> None:
    from debrief.engine.teaching_harness import build_generation_messages

    systems = []
    for model in (
        "deepseek/deepseek-v4-pro",
        "anthropic/claude-sonnet-4-5",
        "openai/gpt-5.2",
        "gemini/gemini-2.5-pro",
        "relay/custom-model",
    ):
        messages = build_generation_messages("TASK", model=model, stage="lesson_detail")
        assert messages[-1] == {"role": "user", "content": "TASK"}
        assert "所有模型共享的教学契约" in messages[0]["content"]
        assert "生活类比必须映射回准确代码规则" in messages[0]["content"]
        assert "不得使用虚拟教师人设" in messages[0]["content"]
        assert "输出必须是单个合法 JSON 对象" in messages[0]["content"]
        systems.append(messages[0]["content"])

    assert len(set(systems)) == 5


def test_retry_stage_uses_the_same_provider_neutral_teaching_harness() -> None:
    from debrief.engine.teaching_harness import build_generation_messages

    messages = build_generation_messages(
        "REPAIR TASK",
        model="relay/custom-model",
        stage="retry",
    )

    assert "错题修复练习生成引擎" in messages[0]["content"]
    assert "所有模型共享的教学契约" in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "REPAIR TASK"}


def test_harness_combines_parse_schema_and_semantic_failures() -> None:
    from debrief.engine.teaching_harness import assess_payload

    parse_report = assess_payload(
        None,
        model="openai/gpt-5.2",
        stage="lesson_detail",
        required_keys=("content_md", "exercises"),
    )
    schema_report = assess_payload(
        {"content_md": "too short"},
        model="gemini/gemini-2.5-pro",
        stage="lesson_detail",
        required_keys=("content_md", "exercises"),
        semantic_issues=("课程正文不足 800 字",),
    )

    assert not parse_report.passed
    assert parse_report.issues == ("输出不是可解析的 JSON 对象",)
    assert schema_report.issues == (
        "缺少顶层字段: exercises",
        "课程正文不足 800 字",
    )


def test_repair_prompt_is_targeted_but_does_not_echo_raw_output() -> None:
    from debrief.engine.teaching_harness import HarnessReport, build_repair_prompt

    prompt = build_repair_prompt(
        "ORIGINAL EVIDENCE",
        HarnessReport(
            stage="skeleton",
            model="anthropic/claude-sonnet-4-5",
            family="anthropic",
            issues=("缺少顶层字段: lessons",),
        ),
    )

    assert "ORIGINAL EVIDENCE" in prompt
    assert "缺少顶层字段: lessons" in prompt
    assert "只输出修复后的完整 JSON" in prompt
    assert "不要引用上一次输出" in prompt


def test_lesson_repair_prompt_turns_example_failures_into_literal_checkpoints() -> None:
    from debrief.engine.teaching_harness import HarnessReport, build_repair_prompt

    prompt = build_repair_prompt(
        "LESSON EVIDENCE",
        HarnessReport(
            stage="lesson_detail",
            model="deepseek/deepseek-chat",
            family="deepseek",
            issues=(
                "三个递进示例没有逐一展示运行结果或状态变化",
                "三个递进示例没有逐一解释结果是怎样推出来的",
                "代码示例没有展示运行结果或状态变化",
            ),
        ),
    )

    assert "`> 运行结果：...`" in prompt
    assert "`> 推导：先...再...所以...`" in prompt
    assert "`你可以这样判断：...`" in prompt
    assert "每个代码块后立刻写" in prompt


def test_lesson_repair_prompt_replaces_blocked_resource_code_with_state_simulation() -> None:
    from debrief.engine.teaching_harness import HarnessReport, build_repair_prompt

    prompt = build_repair_prompt(
        "RESOURCE LIFECYCLE LESSON",
        HarnessReport(
            stage="lesson_detail",
            model="deepseek/deepseek-v4-pro",
            family="deepseek",
            issues=("练习 1 的 Python 代码会被安全沙箱拦截: open",),
        ),
    )

    assert "失败的是练习代码，不是课程正文" in prompt
    assert "纯内存、无副作用" in prompt
    assert "resource_status = \"已关闭\"" in prompt
    assert "已拦截能力是：open" in prompt
    assert '`type: "mcq"`' in prompt
    assert '`code: ""`' in prompt
    assert "不得再次调用失败清单里的 API" in prompt


def test_lesson_prompt_separates_real_resource_teaching_from_executable_checks() -> None:
    from debrief.engine.debrief_prompter import CURRICULUM_LESSON_DETAIL_PROMPT

    assert "正文和项目证据可以讲 `open()`" in CURRICULUM_LESSON_DETAIL_PROMPT
    assert "可执行练习不能直接调用这些真实资源" in CURRICULUM_LESSON_DETAIL_PROMPT
    assert 'resource_status = "已关闭"' in CURRICULUM_LESSON_DETAIL_PROMPT


def test_lesson_repair_prompt_replaces_unrunnable_top_level_await() -> None:
    from debrief.engine.teaching_harness import HarnessReport, build_repair_prompt

    prompt = build_repair_prompt(
        "ASYNC LESSON",
        HarnessReport(
            stage="lesson_detail",
            model="deepseek/deepseek-chat",
            family="deepseek",
            issues=(
                "练习 1 的 Python 代码无法运行: "
                "Python 语法错误（第 1 行：await 不能直接写在练习最外层）",
            ),
        ),
    )

    assert "失败的是模型生成的练习代码，不是用户作答" in prompt
    assert "不得依赖项目中的 agent、project、load_trace" in prompt
    assert "await/return/yield 不能写在练习最外层" in prompt
    assert "JavaScript/TypeScript 代码也必须符合对应语言语法" in prompt
    assert '`code: ""`' in prompt


def test_runtime_contracts_match_python_and_node_sandbox_boundaries() -> None:
    from debrief.engine.exercise_sandbox import exercise_generation_contract

    python = exercise_generation_contract("Python")
    javascript = exercise_generation_contract("JavaScript")
    typescript = exercise_generation_contract("TypeScript")

    assert "不要写任何 import" in python
    assert "asyncio" in python
    assert "open/input" in python
    assert 'type="mcq"' in python
    assert "import/require" in javascript
    assert "process/Deno/Bun" in javascript
    assert "fetch/WebSocket" in javascript
    assert "TypeScript 练习" in typescript

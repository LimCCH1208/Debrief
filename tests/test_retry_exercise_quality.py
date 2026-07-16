from __future__ import annotations


def _payload(**overrides) -> dict:
    payload = {
        "type": "predict_output",
        "intro": "只观察 print 括号里的数字。",
        "code": "print(2)",
        "expected_output": "2",
        "hint": "先找括号里的字面量",
        "explanation": "先找到括号里的数字 2，再执行 print，所以屏幕会显示 2。",
        "options": [],
    }
    payload.update(overrides)
    return payload


def test_retry_quality_gate_accepts_a_smaller_evidence_based_question() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(),
        Exercise(type="predict_output", intro="输出什么？", code="value = 1\nprint(value)"),
        expected_type="predict_output",
        retry_level=2,
    )

    assert issues == []


def test_retry_quality_gate_rejects_answer_leak_and_repeated_evidence() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(
            intro="再做一次",
            code="print(2)",
            hint="2",
            explanation="答案是 2",
        ),
        Exercise(type="predict_output", intro="再做一次", code="print(2)"),
        expected_type="predict_output",
        retry_level=3,
    )

    assert "修复题重复了原题代码，没有更换证据" in issues
    assert "提示直接泄露了标准答案" in issues
    assert "修复题解释没有给出可复现的推理步骤" in issues
    assert "连续卡住后的题面没有给出单一观察锚点" in issues


def test_retry_quality_gate_enforces_two_option_micro_mcq() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    payload = _payload(
        type="mcq",
        options=["A. 暂停当前任务", "B. 结束整个程序", "C. 删除任务", "D. 跳过结果"],
        expected_output="A",
    )
    issues = retry_exercise_quality_issues(
        payload,
        Exercise(type="mcq", intro="await 做什么？", code="result = await task"),
        expected_type="mcq",
        retry_level=4,
    )

    assert "当前支持档位的选择题必须有 2 个选项" in issues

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
        "concept_refs": ["print"],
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
        lesson_concepts=["print"],
    )

    assert issues == []


def test_retry_quality_gate_rejects_python_code_blocked_by_sandbox() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(code="import threading\nprint(threading.Lock())"),
        Exercise(
            type="predict_output",
            intro="锁现在是什么状态？",
            code="print(False)",
        ),
        expected_type="predict_output",
        retry_level=1,
        lesson_concepts=["print"],
    )

    assert "修复题的 Python 代码会被安全沙箱拦截: threading" in issues


def test_retry_quality_gate_accepts_mcq_option_comparison() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(
            type="mcq",
            code="result = await task",
            options=[
                "A. 删除任务",
                "B. 等待结果",
                "C. 跳过结果",
                "D. 关闭程序",
            ],
            expected_output="B",
            concept_refs=["await"],
            explanation=(
                "B 符合等待结果后继续执行的规则。"
                "A 会删掉任务，C 会丢失结果，D 会结束整个程序。"
            ),
        ),
        Exercise(
            type="mcq",
            intro="await 做什么？",
            code="value = await load()",
            concept_refs=["await"],
        ),
        expected_type="mcq",
        retry_level=1,
        lesson_concepts=["await"],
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


def test_retry_quality_gate_rejects_an_unrelated_question_for_the_lesson() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(concept_refs=["print"]),
        Exercise(
            type="predict_output",
            intro="await 后哪一行先继续？",
            code="result = await task",
            concept_refs=["await"],
        ),
        expected_type="predict_output",
        retry_level=2,
        lesson_concepts=["await"],
    )

    assert "修复题绑定了本关之外的概念: print" in issues


def test_retry_quality_gate_rejects_a_false_concept_label_without_evidence() -> None:
    from debrief.engine.curriculum_planner import Exercise, retry_exercise_quality_issues

    issues = retry_exercise_quality_issues(
        _payload(
            concept_refs=["await"],
            explanation=(
                "先把这道题标成 await，再看 print 括号里的数字，"
                "所以屏幕仍然只会显示 2。"
            ),
        ),
        Exercise(
            type="predict_output",
            intro="await 后哪一行先继续？",
            code="result = await task",
            concept_refs=["await"],
        ),
        expected_type="predict_output",
        retry_level=2,
        lesson_concepts=["await"],
    )

    assert "修复题代码没有体现所标注的本关概念" in issues

from debrief.engine.gameful_learning import (
    active_checkpoint_index,
    build_execution_trace,
    build_runtime_receipt,
    checkpoint_block_message,
    checkpoint_progress,
    current_quest_brief,
    daily_quest_signal,
    lesson_settlement_beat,
    lesson_concept_label,
    lesson_story_beat,
    micro_goal_for,
    project_course_status,
    quest_beat_for_grade,
    review_settlement_beat,
    state_for_grade,
    review_interval_days,
)
from debrief.engine.curriculum_planner import Exercise


def test_current_quest_brief_uses_persisted_course_state() -> None:
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    lessons = [
        LessonSpec(id="one", title="入口", status="completed"),
        LessonSpec(
            id="two",
            title="理解异步等待",
            part=2,
            concept_refs=["await", "event loop"],
            user_code_refs=[CodeRef(file="app.py", lines=[2])],
            estimated_minutes=8,
            status="current",
        ),
        LessonSpec(id="three", title="错误恢复"),
    ]
    brief = current_quest_brief(lessons, {
        "one": {"state": "archived"},
        "two": {"state": "repairing", "support_level": 2, "micro_goal": "范围已经缩小"},
        "three": {"state": "locked-risk"},
    })

    assert brief is not None
    assert brief.lesson_id == "two"
    assert brief.position == 2 and brief.total == 3
    assert brief.title == "理解异步等待"
    assert brief.concepts == ("await", "event loop")
    assert brief.evidence_count == 1
    assert brief.micro_goal == "范围已经缩小"
    assert brief.action_label == "继续第 2 关"


def test_current_quest_brief_returns_none_when_course_is_complete() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    lessons = [LessonSpec(id="done", title="完成", status="completed")]
    assert current_quest_brief(lessons, {"done": {"state": "archived"}}) is None


def test_current_quest_brief_keeps_new_lesson_ahead_of_due_review() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    lessons = [
        LessonSpec(id="review", title="入口", status="completed"),
        LessonSpec(id="next", title="输出结果", status="current"),
        LessonSpec(id="later", title="函数调用"),
    ]

    brief = current_quest_brief(lessons, {
        "review": {"state": "review_due"},
        "next": {"state": "available"},
        "later": {"state": "locked-risk"},
    })

    assert brief is not None
    assert brief.lesson_id == "next"
    assert brief.position == 2
    assert brief.action_label == "开始第 2 关"


def test_current_quest_brief_humanizes_internal_concept_keys() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    lesson = LessonSpec(
        id="entry",
        title="程序从哪里开始运行",
        concept_refs=["entry_point", "main"],
        status="current",
    )

    brief = current_quest_brief([lesson], {"entry": {"state": "available"}})

    assert brief is not None
    assert brief.concepts == ("项目启动入口", "main")
    assert lesson.concept_refs == ["entry_point", "main"]
    assert lesson_concept_label("entry_point") == "项目启动入口"


def test_project_course_status_exposes_real_entry_state() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    lessons = [
        LessonSpec(id="one", title="入口", status="current"),
        LessonSpec(id="two", title="调用", status="pending"),
    ]

    new = project_course_status([])
    ready = project_course_status(lessons, {
        "one": {"state": "available"},
        "two": {"state": "locked-risk"},
    })
    active = project_course_status(lessons, {
        "one": {"state": "observing", "micro_goal": "找到变化位置"},
        "two": {"state": "locked-risk"},
    })
    between_quests = project_course_status(lessons, {
        "one": {"state": "archived"},
        "two": {"state": "available"},
    })
    waiting = project_course_status(
        lessons,
        {
            "one": {"state": "observing"},
            "two": {"state": "locked-risk"},
        },
        {"one": {"beat": "waiting_model_grade"}},
    )
    complete = project_course_status(lessons, {
        "one": {"state": "archived"},
        "two": {"state": "archived"},
    })

    assert (new.phase, new.action_label, new.status_label) == (
        "new", "生成课程", "尚未生成",
    )
    assert ready.phase == "ready" and ready.action_label == "开始第 1 关"
    assert ready.lesson_id == "one"
    assert active.phase == "active" and active.detail == "第 1/2 关 · 找到变化位置"
    assert active.lesson_id == "one"
    assert (
        between_quests.phase,
        between_quests.action_label,
        between_quests.status_label,
        between_quests.detail,
    ) == (
        "active",
        "开始第 2 关",
        "继续学习",
        "已完成 1/2 关 · 第 2 关待开始",
    )
    assert between_quests.lesson_id == "two"
    assert waiting.phase == "waiting_model"
    assert waiting.action_label == "继续第 1 关" and "答案已保存" in waiting.detail
    assert waiting.lesson_id == "one"
    assert complete.phase == "completed" and complete.action_label == "查看成果"


def test_daily_quest_signal_is_clear_and_low_pressure() -> None:
    active = daily_quest_signal({"completed": 0, "target": 1, "current_streak": 0})
    complete = daily_quest_signal({"completed": 1, "target": 1, "current_streak": 4})

    assert active.title == "今天只推进一个检查点"
    assert active.progress_label == "0/1" and active.streak_label == "从今天开始"
    assert complete.done and complete.title == "今日路线已点亮"
    assert complete.progress_label == "1/1" and complete.streak_label == "连续 4 天"
    assert "停" in complete.body and "也算完成" in complete.body


def test_quest_story_and_feedback_are_project_specific_and_low_penalty() -> None:
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    lesson = LessonSpec(
        id="async",
        title="理解等待点",
        concept_refs=["await"],
        user_code_refs=[CodeRef(file="app.py", lines=[2])],
    )
    opening = lesson_story_beat(lesson, position=2, total=5)
    repair = quest_beat_for_grade("wrong", support_level=2)
    chain = quest_beat_for_grade("correct", correct_chain=3)
    settlement = lesson_settlement_beat(
        lesson,
        exercises=[
            Exercise(
                intro="把等待点迁移到头像上传任务，哪一步需要 await？",
                grade="correct",
                checkpoint_role="transfer",
            )
        ],
        xp=30,
        next_title="验证任务恢复顺序",
    )

    assert opening.eyebrow == "MISSION 02 / 05"
    assert "沿 1 处项目证据" in opening.body and "await" in opening.body
    assert "实际做了什么" in opening.body
    assert "app.py" in opening.body and "最小实验" in opening.body
    assert repair.kind == "repair_open"
    assert "不会" in repair.body and "清" not in repair.title
    assert chain.kind == "correct_chain" and chain.duration_ms >= 2000
    checkpoint = quest_beat_for_grade("correct")
    assert checkpoint.kind == "checkpoint_clear"
    assert checkpoint.duration_ms >= 1600
    assert settlement.kind == "lesson_complete" and "+30 XP" in settlement.body
    assert "await" in settlement.body
    assert "1 处项目证据" not in settlement.body
    assert settlement.stage_details == (
        "app.py:L2",
        "await · 新场景迁移通过",
        "验证任务恢复顺序",
    )
    assert settlement.stage_labels == ("EVIDENCE", "MASTERY", "NEXT ROUTE")
    assert settlement.action_label == "继续下一关"


def test_review_settlement_returns_to_map_without_repeating_archive() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    settlement = review_settlement_beat(
        LessonSpec(
            id="async",
            title="理解等待点",
            concept_refs=["await", "event loop"],
        )
    )

    assert settlement.kind == "review_complete"
    assert settlement.eyebrow == "REVIEW COMPLETE"
    assert settlement.action_label == "返回课程地图"
    assert settlement.stage_labels == ("RECALL", "MASTERY", "NEXT REVIEW")
    assert "归档" not in settlement.action_label


def test_quest_story_humanizes_internal_entry_point_key() -> None:
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    lesson = LessonSpec(
        id="entry",
        title="从 Python 项目入口读懂执行顺序",
        concept_refs=["entry_point"],
        user_code_refs=[CodeRef(file="agent_cli/main.py", lines=[42])],
    )

    opening = lesson_story_beat(lesson, position=1, total=5)

    assert "项目启动入口" in opening.body
    assert "entry_point" not in opening.body


def test_story_without_code_refs_does_not_claim_real_project_evidence() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    opening = lesson_story_beat(
        LessonSpec(id="variable", title="变量", concept_refs=["variable"]),
        position=1,
        total=3,
    )

    assert "还没有提供可定位的文件行号" in opening.body
    assert "真实项目线索" not in opening.body
    assert "已经从项目记忆中标出" not in opening.body


def test_course_settlement_replaces_next_route_with_course_completion() -> None:
    from debrief.engine.curriculum_planner import LessonSpec

    settlement = lesson_settlement_beat(
        LessonSpec(id="final", title="完成项目复盘", concept_refs=["证据闭环"]),
        course_complete=True,
        next_title="不应显示的下一关",
    )

    assert settlement.title == "路线完整闭环"
    assert settlement.stage_details == (
        "本关练习证据",
        "证据闭环",
        "整条课程已完成",
    )
    assert settlement.stage_labels == ("EVIDENCE", "MASTERY", "NEXT ROUTE")
    assert settlement.action_label == "查看完成路线"


def test_grade_state_and_micro_goal_reduce_scope_after_repeated_misses() -> None:
    assert micro_goal_for("locked-risk").action == "查看前置要求"
    assert state_for_grade("correct") == "verified"
    assert state_for_grade("wrong") == "repairing"
    assert micro_goal_for("repairing", support_level=1).action == "回看代码证据"
    assert micro_goal_for("repairing", support_level=2).action == "观察唯一变化点"
    assert micro_goal_for("repairing", support_level=4).action == "完成当前微练习"


def test_review_schedule_keeps_short_first_interval() -> None:
    assert review_interval_days(1) == 1
    assert review_interval_days(2) == 3


def test_checkpoint_progress_requires_each_root_or_its_repair() -> None:
    exercises = [
        Exercise(grade="wrong"),
        Exercise(grade="correct"),
        Exercise(grade="correct", repair_for=0),
    ]

    progress = checkpoint_progress(exercises)

    assert progress.total == 2
    assert progress.resolved == 2
    assert progress.pending == 0
    assert progress.complete
    assert not checkpoint_progress([]).complete


def test_python_checkpoint_requires_successful_runtime_evidence() -> None:
    exercise = Exercise(
        type="predict_output",
        language="Python",
        code="print(4)",
        grade="correct",
        runtime_status="running",
    )

    progress = checkpoint_progress([exercise])
    assert not progress.complete
    assert progress.runtime_pending == 1
    assert "尚未完成" in checkpoint_block_message(progress)

    for status in ("failed", "timeout", "blocked", "cancelled", "interrupted"):
        exercise.runtime_status = status
        progress = checkpoint_progress([exercise])
        assert not progress.complete
        assert progress.runtime_failed == 1
        assert "未通过" in checkpoint_block_message(progress)

    exercise.runtime_status = "passed"
    progress = checkpoint_progress([exercise])
    assert progress.complete
    assert progress.runtime_pending == 0
    assert progress.runtime_failed == 0


def test_correct_blocked_checkpoint_distinguishes_model_question_from_user_answer() -> None:
    receipt = build_runtime_receipt(
        exit_code=126,
        stdout="",
        stderr="练习沙箱拦截: threading",
        elapsed_ms=0,
    )

    trace = build_execution_trace(
        exercise_type="predict_output",
        user_answer="False",
        expected_output="False",
        grade="correct",
        runtime_receipt=receipt,
        code="import threading",
    )

    assert trace.tone == "runtime-repair"
    assert "概念判断已通过" in trace.divergence
    assert "最小验证题" in trace.next_action


def test_python_describe_state_checkpoint_requires_successful_runtime() -> None:
    exercise = Exercise(
        type="describe_state",
        language="Python",
        code="value = 4",
        grade="correct",
        runtime_status="running",
    )

    progress = checkpoint_progress([exercise])
    assert not progress.complete
    assert progress.runtime_pending == 1

    exercise.runtime_status = "passed"
    progress = checkpoint_progress([exercise])
    assert progress.complete
    assert progress.runtime_pending == 0


def test_role_aware_checkpoint_progress_requires_verified_transfer() -> None:
    malformed = [
        Exercise(grade="correct", checkpoint_role="understanding"),
        Exercise(grade="correct", checkpoint_role="practice"),
    ]
    progress = checkpoint_progress(malformed)

    assert progress.resolved == 2
    assert progress.transfer_required
    assert progress.transfer_missing
    assert not progress.transfer_verified
    assert not progress.complete
    assert checkpoint_block_message(progress) == (
        "当前关卡缺少迁移检查。请重新生成当前关卡；已有答案会保留。"
    )

    malformed[-1].checkpoint_role = "transfer"
    progress = checkpoint_progress(malformed)
    assert not progress.transfer_missing
    assert progress.transfer_verified
    assert progress.complete


def test_transfer_receipt_accepts_a_correct_repair_for_transfer_root() -> None:
    from debrief.engine.gameful_learning import transfer_checkpoint_evidence

    exercises = [
        Exercise(
            intro="把等待点迁移到文件上传任务，预测恢复顺序。",
            grade="wrong",
            checkpoint_role="transfer",
        ),
        Exercise(grade="correct", checkpoint_role="repair", repair_for=0),
    ]

    assert transfer_checkpoint_evidence(exercises) == (
        "把等待点迁移到文件上传任务，预测恢复顺序。"
    )


def test_active_checkpoint_selects_one_root_or_repair_at_a_time() -> None:
    exercises = [Exercise(), Exercise()]
    assert active_checkpoint_index(exercises) == 0

    exercises[0].grade = "correct"
    assert active_checkpoint_index(exercises) == 1

    exercises[1].grade = "wrong"
    exercises.append(Exercise(repair_for=1))
    assert active_checkpoint_index(exercises) == 2

    exercises[2].grade = "correct"
    assert active_checkpoint_index(exercises) is None


def test_execution_trace_reports_first_output_divergence_without_claiming_runtime() -> None:
    trace = build_execution_trace(
        exercise_type="predict_output",
        user_answer="ready\n3",
        expected_output="ready\n4",
        grade="wrong",
        explanation="循环结束后计数器已经加到 4。",
        code="count = 3\ncount += 1\nprint(count)",
    )

    assert trace.prediction == "ready\n3"
    assert trace.validated_result == "ready\n4"
    assert trace.divergence == "第 2 行第 1 个字符开始不同"
    assert trace.source_label == "课程模型 + 项目证据"
    assert "更小检查点" in trace.next_action
    assert trace.code_lines == ("count = 3", "count += 1", "print(count)")


def test_execution_trace_marks_aligned_prediction_and_mcq_repair() -> None:
    aligned = build_execution_trace(
        exercise_type="cloze",
        user_answer="await task",
        expected_output="await task",
        grade="correct",
    )
    choice = build_execution_trace(
        exercise_type="mcq",
        user_answer="A",
        expected_output="C",
        grade="partial",
    )

    assert aligned.tone == "success" and "含义与证据一致" in aligned.divergence
    assert choice.tone == "repair" and "A" in choice.divergence and "C" in choice.divergence


def test_execution_trace_prefers_verified_sandbox_stdout() -> None:
    receipt = build_runtime_receipt(
        exit_code=0,
        stdout="ready\n4\n",
        stderr="",
        elapsed_ms=23,
    )
    trace = build_execution_trace(
        exercise_type="predict_output",
        user_answer="ready\n3",
        expected_output="model fallback",
        grade="wrong",
        runtime_receipt=receipt,
    )

    assert receipt.status == "passed"
    assert trace.validated_result == "ready\n4"
    assert trace.divergence == "第 2 行第 1 个字符开始不同"
    assert trace.source_label == "安全沙箱 + 课程模型 + 项目证据"
    assert trace.runtime_status == "passed"
    assert trace.runtime_label == "安全沙箱通过 · 23ms"


def test_describe_state_trace_keeps_semantic_answer_and_reports_runtime() -> None:
    receipt = build_runtime_receipt(
        exit_code=0,
        stdout="",
        stderr="",
        elapsed_ms=11,
    )
    trace = build_execution_trace(
        exercise_type="describe_state",
        user_answer="c.count 是 0",
        expected_output="对象状态 count 保存数字 0",
        grade="correct",
        runtime_receipt=receipt,
    )

    assert trace.validated_result == "对象状态 count 保存数字 0"
    assert trace.divergence == "课程判分通过 · 代码已在安全沙箱执行"
    assert trace.source_label == "安全沙箱 + 课程模型 + 项目证据"
    assert trace.runtime_status == "passed"


def test_failed_sandbox_run_remains_distinct_from_learning_grade() -> None:
    receipt = build_runtime_receipt(
        exit_code=1,
        stdout="",
        stderr="NameError: name 'value' is not defined",
        elapsed_ms=31,
    )
    trace = build_execution_trace(
        exercise_type="predict_output",
        user_answer="4",
        expected_output="4",
        grade="correct",
        runtime_receipt=receipt,
    )

    assert trace.grade == "correct"
    assert "NameError" in trace.validated_result
    assert trace.runtime_status == "failed"
    assert "退出码 1" in trace.runtime_label
    assert trace.source_label == "安全沙箱 + 课程模型 + 项目证据"
    assert trace.divergence == "安全运行在产生预期输出前停止"
    assert trace.next_action == "保留当前判断，换成可运行代码后再验证"


def test_toml_metadata_checkpoint_does_not_require_python_runtime() -> None:
    from debrief.engine.curriculum_planner import Exercise
    from debrief.engine.gameful_learning import checkpoint_runtime_required

    exercise = Exercise(
        type="predict_output",
        intro="这条命令会调用什么？",
        code='[project.gui-scripts]\ngreet = "hello.cli:say_hello"',
        expected_output="导入 hello.cli 模块并调用 say_hello() 函数",
        language="Python",
    )

    assert checkpoint_runtime_required(exercise) is False


def test_python_output_checkpoint_still_requires_runtime() -> None:
    from debrief.engine.curriculum_planner import Exercise
    from debrief.engine.gameful_learning import checkpoint_runtime_required

    exercise = Exercise(
        type="predict_output",
        intro="会输出什么？",
        code="value = 2 + 2\nprint(value)",
        expected_output="4",
        language="Python",
    )

    assert checkpoint_runtime_required(exercise) is True


def test_execution_trace_derives_concept_scene_from_real_python_source() -> None:
    cases = (
        ("value = 2\nvalue += 3\nprint(value)", "state", "状态变化", "value <- 2"),
        ("if ready:\n    print('go')\nelse:\n    print('wait')", "branch", "条件分岔", "if ready"),
        ("for item in items:\n    print(item)", "loop", "循环回路", "item in items"),
        ("result = await client.fetch()", "state", "状态变化", "result <- await client.fetch()"),
        ("print(load_data())", "call", "调用传递", "print()"),
    )
    for code, kind, label, cue in cases:
        trace = build_execution_trace(
            exercise_type="predict_output",
            user_answer="ok",
            expected_output="ok",
            grade="correct",
            code=code,
        )
        assert trace.scene_kind == kind
        assert trace.scene_label == label
        assert cue in trace.scene_cues


def test_execution_trace_uses_bounded_fallback_scene_for_non_python_source() -> None:
    trace = build_execution_trace(
        exercise_type="predict_output",
        user_answer="3",
        expected_output="3",
        grade="correct",
        code="for (const item of items) {\n  console.log(item);\n}",
    )

    assert trace.scene_kind == "loop"
    assert trace.scene_label == "循环回路"
    assert trace.scene_cues == ("for (const item of items) {",)
    assert len(trace.scene_cues[0]) <= 34

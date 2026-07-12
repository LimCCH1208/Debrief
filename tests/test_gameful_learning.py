from debrief.engine.gameful_learning import (
    micro_goal_for,
    normalize_presence,
    should_teacher_intervene,
    state_for_grade,
    teacher_motion_for,
    review_interval_days,
)


def test_grade_state_and_micro_goal_reduce_scope_after_repeated_misses() -> None:
    assert micro_goal_for("locked-risk").action == "查看前置要求"
    assert state_for_grade("correct") == "verified"
    assert state_for_grade("wrong") == "repairing"
    assert micro_goal_for("repairing", support_level=1).action == "回看代码证据"
    assert micro_goal_for("repairing", support_level=2).action == "观察唯一变化点"
    assert micro_goal_for("repairing", support_level=4).action == "完成当前微练习"


def test_teacher_presence_changes_frequency_not_learning_rules() -> None:
    assert normalize_presence("missing") == "standard"
    assert not should_teacher_intervene("quiet", "lesson_opened")
    assert should_teacher_intervene("standard", "lesson_opened")
    assert should_teacher_intervene("active", "answer_submitted")
    assert should_teacher_intervene("quiet", "repairing", support_level=2)
    assert should_teacher_intervene("quiet", "part_completed")


def test_each_teacher_has_distinct_motion_semantics() -> None:
    assert teacher_motion_for("mira", "lesson_opened") == "observe"
    assert teacher_motion_for("rowan", "lesson_opened") == "inspect"
    assert teacher_motion_for("mira", "answer_wrong") == "reframe"
    assert teacher_motion_for("rowan", "answer_wrong") == "compress"
    assert review_interval_days(1) == 1
    assert review_interval_days(2) == 3

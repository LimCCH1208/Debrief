from debrief.engine.gameful_learning import (
    active_checkpoint_index,
    checkpoint_progress,
    micro_goal_for,
    normalize_presence,
    should_teacher_intervene,
    state_for_grade,
    teacher_motion_for,
    review_interval_days,
)
from debrief.engine.curriculum_planner import Exercise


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
    assert should_teacher_intervene("quiet", "answer_wrong", support_level=2)
    assert not should_teacher_intervene("quiet", "answer_wrong", support_level=1)
    assert should_teacher_intervene("quiet", "part_completed")


def test_each_teacher_has_distinct_motion_semantics() -> None:
    assert teacher_motion_for("mira", "lesson_opened") == "observe"
    assert teacher_motion_for("rowan", "lesson_opened") == "inspect"
    assert teacher_motion_for("mira", "answer_wrong") == "reframe"
    assert teacher_motion_for("rowan", "answer_wrong") == "compress"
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

from debrief.engine.gameful_learning import (
    active_checkpoint_index,
    checkpoint_progress,
    current_quest_brief,
    lesson_settlement_beat,
    lesson_story_beat,
    micro_goal_for,
    normalize_presence,
    quest_beat_for_grade,
    should_teacher_intervene,
    state_for_grade,
    teacher_expression_for,
    teacher_motion_for,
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
    settlement = lesson_settlement_beat(lesson, xp=30)

    assert opening.eyebrow == "MISSION 02 / 05"
    assert "1 处项目证据" in opening.body and "await" in opening.body
    assert "app.py" in opening.body and "最小实验" in opening.body
    assert repair.kind == "repair_open"
    assert "不会" in repair.body and "清" not in repair.title
    assert chain.kind == "correct_chain" and chain.duration_ms > 1000
    assert settlement.kind == "lesson_complete" and "+30 XP" in settlement.body
    assert "1 处项目证据" in settlement.body and "await" in settlement.body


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
    assert should_teacher_intervene("standard", "answer_submitted")
    assert should_teacher_intervene("standard", "answer_correct")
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
    assert teacher_expression_for("mira", "answer_wrong") == "curious"
    assert teacher_expression_for("rowan", "answer_wrong") == "steady"
    assert teacher_expression_for("mira", "answer_correct") == "bright"
    assert teacher_expression_for("rowan", "answer_correct") == "proud"
    assert teacher_motion_for("mira", "surprise_praise") == "part_complete"
    assert teacher_expression_for("rowan", "surprise_praise") == "celebrate"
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

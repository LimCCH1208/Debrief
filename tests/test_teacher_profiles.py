from debrief.engine.teacher_profiles import (
    DEFAULT_TEACHER_ID,
    TEACHERS,
    attributed_feedback,
    checkpoint_feedback,
    get_teacher,
    local_grade_feedback,
    teaching_voice_block,
    teacher_event_feedback,
    teacher_asset_path,
)


def test_teacher_profiles_keep_distinct_teaching_styles() -> None:
    assert [teacher.id for teacher in TEACHERS] == ["mira", "rowan"]
    assert get_teacher("mira").role == "概念引导师"
    assert get_teacher("rowan").role == "代码教练"
    assert get_teacher("mira").teaching_style != get_teacher("rowan").teaching_style
    assert "精准挑错" in get_teacher("mira").teaching_style
    assert "混乱压缩" in get_teacher("rowan").teaching_style


def test_teacher_profile_falls_back_to_default() -> None:
    assert get_teacher("missing").id == DEFAULT_TEACHER_ID


def test_teacher_voice_changes_method_but_keeps_standards() -> None:
    mira = teaching_voice_block("mira", surface="课程节点讲解")
    rowan = teaching_voice_block("rowan", surface="课程节点讲解")

    assert "Mira" in mira and "精准挑错者" in mira
    assert "Rowan" in rowan and "混乱压缩者" in rowan
    assert "不得改变知识顺序、正确答案、评分尺度或练习难度" in mira
    assert "不得改变知识顺序、正确答案、评分尺度或练习难度" in rowan
    assert "不撒娇、不调情" in mira
    assert "不撒娇、不调情" in rowan


def test_teacher_feedback_is_distinct_and_attributed() -> None:
    assert local_grade_feedback("mira", "correct") != local_grade_feedback("rowan", "correct")
    assert attributed_feedback("rowan", "答案一致") == "Rowan · 答案一致"
    assert "证据" in checkpoint_feedback("mira", "exercise_correct")
    assert "最小验证" in checkpoint_feedback("rowan", "exercise_partial")
    assert teacher_event_feedback("mira", "lesson_opened") != teacher_event_feedback(
        "rowan", "lesson_opened"
    )
    assert "证据" in teacher_event_feedback("mira", "lesson_opened")
    assert "当前代码" in teacher_event_feedback("rowan", "lesson_opened")
    assert "只找这一个断点" in teacher_event_feedback(
        "mira", "answer_wrong", support_level=2
    )


def test_teacher_surprise_praise_is_rare_stronger_and_evidence_specific() -> None:
    normal = teacher_event_feedback("mira", "answer_correct")
    surprise = teacher_event_feedback("mira", "answer_correct", surprise=True)
    repaired = teacher_event_feedback("rowan", "repair_completed", surprise=True)

    assert normal != surprise
    assert "太漂亮了" in surprise
    assert "证据" in surprise
    assert "这个很硬" in repaired


def test_teacher_assets_resolve_to_full_resolution_pngs() -> None:
    for teacher in TEACHERS:
        path = teacher_asset_path(teacher.id)
        assert path.exists()
        assert path.suffix == ".png"
        assert path.stat().st_size > 100_000


def test_teacher_assets_have_valid_display_p3_profiles_without_png_warnings() -> None:
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtGui import QImage

    png_warnings: list[str] = []

    def collect_png_warning(_message_type, _context, message: str) -> None:
        if "libpng" in message or "iCCP" in message:
            png_warnings.append(message)

    previous_handler = qInstallMessageHandler(collect_png_warning)
    try:
        images = [QImage(str(teacher_asset_path(teacher.id))) for teacher in TEACHERS]
    finally:
        qInstallMessageHandler(previous_handler)

    assert all(not image.isNull() for image in images)
    assert all(image.colorSpace().isValid() for image in images)
    assert all("Display P3" in image.colorSpace().description() for image in images)
    assert png_warnings == []

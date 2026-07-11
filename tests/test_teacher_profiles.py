from debrief.engine.teacher_profiles import DEFAULT_TEACHER_ID, TEACHERS, get_teacher


def test_teacher_profiles_keep_distinct_teaching_styles() -> None:
    assert [teacher.id for teacher in TEACHERS] == ["mira", "rowan"]
    assert get_teacher("mira").role == "概念引导师"
    assert get_teacher("rowan").role == "代码教练"
    assert get_teacher("mira").teaching_style != get_teacher("rowan").teaching_style


def test_teacher_profile_falls_back_to_default() -> None:
    assert get_teacher("missing").id == DEFAULT_TEACHER_ID

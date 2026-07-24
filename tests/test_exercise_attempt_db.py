from __future__ import annotations


def test_course_attempt_is_owned_without_chat_session_and_isolated_by_project(
    tmp_path,
) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        first_project = database.upsert_project("/first", "first")
        second_project = database.upsert_project("/second", "second")
        database.add_exercise_attempt(
            None,
            "print(4)",
            "4\n",
            "",
            0,
            9,
            first_project,
            "lesson-1#0",
        )

        first_attempts = database.list_exercise_attempts_for_project(first_project)
        second_attempts = database.list_exercise_attempts_for_project(second_project)
    finally:
        database.close()

    assert len(first_attempts) == 1
    assert first_attempts[0]["session_id"] is None
    assert first_attempts[0]["project_id"] == first_project
    assert first_attempts[0]["lesson_id"] == "lesson-1#0"
    assert second_attempts == []

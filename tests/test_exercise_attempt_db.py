from __future__ import annotations

import sqlite3

import pytest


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


def test_runtime_receipt_and_new_session_roll_back_together(tmp_path) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        project_id = database.upsert_project("/project", "project")
        database._conn.execute(
            "CREATE TRIGGER reject_exercise_attempt "
            "BEFORE INSERT ON exercise_attempt "
            "BEGIN SELECT RAISE(ABORT, 'forced receipt failure'); END"
        )

        with pytest.raises(sqlite3.IntegrityError, match="forced receipt failure"):
            database.record_exercise_attempt(
                None,
                "print(4)",
                "4\n",
                "",
                0,
                9,
                project_id=project_id,
                lesson_id="lesson-1#0",
            )

        session_count = database._conn.execute(
            "SELECT COUNT(*) FROM session WHERE project_id = ?",
            (project_id,),
        ).fetchone()[0]
        attempt_count = database._conn.execute(
            "SELECT COUNT(*) FROM exercise_attempt WHERE project_id = ?",
            (project_id,),
        ).fetchone()[0]
    finally:
        database.close()

    assert session_count == 0
    assert attempt_count == 0


def test_runtime_receipt_rejects_session_owned_by_another_project(tmp_path) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        first_project = database.upsert_project("/first", "first")
        second_project = database.upsert_project("/second", "second")
        first_session = database.create_session(first_project, "main.py", 1)

        with pytest.raises(
            sqlite3.IntegrityError,
            match="does not belong to project",
        ):
            database.record_exercise_attempt(
                first_session,
                "print(4)",
                "4\n",
                "",
                0,
                9,
                project_id=second_project,
                lesson_id="lesson-1#0",
            )

        attempts = database.list_exercise_attempts_for_project(second_project)
    finally:
        database.close()

    assert attempts == []


def test_latest_runtime_receipt_requires_exact_run_identity(tmp_path) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        project_id = database.upsert_project("/project", "project")
        database.record_exercise_attempt(
            None,
            "print(4)",
            "4\n",
            "",
            0,
            9,
            project_id=project_id,
            lesson_id="lesson-1#0",
        )

        exact = database.latest_exercise_attempt(
            project_id,
            "lesson-1#0",
            "print(4)",
            not_before="2000-01-01T00:00:00",
        )
        wrong_code = database.latest_exercise_attempt(
            project_id,
            "lesson-1#0",
            "print(5)",
            not_before="2000-01-01T00:00:00",
        )
        future_run = database.latest_exercise_attempt(
            project_id,
            "lesson-1#0",
            "print(4)",
            not_before="2099-01-01T00:00:00",
        )
    finally:
        database.close()

    assert exact is not None
    assert exact["stdout"] == "4\n"
    assert wrong_code is None
    assert future_run is None

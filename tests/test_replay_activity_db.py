from __future__ import annotations

from datetime import date, timedelta


def test_replay_days_include_course_exercises_and_learning_events(tmp_path) -> None:
    from debrief.data.db import DB

    db = DB(tmp_path / "debrief.sqlite3")
    project = tmp_path / "project"
    project.mkdir()
    project_id = db.upsert_project(str(project), project.name)
    other = tmp_path / "other"
    other.mkdir()
    other_id = db.upsert_project(str(other), other.name)
    day = date.today().isoformat()
    other_day = (date.today() - timedelta(days=1)).isoformat()
    try:
        db.add_exercise_attempt(
            None,
            "print('ok')",
            "ok",
            "",
            0,
            8,
            project_id,
            "lesson-1",
        )
        db.record_learning_event(
            event_type="lesson_completed",
            evidence_key=f"project:{project_id}:lesson:lesson-1:completed",
            xp=30,
            meaningful=True,
            project_id=project_id,
            lesson_id="lesson-1",
            grade="pass",
            occurred_at=f"{day}T10:15:00",
        )
        db.record_learning_event(
            event_type="lesson_completed",
            evidence_key=f"project:{other_id}:lesson:lesson-9:completed",
            xp=30,
            meaningful=True,
            project_id=other_id,
            lesson_id="lesson-9",
            occurred_at=f"{other_day}T10:15:00",
        )

        rows = db.list_active_days(project_id)
        today = next(row for row in rows if row["d"] == day)
        assert today["learning_count"] == 1
        assert today["exercise_count"] == 1
        assert today["mc"] == 2
        assert today["sc"] == 1
        assert all(row["d"] != other_day for row in rows)

        evidence = db.get_replay_evidence_for_day(
            project_id,
            day,
        )
        assert [item["evidence_type"] for item in evidence] == [
            "exercise",
            "learning",
        ]
        assert "运行通过" in evidence[0]["content"]
        assert "完成关卡" in evidence[1]["content"]
        assert "lesson-1" in evidence[1]["content"]
    finally:
        db.close()


def test_replay_days_keep_summary_only_dates_visible(tmp_path) -> None:
    from debrief.data.db import DB

    db = DB(tmp_path / "debrief.sqlite3")
    project = tmp_path / "project"
    project.mkdir()
    project_id = db.upsert_project(str(project), project.name)
    try:
        db.upsert_daily_summary(
            project_id,
            "2026-07-20",
            "保留的总结",
            0,
            0,
            0,
        )

        assert db.list_active_days(project_id) == [{
            "d": "2026-07-20",
            "sc": 0,
            "mc": 0,
            "has_summary": 1,
            "chat_count": 0,
            "exercise_count": 0,
            "learning_count": 0,
        }]
    finally:
        db.close()

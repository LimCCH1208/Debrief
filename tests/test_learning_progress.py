import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from debrief.data.db import DB
from debrief.engine.learning_progress import record_grade, record_lesson_completed


def _create_project(db: DB, tmp_path, name: str = "project") -> int:
    return db.upsert_project(str(tmp_path / name), name)


def test_learning_event_is_deduplicated_and_persisted(tmp_path) -> None:
    path = tmp_path / "debrief.sqlite3"
    db = DB(path)
    project_id = _create_project(db, tmp_path)
    first = record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        occurred_at="2026-07-09T10:00:00",
    )
    duplicate = record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        occurred_at="2026-07-09T10:01:00",
    )
    db.close()

    reopened = DB(path)
    try:
        assert first.xp == 10
        assert duplicate.xp == 0
        assert reopened.get_learning_progress()["total_xp"] == 10
        assert len(reopened.list_learning_events()) == 1
    finally:
        reopened.close()


def test_cancelled_grade_rolls_back_event_and_xp(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    checks = 0

    def cancelled() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 2

    try:
        project_id = _create_project(db, tmp_path)
        with pytest.raises(InterruptedError):
            record_grade(
                db,
                project_id=project_id,
                lesson_key="lesson-cancelled#0",
                grade="correct",
                cancelled=cancelled,
            )

        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
    finally:
        db.close()


@pytest.mark.skipif(os.name == "nt", reason="SIGKILL recovery is a POSIX lifecycle test")
def test_lesson_settlement_rolls_back_when_process_is_killed(tmp_path) -> None:
    path = tmp_path / "debrief.sqlite3"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import sys,time; "
                "from pathlib import Path; "
                "from debrief.data.db import DB; "
                "from debrief.engine.learning_progress import record_lesson_completed; "
                "db=DB(Path(sys.argv[1])); "
                "pid=db.upsert_project('/project','project'); "
                "db.upsert_user_concept_v3('entry_point',0,source_project_id=pid); "
                "tx=db.write_transaction(); tx.__enter__(); "
                "record_lesson_completed(db,project_id=pid,lesson_id='lesson-1'); "
                "db.apply_mastery_evidence_batch("
                "project_id=pid,lesson_id='lesson-1',concepts=['entry_point'],"
                "outcome='lesson_completed'); "
                "db.upsert_learning_quest_run("
                "project_id=pid,lesson_id='lesson-1',beat='lesson_complete'); "
                "db.upsert_learning_node_state("
                "project_id=pid,lesson_id='lesson-1',part=1,state='archived'); "
                "print(pid,flush=True); time.sleep(30)"
            ),
            str(path),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert child.stdout is not None
    project_id = int(child.stdout.readline().strip())
    child.kill()
    child.wait(timeout=5)

    db = DB(path)
    try:
        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
        assert db.get_mastery_level("entry_point") == 0
        assert db.get_learning_quest_run(project_id, "lesson-1") is None
        assert db.get_learning_node_state(project_id, "lesson-1") is None
        assert db._conn.execute(
            "SELECT COUNT(*) FROM mastery_evidence"
        ).fetchone()[0] == 0
        assert db._conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()


def test_wrong_answer_records_evidence_without_rewarding_failure(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        award = record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-2#0",
            grade="wrong",
            occurred_at="2026-07-09T10:00:00",
        )
        assert award.xp == 0
        assert db.get_learning_progress()["current_streak"] == 0
        assert db.list_learning_events()[0]["meaningful"] == 0
    finally:
        db.close()


def test_correcting_a_miss_earns_repair_bonus_once(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-2#0",
            grade="wrong",
            occurred_at="2026-07-09T10:00:00",
        )
        repaired = record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-2#0",
            grade="correct",
            occurred_at="2026-07-09T10:04:00",
        )
        assert repaired.repaired
        assert repaired.xp == 15
        assert db.get_learning_progress()["total_xp"] == 15
    finally:
        db.close()


def test_generated_retry_index_closes_one_lesson_repair_loop(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-4#0",
            grade="wrong",
            occurred_at="2026-07-09T10:00:00",
        )
        repaired = record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-4#1",
            grade="correct",
            occurred_at="2026-07-09T10:02:00",
        )
        next_correct = record_grade(
            db,
            project_id=project_id,
            lesson_key="lesson-4#2",
            grade="correct",
            occurred_at="2026-07-09T10:04:00",
        )
        assert repaired.repaired and repaired.xp == 15
        assert not next_correct.repaired and next_correct.xp == 10
        assert db.get_learning_progress()["total_xp"] == 25
    finally:
        db.close()


def test_meaningful_learning_days_advance_streak(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        for index, day in enumerate(("2026-07-07", "2026-07-08", "2026-07-09")):
            record_grade(
                db,
                project_id=project_id,
                lesson_key=f"lesson-{index}#0",
                grade="correct",
                occurred_at=f"{day}T20:00:00",
            )
        progress = db.get_learning_progress(as_of="2026-07-09")
        assert progress["current_streak"] == 3
        assert progress["longest_streak"] == 3
        assert progress["last_learning_date"] == "2026-07-09"
    finally:
        db.close()


def test_gap_restarts_current_streak_without_losing_longest(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        for index, day in enumerate(("2026-07-01", "2026-07-02", "2026-07-05")):
            record_grade(
                db,
                project_id=project_id,
                lesson_key=f"lesson-{index}#0",
                grade="partial",
                occurred_at=f"{day}T08:00:00",
            )
        progress = db.get_learning_progress(as_of="2026-07-05")
        assert progress["current_streak"] == 1
        assert progress["longest_streak"] == 2
    finally:
        db.close()


def test_lesson_completion_award_is_deduplicated(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        first = record_lesson_completed(
            db,
            project_id=project_id,
            lesson_id="lesson-3",
            occurred_at="2026-07-09T12:00:00",
        )
        duplicate = record_lesson_completed(
            db,
            project_id=project_id,
            lesson_id="lesson-3",
            occurred_at="2026-07-09T12:01:00",
        )
        assert first.xp == 30
        assert duplicate.xp == 0
        assert db.get_learning_progress()["total_xp"] == 30
    finally:
        db.close()


def test_mastery_evidence_batch_rolls_back_and_retries_once(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        for concept in ("await", "event_loop"):
            db.upsert_user_concept_v3(
                concept,
                0,
                source_project_id=project_id,
            )
        db._conn.executescript(
            """
            CREATE TRIGGER fail_event_loop_mastery
            BEFORE UPDATE OF mastery_level ON user_knowledge
            WHEN OLD.concept_name = 'event_loop'
            BEGIN
                SELECT RAISE(ABORT, 'injected mastery failure');
            END;
            """
        )

        with pytest.raises(sqlite3.IntegrityError, match="injected mastery failure"):
            db.apply_mastery_evidence_batch(
                project_id=project_id,
                lesson_id="lesson-1#0",
                concepts=["await", "event_loop"],
                outcome="grade_correct",
                occurred_at="2026-07-23T10:00:00",
            )

        assert db.get_mastery_level("await") == 0
        assert db.get_mastery_level("event_loop") == 0
        assert db._conn.execute(
            "SELECT COUNT(*) FROM mastery_evidence"
        ).fetchone()[0] == 0
        assert db._conn.execute(
            "SELECT COUNT(*) FROM concept_review_schedule"
        ).fetchone()[0] == 0

        db._conn.execute("DROP TRIGGER fail_event_loop_mastery")
        first = db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="lesson-1#0",
            concepts=["await", "event_loop"],
            outcome="grade_correct",
            occurred_at="2026-07-23T10:01:00",
        )
        duplicate = db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="lesson-1#0",
            concepts=["await", "event_loop"],
            outcome="grade_correct",
            occurred_at="2026-07-23T10:02:00",
        )

        assert first["inserted"] == ["await", "event_loop"]
        assert duplicate["inserted"] == []
        assert db.get_mastery_level("await") == 1
        assert db.get_mastery_level("event_loop") == 1
        assert db._conn.execute(
            "SELECT COUNT(*) FROM mastery_evidence"
        ).fetchone()[0] == 2
        assert db._conn.execute(
            "SELECT COUNT(*) FROM concept_review_schedule"
        ).fetchone()[0] == 2
        assert db.list_learning_events() == []
    finally:
        db.close()


def test_due_reviews_are_isolated_for_same_named_concepts_across_projects(
    tmp_path,
) -> None:
    path = tmp_path / "debrief.sqlite3"
    db = DB(path)
    first_project = _create_project(db, tmp_path, "python-project")
    second_project = _create_project(db, tmp_path, "typescript-project")
    try:
        db.apply_mastery_evidence_batch(
            project_id=first_project,
            lesson_id="python-main#0",
            concepts=["main"],
            outcome="grade_correct",
            occurred_at="2026-07-01T09:00:00",
        )
        assert [
            row["concept_name"]
            for row in db.get_due_reviews(first_project, "2026-07-10T00:00:00")
        ] == ["main"]
        assert db.get_due_reviews(second_project, "2026-07-10T00:00:00") == []

        db.apply_mastery_evidence_batch(
            project_id=first_project,
            lesson_id="python-main",
            concepts=["main"],
            outcome="lesson_completed",
            occurred_at="2026-07-01T09:05:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=first_project,
            lesson_id="python-main#review",
            concepts=["main"],
            outcome="review_pass",
            occurred_at="2026-07-01T09:10:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=first_project,
            lesson_id="python-main#0",
            concepts=["main"],
            outcome="grade_correct",
            occurred_at="2026-07-01T09:00:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=second_project,
            lesson_id="typescript-main#0",
            concepts=["main"],
            outcome="grade_correct",
            occurred_at="2026-07-02T09:00:00",
        )

        assert db.get_mastery_level("main") == 3
        assert db.get_due_reviews(first_project, "2099-01-01T00:00:00") == []
        second_due = db.get_due_reviews(
            second_project,
            "2099-01-01T00:00:00",
        )
        assert [(row["concept_name"], row["mastery_level"]) for row in second_due] == [
            ("main", 1)
        ]
        assert db.count_due_reviews("2099-01-01T00:00:00") == 1
    finally:
        db.close()

    reopened = DB(path)
    try:
        assert reopened.get_due_reviews(
            first_project,
            "2099-01-01T00:00:00",
        ) == []
        assert [
            (row["concept_name"], row["mastery_level"])
            for row in reopened.get_due_reviews(
                second_project,
                "2099-01-01T00:00:00",
            )
        ] == [("main", 1)]
    finally:
        reopened.close()


def test_stale_streak_reads_as_zero_without_erasing_longest(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        for index, day in enumerate(("2026-07-07", "2026-07-08")):
            record_grade(
                db,
                project_id=project_id,
                lesson_key=f"lesson-{index}#0",
                grade="correct",
                occurred_at=f"{day}T10:00:00",
            )
        progress = db.get_learning_progress(as_of="2026-07-10")
        assert progress["current_streak"] == 0
        assert progress["longest_streak"] == 2
        assert progress["last_learning_date"] == "2026-07-08"
    finally:
        db.close()


def test_learning_quest_run_survives_restart_and_keeps_best_chain(tmp_path) -> None:
    path = tmp_path / "debrief.sqlite3"
    db = DB(path)
    project_id = _create_project(db, tmp_path)
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id="lesson-2#1",
        beat="checkpoint_clear",
        checkpoint_index=2,
        correct_chain=3,
        best_chain=3,
        mistakes=1,
    )
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id="lesson-2",
        beat="repair_open",
        checkpoint_index=3,
        correct_chain=0,
        best_chain=0,
        mistakes=2,
    )
    db.close()

    reopened = DB(path)
    try:
        run = reopened.get_learning_quest_run(project_id, "lesson-2")
        assert run is not None
        assert run["beat"] == "repair_open"
        assert run["checkpoint_index"] == 3
        assert run["correct_chain"] == 0
        assert run["best_chain"] == 3
        assert run["mistakes"] == 2
        assert [item["lesson_id"] for item in reopened.list_learning_quest_runs(project_id)] == [
            "lesson-2"
        ]
    finally:
        reopened.close()


def test_grade_result_receipt_survives_restart_and_replaces_only_same_checkpoint(
    tmp_path,
) -> None:
    path = tmp_path / "debrief.sqlite3"
    db = DB(path)
    project_id = _create_project(db, tmp_path)
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-2#1",
        exercise_sha256="exercise-a",
        answer_sha256="answer-a",
        grade="partial",
        feedback="再检查一次边界条件",
        model_route="relay:model-a",
    )
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-2#1",
        exercise_sha256="exercise-b",
        answer_sha256="answer-b",
        grade="correct",
        feedback="判断正确",
        model_route="openai:model-b",
    )
    db.close()

    reopened = DB(path)
    try:
        receipt = reopened.get_grade_result_receipt(project_id, "lesson-2#1")
        assert receipt is not None
        assert receipt["exercise_sha256"] == "exercise-b"
        assert receipt["answer_sha256"] == "answer-b"
        assert receipt["grade"] == "correct"
        assert receipt["feedback"] == "判断正确"
        assert receipt["model_route"] == "openai:model-b"
        assert len(reopened.list_grade_result_receipts(project_id)) == 1

        reopened.delete_grade_result_receipt(project_id, "lesson-2#1")
        assert reopened.get_grade_result_receipt(project_id, "lesson-2#1") is None
    finally:
        reopened.close()


def test_clear_learning_route_state_preserves_learning_history_and_other_projects(
    tmp_path,
) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        first_project = _create_project(db, tmp_path, "first")
        second_project = _create_project(db, tmp_path, "second")
        for project_id in (first_project, second_project):
            db.upsert_learning_node_state(
                project_id=project_id,
                lesson_id="lesson-1",
                part=1,
                state="archived",
            )
            db.upsert_learning_quest_run(
                project_id=project_id,
                lesson_id="lesson-1",
                beat="lesson_complete",
            )
            db.upsert_grade_result_receipt(
                project_id=project_id,
                lesson_key="lesson-1#0",
                exercise_sha256="exercise",
                answer_sha256="answer",
                grade="correct",
                feedback="完成",
            )
        record_grade(
            db,
            project_id=first_project,
            lesson_key="lesson-1#0",
            grade="correct",
            occurred_at="2026-07-09T10:00:00",
        )

        db.clear_learning_route_state(first_project)

        assert db.list_learning_node_states(first_project) == []
        assert db.list_learning_quest_runs(first_project) == []
        assert db.list_grade_result_receipts(first_project) == []
        assert len(db.list_learning_node_states(second_project)) == 1
        assert len(db.list_learning_quest_runs(second_project)) == 1
        assert len(db.list_grade_result_receipts(second_project)) == 1
        assert db.get_learning_progress()["total_xp"] == 10
        assert len(db.list_learning_events()) == 1
    finally:
        db.close()


def test_prune_learning_route_state_removes_only_inactive_route_rows(
    tmp_path,
) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path, "current")
        other_project = _create_project(db, tmp_path, "other")
        for target_project, lesson_id in (
            (project_id, "lesson-current"),
            (project_id, "local-stale"),
            (other_project, "local-stale"),
        ):
            db.upsert_learning_node_state(
                project_id=target_project,
                lesson_id=lesson_id,
                part=1,
                state="archived",
            )
            db.upsert_learning_quest_run(
                project_id=target_project,
                lesson_id=lesson_id,
                beat="lesson_complete",
            )
        record_grade(
            db,
            project_id=project_id,
            lesson_key="local-stale#0",
            grade="correct",
            occurred_at="2026-07-24T09:00:00",
        )

        result = db.prune_learning_route_state(project_id, {"lesson-current"})

        assert result == {"node_states": 1, "quest_runs": 1}
        assert [
            row["lesson_id"] for row in db.list_learning_node_states(project_id)
        ] == ["lesson-current"]
        assert [
            row["lesson_id"] for row in db.list_learning_quest_runs(project_id)
        ] == ["lesson-current"]
        assert len(db.list_learning_node_states(other_project)) == 1
        assert len(db.list_learning_quest_runs(other_project)) == 1
        assert db.get_learning_progress()["total_xp"] == 10
        assert db.list_learning_events()[0]["lesson_id"] == "local-stale#0"
    finally:
        db.close()


def test_prune_learning_route_state_joins_outer_transaction(
    tmp_path,
) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path, "current")
        for lesson_id in ("lesson-current", "lesson-stale"):
            db.upsert_learning_node_state(
                project_id=project_id,
                lesson_id=lesson_id,
                part=1,
                state="archived",
            )
            db.upsert_learning_quest_run(
                project_id=project_id,
                lesson_id=lesson_id,
                beat="lesson_complete",
            )

        with pytest.raises(RuntimeError, match="abort route sync"):
            with db.write_transaction():
                result = db.prune_learning_route_state(
                    project_id,
                    {"lesson-current"},
                )
                assert result == {"node_states": 1, "quest_runs": 1}
                raise RuntimeError("abort route sync")

        assert {
            row["lesson_id"]
            for row in db.list_learning_node_states(project_id)
        } == {"lesson-current", "lesson-stale"}
        assert {
            row["lesson_id"]
            for row in db.list_learning_quest_runs(project_id)
        } == {"lesson-current", "lesson-stale"}
    finally:
        db.close()


def test_reconcile_learning_route_state_keeps_only_mapped_lessons(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path, "refresh")
        for lesson_id in ("old-entry", "old-removed"):
            db.upsert_learning_node_state(
                project_id=project_id,
                lesson_id=lesson_id,
                part=1,
                state="archived",
                checkpoint_index=2,
            )
            db.upsert_learning_quest_run(
                project_id=project_id,
                lesson_id=lesson_id,
                beat="lesson_complete",
                best_chain=3,
            )
        record_grade(
            db,
            project_id=project_id,
            lesson_key="old-entry#0",
            grade="correct",
            occurred_at="2026-07-23T09:00:00",
        )
        record_lesson_completed(
            db,
            project_id=project_id,
            lesson_id="old-entry",
            occurred_at="2026-07-23T09:05:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="old-entry#0",
            concepts=["entry_point"],
            outcome="grade_correct",
            occurred_at="2026-07-23T09:00:00",
        )
        db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="old-entry",
            concepts=["entry_point"],
            outcome="lesson_completed",
            occurred_at="2026-07-23T09:05:00",
        )

        result = db.reconcile_learning_route_state(
            project_id,
            {"old-entry": "new-entry"},
        )

        assert result == {
            "node_states": 1,
            "quest_runs": 1,
            "learning_events": 2,
            "mastery_evidence": 2,
        }
        assert db.get_learning_node_state(project_id, "old-entry") is None
        kept_node = db.get_learning_node_state(project_id, "new-entry")
        assert kept_node is not None
        assert kept_node["state"] == "archived"
        assert kept_node["checkpoint_index"] == 2
        assert db.get_learning_quest_run(project_id, "old-removed") is None
        kept_run = db.get_learning_quest_run(project_id, "new-entry")
        assert kept_run is not None
        assert kept_run["beat"] == "lesson_complete"
        assert kept_run["best_chain"] == 3
        events = db.list_learning_events()
        assert {event["lesson_id"] for event in events} == {
            "new-entry",
            "new-entry#0",
        }
        assert all(":lesson:new-entry" in event["evidence_key"] for event in events)
        mastery_rows = db._conn.execute(
            "SELECT lesson_id, evidence_key FROM mastery_evidence "
            "WHERE project_id = ? ORDER BY lesson_id",
            (project_id,),
        ).fetchall()
        assert {row["lesson_id"] for row in mastery_rows} == {
            "new-entry",
            "new-entry#0",
        }
        assert all(
            ":lesson:new-entry" in row["evidence_key"]
            for row in mastery_rows
        )
        repeated = db.reconcile_learning_route_state(
            project_id,
            {"old-entry": "new-entry"},
        )
        assert repeated == {
            "node_states": 1,
            "quest_runs": 1,
            "learning_events": 0,
            "mastery_evidence": 0,
        }
        assert db.get_learning_node_state(project_id, "new-entry") is not None
        assert db.get_learning_quest_run(project_id, "new-entry") is not None
        assert db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="new-entry#0",
            concepts=["entry_point"],
            outcome="grade_correct",
        )["inserted"] == []
        assert db.apply_mastery_evidence_batch(
            project_id=project_id,
            lesson_id="new-entry",
            concepts=["entry_point"],
            outcome="lesson_completed",
        )["inserted"] == []
        assert db.get_learning_progress()["total_xp"] == 40
        assert record_grade(
            db,
            project_id=project_id,
            lesson_key="new-entry#0",
            grade="correct",
        ).xp == 0
        assert record_lesson_completed(
            db,
            project_id=project_id,
            lesson_id="new-entry",
        ).xp == 0
        assert db.get_learning_progress()["total_xp"] == 40
    finally:
        db.close()


def test_daily_quest_counts_meaningful_progress_without_penalizing_miss(tmp_path) -> None:
    db = DB(tmp_path / "debrief.sqlite3")
    try:
        project_id = _create_project(db, tmp_path)
        record_grade(
            db, project_id=project_id, lesson_key="one#0", grade="wrong",
            occurred_at="2026-07-15T08:00:00",
        )
        assert db.get_daily_quest_progress("2026-07-15")["completed"] == 0
        record_grade(
            db, project_id=project_id, lesson_key="one#0", grade="correct",
            occurred_at="2026-07-15T08:03:00",
        )
        daily = db.get_daily_quest_progress("2026-07-15")
        assert daily["done"]
        assert daily["completed"] == 1
        assert daily["current_streak"] == 1
    finally:
        db.close()

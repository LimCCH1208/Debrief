from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import threading
import time

import pytest


_LEGACY_SCHEMA = """
CREATE TABLE user_knowledge (
    concept_name TEXT PRIMARY KEY,
    mastery TEXT NOT NULL DEFAULT 'learning',
    category TEXT,
    first_seen TEXT NOT NULL,
    last_updated TEXT NOT NULL,
    source_projects TEXT NOT NULL DEFAULT '[]',
    sessions_count INTEGER NOT NULL DEFAULT 0
);
INSERT INTO user_knowledge (
    concept_name, mastery, first_seen, last_updated, source_projects, sessions_count
) VALUES ('asyncio', 'learning', '2026-07-01', '2026-07-02', '[7]', 3);
"""


def _create_legacy_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(_LEGACY_SCHEMA)
    finally:
        connection.close()


def test_legacy_database_is_backed_up_and_migrated_without_data_loss(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    _create_legacy_database(path)

    database = DB(path)
    try:
        row = database._conn.execute(
            "SELECT concept_name, mastery, source_projects, sessions_count, mastery_level "
            "FROM user_knowledge WHERE concept_name = 'asyncio'"
        ).fetchone()
        assert tuple(row) == ("asyncio", "learning", "[7]", 3, 0)
    finally:
        database.close()

    backup_path = tmp_path / "debrief.db.pre-v3.bak"
    assert backup_path.is_file()
    backup = sqlite3.connect(backup_path)
    try:
        columns = {
            str(row[1])
            for row in backup.execute("PRAGMA table_info(user_knowledge)").fetchall()
        }
        retained = backup.execute(
            "SELECT concept_name, sessions_count FROM user_knowledge"
        ).fetchone()
    finally:
        backup.close()
    assert "mastery_level" not in columns
    assert retained == ("asyncio", 3)
    if os.name != "nt":
        assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600


def test_current_database_reopen_does_not_create_migration_backup(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    DB(path).close()
    DB(path).close()

    assert not (tmp_path / "debrief.db.pre-v3.bak").exists()


def test_practice_drafts_survive_reopen_and_stay_project_language_scoped(
    tmp_path,
) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB(path)
    first_project = database.upsert_project("/first", "first")
    second_project = database.upsert_project("/second", "second")
    python_code = "def main():\n    return 42\n"
    typescript_code = "const answer: number = 42;\n"
    database.upsert_practice_draft(first_project, "Python", python_code)
    database.upsert_practice_draft(
        first_project,
        "TypeScript",
        typescript_code,
    )
    database.upsert_practice_draft(second_project, "Python", "print('second')\n")
    database.close()

    reopened = DB(path)
    try:
        assert reopened.get_practice_draft(first_project, "Python")["code"] == python_code
        assert (
            reopened.get_practice_draft(first_project, "TypeScript")["code"]
            == typescript_code
        )
        assert (
            reopened.get_practice_draft(second_project, "Python")["code"]
            == "print('second')\n"
        )
        reopened.upsert_practice_draft(first_project, "Python", "")
        assert reopened.get_practice_draft(first_project, "Python") is None
        assert reopened.get_practice_draft(first_project, "TypeScript") is not None
        assert reopened.get_practice_draft(second_project, "Python") is not None
    finally:
        reopened.close()


def test_exercise_attempt_owner_columns_are_migrated_without_data_loss(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB(path)
    project_id = database.upsert_project("/project", "project")
    session_id = database.create_session(project_id, "app.py", 3)
    database.close()

    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            ALTER TABLE exercise_attempt RENAME TO exercise_attempt_current;
            CREATE TABLE exercise_attempt (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                code TEXT NOT NULL,
                stdout TEXT,
                stderr TEXT,
                exit_code INTEGER,
                elapsed_ms INTEGER,
                ts TEXT NOT NULL
            );
            INSERT INTO exercise_attempt (
                session_id, code, stdout, stderr, exit_code, elapsed_ms, ts
            ) VALUES (
                %d, 'print(4)', '4', '', 0, 9, '2026-07-24T00:00:00'
            );
            DROP TABLE exercise_attempt_current;
            """
            % session_id
        )
    finally:
        connection.close()

    migrated = DB(path)
    try:
        columns = {
            str(row[1])
            for row in migrated._conn.execute(
                "PRAGMA table_info(exercise_attempt)"
            ).fetchall()
        }
        attempts = migrated.list_exercise_attempts_for_project(project_id)
    finally:
        migrated.close()

    assert {"project_id", "lesson_id"}.issubset(columns)
    assert len(attempts) == 1
    assert attempts[0]["project_id"] == project_id
    assert attempts[0]["lesson_id"] is None
    assert attempts[0]["code"] == "print(4)"


def test_database_enables_wal_timeout_and_foreign_keys(tmp_path) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        journal_mode = database._conn.execute("PRAGMA journal_mode").fetchone()[0]
        busy_timeout = database._conn.execute("PRAGMA busy_timeout").fetchone()[0]
        foreign_keys = database._conn.execute("PRAGMA foreign_keys").fetchone()[0]
    finally:
        database.close()

    assert journal_mode == "wal"
    assert busy_timeout == 2000
    assert foreign_keys == 1


def test_resilient_open_keeps_two_verified_recovery_snapshots(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB.open_resilient(path)
    project_id = database.upsert_project("/one", "one")
    database.create_recovery_snapshot()
    database.upsert_project("/two", "two")
    database.create_recovery_snapshot()
    database.close()

    current_path = tmp_path / "debrief.db.recovery.bak"
    previous_path = tmp_path / "debrief.db.recovery.prev.bak"
    assert current_path.is_file()
    assert previous_path.is_file()

    current = sqlite3.connect(current_path)
    previous = sqlite3.connect(previous_path)
    try:
        assert current.execute("PRAGMA quick_check").fetchone() == ("ok",)
        assert previous.execute("PRAGMA quick_check").fetchone() == ("ok",)
        assert current.execute("SELECT COUNT(*) FROM project").fetchone() == (2,)
        assert previous.execute(
            "SELECT id FROM project WHERE id = ?", (project_id,)
        ).fetchone() == (project_id,)
        assert previous.execute(
            "SELECT COUNT(*) FROM project WHERE path = '/two'"
        ).fetchone() == (0,)
    finally:
        current.close()
        previous.close()


def test_recovery_snapshot_publish_never_removes_current_path(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    database = db_module.DB.open_resilient(path)
    current_path = tmp_path / "debrief.db.recovery.bak"
    database.upsert_project("/first", "first")
    database.create_recovery_snapshot()
    assert current_path.is_file()
    database.upsert_project("/second", "second")
    real_replace = db_module.os.replace
    observed_current_publish: list[bool] = []

    def replace_without_gap(source, destination) -> None:
        if Path(destination) == current_path:
            observed_current_publish.append(current_path.is_file())
        real_replace(source, destination)

    monkeypatch.setattr(db_module.os, "replace", replace_without_gap)
    try:
        database.create_recovery_snapshot()
    finally:
        database.close()

    assert observed_current_publish == [True]


def test_recovery_snapshot_refresh_skips_unchanged_database(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB.open_resilient(path)
    try:
        assert database.create_recovery_snapshot_if_changed() is None

        database.upsert_project("/new-progress", "new-progress")
        refreshed = database.create_recovery_snapshot_if_changed()

        assert refreshed == tmp_path / "debrief.db.recovery.bak"
        assert database.create_recovery_snapshot_if_changed() is None
    finally:
        database.close()


def test_background_recovery_snapshot_captures_recent_learning_progress(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    monkeypatch.setattr(db_module, "_RECOVERY_SNAPSHOT_INTERVAL_SECONDS", 0.05)
    path = tmp_path / "debrief.db"
    database = db_module.DB.open_resilient(path)
    project_id = database.upsert_project("/recent", "recent")
    database.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="validating",
        checkpoint_index=2,
        micro_goal="验证真实运行结果",
    )

    snapshot = tmp_path / "debrief.db.recovery.bak"
    deadline = time.monotonic() + 2.0
    captured = False
    while time.monotonic() < deadline:
        connection = sqlite3.connect(snapshot)
        try:
            row = connection.execute(
                "SELECT state, checkpoint_index, micro_goal "
                "FROM learning_node_state WHERE project_id = ? AND lesson_id = ?",
                (project_id, "lesson-1"),
            ).fetchone()
        finally:
            connection.close()
        if row == ("validating", 2, "验证真实运行结果"):
            captured = True
            break
        time.sleep(0.02)

    database.close()
    assert captured

    path.write_bytes(b"corrupt after recent checkpoint")
    recovered = db_module.DB.open_resilient(path)
    try:
        state = recovered.get_learning_node_state(project_id, "lesson-1")
        assert state is not None
        assert state["state"] == "validating"
        assert state["checkpoint_index"] == 2
        assert state["micro_goal"] == "验证真实运行结果"
    finally:
        recovered.close()


def test_recovery_snapshot_cancellation_preserves_last_verified_copy(
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    database = db_module.DB(path)
    database.upsert_project("/verified", "verified")
    current_path = database.create_recovery_snapshot()
    verified_bytes = current_path.read_bytes()
    with database._lock:
        database._conn.execute(
            "CREATE TABLE cancellation_payload (value TEXT NOT NULL)"
        )
        database._conn.executemany(
            "INSERT INTO cancellation_payload(value) VALUES (?)",
            [("x" * 1_024,) for _ in range(2_000)],
        )
    checks = 0

    def stop_requested() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 3

    try:
        with pytest.raises(db_module._RecoverySnapshotCancelled):
            database.create_recovery_snapshot(
                stop_requested=stop_requested,
            )
    finally:
        database.close()

    assert checks >= 3
    assert current_path.read_bytes() == verified_bytes
    assert db_module.DB._snapshot_is_valid(current_path)
    assert not (tmp_path / "debrief.db.recovery.tmp").exists()
    assert not (tmp_path / "debrief.db.recovery.prev.tmp").exists()


def test_database_close_cancels_background_snapshot_before_closing_connection(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    started = threading.Event()
    stopped = threading.Event()

    def slow_snapshot(self, *, stop_requested=None):
        if stop_requested is None:
            return None
        started.set()
        while not stop_requested():
            time.sleep(0.005)
        stopped.set()
        raise db_module._RecoverySnapshotCancelled

    monkeypatch.setattr(
        db_module.DB,
        "create_recovery_snapshot_if_changed",
        slow_snapshot,
    )
    monkeypatch.setattr(
        db_module,
        "_FINAL_RECOVERY_SNAPSHOT_BUDGET_SECONDS",
        0.05,
    )
    database = db_module.DB(tmp_path / "debrief.db")
    database._start_recovery_snapshot_loop(interval_seconds=0.01)
    assert started.wait(1.0)

    started_at = time.monotonic()
    database.close()
    elapsed = time.monotonic() - started_at

    assert stopped.is_set()
    assert elapsed < 0.5
    assert database._recovery_snapshot_thread is None
    with pytest.raises(sqlite3.ProgrammingError):
        database._conn.execute("SELECT 1")


def test_resilient_open_recovers_corrupt_database_without_erasing_evidence(
    tmp_path,
) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB.open_resilient(path)
    database.upsert_project("/kept", "kept")
    database.create_recovery_snapshot()
    database.close()
    path.write_bytes(b"not a sqlite database")

    recovered = DB.open_resilient(path)
    try:
        assert [row["path"] for row in recovered.list_projects()] == ["/kept"]
        assert recovered.recovered_from_backup is not None
        assert recovered.preserved_corrupt_database is not None
        assert recovered.preserved_corrupt_database.read_bytes() == b"not a sqlite database"
        assert tuple(recovered._conn.execute("PRAGMA quick_check").fetchone()) == ("ok",)
    finally:
        recovered.close()


def test_resilient_open_falls_back_to_previous_verified_snapshot(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    database = DB.open_resilient(path)
    database.upsert_project("/first", "first")
    database.create_recovery_snapshot()
    database.upsert_project("/newer", "newer")
    database.create_recovery_snapshot()
    database.close()

    path.write_bytes(b"broken primary")
    (tmp_path / "debrief.db.recovery.bak").write_bytes(b"broken recovery")

    recovered = DB.open_resilient(path)
    try:
        assert [row["path"] for row in recovered.list_projects()] == ["/first"]
        assert recovered.recovered_from_backup == (
            tmp_path / "debrief.db.recovery.prev.bak"
        )
    finally:
        recovered.close()


def test_database_snapshot_recovery_rebinds_newer_curriculum_by_project_path(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    path = data_dir / "temp" / "debrief.db"
    first_project = tmp_path / "first"
    other_project = tmp_path / "other"
    target_project = tmp_path / "target"

    database = DB.open_resilient(path)
    database.upsert_project(str(first_project), "first")
    database.create_recovery_snapshot()
    other_id = database.upsert_project(str(other_project), "other")
    target_id = database.upsert_project(str(target_project), "target")
    assert (other_id, target_id) == (2, 3)
    assert save_curriculum(
        Curriculum(
            project_id=other_id,
            project_path=str(other_project),
            generated_at="2026-07-29T00:00:00",
            skeleton=[LessonSpec(id="other", title="其他项目课程")],
        )
    )
    assert save_curriculum(
        Curriculum(
            project_id=target_id,
            project_path=str(target_project),
            generated_at="2026-07-29T01:00:00",
            skeleton=[
                LessonSpec(
                    id="entry",
                    title="目标项目课程",
                    status="completed",
                )
            ],
        )
    )
    database.close()

    path.write_bytes(b"broken primary")
    path.with_name("debrief.db.recovery.bak").write_bytes(b"broken recovery")
    recovered = DB.open_resilient(path)
    try:
        assert recovered.recovered_from_backup == path.with_name(
            "debrief.db.recovery.prev.bak"
        )
        rebound_id = recovered.upsert_project(str(target_project), "target")
        assert rebound_id == 2
        curriculum = load_curriculum(
            rebound_id,
            expected_project_path=target_project,
        )
        assert curriculum is not None
        assert curriculum.project_id == rebound_id
        assert curriculum.project_path == str(target_project)
        assert [(item.id, item.status) for item in curriculum.skeleton] == [
            ("entry", "completed")
        ]
        assert tuple(recovered._conn.execute("PRAGMA quick_check").fetchone()) == (
            "ok",
        )
    finally:
        recovered.close()


def test_resilient_open_without_snapshot_starts_fresh_and_preserves_corrupt_primary(
    tmp_path,
) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    damaged = b"not recoverable"
    path.write_bytes(damaged)

    database = DB.open_resilient(path)
    try:
        assert database.started_fresh_after_corruption
        assert database.recovered_from_backup is None
        assert database.preserved_corrupt_database is not None
        assert database.preserved_corrupt_database.read_bytes() == damaged
        assert database.list_projects() == []
        assert tuple(database._conn.execute("PRAGMA quick_check").fetchone()) == ("ok",)
    finally:
        database.close()


def test_failed_fresh_start_restores_unrecoverable_primary(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    original = db_module.DB(path)
    original.upsert_project("/keep", "keep")
    original.close()
    original_bytes = path.read_bytes()
    checks = 0

    def fail_integrity(_self) -> None:
        nonlocal checks
        checks += 1
        raise sqlite3.DatabaseError("database disk image is malformed")

    monkeypatch.setattr(db_module.DB, "_verify_integrity", fail_integrity)

    with pytest.raises(sqlite3.DatabaseError, match="malformed"):
        db_module.DB.open_resilient(path)

    assert checks == 2
    assert path.read_bytes() == original_bytes
    assert not list(tmp_path.glob("debrief.db.corrupt-*"))


def test_failed_recovery_publish_restores_corrupt_primary(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    database = db_module.DB.open_resilient(path)
    database.upsert_project("/recoverable", "recoverable")
    database.create_recovery_snapshot()
    database.close()
    damaged = b"preserve me when publish fails"
    path.write_bytes(damaged)

    real_replace = db_module.os.replace

    def fail_restore_publish(source, destination):
        if str(source).endswith(".restore.tmp") and Path(destination) == path:
            raise OSError("injected publish failure")
        return real_replace(source, destination)

    monkeypatch.setattr(db_module.os, "replace", fail_restore_publish)

    with pytest.raises(OSError, match="injected publish failure"):
        db_module.DB.open_resilient(path)

    assert path.read_bytes() == damaged
    assert not list(tmp_path.glob("debrief.db.corrupt-*"))


def test_resilient_open_does_not_treat_schema_code_error_as_corruption(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    _create_legacy_database(path)
    broken_schema = tmp_path / "broken-schema.sql"
    broken_schema.write_text("THIS IS NOT SQL;", encoding="utf-8")
    monkeypatch.setattr(db_module, "SCHEMA_FILE", broken_schema)

    with pytest.raises(sqlite3.Error, match="syntax error"):
        db_module.DB.open_resilient(path)

    assert not list(tmp_path.glob("debrief.db.corrupt-*"))


def test_database_rejects_rows_for_unknown_projects(tmp_path) -> None:
    from debrief.data.db import DB

    database = DB(tmp_path / "debrief.db")
    try:
        with pytest.raises(sqlite3.IntegrityError):
            database.create_session(999, "missing.py", 1)
    finally:
        database.close()


def test_database_and_parent_permissions_are_repaired_on_posix(tmp_path) -> None:
    if os.name == "nt":
        pytest.skip("Windows uses ACLs instead of POSIX file modes")

    from debrief.data.db import DB

    data_dir = tmp_path / "data"
    data_dir.mkdir(mode=0o755)
    path = data_dir / "debrief.db"
    _create_legacy_database(path)
    path.chmod(0o644)

    DB(path).close()

    assert stat.S_IMODE(data_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_failed_schema_upgrade_stops_startup_and_preserves_legacy_database(
    monkeypatch, tmp_path
) -> None:
    from debrief.data import db as db_module

    path = tmp_path / "debrief.db"
    _create_legacy_database(path)
    broken_schema = tmp_path / "broken-schema.sql"
    broken_schema.write_text(
        "CREATE TABLE migration_should_rollback (id INTEGER);\nTHIS IS NOT SQL;",
        encoding="utf-8",
    )
    monkeypatch.setattr(db_module, "SCHEMA_FILE", broken_schema)

    with pytest.raises(sqlite3.Error):
        db_module.DB(path)

    original = sqlite3.connect(path)
    try:
        retained = original.execute(
            "SELECT concept_name, sessions_count FROM user_knowledge"
        ).fetchone()
        partial_table = original.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name = 'migration_should_rollback'"
        ).fetchone()
    finally:
        original.close()
    assert retained == ("asyncio", 3)
    assert partial_table is None
    assert (tmp_path / "debrief.db.pre-v3.bak").is_file()


@pytest.mark.skipif(os.name == "nt", reason="SIGKILL recovery is a POSIX lifecycle test")
def test_migration_transaction_recovers_after_process_is_killed(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
    _create_legacy_database(path)
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import sqlite3,sys,time; "
                "db=sqlite3.connect(sys.argv[1], isolation_level=None); "
                "db.execute('BEGIN IMMEDIATE'); "
                "db.execute('ALTER TABLE user_knowledge ADD COLUMN interrupted TEXT'); "
                "print('migration-open', flush=True); time.sleep(30)"
            ),
            str(path),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert child.stdout is not None
    assert child.stdout.readline().strip() == "migration-open"
    child.kill()
    child.wait(timeout=5)

    database = DB(path)
    try:
        columns = {
            str(row[1])
            for row in database._conn.execute("PRAGMA table_info(user_knowledge)").fetchall()
        }
        retained = database._conn.execute(
            "SELECT concept_name, sessions_count FROM user_knowledge"
        ).fetchone()
        integrity = database._conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        database.close()

    assert "interrupted" not in columns
    assert "mastery_level" in columns
    assert tuple(retained) == ("asyncio", 3)
    assert integrity == "ok"
    assert (tmp_path / "debrief.db.pre-v3.bak").is_file()


@pytest.mark.skipif(os.name == "nt", reason="SIGKILL recovery is a POSIX lifecycle test")
def test_committed_learning_progress_survives_process_kill(tmp_path) -> None:
    from debrief.data.db import DB

    path = tmp_path / "debrief.db"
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
                "db=DB.open_resilient(Path(sys.argv[1])); "
                "project_id=db.upsert_project('/real-project','real-project'); "
                "db.upsert_learning_node_state("
                "project_id=project_id,lesson_id='lesson-entry',part=2,"
                "state='validating',checkpoint_index=3,"
                "micro_goal='verify entry order'); "
                "db.record_learning_event("
                "event_type='checkpoint_complete',evidence_key='kill-proof-1',"
                "xp=12,meaningful=True,project_id=project_id,"
                "lesson_id='lesson-entry',grade='pass'); "
                "print(project_id,flush=True); time.sleep(30)"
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

    database = DB.open_resilient(path)
    try:
        state = database.get_learning_node_state(project_id, "lesson-entry")
        events = database.list_learning_events(limit=10)
        progress = database.get_learning_progress()
        integrity = database._conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        database.close()

    assert state is not None
    assert state["state"] == "validating"
    assert state["checkpoint_index"] == 3
    assert state["micro_goal"] == "verify entry order"
    assert any(row["evidence_key"] == "kill-proof-1" for row in events)
    assert progress["total_xp"] == 12
    assert integrity == "ok"

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys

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


def test_new_install_uses_database_at_the_user_state_root(tmp_path) -> None:
    from debrief.data.db import database_path

    assert database_path(tmp_path) == tmp_path / "debrief.db"
    assert not (tmp_path / "temp").exists()


def test_historical_temp_database_is_copied_without_mutating_the_rollback_copy(
    tmp_path,
) -> None:
    from debrief.data.db import database_path

    legacy = tmp_path / "temp" / "debrief.db"
    legacy.parent.mkdir()
    writer = sqlite3.connect(legacy)
    try:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        writer.execute("INSERT INTO project(name) VALUES ('kept from wal')")
        writer.commit()
        legacy_before = legacy.read_bytes()

        canonical = database_path(tmp_path)

        migrated = sqlite3.connect(canonical)
        try:
            assert migrated.execute("SELECT name FROM project").fetchone() == (
                "kept from wal",
            )
            assert migrated.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        finally:
            migrated.close()
        assert legacy.read_bytes() == legacy_before
        assert database_path(tmp_path) == canonical
    finally:
        writer.close()

    if os.name != "nt":
        assert stat.S_IMODE(canonical.stat().st_mode) == 0o600
        assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700


def test_existing_canonical_database_wins_over_historical_temp_copy(
    tmp_path,
) -> None:
    from debrief.data.db import database_path

    canonical = tmp_path / "debrief.db"
    legacy = tmp_path / "temp" / "debrief.db"
    legacy.parent.mkdir()
    for path, value in ((canonical, "current"), (legacy, "historical")):
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE marker (value TEXT NOT NULL)")
        connection.execute("INSERT INTO marker(value) VALUES (?)", (value,))
        connection.commit()
        connection.close()

    assert database_path(tmp_path) == canonical
    connection = sqlite3.connect(canonical)
    try:
        assert connection.execute("SELECT value FROM marker").fetchone() == ("current",)
    finally:
        connection.close()


def test_failed_temp_database_copy_preserves_both_original_paths(tmp_path) -> None:
    from debrief.data.db import database_path

    canonical = tmp_path / "debrief.db"
    canonical.write_bytes(b"")
    legacy = tmp_path / "temp" / "debrief.db"
    legacy.parent.mkdir()
    legacy.write_bytes(b"not a sqlite database")

    with pytest.raises(sqlite3.DatabaseError):
        database_path(tmp_path)

    assert canonical.read_bytes() == b""
    assert legacy.read_bytes() == b"not a sqlite database"
    assert not (tmp_path / ".debrief.db.migrating").exists()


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

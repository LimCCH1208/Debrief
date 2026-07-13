from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import stat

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

"""SQLite 持久化。仿 screen-copilot/history_store.py 模式。"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from time import monotonic
from urllib.parse import quote
from typing import Any, Callable

from loguru import logger


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _now_precise() -> str:
    return datetime.now().isoformat(timespec="microseconds")


def _resolve_schema_path() -> Path:
    """PyInstaller frozen 时 __file__ 指 _MEIPASS, schema.sql 被打到 debrief/data/schema.sql。"""
    import sys
    p1 = Path(__file__).parent / "schema.sql"
    if p1.exists():
        return p1
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p2 = Path(base) / "debrief" / "data" / "schema.sql"
        if p2.exists():
            return p2
    return p1  # 让后续 read_text 报清晰错误


SCHEMA_FILE = _resolve_schema_path()
_CURRENT_SCHEMA_TABLES = {
    "concept_review_schedule",
    "learning_event",
    "learning_progress",
    "mastery_evidence",
    "learning_node_state",
    "learning_quest_run",
    "grade_result_receipt",
    "practice_draft",
}
_USER_KNOWLEDGE_V3_COLUMNS = {
    "parent_concept": "TEXT",
    "domain": "TEXT",
    "subdomain": "TEXT",
    "mastery_level": "INTEGER NOT NULL DEFAULT 0",
    "xp": "INTEGER NOT NULL DEFAULT 0",
    "last_practiced_at": "TEXT",
    "next_review_due_at": "TEXT",
    "prerequisites": "TEXT NOT NULL DEFAULT '[]'",
    "tree_x": "REAL",
    "tree_y": "REAL",
}
_CURRENT_USER_KNOWLEDGE_COLUMNS = set(_USER_KNOWLEDGE_V3_COLUMNS)
_EXERCISE_ATTEMPT_OWNER_COLUMNS = {
    "project_id": "INTEGER",
    "lesson_id": "TEXT",
}
_PROJECT_IDENTITY_COLUMNS = {
    "identity_sha256": "TEXT",
    "identity_file_count": "INTEGER",
    "identity_byte_count": "INTEGER",
}
_CORRUPTION_ERROR_MARKERS = (
    "database disk image is malformed",
    "database integrity check failed",
    "file is not a database",
    "malformed database schema",
    "unsupported file format",
)
_RECOVERY_SNAPSHOT_INTERVAL_SECONDS = 15.0
_FINAL_RECOVERY_SNAPSHOT_BUDGET_SECONDS = 1.0
_TRANSFERABLE_CONCEPT_KINDS = {
    "call",
    "context_mgr",
    "decorator",
    "import",
}


class _VerifiedSnapshotUnavailable(sqlite3.DatabaseError):
    """Raised when a corrupt database has no verified recovery snapshot."""


class _RecoverySnapshotCancelled(Exception):
    """Raised only to stop an in-flight background recovery snapshot."""


@dataclass(frozen=True)
class ImportProjectSnapshotResult:
    project_id: int
    concepts_added: int
    history_items: int
    relocated_from: str = ""

    def __iter__(self):
        yield self.project_id
        yield self.concepts_added
        yield self.history_items


def _schema_is_current(connection: sqlite3.Connection) -> bool:
    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if (
        not _CURRENT_SCHEMA_TABLES.issubset(tables)
        or "user_knowledge" not in tables
        or "exercise_attempt" not in tables
    ):
        return False
    knowledge_columns = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(user_knowledge)").fetchall()
    }
    exercise_columns = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(exercise_attempt)").fetchall()
    }
    project_columns = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(project)").fetchall()
    }
    return (
        _CURRENT_USER_KNOWLEDGE_COLUMNS.issubset(knowledge_columns)
        and set(_EXERCISE_ATTEMPT_OWNER_COLUMNS).issubset(exercise_columns)
        and set(_PROJECT_IDENTITY_COLUMNS).issubset(project_columns)
    )


def _is_corruption_error(error: BaseException) -> bool:
    message = str(error).lower()
    return any(marker in message for marker in _CORRUPTION_ERROR_MARKERS)


class DB:
    """所有表的访问门面。线程安全。"""

    def __init__(self, db_path: Path):
        self.path = Path(db_path)
        self.recovered_from_backup: Path | None = None
        self.preserved_corrupt_database: Path | None = None
        self.started_fresh_after_corruption = False
        self._had_existing_database = self.path.is_file() and self.path.stat().st_size > 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            self.path.parent.chmod(0o700)
        self._lock = threading.RLock()
        self._recovery_snapshot_stop = threading.Event()
        self._recovery_snapshot_thread: threading.Thread | None = None
        self._recovery_snapshot_enabled = False
        self._snapshot_total_changes: int | None = None
        self._closed = False
        self._conn = sqlite3.connect(
            self.path,
            timeout=2.0,
            check_same_thread=False,
            isolation_level=None,
        )
        try:
            if os.name != "nt":
                self.path.chmod(0o600)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA busy_timeout = 2000")
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._init_schema()
        except BaseException:
            self._conn.close()
            raise

    @classmethod
    def open_resilient(cls, db_path: Path) -> DB:
        """Open a database and recover only from verified snapshots on corruption."""
        path = Path(db_path)
        database: DB | None = None
        try:
            database = cls(path)
            database._verify_integrity()
        except sqlite3.DatabaseError as error:
            if database is not None:
                database.close()
            if not _is_corruption_error(error):
                raise
            try:
                backup_path, preserved_path = cls._restore_verified_snapshot(path)
            except _VerifiedSnapshotUnavailable:
                database, preserved_path = cls._start_fresh_after_corruption(path)
                database.preserved_corrupt_database = preserved_path
                database.started_fresh_after_corruption = True
                logger.error(
                    "database corruption had no verified recovery snapshot; "
                    "damaged database preserved at {} and a fresh database was opened",
                    preserved_path,
                )
            else:
                database = cls(path)
                try:
                    database._verify_integrity()
                except BaseException:
                    database.close()
                    raise
                database.recovered_from_backup = backup_path
                database.preserved_corrupt_database = preserved_path
                logger.error(
                    "database corruption recovered from {}; damaged database preserved at {}",
                    backup_path,
                    preserved_path,
                )
        try:
            database.create_recovery_snapshot()
        except (OSError, sqlite3.Error):
            logger.exception("database recovery snapshot could not be updated")
        database._start_recovery_snapshot_loop()
        return database

    def _schema_is_current(self) -> bool:
        return _schema_is_current(self._conn)

    def _verify_integrity(self) -> None:
        with self._lock:
            rows = [
                str(row[0])
                for row in self._conn.execute("PRAGMA quick_check").fetchall()
            ]
        if rows != ["ok"]:
            detail = "; ".join(rows[:3]) or "no result"
            raise sqlite3.DatabaseError(f"database integrity check failed: {detail}")

    @contextmanager
    def write_transaction(self):
        """Join or own one immediate transaction on the shared connection."""
        with self._lock:
            owns_transaction = not self._conn.in_transaction
            if owns_transaction:
                self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield
                if owns_transaction:
                    self._conn.execute("COMMIT")
            except BaseException:
                if owns_transaction and self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    @staticmethod
    def _snapshot_paths(path: Path) -> tuple[Path, Path]:
        return (
            path.with_name(f"{path.name}.recovery.bak"),
            path.with_name(f"{path.name}.recovery.prev.bak"),
        )

    @staticmethod
    def _raise_if_snapshot_cancelled(
        stop_requested: Callable[[], bool] | None,
    ) -> None:
        if stop_requested is not None and stop_requested():
            raise _RecoverySnapshotCancelled

    @classmethod
    def _snapshot_is_valid(
        cls,
        path: Path,
        *,
        stop_requested: Callable[[], bool] | None = None,
    ) -> bool:
        cls._raise_if_snapshot_cancelled(stop_requested)
        if not path.is_file() or path.stat().st_size <= 0:
            return False
        uri = f"file:{quote(path.resolve().as_posix(), safe='/')}?mode=ro&immutable=1"
        try:
            connection = sqlite3.connect(uri, uri=True)
        except sqlite3.DatabaseError:
            return False
        try:
            if stop_requested is not None:
                connection.set_progress_handler(
                    lambda: 1 if stop_requested() else 0,
                    1_000,
                )
            rows = [
                str(row[0])
                for row in connection.execute("PRAGMA quick_check").fetchall()
            ]
            valid = rows == ["ok"] and _schema_is_current(connection)
            cls._raise_if_snapshot_cancelled(stop_requested)
            return valid
        except sqlite3.DatabaseError:
            cls._raise_if_snapshot_cancelled(stop_requested)
            return False
        finally:
            connection.close()

    def create_recovery_snapshot(
        self,
        *,
        stop_requested: Callable[[], bool] | None = None,
    ) -> Path:
        """Atomically retain the latest two verified, committed database snapshots."""
        self._raise_if_snapshot_cancelled(stop_requested)
        current_path, previous_path = self._snapshot_paths(self.path)
        temporary_path = self.path.with_name(f"{self.path.name}.recovery.tmp")
        previous_temporary_path = self.path.with_name(
            f"{self.path.name}.recovery.prev.tmp"
        )
        with self._lock:
            self._raise_if_snapshot_cancelled(stop_requested)
            temporary_path.unlink(missing_ok=True)
            previous_temporary_path.unlink(missing_ok=True)
            try:
                backup = sqlite3.connect(temporary_path)
                try:
                    self._conn.backup(
                        backup,
                        pages=128,
                        progress=lambda _status, _remaining, _total:
                            self._raise_if_snapshot_cancelled(stop_requested),
                    )
                finally:
                    backup.close()
                if os.name != "nt":
                    temporary_path.chmod(0o600)
                if not self._snapshot_is_valid(
                    temporary_path,
                    stop_requested=stop_requested,
                ):
                    raise sqlite3.DatabaseError(
                        "database recovery snapshot verification failed"
                    )
                if self._snapshot_is_valid(
                    current_path,
                    stop_requested=stop_requested,
                ):
                    shutil.copy2(current_path, previous_temporary_path)
                    if not self._snapshot_is_valid(
                        previous_temporary_path,
                        stop_requested=stop_requested,
                    ):
                        raise sqlite3.DatabaseError(
                            "previous database recovery snapshot verification failed"
                        )
                    self._raise_if_snapshot_cancelled(stop_requested)
                    os.replace(previous_temporary_path, previous_path)
                else:
                    current_path.unlink(missing_ok=True)
                os.replace(temporary_path, current_path)
                if os.name != "nt":
                    current_path.chmod(0o600)
                    if previous_path.exists():
                        previous_path.chmod(0o600)
                self._snapshot_total_changes = self._conn.total_changes
            except (OSError, sqlite3.Error, _RecoverySnapshotCancelled):
                temporary_path.unlink(missing_ok=True)
                previous_temporary_path.unlink(missing_ok=True)
                raise
        logger.debug("database recovery snapshot updated: {}", current_path)
        return current_path

    def create_recovery_snapshot_if_changed(
        self,
        *,
        stop_requested: Callable[[], bool] | None = None,
    ) -> Path | None:
        """Refresh recovery evidence only when committed database state changed."""
        with self._lock:
            self._raise_if_snapshot_cancelled(stop_requested)
            if self._closed:
                return None
            if (
                self._snapshot_total_changes is not None
                and self._conn.total_changes == self._snapshot_total_changes
            ):
                return None
            return self.create_recovery_snapshot(
                stop_requested=stop_requested,
            )

    def _start_recovery_snapshot_loop(
        self,
        interval_seconds: float | None = None,
    ) -> None:
        """Keep a recent verified snapshot without blocking each learning write."""
        if self._recovery_snapshot_thread is not None:
            return
        self._recovery_snapshot_enabled = True
        self._recovery_snapshot_stop.clear()
        interval = max(
            0.05,
            float(
                _RECOVERY_SNAPSHOT_INTERVAL_SECONDS
                if interval_seconds is None
                else interval_seconds
            ),
        )

        def checkpoint_loop() -> None:
            while not self._recovery_snapshot_stop.wait(interval):
                try:
                    self.create_recovery_snapshot_if_changed(
                        stop_requested=self._recovery_snapshot_stop.is_set,
                    )
                except _RecoverySnapshotCancelled:
                    break
                except (OSError, sqlite3.Error):
                    logger.exception(
                        "background database recovery snapshot could not be updated"
                    )

        thread = threading.Thread(
            target=checkpoint_loop,
            name="debrief-db-recovery-snapshot",
            daemon=True,
        )
        self._recovery_snapshot_thread = thread
        thread.start()

    def _stop_recovery_snapshot_loop(self) -> None:
        thread = self._recovery_snapshot_thread
        self._recovery_snapshot_stop.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join()
        self._recovery_snapshot_thread = None

    @classmethod
    def _restore_verified_snapshot(cls, path: Path) -> tuple[Path, Path]:
        current_path, previous_path = cls._snapshot_paths(path)
        backup_path = next(
            (
                candidate
                for candidate in (current_path, previous_path)
                if cls._snapshot_is_valid(candidate)
            ),
            None,
        )
        if backup_path is None:
            raise _VerifiedSnapshotUnavailable(
                "database is corrupted and no verified recovery snapshot is available"
            )

        temporary_path = path.with_name(f"{path.name}.restore.tmp")
        temporary_path.unlink(missing_ok=True)
        source_uri = (
            f"file:{quote(backup_path.resolve().as_posix(), safe='/')}"
            "?mode=ro&immutable=1"
        )
        source = sqlite3.connect(source_uri, uri=True)
        restored = sqlite3.connect(temporary_path)
        try:
            source.backup(restored)
        finally:
            restored.close()
            source.close()
        if not cls._snapshot_is_valid(temporary_path):
            temporary_path.unlink(missing_ok=True)
            raise sqlite3.DatabaseError("restored database snapshot verification failed")

        preserved_path, moved = cls._preserve_corrupt_database(path)
        try:
            os.replace(temporary_path, path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            cls._restore_preserved_database(moved)
            raise
        if os.name != "nt":
            path.chmod(0o600)
        return backup_path, preserved_path

    @staticmethod
    def _preserve_corrupt_database(
        path: Path,
    ) -> tuple[Path, list[tuple[Path, Path]]]:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        preserved_path = path.with_name(f"{path.name}.corrupt-{stamp}")
        moved: list[tuple[Path, Path]] = []
        try:
            for suffix in ("", "-wal", "-shm"):
                original = Path(f"{path}{suffix}")
                if not original.exists():
                    continue
                preserved = (
                    preserved_path if not suffix else Path(f"{preserved_path}{suffix}")
                )
                os.replace(original, preserved)
                moved.append((original, preserved))
                if os.name != "nt":
                    preserved.chmod(0o600)
        except OSError:
            DB._restore_preserved_database(moved)
            raise
        return preserved_path, moved

    @staticmethod
    def _restore_preserved_database(moved: list[tuple[Path, Path]]) -> None:
        for original, preserved in reversed(moved):
            if preserved.exists() and not original.exists():
                os.replace(preserved, original)

    @classmethod
    def _start_fresh_after_corruption(cls, path: Path) -> tuple[DB, Path]:
        """Quarantine an unrecoverable database without keeping the app offline."""
        preserved_path, moved = cls._preserve_corrupt_database(path)
        database: DB | None = None
        try:
            database = cls(path)
            database._verify_integrity()
        except BaseException:
            if database is not None:
                database.close()
            for suffix in ("", "-wal", "-shm"):
                Path(f"{path}{suffix}").unlink(missing_ok=True)
            cls._restore_preserved_database(moved)
            raise
        return database, preserved_path

    def _user_knowledge_columns(self) -> set[str]:
        return {
            str(row[1])
            for row in self._conn.execute("PRAGMA table_info(user_knowledge)").fetchall()
        }

    def _init_schema(self) -> None:
        with self._lock:
            if self._schema_is_current():
                return
            if self._had_existing_database:
                self._backup_before_migration()
            sql = SCHEMA_FILE.read_text(encoding="utf-8")
            existing = self._user_knowledge_columns()
            exercise_table_exists = (
                self._conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'exercise_attempt'"
                ).fetchone()
                is not None
            )
            exercise_existing = {
                str(row[1])
                for row in self._conn.execute(
                    "PRAGMA table_info(exercise_attempt)"
                ).fetchall()
            }
            project_table_exists = (
                self._conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'project'"
                ).fetchone()
                is not None
            )
            project_existing = {
                str(row[1])
                for row in self._conn.execute(
                    "PRAGMA table_info(project)"
                ).fetchall()
            }
            missing = [
                (name, column_type)
                for name, column_type in _USER_KNOWLEDGE_V3_COLUMNS.items()
                if name not in existing
            ]
            exercise_missing = [
                (name, column_type)
                for name, column_type in _EXERCISE_ATTEMPT_OWNER_COLUMNS.items()
                if exercise_table_exists and name not in exercise_existing
            ]
            project_missing = [
                (name, column_type)
                for name, column_type in _PROJECT_IDENTITY_COLUMNS.items()
                if project_table_exists and name not in project_existing
            ]
            alters = "\n".join(
                f"ALTER TABLE user_knowledge ADD COLUMN {name} {column_type};"
                for name, column_type in missing
            )
            exercise_alters = "\n".join(
                f"ALTER TABLE exercise_attempt ADD COLUMN {name} {column_type};"
                for name, column_type in exercise_missing
            )
            project_alters = "\n".join(
                f"ALTER TABLE project ADD COLUMN {name} {column_type};"
                for name, column_type in project_missing
            )
            try:
                self._conn.executescript(
                    f"BEGIN IMMEDIATE;\n{sql}\n{alters}\n{exercise_alters}\n"
                    f"{project_alters}\n"
                    "CREATE INDEX IF NOT EXISTS idx_project_identity "
                    "ON project(identity_sha256, identity_file_count, identity_byte_count);\n"
                    "COMMIT;"
                )
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
            for name, _column_type in missing:
                logger.info("migrate v3: 加列 {}", name)
            for name, _column_type in exercise_missing:
                logger.info("migrate exercise_attempt: 加列 {}", name)
            for name, _column_type in project_missing:
                logger.info("migrate project identity: 加列 {}", name)
            if not self._schema_is_current():
                raise sqlite3.DatabaseError("database schema migration did not reach the current version")

    def _backup_before_migration(self) -> Path:
        """Keep one untouched v2 snapshot before applying the v3 schema."""
        backup_path = self.path.with_name(f"{self.path.name}.pre-v3.bak")
        if backup_path.exists():
            if os.name != "nt":
                backup_path.chmod(0o600)
            return backup_path
        backup = sqlite3.connect(backup_path)
        try:
            self._conn.backup(backup)
        finally:
            backup.close()
        if os.name != "nt":
            backup_path.chmod(0o600)
        logger.info("database pre-v3 backup created: {}", backup_path)
        return backup_path

    def migrate_user_knowledge_v3(self) -> None:
        """v3 migration: 加 8+2 个新字段到 user_knowledge. 启动时调, 已 migration 过则 noop."""
        with self._lock:
            existing = self._user_knowledge_columns()
            missing = [
                (name, column_type)
                for name, column_type in _USER_KNOWLEDGE_V3_COLUMNS.items()
                if name not in existing
            ]
            if not missing:
                return
            alters = "\n".join(
                f"ALTER TABLE user_knowledge ADD COLUMN {name} {column_type};"
                for name, column_type in missing
            )
            try:
                self._conn.executescript(f"BEGIN IMMEDIATE;\n{alters}\nCOMMIT;")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
            for name, _column_type in missing:
                logger.info("migrate v3: 加列 {}", name)

    # ---------- project ----------
    def upsert_project(self, path: str, name: str) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM project WHERE path = ?", (path,)
            ).fetchone()
            if row:
                return int(row["id"])
            cur = self._conn.execute(
                "INSERT INTO project (path, name, imported_at) VALUES (?, ?, ?)",
                (path, name, _now()),
            )
            return int(cur.lastrowid)

    def import_project_snapshot(
        self,
        path: str,
        name: str,
        concepts: list[dict],
        histories: dict[str, list[dict]],
    ) -> tuple[int, int, int]:
        result = self.import_project_snapshot_with_identity(
            path,
            name,
            concepts,
            histories,
        )
        return (
            result.project_id,
            result.concepts_added,
            result.history_items,
        )

    def import_project_snapshot_with_identity(
        self,
        path: str,
        name: str,
        concepts: list[dict],
        histories: dict[str, list[dict]],
        *,
        identity_sha256: str = "",
        identity_file_count: int = 0,
        identity_byte_count: int = 0,
    ) -> ImportProjectSnapshotResult:
        """Atomically publish one completed project scan."""
        identity_sha256 = str(identity_sha256 or "").strip().lower()
        identity_file_count = max(0, int(identity_file_count or 0))
        identity_byte_count = max(0, int(identity_byte_count or 0))
        identity_available = bool(
            len(identity_sha256) == 64
            and identity_file_count > 0
            and identity_byte_count >= 0
        )
        history_rows = [
            (
                source,
                item.get("session_uuid"),
                item.get("ts"),
                item.get("role"),
                item.get("content", ""),
                json.dumps(item.get("mentioned_files", []), ensure_ascii=False),
            )
            for source, items in histories.items()
            for item in items
        ]
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                relocated_from = ""
                row = self._conn.execute(
                    "SELECT id FROM project WHERE path = ?", (path,)
                ).fetchone()
                if row:
                    project_id = int(row["id"])
                else:
                    candidates = []
                    if identity_available:
                        candidates = self._conn.execute(
                            "SELECT id, path FROM project "
                            "WHERE identity_sha256 = ? "
                            "AND identity_file_count = ? "
                            "AND identity_byte_count = ?",
                            (
                                identity_sha256,
                                identity_file_count,
                                identity_byte_count,
                            ),
                        ).fetchall()
                    if len(candidates) == 1:
                        previous_path = Path(str(candidates[0]["path"]))
                        try:
                            previous_path_missing = (
                                previous_path.parent.is_dir()
                                and not previous_path.exists()
                            )
                        except OSError:
                            previous_path_missing = False
                        if previous_path_missing:
                            project_id = int(candidates[0]["id"])
                            relocated_from = str(candidates[0]["path"])
                            self._conn.execute(
                                "UPDATE project SET path = ?, name = ?, imported_at = ? "
                                "WHERE id = ?",
                                (path, name, _now(), project_id),
                            )
                        else:
                            candidates = []
                    if not relocated_from:
                        cur = self._conn.execute(
                            "INSERT INTO project "
                            "(path, name, imported_at, identity_sha256, "
                            "identity_file_count, identity_byte_count) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            (
                                path,
                                name,
                                _now(),
                                identity_sha256 if identity_available else None,
                                identity_file_count if identity_available else None,
                                identity_byte_count if identity_available else None,
                            ),
                        )
                        project_id = int(cur.lastrowid)

                if identity_available:
                    self._conn.execute(
                        "UPDATE project SET name = ?, identity_sha256 = ?, "
                        "identity_file_count = ?, identity_byte_count = ? "
                        "WHERE id = ?",
                        (
                            name,
                            identity_sha256,
                            identity_file_count,
                            identity_byte_count,
                            project_id,
                        ),
                    )

                previous_concepts = {
                    (
                        str(previous["name"]),
                        str(previous["file_path"] or ""),
                        int(previous["line"] if previous["line"] is not None else -1),
                    ): (str(previous["status"] or "pending"), str(previous["first_seen"]))
                    for previous in self._conn.execute(
                        "SELECT name, file_path, line, status, first_seen "
                        "FROM concept WHERE project_id = ?",
                        (project_id,),
                    ).fetchall()
                }
                status_rank = {"pending": 0, "learning": 1, "mastered": 2}
                previous_by_name: dict[str, tuple[str, str]] = {}
                for (concept_name, _file_path, _line), state in previous_concepts.items():
                    current = previous_by_name.get(concept_name)
                    if current is None or status_rank.get(state[0], 0) > status_rank.get(current[0], 0):
                        previous_by_name[concept_name] = state
                self._conn.execute(
                    "DELETE FROM concept WHERE project_id = ?",
                    (project_id,),
                )
                added = 0
                for concept in concepts:
                    key = (
                        str(concept["name"]),
                        str(concept.get("file") or ""),
                        int(concept.get("line") if concept.get("line") is not None else -1),
                    )
                    status, first_seen = previous_concepts.get(
                        key,
                        previous_by_name.get(key[0], ("pending", _now())),
                    )
                    cur = self._conn.execute(
                        "INSERT OR IGNORE INTO concept "
                        "(project_id, name, file_path, line, kind, status, first_seen) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            project_id,
                            concept["name"],
                            concept.get("file"),
                            concept.get("line"),
                            concept.get("kind"),
                            status,
                            first_seen,
                        ),
                    )
                    if key not in previous_concepts and cur.rowcount and cur.rowcount > 0:
                        added += 1

                self._conn.execute(
                    "DELETE FROM agent_history WHERE project_id = ?",
                    (project_id,),
                )
                self._conn.executemany(
                    "INSERT INTO agent_history "
                    "(project_id, source, session_uuid, ts, role, content, mentioned_files) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ((project_id, *values) for values in history_rows),
                )
                self._conn.execute("COMMIT")
            except BaseException:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return ImportProjectSnapshotResult(
            project_id=project_id,
            concepts_added=added,
            history_items=len(history_rows),
            relocated_from=relocated_from,
        )

    def list_projects(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, path, name, imported_at, debt_summary FROM project ORDER BY imported_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_project_by_path(self, path: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, path, name, imported_at, debt_summary FROM project WHERE path = ?",
                (path,),
            ).fetchone()
            return dict(row) if row else None

    def upsert_practice_draft(
        self,
        project_id: int,
        language: str,
        code: str,
    ) -> None:
        normalized_language = str(language or "").strip() or "Python"
        value = str(code or "")
        with self._lock:
            if not value:
                self._conn.execute(
                    "DELETE FROM practice_draft WHERE project_id = ? AND language = ?",
                    (int(project_id), normalized_language),
                )
                return
            self._conn.execute(
                "INSERT INTO practice_draft "
                "(project_id, language, code, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(project_id, language) DO UPDATE SET "
                "code = excluded.code, updated_at = excluded.updated_at",
                (int(project_id), normalized_language, value, _now_precise()),
            )

    def get_practice_draft(
        self,
        project_id: int,
        language: str,
    ) -> dict | None:
        normalized_language = str(language or "").strip() or "Python"
        with self._lock:
            row = self._conn.execute(
                "SELECT project_id, language, code, updated_at "
                "FROM practice_draft WHERE project_id = ? AND language = ?",
                (int(project_id), normalized_language),
            ).fetchone()
            return dict(row) if row else None

    def set_debt_summary(self, project_id: int, summary: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE project SET debt_summary = ? WHERE id = ?", (summary, project_id)
            )

    # ---------- concept ----------
    def add_concepts(self, project_id: int, concepts: list[dict]) -> int:
        added = 0
        with self._lock:
            for c in concepts:
                try:
                    cur = self._conn.execute(
                        "INSERT OR IGNORE INTO concept (project_id, name, file_path, line, kind, status, first_seen) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (project_id, c["name"], c.get("file"), c.get("line"), c.get("kind"), "pending", _now()),
                    )
                    if cur.rowcount and cur.rowcount > 0:
                        added += 1
                except sqlite3.Error:
                    logger.exception("写 concept 失败: {}", c)
        return added

    def list_concepts(self, project_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, name, file_path, line, kind, status, first_seen FROM concept "
                "WHERE project_id = ? ORDER BY status, name",
                (project_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_concept_evidence(self, project_id: int, concept_name: str) -> list[dict]:
        """Return every indexed source location for one project concept."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT file_path, line, kind FROM concept "
                "WHERE project_id = ? AND name = ? COLLATE NOCASE "
                "ORDER BY file_path, line",
                (int(project_id), str(concept_name)),
            ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def _concept_semantic_key(concept: dict, fallback_language: str) -> tuple[str, str, str] | None:
        """Return a conservative identity for concepts that can transfer between projects."""
        name = str(concept.get("name") or concept.get("concept_name") or "").strip()
        kind = str(concept.get("kind") or "").strip()
        if not name or kind not in _TRANSFERABLE_CONCEPT_KINDS:
            return None
        from ..engine.project_language import language_for_file

        language = language_for_file(
            str(concept.get("file_path") or concept.get("file") or "")
        ) or fallback_language
        return (language.casefold(), kind, name)

    @staticmethod
    def _normalized_project_ids(raw_value: object) -> set[int]:
        if isinstance(raw_value, str):
            try:
                values = json.loads(raw_value or "[]")
            except (json.JSONDecodeError, TypeError, ValueError):
                values = []
        elif isinstance(raw_value, list):
            values = raw_value
        else:
            values = []
        normalized: set[int] = set()
        for value in values:
            try:
                normalized.add(int(value))
            except (TypeError, ValueError):
                continue
        return normalized

    def get_transferable_project_knowledge(
        self,
        project_id: int,
        concepts: list[dict] | None = None,
        project_path: str | None = None,
    ) -> dict[str, dict]:
        """Return cross-project state only for semantically identical reusable concepts."""
        project = int(project_id)
        with self._lock:
            current_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT name, file_path, line, kind, status, first_seen FROM concept "
                    "WHERE project_id = ?",
                    (project,),
                ).fetchall()
            ]
            project_row = self._conn.execute(
                "SELECT path FROM project WHERE id = ?",
                (project,),
            ).fetchone()
            source_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT c.project_id, p.path AS project_path, c.name, c.file_path, "
                    "c.kind, c.status, COALESCE(MAX(e.new_level), 0) AS evidence_level "
                    "FROM concept c JOIN project p ON p.id = c.project_id "
                    "LEFT JOIN mastery_evidence e "
                    "ON e.project_id = c.project_id AND e.concept_name = c.name "
                    "WHERE c.project_id != ? "
                    "GROUP BY c.project_id, p.path, c.name, c.file_path, c.kind, c.status",
                    (project,),
                ).fetchall()
            ]

        from ..engine.project_language import detect_project_language

        current_concepts = list(concepts or current_rows)
        current_root = project_path or (
            str(project_row["path"]) if project_row is not None else ""
        )
        current_language = detect_project_language(
            current_root,
            current_concepts,
        ).name
        current_keys_by_name: dict[str, set[tuple[str, str, str] | None]] = {}
        for concept in current_concepts:
            name = str(concept.get("name") or concept.get("concept_name") or "").strip()
            if not name:
                continue
            current_keys_by_name.setdefault(name, set()).add(
                self._concept_semantic_key(concept, current_language)
            )
        current_keys = {
            next(iter(keys))
            for keys in current_keys_by_name.values()
            if len(keys) == 1 and None not in keys
        }
        if not current_keys:
            return {}

        status_level = {"pending": 0, "learning": 1, "mastered": 3}
        language_by_project: dict[int, str] = {}
        concepts_by_project: dict[int, list[dict]] = {}
        path_by_project: dict[int, str] = {}
        for row in source_rows:
            source_project = int(row["project_id"])
            concepts_by_project.setdefault(source_project, []).append(row)
            path_by_project[source_project] = str(row.get("project_path") or "")
        for source_project, project_concepts in concepts_by_project.items():
            language_by_project[source_project] = detect_project_language(
                path_by_project[source_project],
                project_concepts,
            ).name

        transferable: dict[str, dict] = {}
        for row in source_rows:
            source_project = int(row["project_id"])
            key = self._concept_semantic_key(
                row,
                language_by_project.get(source_project, "Python"),
            )
            if key is None or key not in current_keys:
                continue
            level = max(
                status_level.get(str(row.get("status") or "pending"), 0),
                int(row.get("evidence_level") or 0),
            )
            if level <= 0:
                continue
            name = str(row["name"])
            existing = transferable.get(name)
            if existing is None:
                transferable[name] = {
                    "mastery_level": level,
                    "source_projects": [source_project],
                }
                continue
            existing["mastery_level"] = max(
                int(existing["mastery_level"]),
                level,
            )
            if source_project not in existing["source_projects"]:
                existing["source_projects"].append(source_project)
        return transferable

    def list_transferable_user_concepts(
        self,
        project_id: int,
        concepts: list[dict] | None = None,
        project_path: str | None = None,
    ) -> tuple[list[str], list[str]]:
        """Split safe cross-project matches into mastered and still-learning names."""
        rows = self.get_transferable_project_knowledge(
            project_id,
            concepts,
            project_path,
        )
        mastered = sorted(
            name for name, row in rows.items()
            if int(row.get("mastery_level") or 0) >= 3
        )
        learning = sorted(
            name for name, row in rows.items()
            if 0 < int(row.get("mastery_level") or 0) < 3
        )
        return mastered, learning

    def get_project_knowledge_for_tree(self, project_id: int) -> list[dict]:
        """Return current-project concepts with only safe cross-project transfer."""
        project = int(project_id)
        with self._lock:
            concept_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT name, file_path, line, kind, status, first_seen FROM concept "
                    "WHERE project_id = ? ORDER BY name, file_path, line",
                    (project,),
                ).fetchall()
            ]
            knowledge_by_name = {
                str(row["concept_name"]): dict(row)
                for row in self._conn.execute("SELECT * FROM user_knowledge").fetchall()
            }
            local_evidence = {
                str(row["concept_name"]): int(row["mastery_level"] or 0)
                for row in self._conn.execute(
                    "SELECT concept_name, MAX(new_level) AS mastery_level "
                    "FROM mastery_evidence WHERE project_id = ? GROUP BY concept_name",
                    (project,),
                ).fetchall()
            }
            project_row = self._conn.execute(
                "SELECT path FROM project WHERE id = ?",
                (project,),
            ).fetchone()

        transferred = self.get_transferable_project_knowledge(
            project,
            concept_rows,
            str(project_row["path"]) if project_row is not None else "",
        )

        level_by_status = {"pending": 0, "learning": 2, "mastered": 3}
        grouped: dict[str, dict] = {}
        for concept in concept_rows:
            name = str(concept.get("name") or "").strip()
            if not name:
                continue
            project_status = str(concept.get("status") or "pending")
            current = grouped.get(name)
            if current is not None:
                current["evidence_count"] = int(current.get("evidence_count") or 1) + 1
                candidate_level = max(
                    int(local_evidence.get(name) or 0),
                    int((transferred.get(name) or {}).get("mastery_level") or 0),
                    level_by_status.get(project_status, 0),
                )
                if candidate_level > int(current.get("mastery_level") or 0):
                    current["mastery_level"] = candidate_level
                    current["mastery"] = (
                        "mastered"
                        if candidate_level >= 3
                        else "learning"
                        if candidate_level > 0
                        else "pending"
                    )
                continue

            transfer = dict(transferred.get(name) or {})
            valid_sources = {project}
            valid_sources.update(
                int(source)
                for source in transfer.get("source_projects") or []
            )
            knowledge = dict(knowledge_by_name.get(name) or {})
            knowledge_sources = self._normalized_project_ids(
                knowledge.get("source_projects")
            )
            row = knowledge if knowledge_sources.intersection(valid_sources) else {}
            level = max(
                int(local_evidence.get(name) or 0),
                int(transfer.get("mastery_level") or 0),
                level_by_status.get(project_status, 0),
            )
            best_status = (
                "mastered" if level >= 3 else "learning" if level > 0 else "pending"
            )

            row.update({
                "concept_name": name,
                "mastery": best_status,
                "mastery_level": level,
                "domain": row.get("domain") or "当前项目",
                "subdomain": row.get("subdomain") or concept.get("kind") or "概念",
                "source_projects": json.dumps(sorted(valid_sources), ensure_ascii=False),
                "file_path": concept.get("file_path"),
                "line": concept.get("line"),
                "kind": concept.get("kind"),
                "first_seen": row.get("first_seen") or concept.get("first_seen"),
                "sessions_count": int(row.get("sessions_count") or 0),
                "xp": int(row.get("xp") or 0),
                "evidence_count": 1,
                "current_project_id": project,
            })
            grouped[name] = row

        for name, knowledge in knowledge_by_name.items():
            if name in grouped:
                continue
            try:
                source_projects = json.loads(knowledge.get("source_projects") or "[]")
                if not isinstance(source_projects, list):
                    source_projects = []
            except (json.JSONDecodeError, TypeError, ValueError):
                source_projects = []
            normalized_sources: set[int] = set()
            for source_project in source_projects:
                try:
                    normalized_sources.add(int(source_project))
                except (TypeError, ValueError):
                    continue
            if project not in normalized_sources:
                continue

            row = dict(knowledge)
            level = int(local_evidence.get(name) or 0)
            if name not in local_evidence and normalized_sources == {project}:
                level = int(row.get("mastery_level") or 0)
            knowledge_status = (
                "mastered" if level >= 3 else "learning" if level > 0 else "pending"
            )
            row.update({
                "concept_name": name,
                "mastery": knowledge_status,
                "mastery_level": level,
                "domain": row.get("domain") or "当前课程",
                "subdomain": row.get("subdomain") or "课程概念",
                "source_projects": json.dumps(source_projects, ensure_ascii=False),
                "file_path": None,
                "line": None,
                "kind": row.get("subdomain") or "course_concept",
                "evidence_count": 0,
                "current_project_id": project,
            })
            grouped[name] = row

        return sorted(
            grouped.values(),
            key=lambda row: (
                str(row.get("domain") or ""),
                str(row.get("subdomain") or ""),
                str(row.get("concept_name") or "").casefold(),
            ),
        )

    def update_concept_status(self, concept_id: int, status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE concept SET status = ? WHERE id = ?", (status, concept_id)
            )

    def update_concepts_status_by_names(self, project_id: int, names: list[str], status: str) -> int:
        if not names:
            return 0
        with self._lock:
            updated = 0
            for n in names:
                cur = self._conn.execute(
                    "UPDATE concept SET status = ? WHERE project_id = ? AND name = ? AND status != ?",
                    (status, project_id, n, status),
                )
                updated += cur.rowcount or 0
            return updated

    # ---------- session + message ----------
    def create_session(self, project_id: int, file_path: str | None, line: int | None) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO session (project_id, file_path, line, started_at) VALUES (?, ?, ?, ?)",
                (project_id, file_path, line, _now()),
            )
            return int(cur.lastrowid)

    def add_message(self, session_id: int, role: str, content: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO message (session_id, role, content, ts) VALUES (?, ?, ?, ?)",
                (session_id, role, content, _now()),
            )

    def list_messages(self, session_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT role, content, ts FROM message WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------- agent_history ----------
    def replace_agent_history(self, project_id: int, source: str, items: list[dict]) -> int:
        """重写某 project 的 agent_history（导入时调用，幂等）。"""
        with self._lock:
            self._conn.execute(
                "DELETE FROM agent_history WHERE project_id = ? AND source = ?",
                (project_id, source),
            )
            for it in items:
                self._conn.execute(
                    "INSERT INTO agent_history (project_id, source, session_uuid, ts, role, content, mentioned_files) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        project_id,
                        source,
                        it.get("session_uuid"),
                        it.get("ts"),
                        it.get("role"),
                        it.get("content", ""),
                        json.dumps(it.get("mentioned_files", []), ensure_ascii=False),
                    ),
                )
            return len(items)

    def replace_project_agent_history(
        self,
        project_id: int,
        items_by_source: dict[str, list[dict]],
    ) -> int:
        """Atomically replace every agent source attached to one project."""
        rows = [
            (
                project_id,
                source,
                item.get("session_uuid"),
                item.get("ts"),
                item.get("role"),
                item.get("content", ""),
                json.dumps(item.get("mentioned_files", []), ensure_ascii=False),
            )
            for source, items in items_by_source.items()
            for item in items
        ]
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute(
                    "DELETE FROM agent_history WHERE project_id = ?",
                    (project_id,),
                )
                self._conn.executemany(
                    "INSERT INTO agent_history "
                    "(project_id, source, session_uuid, ts, role, content, mentioned_files) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    rows,
                )
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return len(rows)

    def find_agent_history_for_file(self, project_id: int, file_stem: str, limit: int = 8) -> list[dict]:
        """按文件名/stem 命中历史对话。"""
        with self._lock:
            like = f'%"{file_stem}"%'
            rows = self._conn.execute(
                "SELECT source, role, content, ts, session_uuid FROM agent_history "
                "WHERE project_id = ? AND (mentioned_files LIKE ? OR content LIKE ?) "
                "ORDER BY ts DESC LIMIT ?",
                (project_id, like, f"%{file_stem}%", limit),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------- daily_summary (v0.2) ----------
    def upsert_daily_summary(self, project_id: int | None, date: str, summary: str,
                              sessions_count: int, messages_count: int,
                              concepts_learned: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO daily_summary (project_id, date, summary, sessions_count, "
                "messages_count, concepts_learned, created_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, date) DO UPDATE SET "
                "summary=excluded.summary, sessions_count=excluded.sessions_count, "
                "messages_count=excluded.messages_count, concepts_learned=excluded.concepts_learned, "
                "created_at=excluded.created_at",
                (project_id, date, summary, sessions_count, messages_count, concepts_learned, _now()),
            )

    def get_daily_summary(self, project_id: int | None, date: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM daily_summary WHERE project_id IS ? AND date = ?",
                (project_id, date),
            ).fetchone()
            return dict(row) if row else None

    def list_active_days(self, project_id: int | None, since_date: str | None = None) -> list[dict]:
        """Return replay days across dialogue, exercises, and learning events."""
        with self._lock:
            date_clause = "AND {timestamp} >= ? " if since_date else ""
            activity_sql = (
                "WITH replay_evidence AS ("
                "SELECT substr(m.ts, 1, 10) AS d, "
                "'dialogue:' || CAST(m.session_id AS TEXT) AS segment_key, "
                "'chat' AS source "
                "FROM message m "
                "JOIN session s ON s.id = m.session_id "
                "WHERE (? IS NULL OR s.project_id = ?) "
                + date_clause.format(timestamp="substr(m.ts, 1, 10)")
                + "UNION ALL "
                "SELECT substr(ea.ts, 1, 10) AS d, "
                "CASE "
                "WHEN trim(COALESCE(ea.lesson_id, '')) <> '' "
                "THEN 'lesson:' || ea.lesson_id "
                "WHEN ea.session_id IS NOT NULL "
                "THEN 'dialogue:' || CAST(ea.session_id AS TEXT) "
                "ELSE 'exercise:' || CAST(ea.id AS TEXT) "
                "END AS segment_key, "
                "'exercise' AS source "
                "FROM exercise_attempt ea "
                "LEFT JOIN session s ON s.id = ea.session_id "
                "WHERE (? IS NULL OR COALESCE(ea.project_id, s.project_id) = ?) "
                + date_clause.format(timestamp="substr(ea.ts, 1, 10)")
                + "UNION ALL "
                "SELECT substr(le.occurred_at, 1, 10) AS d, "
                "CASE "
                "WHEN trim(COALESCE(le.lesson_id, '')) <> '' "
                "THEN 'lesson:' || le.lesson_id "
                "WHEN trim(COALESCE(le.evidence_key, '')) <> '' "
                "THEN 'learning:' || le.evidence_key "
                "ELSE 'learning:' || CAST(le.id AS TEXT) "
                "END AS segment_key, "
                "'learning' AS source "
                "FROM learning_event le "
                "WHERE (? IS NULL OR le.project_id = ?) "
                + date_clause.format(timestamp="substr(le.occurred_at, 1, 10)")
                + ") "
                "SELECT d, COUNT(DISTINCT segment_key) AS sc, COUNT(*) AS mc, "
                "SUM(CASE WHEN source = 'chat' THEN 1 ELSE 0 END) AS chat_count, "
                "SUM(CASE WHEN source = 'exercise' THEN 1 ELSE 0 END) "
                "AS exercise_count, "
                "SUM(CASE WHEN source = 'learning' THEN 1 ELSE 0 END) "
                "AS learning_count "
                "FROM replay_evidence "
                "WHERE d <> '' "
                "GROUP BY d ORDER BY d ASC"
            )
            params: list[object] = []
            for _source in range(3):
                params.extend((project_id, project_id))
                if since_date:
                    params.append(since_date)
            activity = {}
            for raw in self._conn.execute(activity_sql, tuple(params)).fetchall():
                row = dict(raw)
                day = str(row.get("d") or "")
                if not day:
                    continue
                row["has_summary"] = 0
                activity[day] = row

            summary_sql = (
                "SELECT date AS d FROM daily_summary WHERE project_id IS ? "
                + ("AND date >= ? " if since_date else "")
            )
            summary_params: tuple = (
                (project_id, since_date) if since_date else (project_id,)
            )
            for raw in self._conn.execute(
                summary_sql,
                summary_params,
            ).fetchall():
                day = str(raw["d"] or "")
                if not day:
                    continue
                target = activity.setdefault(
                    day,
                    {
                        "d": day,
                        "sc": 0,
                        "mc": 0,
                        "has_summary": 0,
                        "chat_count": 0,
                        "exercise_count": 0,
                        "learning_count": 0,
                    },
                )
                target["has_summary"] = 1
            return [activity[day] for day in sorted(activity)]

    def count_concepts_learned_on(self, project_id: int | None, date: str) -> int:
        """那天对话里 status 升级到 learning/mastered 的概念近似数 — 用 assistant message 计数代理"""
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM message m JOIN session s ON s.id = m.session_id "
                "WHERE s.project_id IS ? AND substr(m.ts, 1, 10) = ? AND m.role = 'assistant'",
                (project_id, date),
            ).fetchone()
            return int(row[0]) if row else 0

    def get_messages_for_day(self, project_id: int | None, date: str, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT m.role, m.content, m.ts, s.file_path, s.line "
                "FROM message m JOIN session s ON s.id = m.session_id "
                "WHERE s.project_id IS ? AND substr(m.ts, 1, 10) = ? "
                "ORDER BY m.id ASC LIMIT ?",
                (project_id, date, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_replay_evidence_for_day(
        self,
        project_id: int | None,
        date: str,
        limit: int = 80,
    ) -> list[dict]:
        """Return normalized evidence for the replay trail and daily summary."""
        safe_limit = max(1, min(500, int(limit or 80)))
        with self._lock:
            messages = [
                {
                    **dict(row),
                    "evidence_type": "dialogue",
                }
                for row in self._conn.execute(
                    "SELECT m.role, m.content, m.ts, s.file_path, s.line "
                    "FROM message m JOIN session s ON s.id = m.session_id "
                    "WHERE (? IS NULL OR s.project_id = ?) "
                    "AND substr(m.ts, 1, 10) = ? "
                    "ORDER BY m.id ASC LIMIT ?",
                    (project_id, project_id, date, safe_limit),
                ).fetchall()
            ]
            attempts = []
            for row in self._conn.execute(
                "SELECT ea.lesson_id, ea.code, ea.stdout, ea.stderr, "
                "ea.exit_code, ea.elapsed_ms, ea.ts, s.file_path, s.line "
                "FROM exercise_attempt ea "
                "LEFT JOIN session s ON s.id = ea.session_id "
                "WHERE (? IS NULL OR COALESCE(ea.project_id, s.project_id) = ?) "
                "AND substr(ea.ts, 1, 10) = ? "
                "ORDER BY ea.id ASC LIMIT ?",
                (project_id, project_id, date, safe_limit),
            ).fetchall():
                item = dict(row)
                lesson_id = str(item.get("lesson_id") or "课程练习")
                exit_code = item.get("exit_code")
                result = "运行通过" if exit_code == 0 else f"退出码 {exit_code}"
                code = str(item.get("code") or "").strip()
                stdout = str(item.get("stdout") or "").strip()
                detail = f"{lesson_id} · {result}"
                if code:
                    detail += f"\n代码: {code[:320]}"
                if stdout:
                    detail += f"\n输出: {stdout[:240]}"
                attempts.append({
                    "role": "exercise",
                    "content": detail,
                    "ts": item.get("ts"),
                    "file_path": item.get("file_path"),
                    "line": item.get("line"),
                    "evidence_type": "exercise",
                })
            learning = []
            event_labels = {
                "lesson_completed": "完成关卡",
                "exercise_correct": "练习答对",
                "exercise_partial": "部分理解",
                "exercise_wrong": "练习待修复",
                "exercise_repaired": "完成修复",
            }
            grade_labels = {
                "completed": "已完成",
                "correct": "正确",
                "partial": "部分正确",
                "wrong": "待修复",
                "pass": "通过",
            }
            for row in self._conn.execute(
                "SELECT event_type, lesson_id, grade, xp, occurred_at "
                "FROM learning_event "
                "WHERE (? IS NULL OR project_id = ?) "
                "AND substr(occurred_at, 1, 10) = ? "
                "ORDER BY id ASC LIMIT ?",
                (project_id, project_id, date, safe_limit),
            ).fetchall():
                item = dict(row)
                parts = [
                    event_labels.get(
                        str(item.get("event_type") or ""),
                        "学习事件",
                    ),
                    str(item.get("lesson_id") or "课程"),
                ]
                if item.get("grade"):
                    grade = str(item["grade"])
                    parts.append(f"判定 {grade_labels.get(grade, grade)}")
                if int(item.get("xp") or 0):
                    parts.append(f"+{int(item['xp'])} XP")
                learning.append({
                    "role": "learning",
                    "content": " · ".join(parts),
                    "ts": item.get("occurred_at"),
                    "file_path": None,
                    "line": None,
                    "evidence_type": "learning",
                })
        evidence = messages + attempts + learning
        evidence.sort(key=lambda item: str(item.get("ts") or ""))
        return evidence[:safe_limit]

    # ---------- user_knowledge (跨项目知识库, MVP) ----------
    # mastery 升级顺序: pending=0 < learning=1 < mastered=2. 单向只升不降.
    _MASTERY_RANK = {"pending": 0, "learning": 1, "mastered": 2}

    def upsert_user_concept(
        self,
        concept_name: str,
        mastery: str,
        project_id: int | None = None,
    ) -> None:
        """跨项目概念 upsert. 存在则只升不降 mastery, 追加 project_id (去重), sessions_count+=1.
        不存在则 INSERT.
        """
        name = (concept_name or "").strip()
        if not name:
            return
        new_rank = self._MASTERY_RANK.get(mastery, 1)
        with self._lock:
            row = self._conn.execute(
                "SELECT mastery, source_projects, sessions_count FROM user_knowledge WHERE concept_name = ?",
                (name,),
            ).fetchone()
            now = _now()
            if row is None:
                src = []
                if project_id is not None:
                    src.append(int(project_id))
                self._conn.execute(
                    "INSERT INTO user_knowledge "
                    "(concept_name, mastery, category, first_seen, last_updated, source_projects, sessions_count) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        name,
                        mastery if mastery in self._MASTERY_RANK else "learning",
                        None,
                        now,
                        now,
                        json.dumps(src, ensure_ascii=False),
                        1,
                    ),
                )
                return
            cur_mastery = row["mastery"] or "learning"
            cur_rank = self._MASTERY_RANK.get(cur_mastery, 1)
            final_mastery = mastery if new_rank > cur_rank else cur_mastery
            # source_projects 去重追加
            try:
                src_list = json.loads(row["source_projects"] or "[]")
                if not isinstance(src_list, list):
                    src_list = []
            except (json.JSONDecodeError, TypeError):
                src_list = []
            if project_id is not None and int(project_id) not in src_list:
                src_list.append(int(project_id))
            sessions_count = int(row["sessions_count"] or 0) + 1
            self._conn.execute(
                "UPDATE user_knowledge SET mastery = ?, last_updated = ?, "
                "source_projects = ?, sessions_count = ? WHERE concept_name = ?",
                (
                    final_mastery,
                    now,
                    json.dumps(src_list, ensure_ascii=False),
                    sessions_count,
                    name,
                ),
            )

    def bulk_upsert_user_concepts(
        self,
        concept_names: list[str],
        mastery: str,
        project_id: int | None = None,
    ) -> int:
        """批量 upsert, 返回处理数. 单条失败不影响其他."""
        if not concept_names:
            return 0
        done = 0
        for n in concept_names:
            try:
                self.upsert_user_concept(n, mastery, project_id)
                done += 1
            except sqlite3.Error:
                logger.exception("upsert_user_concept 失败: {}", n)
        return done

    def list_user_mastered_concepts(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT concept_name FROM user_knowledge WHERE mastery = 'mastered' "
                "ORDER BY last_updated DESC"
            ).fetchall()
            return [r["concept_name"] for r in rows]

    def list_user_learning_concepts(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT concept_name FROM user_knowledge WHERE mastery = 'learning' "
                "ORDER BY last_updated DESC"
            ).fetchall()
            return [r["concept_name"] for r in rows]

    # ---------- user_knowledge v3 (knowledge tree / mastery ladder) ----------

    def upsert_user_concept_v3(
        self,
        concept_name: str,
        mastery_level: int,
        domain: str | None = None,
        subdomain: str | None = None,
        parent_concept: str | None = None,
        source_project_id: int | None = None,
    ) -> None:
        """v3 upsert: 扩展原 upsert, 支持 domain/subdomain/parent + mastery_level.
        存在则更新这些字段 (mastery_level 不强制升降, 由 caller 决定), 不存在则 INSERT 初始化.
        兼容旧 mastery 字段: 同步写一份 pending/learning/mastered 文本.
        """
        name = (concept_name or "").strip()
        if not name:
            return
        level = max(0, min(3, int(mastery_level)))
        # 兼容旧 mastery 文本
        from ..engine.mastery_ladder import LEVEL_TO_STATUS  # 局部 import 防循环
        mastery_text = LEVEL_TO_STATUS.get(level, "learning")
        now = _now()
        with self._lock:
            row = self._conn.execute(
                "SELECT concept_name, source_projects, sessions_count FROM user_knowledge "
                "WHERE concept_name = ?",
                (name,),
            ).fetchone()
            if row is None:
                src = []
                if source_project_id is not None:
                    src.append(int(source_project_id))
                self._conn.execute(
                    "INSERT INTO user_knowledge "
                    "(concept_name, mastery, category, first_seen, last_updated, "
                    "source_projects, sessions_count, parent_concept, domain, subdomain, "
                    "mastery_level, xp, prerequisites) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        name, mastery_text, None, now, now,
                        json.dumps(src, ensure_ascii=False), 1,
                        parent_concept, domain, subdomain,
                        level, 0, '[]',
                    ),
                )
                return
            try:
                src_list = json.loads(row["source_projects"] or "[]")
                if not isinstance(src_list, list):
                    src_list = []
            except (json.JSONDecodeError, TypeError):
                src_list = []
            if source_project_id is not None and int(source_project_id) not in src_list:
                src_list.append(int(source_project_id))
            self._conn.execute(
                "UPDATE user_knowledge SET mastery = ?, last_updated = ?, "
                "source_projects = ?, parent_concept = COALESCE(?, parent_concept), "
                "domain = COALESCE(?, domain), subdomain = COALESCE(?, subdomain), "
                "mastery_level = ? "
                "WHERE concept_name = ?",
                (
                    mastery_text, now, json.dumps(src_list, ensure_ascii=False),
                    parent_concept, domain, subdomain, level, name,
                ),
            )

    def list_concepts_by_domain(self, domain: str) -> list[dict]:
        """SELECT 全部字段, 按 subdomain/concept_name 排序, 供知识树视图筛选用."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM user_knowledge WHERE domain = ? "
                "ORDER BY subdomain, concept_name",
                (domain,),
            ).fetchall()
            return [dict(r) for r in rows]

    def bulk_set_classifications(self, items: list[dict]) -> int:
        """批量写 domain/subdomain/parent_concept/prerequisites. items 每个:
        {concept_name, domain, subdomain, parent_concept, prerequisites: list[str]}.
        返回成功更新数; 不存在的 concept 自动 noop.
        """
        if not items:
            return 0
        updated = 0
        now = _now()
        with self._lock:
            for it in items:
                name = (it.get("concept_name") or "").strip()
                if not name:
                    continue
                prereqs = it.get("prerequisites") or []
                try:
                    prereqs_json = json.dumps(prereqs, ensure_ascii=False)
                except (TypeError, ValueError):
                    prereqs_json = "[]"
                try:
                    cur = self._conn.execute(
                        "UPDATE user_knowledge SET domain = ?, subdomain = ?, "
                        "parent_concept = ?, prerequisites = ?, last_updated = ? "
                        "WHERE concept_name = ?",
                        (
                            it.get("domain"),
                            it.get("subdomain"),
                            it.get("parent_concept"),
                            prereqs_json,
                            now,
                            name,
                        ),
                    )
                    updated += cur.rowcount or 0
                except sqlite3.Error:
                    logger.exception("bulk_set_classifications 单条失败: {}", name)
        return updated

    def bulk_set_tree_coords(self, coords: list[tuple[str, float, float]]) -> int:
        """批量写 tree_x/tree_y. coords 每个 (concept_name, x, y). 返回更新数."""
        if not coords:
            return 0
        updated = 0
        with self._lock:
            for name, x, y in coords:
                if not name:
                    continue
                try:
                    cur = self._conn.execute(
                        "UPDATE user_knowledge SET tree_x = ?, tree_y = ? "
                        "WHERE concept_name = ?",
                        (float(x), float(y), name),
                    )
                    updated += cur.rowcount or 0
                except (sqlite3.Error, TypeError, ValueError):
                    logger.exception("bulk_set_tree_coords 单条失败: {}", name)
        return updated

    def get_user_knowledge_for_tree(self) -> list[dict]:
        """一次 SELECT 全部 user_knowledge, 含所有 v3 字段, 供知识树视图渲染."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM user_knowledge ORDER BY domain, subdomain, concept_name"
            ).fetchall()
            return [dict(r) for r in rows]

    def update_mastery_level(self, concept_name: str, new_level: int) -> None:
        """UPDATE mastery_level + last_updated. 同时同步旧 mastery 文本字段."""
        name = (concept_name or "").strip()
        if not name:
            return
        level = max(0, min(3, int(new_level)))
        from ..engine.mastery_ladder import LEVEL_TO_STATUS
        mastery_text = LEVEL_TO_STATUS.get(level, "learning")
        with self._lock:
            self._conn.execute(
                "UPDATE user_knowledge SET mastery_level = ?, mastery = ?, "
                "last_updated = ? WHERE concept_name = ?",
                (level, mastery_text, _now(), name),
            )

    def get_mastery_level(self, concept_name: str) -> int:
        """读单 concept 的 mastery_level. 不存在返回 0."""
        name = (concept_name or "").strip()
        if not name:
            return 0
        with self._lock:
            row = self._conn.execute(
                "SELECT mastery_level FROM user_knowledge WHERE concept_name = ?",
                (name,),
            ).fetchone()
            if row is None:
                return 0
            try:
                return int(row["mastery_level"] or 0)
            except (TypeError, ValueError):
                return 0

    def schedule_concept_review(
        self,
        project_id: int,
        concept_name: str,
        mastery_level: int,
        *,
        practiced_at: str | None = None,
    ) -> str | None:
        name = (concept_name or "").strip()
        if not name:
            return None
        from ..engine.gameful_learning import review_interval_days

        practiced = datetime.fromisoformat(practiced_at) if practiced_at else datetime.now()
        due = practiced + timedelta(days=review_interval_days(mastery_level))
        practiced_iso = practiced.isoformat(timespec="seconds")
        due_iso = due.isoformat(timespec="seconds")
        with self._lock:
            self._upsert_concept_review_schedule_locked(
                project_id=int(project_id),
                concept_name=name,
                mastery_level=mastery_level,
                practiced_iso=practiced_iso,
                due_iso=due_iso,
            )
            self._conn.execute(
                "UPDATE user_knowledge SET last_practiced_at = ?, next_review_due_at = ?, "
                "last_updated = ? WHERE concept_name = ?",
                (practiced_iso, due_iso, _now(), name),
            )
        return due_iso

    def _upsert_concept_review_schedule_locked(
        self,
        *,
        project_id: int,
        concept_name: str,
        mastery_level: int,
        practiced_iso: str,
        due_iso: str,
    ) -> None:
        self._conn.execute(
            "INSERT INTO concept_review_schedule "
            "(project_id, concept_name, mastery_level, last_practiced_at, "
            "next_review_due_at, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(project_id, concept_name) DO UPDATE SET "
            "mastery_level = excluded.mastery_level, "
            "last_practiced_at = excluded.last_practiced_at, "
            "next_review_due_at = excluded.next_review_due_at, "
            "updated_at = excluded.updated_at",
            (
                int(project_id),
                concept_name,
                max(0, min(3, int(mastery_level))),
                practiced_iso,
                due_iso,
                _now(),
            ),
        )

    def apply_mastery_evidence_batch(
        self,
        *,
        project_id: int,
        lesson_id: str,
        concepts: list[str],
        outcome: str,
        occurred_at: str | None = None,
    ) -> dict:
        """Atomically apply one idempotent mastery step to all concepts."""
        lesson = (lesson_id or "").strip()
        kind = (outcome or "").strip()
        if not lesson:
            raise ValueError("lesson_id is required")
        if kind not in {"grade_correct", "lesson_completed", "review_pass"}:
            raise ValueError(f"unsupported mastery outcome: {outcome}")
        names = list(dict.fromkeys(
            str(concept or "").strip()
            for concept in concepts
            if str(concept or "").strip()
        ))
        if not names:
            return {"inserted": [], "levels": {}}

        from ..engine.gameful_learning import review_interval_days
        from ..engine.mastery_ladder import (
            LEVEL_TO_STATUS,
            apply_grade,
            apply_lesson_completed,
            apply_review_pass,
        )

        timestamp = (occurred_at or _now()).strip()
        practiced = datetime.fromisoformat(timestamp)
        now = _now()
        levels: dict[str, int] = {}
        inserted: list[str] = []

        with self._lock:
            owns_transaction = not self._conn.in_transaction
            if owns_transaction:
                self._conn.execute("BEGIN IMMEDIATE")
            try:
                for name in names:
                    evidence_key = (
                        f"project:{int(project_id)}:lesson:{lesson}:"
                        f"mastery:{kind}:{name}"
                    )
                    existing = self._conn.execute(
                        "SELECT new_level, occurred_at FROM mastery_evidence "
                        "WHERE evidence_key = ?",
                        (evidence_key,),
                    ).fetchone()
                    if existing is not None:
                        existing_level = int(existing["new_level"] or 0)
                        schedule_exists = self._conn.execute(
                            "SELECT 1 FROM concept_review_schedule "
                            "WHERE project_id = ? AND concept_name = ?",
                            (int(project_id), name),
                        ).fetchone()
                        if schedule_exists is None:
                            existing_practiced = datetime.fromisoformat(
                                str(existing["occurred_at"])
                            )
                            existing_due = existing_practiced + timedelta(
                                days=review_interval_days(existing_level)
                            )
                            self._upsert_concept_review_schedule_locked(
                                project_id=int(project_id),
                                concept_name=name,
                                mastery_level=existing_level,
                                practiced_iso=existing_practiced.isoformat(
                                    timespec="seconds"
                                ),
                                due_iso=existing_due.isoformat(timespec="seconds"),
                            )
                        levels[name] = existing_level
                        continue

                    row = self._conn.execute(
                        "SELECT source_projects, mastery_level FROM user_knowledge "
                        "WHERE concept_name = ?",
                        (name,),
                    ).fetchone()
                    local_row = self._conn.execute(
                        "SELECT MAX(new_level) AS mastery_level FROM mastery_evidence "
                        "WHERE project_id = ? AND concept_name = ?",
                        (int(project_id), name),
                    ).fetchone()
                    has_local_evidence = (
                        local_row is not None
                        and local_row["mastery_level"] is not None
                    )
                    current = max(
                        0,
                        min(
                            3,
                            int(
                                local_row["mastery_level"]
                                if has_local_evidence
                                else 0
                            ),
                        ),
                    )
                    if row is None:
                        source_projects = [int(project_id)]
                        global_level = 0
                        self._conn.execute(
                            "INSERT INTO user_knowledge "
                            "(concept_name, mastery, category, first_seen, last_updated, "
                            "source_projects, sessions_count, parent_concept, domain, "
                            "subdomain, mastery_level, xp, prerequisites) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (
                                name, LEVEL_TO_STATUS[current], None, now, now,
                                json.dumps(source_projects, ensure_ascii=False), 1,
                                None, None, None, current, 0, "[]",
                            ),
                        )
                    else:
                        global_level = max(
                            0,
                            min(3, int(row["mastery_level"] or 0)),
                        )
                        try:
                            source_projects = json.loads(row["source_projects"] or "[]")
                            if not isinstance(source_projects, list):
                                source_projects = []
                        except (json.JSONDecodeError, TypeError):
                            source_projects = []
                        if (
                            not has_local_evidence
                            and self._normalized_project_ids(source_projects)
                            == {int(project_id)}
                        ):
                            current = global_level
                        if int(project_id) not in source_projects:
                            source_projects.append(int(project_id))

                    if kind == "grade_correct":
                        new_level = apply_grade(current, "correct")
                    elif kind == "lesson_completed":
                        new_level = apply_lesson_completed(current)
                    else:
                        new_level = apply_review_pass(current)
                    due = practiced + timedelta(days=review_interval_days(new_level))
                    global_level = max(global_level, new_level)

                    self._conn.execute(
                        "INSERT INTO mastery_evidence "
                        "(evidence_key, project_id, lesson_id, concept_name, outcome, "
                        "previous_level, new_level, occurred_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            evidence_key, int(project_id), lesson, name, kind,
                            current, new_level, timestamp,
                        ),
                    )
                    self._conn.execute(
                        "UPDATE user_knowledge SET mastery_level = ?, mastery = ?, "
                        "source_projects = ?, last_practiced_at = ?, "
                        "next_review_due_at = ?, last_updated = ? "
                        "WHERE concept_name = ?",
                        (
                            global_level,
                            LEVEL_TO_STATUS.get(global_level, "learning"),
                            json.dumps(source_projects, ensure_ascii=False),
                            practiced.isoformat(timespec="seconds"),
                            due.isoformat(timespec="seconds"),
                            now,
                            name,
                        ),
                    )
                    self._upsert_concept_review_schedule_locked(
                        project_id=int(project_id),
                        concept_name=name,
                        mastery_level=new_level,
                        practiced_iso=practiced.isoformat(timespec="seconds"),
                        due_iso=due.isoformat(timespec="seconds"),
                    )
                    inserted.append(name)
                    levels[name] = new_level
                if owns_transaction:
                    self._conn.execute("COMMIT")
            except BaseException:
                if owns_transaction and self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return {"inserted": inserted, "levels": levels}

    def get_due_reviews(self, project_id: int, now_iso: str) -> list[dict]:
        """Return due concepts for one project without leaking names across projects."""
        project = int(project_id)
        with self._lock:
            rows = self._conn.execute(
                "SELECT schedule.concept_name, schedule.mastery_level, "
                "COALESCE(knowledge.xp, 0) AS xp, schedule.last_practiced_at, "
                "schedule.next_review_due_at "
                "FROM concept_review_schedule AS schedule "
                "LEFT JOIN user_knowledge AS knowledge "
                "ON knowledge.concept_name = schedule.concept_name "
                "WHERE schedule.project_id = ? "
                "AND schedule.next_review_due_at <= ? "
                "AND schedule.mastery_level < 3 "
                "ORDER BY schedule.next_review_due_at ASC",
                (project, now_iso),
            ).fetchall()
            due = [dict(row) for row in rows]
            scheduled_names = {
                str(row["concept_name"])
                for row in self._conn.execute(
                    "SELECT concept_name FROM concept_review_schedule "
                    "WHERE project_id = ?",
                    (project,),
                ).fetchall()
            }
            evidence_rows = self._conn.execute(
                "SELECT evidence.concept_name, evidence.new_level AS mastery_level, "
                "evidence.occurred_at AS last_practiced_at, "
                "COALESCE(knowledge.xp, 0) AS xp "
                "FROM mastery_evidence AS evidence "
                "LEFT JOIN user_knowledge AS knowledge "
                "ON knowledge.concept_name = evidence.concept_name "
                "WHERE evidence.project_id = ? "
                "ORDER BY evidence.concept_name, evidence.occurred_at DESC, "
                "evidence.rowid DESC",
                (project,),
            ).fetchall()
            legacy_evidence_names: set[str] = set()
            from ..engine.gameful_learning import review_interval_days

            for row in evidence_rows:
                name = str(row["concept_name"] or "")
                if not name or name in scheduled_names or name in legacy_evidence_names:
                    continue
                legacy_evidence_names.add(name)
                level = max(0, min(3, int(row["mastery_level"] or 0)))
                practiced = datetime.fromisoformat(str(row["last_practiced_at"]))
                due_at = practiced + timedelta(days=review_interval_days(level))
                due_iso = due_at.isoformat(timespec="seconds")
                if level < 3 and due_iso <= now_iso:
                    due.append({
                        "concept_name": name,
                        "mastery_level": level,
                        "xp": int(row["xp"] or 0),
                        "last_practiced_at": practiced.isoformat(timespec="seconds"),
                        "next_review_due_at": due_iso,
                    })

            legacy_rows = self._conn.execute(
                "SELECT concept_name, mastery_level, xp, last_practiced_at, "
                "next_review_due_at, source_projects FROM user_knowledge "
                "WHERE next_review_due_at IS NOT NULL "
                "AND next_review_due_at <= ? "
                "AND COALESCE(mastery_level, 0) < 3 "
                "ORDER BY next_review_due_at ASC",
                (now_iso,),
            ).fetchall()
            for row in legacy_rows:
                name = str(row["concept_name"] or "")
                if (
                    not name
                    or name in scheduled_names
                    or name in legacy_evidence_names
                ):
                    continue
                try:
                    source_projects = json.loads(row["source_projects"] or "[]")
                except (json.JSONDecodeError, TypeError):
                    source_projects = []
                if self._normalized_project_ids(source_projects) != {project}:
                    continue
                due.append({
                    key: row[key]
                    for key in (
                        "concept_name",
                        "mastery_level",
                        "xp",
                        "last_practiced_at",
                        "next_review_due_at",
                    )
                })
            due.sort(key=lambda item: str(item.get("next_review_due_at") or ""))
            return due

    def count_due_reviews(self, now_iso: str) -> int:
        """Count project-owned review tasks across the whole local workspace."""
        with self._lock:
            project_ids = [
                int(row["id"])
                for row in self._conn.execute(
                    "SELECT id FROM project ORDER BY id"
                ).fetchall()
            ]
            return sum(
                len(self.get_due_reviews(project_id, now_iso))
                for project_id in project_ids
            )

    # ---------- learning progression ----------

    def get_learning_progress(self, as_of: str | date | None = None) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT total_xp, current_streak, longest_streak, "
                "last_learning_date, updated_at FROM learning_progress WHERE id = 1"
            ).fetchone()
            if row is None:
                return {
                    "total_xp": 0,
                    "current_streak": 0,
                    "longest_streak": 0,
                    "last_learning_date": None,
                    "updated_at": None,
                }
            progress = dict(row)
        reference_day = (
            as_of
            if isinstance(as_of, date)
            else date.fromisoformat(str(as_of)[:10])
            if as_of
            else date.today()
        )
        last_day_raw = str(progress.get("last_learning_date") or "")
        if last_day_raw:
            last_day = date.fromisoformat(last_day_raw)
            if reference_day > last_day + timedelta(days=1):
                progress["current_streak"] = 0
        return progress

    def has_learning_event(self, evidence_key: str) -> bool:
        key = (evidence_key or "").strip()
        if not key:
            return False
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM learning_event WHERE evidence_key = ?", (key,)
            ).fetchone()
            return row is not None

    def has_lesson_learning_event(
        self,
        *,
        project_id: int,
        lesson_id: str,
        grades: tuple[str, ...] = (),
        event_types: tuple[str, ...] = (),
    ) -> bool:
        base = (lesson_id or "").split("#", 1)[0].strip()
        if not base or (not grades and not event_types):
            return False
        clauses = []
        params: list[Any] = [int(project_id), base, f"{base}#%"]
        if grades:
            clauses.append(f"grade IN ({','.join('?' for _ in grades)})")
            params.extend(grades)
        if event_types:
            clauses.append(f"event_type IN ({','.join('?' for _ in event_types)})")
            params.extend(event_types)
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM learning_event WHERE project_id = ? "
                "AND (lesson_id = ? OR lesson_id LIKE ?) "
                f"AND ({' OR '.join(clauses)}) LIMIT 1",
                tuple(params),
            ).fetchone()
            return row is not None

    def record_learning_event(
        self,
        *,
        event_type: str,
        evidence_key: str,
        xp: int,
        meaningful: bool,
        project_id: int | None = None,
        lesson_id: str | None = None,
        grade: str | None = None,
        occurred_at: str | None = None,
        busy_timeout_ms: int | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict:
        """Insert one evidence-backed event and update aggregate progress once."""
        kind = (event_type or "").strip()
        key = (evidence_key or "").strip()
        if not kind or not key:
            raise ValueError("event_type and evidence_key are required")
        awarded_xp = max(0, int(xp or 0))
        timestamp = (occurred_at or _now()).strip()
        event_day = date.fromisoformat(timestamp[:10])

        with self._lock:
            if cancelled is not None and cancelled():
                raise InterruptedError("learning event persistence was cancelled")
            previous_busy_timeout = None
            if busy_timeout_ms is not None:
                previous_busy_timeout = int(
                    self._conn.execute("PRAGMA busy_timeout").fetchone()[0]
                )
                self._conn.execute(
                    f"PRAGMA busy_timeout = {max(0, int(busy_timeout_ms))}"
                )
            try:
                owns_transaction = not self._conn.in_transaction
                if owns_transaction:
                    self._conn.execute("BEGIN IMMEDIATE")
                try:
                    cur = self._conn.execute(
                        "INSERT OR IGNORE INTO learning_event "
                        "(event_type, evidence_key, project_id, lesson_id, grade, xp, meaningful, occurred_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            kind,
                            key,
                            project_id,
                            lesson_id,
                            grade,
                            awarded_xp,
                            1 if meaningful else 0,
                            timestamp,
                        ),
                    )
                    inserted = bool(cur.rowcount)
                    if inserted:
                        row = self._conn.execute(
                            "SELECT total_xp, current_streak, longest_streak, last_learning_date "
                            "FROM learning_progress WHERE id = 1"
                        ).fetchone()
                        total_xp = int(row["total_xp"] or 0) if row else 0
                        current_streak = int(row["current_streak"] or 0) if row else 0
                        longest_streak = int(row["longest_streak"] or 0) if row else 0
                        last_day_raw = str(row["last_learning_date"] or "") if row else ""

                        total_xp += awarded_xp
                        last_learning_date = last_day_raw or None
                        if meaningful:
                            last_day = date.fromisoformat(last_day_raw) if last_day_raw else None
                            if last_day is None or event_day > last_day + timedelta(days=1):
                                current_streak = 1
                            elif event_day == last_day + timedelta(days=1):
                                current_streak += 1
                            elif event_day < last_day:
                                current_streak = max(1, current_streak)
                            last_learning_date = (
                                max(last_day, event_day).isoformat()
                                if last_day
                                else event_day.isoformat()
                            )
                            longest_streak = max(longest_streak, current_streak)

                        self._conn.execute(
                            "INSERT INTO learning_progress "
                            "(id, total_xp, current_streak, longest_streak, last_learning_date, updated_at) "
                            "VALUES (1, ?, ?, ?, ?, ?) "
                            "ON CONFLICT(id) DO UPDATE SET "
                            "total_xp = excluded.total_xp, "
                            "current_streak = excluded.current_streak, "
                            "longest_streak = excluded.longest_streak, "
                            "last_learning_date = excluded.last_learning_date, "
                            "updated_at = excluded.updated_at",
                            (
                                total_xp,
                                current_streak,
                                longest_streak,
                                last_learning_date,
                                timestamp,
                            ),
                        )
                    if cancelled is not None and cancelled():
                        raise InterruptedError(
                            "learning event persistence was cancelled"
                        )
                    if owns_transaction:
                        self._conn.execute("COMMIT")
                except Exception:
                    if owns_transaction and self._conn.in_transaction:
                        self._conn.execute("ROLLBACK")
                    raise
            finally:
                if previous_busy_timeout is not None:
                    self._conn.execute(
                        f"PRAGMA busy_timeout = {previous_busy_timeout}"
                    )

        progress = self.get_learning_progress(as_of=event_day)
        return {
            "inserted": inserted,
            "awarded_xp": awarded_xp if inserted else 0,
            "progress": progress,
        }

    def list_learning_events(self, limit: int = 50) -> list[dict]:
        safe_limit = max(1, min(500, int(limit or 50)))
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM learning_event ORDER BY occurred_at DESC, id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_daily_quest_progress(self, day: str | date | None = None) -> dict:
        quest_day = day.isoformat() if isinstance(day, date) else str(day or date.today().isoformat())[:10]
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS completed FROM learning_event "
                "WHERE meaningful = 1 AND substr(occurred_at, 1, 10) = ?",
                (quest_day,),
            ).fetchone()
        completed = int(row["completed"] if row else 0)
        progress = self.get_learning_progress(as_of=quest_day)
        return {
            "day": quest_day,
            "completed": completed,
            "target": 1,
            "done": completed >= 1,
            "current_streak": int(progress.get("current_streak") or 0),
        }

    def upsert_learning_node_state(
        self,
        *,
        project_id: int,
        lesson_id: str,
        part: int,
        state: str,
        support_level: int = 0,
        checkpoint_index: int = 0,
        micro_goal: str = "",
        review_due_at: str | None = None,
    ) -> None:
        lesson = (lesson_id or "").split("#", 1)[0].strip()
        if not lesson:
            raise ValueError("lesson_id is required")
        with self._lock:
            self._conn.execute(
                "INSERT INTO learning_node_state "
                "(project_id, lesson_id, part, state, support_level, checkpoint_index, "
                "micro_goal, review_due_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, lesson_id) DO UPDATE SET "
                "part=excluded.part, state=excluded.state, support_level=excluded.support_level, "
                "checkpoint_index=excluded.checkpoint_index, micro_goal=excluded.micro_goal, "
                "review_due_at=excluded.review_due_at, updated_at=excluded.updated_at",
                (
                    int(project_id), lesson, max(1, int(part)), state,
                    max(0, int(support_level)), max(0, int(checkpoint_index)),
                    (micro_goal or "").strip(), review_due_at, _now(),
                ),
            )

    def get_learning_node_state(self, project_id: int, lesson_id: str) -> dict | None:
        lesson = (lesson_id or "").split("#", 1)[0].strip()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM learning_node_state WHERE project_id = ? AND lesson_id = ?",
                (int(project_id), lesson),
            ).fetchone()
            return dict(row) if row else None

    def list_learning_node_states(self, project_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM learning_node_state WHERE project_id = ? "
                "ORDER BY part, lesson_id",
                (int(project_id),),
            ).fetchall()
            return [dict(row) for row in rows]

    def upsert_learning_quest_run(
        self,
        *,
        project_id: int,
        lesson_id: str,
        beat: str,
        checkpoint_index: int = 0,
        correct_chain: int = 0,
        best_chain: int = 0,
        mistakes: int = 0,
    ) -> dict:
        lesson = (lesson_id or "").split("#", 1)[0].strip()
        if not lesson:
            raise ValueError("lesson_id is required")
        chain = max(0, int(correct_chain))
        best = max(chain, int(best_chain))
        with self._lock:
            self._conn.execute(
                "INSERT INTO learning_quest_run "
                "(project_id, lesson_id, beat, checkpoint_index, correct_chain, "
                "best_chain, mistakes, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, lesson_id) DO UPDATE SET "
                "beat=excluded.beat, checkpoint_index=excluded.checkpoint_index, "
                "correct_chain=excluded.correct_chain, "
                "best_chain=MAX(learning_quest_run.best_chain, excluded.best_chain), "
                "mistakes=excluded.mistakes, updated_at=excluded.updated_at",
                (
                    int(project_id), lesson, (beat or "story_intro").strip(),
                    max(0, int(checkpoint_index)), chain, best,
                    max(0, int(mistakes)), _now(),
                ),
            )
        return self.get_learning_quest_run(project_id, lesson) or {}

    def get_learning_quest_run(self, project_id: int, lesson_id: str) -> dict | None:
        lesson = (lesson_id or "").split("#", 1)[0].strip()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM learning_quest_run WHERE project_id = ? AND lesson_id = ?",
                (int(project_id), lesson),
            ).fetchone()
            return dict(row) if row else None

    def list_learning_quest_runs(self, project_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM learning_quest_run WHERE project_id = ? "
                "ORDER BY lesson_id",
                (int(project_id),),
            ).fetchall()
            return [dict(row) for row in rows]

    def upsert_grade_result_receipt(
        self,
        *,
        project_id: int,
        lesson_key: str,
        exercise_sha256: str,
        answer_sha256: str,
        grade: str,
        feedback: str,
        model_route: str = "",
    ) -> dict:
        lesson_key = str(lesson_key or "").strip()
        exercise_sha256 = str(exercise_sha256 or "").strip()
        answer_sha256 = str(answer_sha256 or "").strip()
        grade = str(grade or "").strip().lower()
        if not lesson_key or not exercise_sha256 or not answer_sha256:
            raise ValueError("grade receipt identity is incomplete")
        if grade not in {"correct", "partial", "wrong"}:
            raise ValueError(f"unsupported grade receipt: {grade}")
        with self._lock:
            self._conn.execute(
                "INSERT INTO grade_result_receipt "
                "(project_id, lesson_key, exercise_sha256, answer_sha256, grade, "
                "feedback, model_route, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(project_id, lesson_key) DO UPDATE SET "
                "exercise_sha256=excluded.exercise_sha256, "
                "answer_sha256=excluded.answer_sha256, grade=excluded.grade, "
                "feedback=excluded.feedback, model_route=excluded.model_route, "
                "created_at=excluded.created_at",
                (
                    int(project_id),
                    lesson_key,
                    exercise_sha256,
                    answer_sha256,
                    grade,
                    str(feedback or ""),
                    str(model_route or ""),
                    _now_precise(),
                ),
            )
        return self.get_grade_result_receipt(project_id, lesson_key) or {}

    def get_grade_result_receipt(
        self,
        project_id: int,
        lesson_key: str,
    ) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM grade_result_receipt "
                "WHERE project_id = ? AND lesson_key = ?",
                (int(project_id), str(lesson_key or "").strip()),
            ).fetchone()
            return dict(row) if row else None

    def list_grade_result_receipts(self, project_id: int) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM grade_result_receipt WHERE project_id = ? "
                "ORDER BY created_at, lesson_key",
                (int(project_id),),
            ).fetchall()
            return [dict(row) for row in rows]

    def delete_grade_result_receipt(
        self,
        project_id: int,
        lesson_key: str,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM grade_result_receipt "
                "WHERE project_id = ? AND lesson_key = ?",
                (int(project_id), str(lesson_key or "").strip()),
            )

    def clear_learning_route_state(self, project_id: int) -> None:
        """Clear curriculum-local state without erasing durable learning history."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "DELETE FROM grade_result_receipt WHERE project_id = ?",
                    (int(project_id),),
                )
                self._conn.execute(
                    "DELETE FROM learning_quest_run WHERE project_id = ?",
                    (int(project_id),),
                )
                self._conn.execute(
                    "DELETE FROM learning_node_state WHERE project_id = ?",
                    (int(project_id),),
                )
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

    def prune_learning_route_state(
        self,
        project_id: int,
        active_lesson_ids: set[str] | list[str] | tuple[str, ...],
    ) -> dict[str, int]:
        """Remove route-local rows that no longer belong to the active course."""
        lesson_ids = sorted({
            str(lesson_id or "").split("#", 1)[0].strip()
            for lesson_id in active_lesson_ids
            if str(lesson_id or "").strip()
        })
        if not lesson_ids:
            return {"node_states": 0, "quest_runs": 0}
        placeholders = ", ".join("?" for _ in lesson_ids)
        params = (int(project_id), *lesson_ids)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                node_cursor = self._conn.execute(
                    "DELETE FROM learning_node_state "
                    f"WHERE project_id = ? AND lesson_id NOT IN ({placeholders})",
                    params,
                )
                run_cursor = self._conn.execute(
                    "DELETE FROM learning_quest_run "
                    f"WHERE project_id = ? AND lesson_id NOT IN ({placeholders})",
                    params,
                )
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return {
            "node_states": max(0, int(node_cursor.rowcount or 0)),
            "quest_runs": max(0, int(run_cursor.rowcount or 0)),
        }

    def reconcile_learning_route_state(
        self,
        project_id: int,
        lesson_id_map: dict[str, str],
    ) -> dict[str, int]:
        """Keep route state and reward identity across a semantic route refresh."""
        mapping = {
            str(old).strip(): str(new).strip()
            for old, new in lesson_id_map.items()
            if str(old).strip() and str(new).strip()
        }
        mapped_lesson_ids = set(mapping.values())
        with self._lock:
            node_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT * FROM learning_node_state WHERE project_id = ?",
                    (int(project_id),),
                ).fetchall()
            ]
            run_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT * FROM learning_quest_run WHERE project_id = ?",
                    (int(project_id),),
                ).fetchall()
            ]
            event_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT id, evidence_key, lesson_id FROM learning_event "
                    "WHERE project_id = ? AND lesson_id IS NOT NULL",
                    (int(project_id),),
                ).fetchall()
            ]
            mastery_rows = [
                dict(row)
                for row in self._conn.execute(
                    "SELECT evidence_key, lesson_id FROM mastery_evidence "
                    "WHERE project_id = ?",
                    (int(project_id),),
                ).fetchall()
            ]
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "DELETE FROM learning_node_state WHERE project_id = ?",
                    (int(project_id),),
                )
                self._conn.execute(
                    "DELETE FROM learning_quest_run WHERE project_id = ?",
                    (int(project_id),),
                )
                kept_nodes = 0
                for row in node_rows:
                    current_lesson_id = str(row["lesson_id"])
                    lesson_id = mapping.get(current_lesson_id)
                    if (
                        lesson_id is None
                        and current_lesson_id in mapped_lesson_ids
                    ):
                        lesson_id = current_lesson_id
                    if not lesson_id:
                        continue
                    self._conn.execute(
                        "INSERT OR REPLACE INTO learning_node_state "
                        "(project_id, lesson_id, part, state, support_level, "
                        "checkpoint_index, micro_goal, review_due_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            int(project_id), lesson_id, int(row["part"]),
                            row["state"], int(row["support_level"]),
                            int(row["checkpoint_index"]), row["micro_goal"],
                            row["review_due_at"], row["updated_at"],
                        ),
                    )
                    kept_nodes += 1
                kept_runs = 0
                for row in run_rows:
                    current_lesson_id = str(row["lesson_id"])
                    lesson_id = mapping.get(current_lesson_id)
                    if (
                        lesson_id is None
                        and current_lesson_id in mapped_lesson_ids
                    ):
                        lesson_id = current_lesson_id
                    if not lesson_id:
                        continue
                    self._conn.execute(
                        "INSERT OR REPLACE INTO learning_quest_run "
                        "(project_id, lesson_id, beat, checkpoint_index, "
                        "correct_chain, best_chain, mistakes, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            int(project_id), lesson_id, row["beat"],
                            int(row["checkpoint_index"]), int(row["correct_chain"]),
                            int(row["best_chain"]), int(row["mistakes"]),
                            row["updated_at"],
                        ),
                    )
                    kept_runs += 1
                migrated_events = 0
                for row in event_rows:
                    old_lesson_id = str(row["lesson_id"] or "")
                    old_base, marker, suffix = old_lesson_id.partition("#")
                    new_base = mapping.get(old_base)
                    if not new_base or new_base == old_base:
                        continue
                    new_lesson_id = (
                        f"{new_base}{marker}{suffix}" if marker else new_base
                    )
                    old_prefix = (
                        f"project:{int(project_id)}:lesson:{old_lesson_id}:"
                    )
                    new_prefix = (
                        f"project:{int(project_id)}:lesson:{new_lesson_id}:"
                    )
                    old_evidence_key = str(row["evidence_key"] or "")
                    new_evidence_key = (
                        new_prefix + old_evidence_key[len(old_prefix):]
                        if old_evidence_key.startswith(old_prefix)
                        else old_evidence_key
                    )
                    cursor = self._conn.execute(
                        "UPDATE OR IGNORE learning_event "
                        "SET lesson_id = ?, evidence_key = ? WHERE id = ?",
                        (new_lesson_id, new_evidence_key, int(row["id"])),
                    )
                    migrated_events += max(0, int(cursor.rowcount or 0))
                migrated_mastery = 0
                for row in mastery_rows:
                    old_lesson_id = str(row["lesson_id"] or "")
                    old_base, marker, suffix = old_lesson_id.partition("#")
                    new_base = mapping.get(old_base)
                    if not new_base or new_base == old_base:
                        continue
                    new_lesson_id = (
                        f"{new_base}{marker}{suffix}" if marker else new_base
                    )
                    old_prefix = (
                        f"project:{int(project_id)}:lesson:{old_lesson_id}:"
                    )
                    new_prefix = (
                        f"project:{int(project_id)}:lesson:{new_lesson_id}:"
                    )
                    old_evidence_key = str(row["evidence_key"] or "")
                    new_evidence_key = (
                        new_prefix + old_evidence_key[len(old_prefix):]
                        if old_evidence_key.startswith(old_prefix)
                        else old_evidence_key
                    )
                    existing = self._conn.execute(
                        "SELECT 1 FROM mastery_evidence WHERE evidence_key = ?",
                        (new_evidence_key,),
                    ).fetchone()
                    if existing is not None:
                        self._conn.execute(
                            "DELETE FROM mastery_evidence WHERE evidence_key = ?",
                            (old_evidence_key,),
                        )
                    else:
                        self._conn.execute(
                            "UPDATE mastery_evidence "
                            "SET lesson_id = ?, evidence_key = ? "
                            "WHERE evidence_key = ?",
                            (
                                new_lesson_id,
                                new_evidence_key,
                                old_evidence_key,
                            ),
                        )
                    migrated_mastery += 1
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return {
            "node_states": kept_nodes,
            "quest_runs": kept_runs,
            "learning_events": migrated_events,
            "mastery_evidence": migrated_mastery,
        }

    # ---------- exercise_attempt (v0.2) ----------
    def add_exercise_attempt(
        self,
        session_id: int | None,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
        project_id: int | None = None,
        lesson_id: str | None = None,
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO exercise_attempt "
                "(session_id, project_id, lesson_id, code, stdout, stderr, exit_code, elapsed_ms, ts) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id,
                    project_id,
                    lesson_id,
                    code,
                    stdout,
                    stderr,
                    exit_code,
                    elapsed_ms,
                    _now_precise(),
                ),
            )
            return int(cur.lastrowid)

    def record_exercise_attempt(
        self,
        session_id: int | None,
        code: str,
        stdout: str,
        stderr: str,
        exit_code: int,
        elapsed_ms: int,
        *,
        project_id: int,
        lesson_id: str | None = None,
        file_path: str | None = None,
        line: int | None = None,
    ) -> tuple[int, int]:
        """Atomically create the owning session and persist one runtime receipt."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                owned_session_id = session_id
                if owned_session_id is None:
                    session_cursor = self._conn.execute(
                        "INSERT INTO session "
                        "(project_id, file_path, line, started_at) "
                        "VALUES (?, ?, ?, ?)",
                        (int(project_id), file_path, line, _now()),
                    )
                    owned_session_id = int(session_cursor.lastrowid)
                else:
                    owner_row = self._conn.execute(
                        "SELECT project_id FROM session WHERE id = ?",
                        (int(owned_session_id),),
                    ).fetchone()
                    if (
                        owner_row is None
                        or int(owner_row["project_id"]) != int(project_id)
                    ):
                        raise sqlite3.IntegrityError(
                            "exercise attempt session does not belong to project"
                        )
                attempt_cursor = self._conn.execute(
                    "INSERT INTO exercise_attempt "
                    "(session_id, project_id, lesson_id, code, stdout, stderr, "
                    "exit_code, elapsed_ms, ts) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        int(owned_session_id),
                        int(project_id),
                        lesson_id,
                        code,
                        stdout,
                        stderr,
                        exit_code,
                        elapsed_ms,
                        _now_precise(),
                    ),
                )
                attempt_id = int(attempt_cursor.lastrowid)
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return int(owned_session_id), attempt_id

    def list_exercise_attempts_for_project(
        self,
        project_id: int,
        *,
        limit: int = 100,
    ) -> list[dict]:
        """Return runtime receipts that are durably owned by one project."""
        safe_limit = max(1, min(500, int(limit or 100)))
        with self._lock:
            rows = self._conn.execute(
                "SELECT ea.id, ea.session_id, "
                "COALESCE(ea.project_id, s.project_id) AS project_id, "
                "ea.lesson_id, ea.code, ea.stdout, ea.stderr, ea.exit_code, "
                "ea.elapsed_ms, ea.ts, s.file_path, s.line "
                "FROM exercise_attempt ea "
                "LEFT JOIN session s ON s.id = ea.session_id "
                "WHERE (ea.project_id = ? "
                "OR (ea.project_id IS NULL AND s.project_id = ?)) "
                "ORDER BY ea.ts DESC, ea.id DESC LIMIT ?",
                (int(project_id), int(project_id), safe_limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def latest_exercise_attempt(
        self,
        project_id: int,
        lesson_id: str,
        code: str,
        *,
        not_before: str,
    ) -> dict | None:
        """Return the newest exact runtime receipt for one started checkpoint run."""
        with self._lock:
            row = self._conn.execute(
                "SELECT ea.id, ea.session_id, "
                "COALESCE(ea.project_id, s.project_id) AS project_id, "
                "ea.lesson_id, ea.code, ea.stdout, ea.stderr, ea.exit_code, "
                "ea.elapsed_ms, ea.ts, s.file_path, s.line "
                "FROM exercise_attempt ea "
                "LEFT JOIN session s ON s.id = ea.session_id "
                "WHERE COALESCE(ea.project_id, s.project_id) = ? "
                "AND ea.lesson_id = ? AND ea.code = ? AND ea.ts >= ? "
                "ORDER BY ea.ts DESC, ea.id DESC LIMIT 1",
                (
                    int(project_id),
                    str(lesson_id),
                    str(code),
                    str(not_before),
                ),
            ).fetchone()
            return dict(row) if row is not None else None

    def close(self) -> None:
        self._stop_recovery_snapshot_loop()
        with self._lock:
            if self._closed:
                return
            if self._recovery_snapshot_enabled:
                try:
                    deadline = (
                        monotonic()
                        + _FINAL_RECOVERY_SNAPSHOT_BUDGET_SECONDS
                    )
                    self.create_recovery_snapshot_if_changed(
                        stop_requested=lambda: monotonic() >= deadline,
                    )
                except _RecoverySnapshotCancelled:
                    logger.info(
                        "final database recovery snapshot exceeded the shutdown "
                        "budget; the committed primary database remains intact"
                    )
                except (OSError, sqlite3.Error):
                    logger.exception(
                        "final database recovery snapshot could not be updated"
                    )
            self._closed = True
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

from __future__ import annotations

import sqlite3

import pytest

from debrief.data.db import DB


def test_replace_project_agent_history_is_atomic_across_sources(tmp_path) -> None:
    db_path = tmp_path / "debrief.db"
    db = DB(db_path)
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    db.replace_agent_history(project_id, "claude_code", [{
        "session_uuid": "old",
        "role": "user",
        "content": "old.py",
        "mentioned_files": ["old"],
    }])

    count = db.replace_project_agent_history(project_id, {
        "codex": [{
            "session_uuid": "cx-1",
            "ts": "2026-07-10T10:00:00",
            "role": "assistant",
            "content": "检查 route.py",
            "mentioned_files": ["route"],
        }],
        "hermes": [{
            "session_uuid": "hm-1",
            "ts": "2026-07-10T10:01:00",
            "role": "user",
            "content": "复盘 main.py",
            "mentioned_files": ["main"],
        }],
    })

    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT source, session_uuid FROM agent_history WHERE project_id = ? ORDER BY source",
            (project_id,),
        ).fetchall()
    assert count == 2
    assert rows == [("codex", "cx-1"), ("hermes", "hm-1")]
    route_history = db.find_agent_history_for_file(project_id, "route")
    assert route_history[0]["source"] == "codex"


def test_import_project_snapshot_publishes_project_concepts_and_history_together(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    project = tmp_path / "project"

    project_id, added, history_items = db.import_project_snapshot(
        str(project),
        "project",
        [{"name": "asyncio", "file": "main.py", "line": 3, "kind": "import"}],
        {
            "codex": [{
                "session_uuid": "cx-1",
                "role": "assistant",
                "content": "检查 main.py",
                "mentioned_files": ["main"],
            }],
        },
    )

    assert db.get_project_by_path(str(project))["id"] == project_id
    assert added == 1
    assert history_items == 1
    assert db.list_concepts(project_id)[0]["name"] == "asyncio"
    assert db.find_agent_history_for_file(project_id, "main")[0]["source"] == "codex"


def test_identical_project_move_reuses_project_id_and_learning_state(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    previous = tmp_path / "project"
    previous.mkdir()
    identity = "a" * 64
    first = db.import_project_snapshot_with_identity(
        str(previous),
        previous.name,
        [{"name": "route", "file": "main.py", "line": 1, "kind": "function_def"}],
        {},
        identity_sha256=identity,
        identity_file_count=1,
        identity_byte_count=12,
    )
    db.upsert_practice_draft(first.project_id, "Python", "print('kept')\n")

    current = tmp_path / "renamed-project"
    previous.rename(current)
    restored = db.import_project_snapshot_with_identity(
        str(current),
        current.name,
        [{"name": "route", "file": "main.py", "line": 1, "kind": "function_def"}],
        {},
        identity_sha256=identity,
        identity_file_count=1,
        identity_byte_count=12,
    )

    assert restored.project_id == first.project_id
    assert restored.relocated_from == str(previous)
    assert db.get_project_by_path(str(previous)) is None
    assert db.get_project_by_path(str(current))["id"] == first.project_id
    assert db.get_practice_draft(first.project_id, "Python")["code"] == "print('kept')\n"


def test_identical_project_copy_does_not_merge_while_original_exists(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    original = tmp_path / "original"
    copied = tmp_path / "copied"
    original.mkdir()
    copied.mkdir()
    identity = "b" * 64
    first = db.import_project_snapshot_with_identity(
        str(original),
        original.name,
        [],
        {},
        identity_sha256=identity,
        identity_file_count=1,
        identity_byte_count=12,
    )
    second = db.import_project_snapshot_with_identity(
        str(copied),
        copied.name,
        [],
        {},
        identity_sha256=identity,
        identity_file_count=1,
        identity_byte_count=12,
    )

    assert second.project_id != first.project_id
    assert second.relocated_from == ""
    assert len(db.list_projects()) == 2


def test_import_project_snapshot_rolls_back_a_new_partial_index(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    project = tmp_path / "cancelled-project"

    with pytest.raises(KeyError):
        db.import_project_snapshot(
            str(project),
            "cancelled-project",
            [
                {"name": "valid", "file": "main.py", "line": 1, "kind": "symbol"},
                {"file": "broken.py", "line": 2, "kind": "symbol"},
            ],
            {},
        )

    assert db.get_project_by_path(str(project)) is None
    with sqlite3.connect(db.path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM concept").fetchone()[0] == 0


def test_import_project_snapshot_removes_stale_concepts_and_keeps_status(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    project = tmp_path / "project"
    project_id, _, _ = db.import_project_snapshot(
        str(project),
        "project",
        [
            {"name": "keep", "file": "src/app.ts", "line": 2, "kind": "function_def"},
            {"name": "vendor", "file": ".codex-temp/vendor.py", "line": 1, "kind": "class_def"},
        ],
        {},
    )
    keep = next(item for item in db.list_concepts(project_id) if item["name"] == "keep")
    db.update_concept_status(keep["id"], "mastered")

    _, added, _ = db.import_project_snapshot(
        str(project),
        "project",
        [
            {"name": "keep", "file": "src/app.ts", "line": 2, "kind": "function_def"},
            {"name": "fresh", "file": "src/worker.ts", "line": 5, "kind": "class_def"},
        ],
        {},
    )

    concepts = {item["name"]: item for item in db.list_concepts(project_id)}
    assert added == 1
    assert set(concepts) == {"keep", "fresh"}
    assert concepts["keep"]["status"] == "mastered"


def test_import_project_snapshot_keeps_status_when_representative_evidence_moves(tmp_path) -> None:
    db = DB(tmp_path / "debrief.db")
    path = str(tmp_path / "project")
    project_id, _, _ = db.import_project_snapshot(
        path,
        "project",
        [{"name": "route", "file": "src/v1.ts", "line": 2, "kind": "function_def"}],
        {},
    )
    original = db.list_concepts(project_id)[0]
    db.update_concept_status(original["id"], "mastered")

    db.import_project_snapshot(
        path,
        "project",
        [{"name": "route", "file": "src/v2.ts", "line": 7, "kind": "function_def"}],
        {},
    )

    updated = db.list_concepts(project_id)
    assert len(updated) == 1
    assert updated[0]["file_path"] == "src/v2.ts"
    assert updated[0]["status"] == "mastered"

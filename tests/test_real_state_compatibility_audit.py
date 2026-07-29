from __future__ import annotations

import importlib.util
import os
import plistlib
import sqlite3
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_real_state_compatibility.py"
SPEC = importlib.util.spec_from_file_location("real_state_audit", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_database_snapshot_is_stable_and_does_not_modify_database(tmp_path: Path) -> None:
    database = tmp_path / "debrief.db"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE project (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    connection.execute("INSERT INTO project(name) VALUES ('sample')")
    connection.commit()
    connection.close()
    before_mtime = database.stat().st_mtime_ns

    first = MODULE.database_snapshot(database)
    second = MODULE.database_snapshot(database)

    assert first == second
    assert first["integrity_check"] == "ok"
    assert first["foreign_key_violations"] == 0
    assert first["table_counts"] == {"project": 1}
    assert first["table_fingerprints"]["project"]["columns"] == ["id", "name"]
    assert database.stat().st_mtime_ns == before_mtime


def test_database_snapshot_reads_an_immutable_database_without_sidecars(
    tmp_path: Path,
) -> None:
    database = tmp_path / "debrief.db"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE project (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()
    database.chmod(0o400)
    tmp_path.chmod(0o500)
    try:
        snapshot = MODULE.database_snapshot(database)
    finally:
        tmp_path.chmod(0o700)
        database.chmod(0o600)

    assert snapshot["integrity_check"] == "ok"
    assert not database.with_name("debrief.db-shm").exists()
    assert not database.with_name("debrief.db-wal").exists()


def test_database_snapshot_uses_writable_mode_only_for_isolated_copy(
    monkeypatch,
    tmp_path: Path,
) -> None:
    database = tmp_path / "debrief.db"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE project (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()
    original_connect = MODULE.sqlite3.connect
    uris: list[str] = []

    def recording_connect(database_uri, *args, **kwargs):
        uris.append(str(database_uri))
        return original_connect(database_uri, *args, **kwargs)

    monkeypatch.setattr(MODULE.sqlite3, "connect", recording_connect)

    snapshot = MODULE.database_snapshot(database, immutable=False)

    assert snapshot["integrity_check"] == "ok"
    assert uris and "?mode=rw" in uris[0]


def test_curriculum_cache_snapshot_tracks_only_curriculum_cache_files(
    tmp_path: Path,
) -> None:
    curriculum = tmp_path / "curriculum"
    outdated = curriculum / "outdated"
    outdated.mkdir(parents=True)
    current = curriculum / "curriculum_9.json"
    current.write_text('{"course": "current"}\n', encoding="utf-8")
    archived = outdated / "curriculum_9.json.bak.20260726-source-changed"
    archived.write_text('{"course": "old"}\n', encoding="utf-8")
    (curriculum / "dump_skeleton_model.txt").write_text(
        "provider output",
        encoding="utf-8",
    )
    (tmp_path / "config.json").write_text("unrelated", encoding="utf-8")

    snapshot = MODULE.curriculum_cache_snapshot(tmp_path)

    assert sorted(snapshot) == [
        "curriculum_9.json",
        "outdated/curriculum_9.json.bak.20260726-source-changed",
    ]
    assert snapshot["curriculum_9.json"]["bytes"] == current.stat().st_size
    assert len(snapshot["curriculum_9.json"]["sha256"]) == 64


def test_curriculum_cache_snapshot_detects_content_and_path_changes(
    tmp_path: Path,
) -> None:
    curriculum = tmp_path / "curriculum"
    curriculum.mkdir()
    cache = curriculum / "curriculum_1.json"
    cache.write_text("before", encoding="utf-8")
    before = MODULE.curriculum_cache_snapshot(tmp_path)

    cache.write_text("after", encoding="utf-8")
    changed = MODULE.curriculum_cache_snapshot(tmp_path)
    cache.rename(curriculum / "curriculum_2.json")
    renamed = MODULE.curriculum_cache_snapshot(tmp_path)

    assert changed != before
    assert renamed != changed
    assert sorted(renamed) == ["curriculum_2.json"]


def test_curriculum_cache_snapshot_handles_missing_directory(tmp_path: Path) -> None:
    assert MODULE.curriculum_cache_snapshot(tmp_path) == {}


def test_sanitized_environment_removes_provider_credentials() -> None:
    environment, removed = MODULE.sanitized_environment({
        "PATH": "/usr/bin",
        "API_KEY": "secret",
        "OPENAI_API_KEY": "secret",
        "CUSTOM_ACCESS_TOKEN": "secret",
        "SESSION_AUTH_TOKEN": "secret",
        "ORDINARY_SETTING": "kept",
    })

    assert removed == 4
    assert environment == {"PATH": "/usr/bin", "ORDINARY_SETTING": "kept"}


def test_expected_empty_table_migration_preserves_user_data() -> None:
    before = {
        "table_counts": {"project": 2},
        "table_fingerprints": {
            "project": {"columns": ["id"], "rows_sha256": "same"},
        },
    }
    after = {
        "table_counts": {"project": 2, "mastery_evidence": 0},
        "table_fingerprints": {
            "project": {"columns": ["id"], "rows_sha256": "same"},
            "mastery_evidence": {
                "columns": ["evidence_key"],
                "rows_sha256": "empty",
            },
        },
    }

    assessment = MODULE.assess_database_change(
        before,
        after,
        allowed_new_empty_tables={"mastery_evidence"},
    )

    assert assessment["data_unchanged"]
    assert assessment["expected_empty_tables_added"] == ["mastery_evidence"]
    assert assessment["changed_tables"] == []


def test_expected_nullable_columns_preserve_existing_rows() -> None:
    before = {
        "table_counts": {"exercise_attempt": 2},
        "table_fingerprints": {
            "exercise_attempt": {
                "columns": ["id", "code"],
                "rows_sha256": "old-rows",
            },
        },
    }
    after = {
        "table_counts": {"exercise_attempt": 2},
        "table_fingerprints": {
            "exercise_attempt": {
                "columns": ["id", "code", "project_id", "lesson_id"],
                "column_non_null_counts": {
                    "id": 2,
                    "code": 2,
                    "project_id": 0,
                    "lesson_id": 0,
                },
                "prefix_rows_sha256": {"2": "old-rows"},
                "rows_sha256": "rows-with-null-columns",
            },
        },
    }

    assessment = MODULE.assess_database_change(
        before,
        after,
        allowed_added_nullable_columns={
            "exercise_attempt": {"project_id", "lesson_id"},
        },
    )

    assert assessment["data_unchanged"]
    assert assessment["changed_tables"] == []
    assert assessment["expected_nullable_columns_added"] == {
        "exercise_attempt": ["project_id", "lesson_id"],
    }


@pytest.mark.parametrize(
    ("prefix_hash", "project_non_null"),
    [
        ("changed-old-rows", 0),
        ("old-rows", 1),
    ],
)
def test_nullable_column_migration_rejects_changed_or_backfilled_rows(
    prefix_hash: str,
    project_non_null: int,
) -> None:
    before = {
        "table_counts": {"exercise_attempt": 2},
        "table_fingerprints": {
            "exercise_attempt": {
                "columns": ["id", "code"],
                "rows_sha256": "old-rows",
            },
        },
    }
    after = {
        "table_counts": {"exercise_attempt": 2},
        "table_fingerprints": {
            "exercise_attempt": {
                "columns": ["id", "code", "project_id", "lesson_id"],
                "column_non_null_counts": {
                    "project_id": project_non_null,
                    "lesson_id": 0,
                },
                "prefix_rows_sha256": {"2": prefix_hash},
                "rows_sha256": "rows-after-migration",
            },
        },
    }

    assessment = MODULE.assess_database_change(
        before,
        after,
        allowed_added_nullable_columns={
            "exercise_attempt": {"project_id", "lesson_id"},
        },
    )

    assert not assessment["data_unchanged"]
    assert assessment["changed_tables"] == ["exercise_attempt"]


@pytest.mark.parametrize(
    ("after_counts", "after_fingerprint", "failure_key"),
    [
        ({"project": 2}, "changed", "changed_tables"),
        (
            {"project": 2, "mastery_evidence": 1},
            "same",
            "populated_added_tables",
        ),
    ],
)
def test_database_change_assessment_rejects_user_data_changes(
    after_counts: dict[str, int],
    after_fingerprint: str,
    failure_key: str,
) -> None:
    before = {
        "table_counts": {"project": 2},
        "table_fingerprints": {
            "project": {"columns": ["id"], "rows_sha256": "same"},
        },
    }
    after_fingerprints = {
        "project": {"columns": ["id"], "rows_sha256": after_fingerprint},
    }
    if "mastery_evidence" in after_counts:
        after_fingerprints["mastery_evidence"] = {
            "columns": ["evidence_key"],
            "rows_sha256": "populated",
        }

    assessment = MODULE.assess_database_change(
        before,
        {
            "table_counts": after_counts,
            "table_fingerprints": after_fingerprints,
        },
        allowed_new_empty_tables={"mastery_evidence"},
    )

    assert not assessment["data_unchanged"]
    assert assessment[failure_key]


def test_output_directory_must_not_be_inside_source_state(tmp_path: Path) -> None:
    source = tmp_path / "state"
    source.mkdir()

    with pytest.raises(ValueError, match="outside"):
        MODULE.ensure_disjoint(source, source / "audit")
    MODULE.ensure_disjoint(source, tmp_path / "audit")


def test_external_symlink_is_rejected(tmp_path: Path) -> None:
    copied = tmp_path / "copied"
    copied.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (copied / "escape").symlink_to(outside, target_is_directory=True)

    assert MODULE.external_symlinks(copied) == ["escape"]


def test_bundle_details_reads_build_and_version(tmp_path: Path) -> None:
    app = tmp_path / "debrief.app"
    executable = app / "Contents" / "MacOS" / "debrief"
    executable.parent.mkdir(parents=True)
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    with (app / "Contents" / "Info.plist").open("wb") as stream:
        plistlib.dump({
            "CFBundleExecutable": "debrief",
            "CFBundleVersion": "1000",
            "CFBundleShortVersionString": "0.1.0",
        }, stream)

    resolved, build, version = MODULE.bundle_details(app)

    assert resolved == executable.resolve()
    assert build == "1000"
    assert version == "0.1.0"


def test_script_requires_explicit_paths_and_expected_build() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert 'parser.add_argument("--source-data-dir", type=Path, required=True)' in source
    assert 'parser.add_argument("--app", type=Path, required=True)' in source
    assert 'parser.add_argument("--output-dir", type=Path, required=True)' in source
    assert 'parser.add_argument("--expected-build", required=True)' in source
    assert "(version 1)(allow default)(deny network*)" in source
    assert '"&immutable=1" if immutable else ""' in source
    assert '"DEBRIEF_USE_KEYCHAIN": "0"' in source
    assert os.path.expanduser("~") not in source


def test_kill_process_group_stops_audit_children() -> None:
    process = subprocess.Popen(
        ["/bin/sh", "-c", "sleep 30 & wait"],
        start_new_session=True,
    )
    try:
        MODULE._kill_process_group(process)
        process.wait(timeout=2)
    finally:
        if process.poll() is None:
            process.kill()

    assert process.returncode is not None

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


def test_existing_database_path_prefers_canonical_and_supports_legacy(tmp_path) -> None:
    legacy = tmp_path / "temp" / "debrief.db"
    legacy.parent.mkdir()
    legacy.write_bytes(b"legacy")

    assert MODULE.existing_database_path(tmp_path) == legacy

    canonical = tmp_path / "debrief.db"
    canonical.write_bytes(b"canonical")
    assert MODULE.existing_database_path(tmp_path) == canonical


def test_logical_database_state_ignores_only_storage_size() -> None:
    first = {
        "database_bytes": 4096,
        "logical_dump_sha256": "same",
        "table_counts": {"project": 1},
    }
    second = {**first, "database_bytes": 8192}

    assert MODULE.logical_database_state(first) == MODULE.logical_database_state(second)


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

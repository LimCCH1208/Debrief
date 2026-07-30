#!/usr/bin/env python3
"""Audit an installed macOS App against an isolated copy of user state."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote


_FATAL_LOG_PATTERN = re.compile(
    r"ERROR|CRITICAL|Traceback|Segmentation fault|\babort(?:ed)?\b",
    re.IGNORECASE,
)
_DISCOVERY_PATTERN = re.compile(
    r"agent 扫描:\s*(\d+) 家 / (\d+) 个项目"
)
_DISCOVERY_TIME_PATTERN = re.compile(
    r"agent 后台准备完成: discovery=([0-9.]+)s"
)
_ALLOWED_NEW_EMPTY_TABLES = {
    "concept_review_schedule",
    "grade_result_receipt",
    "mastery_evidence",
    "practice_draft",
}
_ALLOWED_ADDED_NULLABLE_COLUMNS = {
    "exercise_attempt": {"project_id", "lesson_id"},
}


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def database_snapshot(path: Path, *, immutable: bool = True) -> dict[str, Any]:
    """Return a read-only logical fingerprint without exposing row contents."""
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise ValueError(f"database does not exist: {resolved}")
    mode = "ro" if immutable else "rw"
    immutable_query = "&immutable=1" if immutable else ""
    uri = f"file:{quote(str(resolved), safe='/')}?mode={mode}{immutable_query}"
    connection = sqlite3.connect(uri, uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        tables = [
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name <> 'sqlite_sequence' ORDER BY name"
            )
        ]
        counts = {
            table: int(
                connection.execute(
                    f'SELECT COUNT(*) FROM "{table.replace(chr(34), chr(34) * 2)}"'
                ).fetchone()[0]
            )
            for table in tables
        }
        fingerprints: dict[str, dict[str, Any]] = {}
        for table in tables:
            escaped = table.replace(chr(34), chr(34) * 2)
            columns = [
                str(row[1])
                for row in connection.execute(f'PRAGMA table_info("{escaped}")')
            ]
            row_hashes: list[bytes] = []
            prefix_hashes: dict[int, list[bytes]] = {
                count: [] for count in range(1, len(columns) + 1)
            }
            non_null_counts = {column: 0 for column in columns}
            for row in connection.execute(f'SELECT * FROM "{escaped}"'):
                values = [
                    {"blob_hex": bytes(value).hex()}
                    if isinstance(value, (bytes, bytearray, memoryview))
                    else value
                    for value in row
                ]
                for index, value in enumerate(row):
                    if value is not None:
                        non_null_counts[columns[index]] += 1
                encoded = json.dumps(
                    values,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                row_hashes.append(hashlib.sha256(encoded).digest())
                for count in prefix_hashes:
                    prefix_encoded = json.dumps(
                        values[:count],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                    prefix_hashes[count].append(
                        hashlib.sha256(prefix_encoded).digest()
                    )
            row_hashes.sort()
            content_hash = hashlib.sha256()
            for digest in row_hashes:
                content_hash.update(digest)
            prefix_rows_sha256: dict[str, str] = {}
            for count, digests in prefix_hashes.items():
                digests.sort()
                prefix_hash = hashlib.sha256()
                for digest in digests:
                    prefix_hash.update(digest)
                prefix_rows_sha256[str(count)] = prefix_hash.hexdigest()
            fingerprints[table] = {
                "columns": columns,
                "column_non_null_counts": non_null_counts,
                "prefix_rows_sha256": prefix_rows_sha256,
                "rows_sha256": content_hash.hexdigest(),
            }
        logical_dump = hashlib.sha256()
        for line in connection.iterdump():
            logical_dump.update(line.encode("utf-8"))
            logical_dump.update(b"\n")
        return {
            "database_bytes": resolved.stat().st_size,
            "foreign_key_violations": len(
                connection.execute("PRAGMA foreign_key_check").fetchall()
            ),
            "integrity_check": str(
                connection.execute("PRAGMA integrity_check").fetchone()[0]
            ),
            "logical_dump_sha256": logical_dump.hexdigest(),
            "table_counts": counts,
            "table_fingerprints": fingerprints,
        }
    finally:
        connection.close()


def curriculum_cache_snapshot(data_root: Path) -> dict[str, dict[str, Any]]:
    """Fingerprint curriculum cache files without recording their contents."""
    curriculum_root = data_root.expanduser().resolve() / "curriculum"
    if not curriculum_root.is_dir():
        return {}
    snapshot: dict[str, dict[str, Any]] = {}
    for path in sorted(curriculum_root.rglob("curriculum_*")):
        if path.is_symlink() or not path.is_file():
            continue
        digest = hashlib.sha256()
        byte_count = 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                byte_count += len(chunk)
        snapshot[path.relative_to(curriculum_root).as_posix()] = {
            "bytes": byte_count,
            "sha256": digest.hexdigest(),
        }
    return snapshot


def assess_database_change(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    *,
    allowed_new_empty_tables: set[str] | frozenset[str] = frozenset(),
    allowed_added_nullable_columns: Mapping[
        str, set[str] | frozenset[str]
    ] | None = None,
) -> dict[str, Any]:
    """Distinguish an expected empty-table migration from user-data changes."""
    before_counts = dict(before.get("table_counts") or {})
    after_counts = dict(after.get("table_counts") or {})
    before_fingerprints = dict(before.get("table_fingerprints") or {})
    after_fingerprints = dict(after.get("table_fingerprints") or {})
    before_tables = set(before_counts)
    after_tables = set(after_counts)
    added = sorted(after_tables - before_tables)
    removed = sorted(before_tables - after_tables)
    changed_candidates = sorted(
        table
        for table in before_tables & after_tables
        if (
            before_counts.get(table) != after_counts.get(table)
            or before_fingerprints.get(table) != after_fingerprints.get(table)
        )
    )
    allowed_columns = allowed_added_nullable_columns or {}
    expected_nullable_columns_added: dict[str, list[str]] = {}
    changed: list[str] = []
    for table in changed_candidates:
        before_fingerprint = dict(before_fingerprints.get(table) or {})
        after_fingerprint = dict(after_fingerprints.get(table) or {})
        before_columns = list(before_fingerprint.get("columns") or [])
        after_columns = list(after_fingerprint.get("columns") or [])
        added_columns = after_columns[len(before_columns):]
        allowed_for_table = set(allowed_columns.get(table) or ())
        prefix_hash = dict(
            after_fingerprint.get("prefix_rows_sha256") or {}
        ).get(str(len(before_columns)))
        non_null_counts = dict(
            after_fingerprint.get("column_non_null_counts") or {}
        )
        additive_nullable_migration = (
            before_counts.get(table) == after_counts.get(table)
            and after_columns[:len(before_columns)] == before_columns
            and bool(added_columns)
            and set(added_columns).issubset(allowed_for_table)
            and before_fingerprint.get("rows_sha256") == prefix_hash
            and all(int(non_null_counts.get(column) or 0) == 0 for column in added_columns)
        )
        if additive_nullable_migration:
            expected_nullable_columns_added[table] = added_columns
        else:
            changed.append(table)
    unexpected_added = sorted(
        table for table in added if table not in allowed_new_empty_tables
    )
    populated_added = sorted(
        table
        for table in added
        if table in allowed_new_empty_tables and int(after_counts.get(table) or 0) != 0
    )
    data_unchanged = not (
        removed or changed or unexpected_added or populated_added
    )
    return {
        "added_tables": added,
        "changed_tables": changed,
        "data_unchanged": data_unchanged,
        "expected_empty_tables_added": sorted(
            table
            for table in added
            if table in allowed_new_empty_tables and table not in populated_added
        ),
        "expected_nullable_columns_added": expected_nullable_columns_added,
        "populated_added_tables": populated_added,
        "removed_tables": removed,
        "unexpected_added_tables": unexpected_added,
    }


def sanitized_environment(environment: Mapping[str, str]) -> tuple[dict[str, str], int]:
    """Drop likely provider credentials before the audited process starts."""
    clean = dict(environment)
    removed = 0
    for key in tuple(clean):
        upper = key.upper()
        if (
            upper == "API_KEY"
            or upper.endswith("_API_KEY")
            or upper.endswith("_ACCESS_TOKEN")
            or upper.endswith("_AUTH_TOKEN")
        ):
            clean.pop(key, None)
            removed += 1
    return clean, removed


def bundle_details(app: Path) -> tuple[Path, str, str]:
    resolved = app.expanduser().resolve()
    if resolved.suffix != ".app":
        raise ValueError(f"expected a macOS .app bundle: {resolved}")
    plist_path = resolved / "Contents" / "Info.plist"
    if not plist_path.is_file():
        raise ValueError(f"Info.plist does not exist: {plist_path}")
    with plist_path.open("rb") as stream:
        metadata = plistlib.load(stream)
    executable = resolved / "Contents" / "MacOS" / str(metadata["CFBundleExecutable"])
    if not executable.is_file():
        raise ValueError(f"app executable does not exist: {executable}")
    return (
        executable,
        str(metadata.get("CFBundleVersion", "")),
        str(metadata.get("CFBundleShortVersionString", "")),
    )


def ensure_disjoint(source: Path, output: Path) -> None:
    source_resolved = source.expanduser().resolve()
    output_resolved = output.expanduser().resolve()
    if output_resolved == source_resolved or output_resolved.is_relative_to(source_resolved):
        raise ValueError("output directory must be outside the source user-state directory")


def external_symlinks(root: Path) -> list[str]:
    """Return copied symlinks that could route audited writes back outside the copy."""
    resolved_root = root.resolve()
    unsafe: list[str] = []
    for path in root.rglob("*"):
        if not path.is_symlink():
            continue
        resolved_target = path.resolve(strict=False)
        if not resolved_target.is_relative_to(resolved_root):
            unsafe.append(str(path.relative_to(root)))
    return unsafe


def _running_processes() -> list[int]:
    result = subprocess.run(
        ["pgrep", "-x", "debrief"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return [int(value) for value in result.stdout.split() if value.isdigit()]


def _kill_process_group(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-data-dir", type=Path, required=True)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--expected-build", required=True)
    parser.add_argument("--run-seconds", type=float, default=8.0)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if sys.platform != "darwin":
        raise SystemExit("macOS is required")
    if not 1.0 <= args.run_seconds <= 60.0:
        raise SystemExit("--run-seconds must be between 1 and 60")

    source = args.source_data_dir.expanduser().resolve()
    output = args.output_dir.expanduser().resolve()
    ensure_disjoint(source, output)
    source_database = source / "temp" / "debrief.db"
    if not source.is_dir():
        raise SystemExit(f"source user-state directory does not exist: {source}")
    if _running_processes():
        raise SystemExit("close the running debrief App before auditing user state")

    executable, build, version = bundle_details(args.app)
    if build != args.expected_build:
        raise SystemExit(f"unexpected app build: {build or 'unknown'}")
    sandbox = Path("/usr/bin/sandbox-exec")
    if not sandbox.is_file():
        raise SystemExit("sandbox-exec is required to deny network access")

    output.mkdir(parents=True, exist_ok=True)
    source_before = database_snapshot(source_database)
    _write_json(output / "source-pre-run-state.json", source_before)
    source_curriculum_before = curriculum_cache_snapshot(source)
    _write_json(
        output / "source-pre-run-curriculum-cache.json",
        source_curriculum_before,
    )
    marker = output / "crash-gate.marker"
    failures: list[str] = []
    runtime_log = ""
    copy_before: dict[str, Any] = {}
    copy_after: dict[str, Any] = {}
    copy_change: dict[str, Any] = {}
    source_after: dict[str, Any] = {}
    copy_curriculum_before: dict[str, dict[str, Any]] = {}
    copy_curriculum_after: dict[str, dict[str, Any]] = {}
    source_curriculum_after: dict[str, dict[str, Any]] = {}
    exit_code: int | None = None
    provider_count: int | None = None
    project_count: int | None = None
    discovery_seconds: float | None = None
    removed_environment_keys = 0

    with tempfile.TemporaryDirectory(prefix="debrief-real-state-audit.") as temporary:
        copied_state = Path(temporary) / "state"
        copy_result = subprocess.run(
            ["/usr/bin/ditto", str(source), str(copied_state)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if copy_result.returncode != 0:
            raise SystemExit(f"could not copy user state: {copy_result.stderr.strip()}")
        unsafe_links = external_symlinks(copied_state)
        if unsafe_links:
            raise SystemExit(
                "isolated copy contains symlinks that leave the copy: "
                + ", ".join(unsafe_links[:5])
            )

        copied_database = copied_state / "temp" / "debrief.db"
        copy_before = database_snapshot(copied_database, immutable=False)
        _write_json(output / "copy-pre-run-state.json", copy_before)
        copy_curriculum_before = curriculum_cache_snapshot(copied_state)
        _write_json(
            output / "copy-pre-run-curriculum-cache.json",
            copy_curriculum_before,
        )
        marker.touch()

        environment, removed_environment_keys = sanitized_environment(os.environ)
        environment.update({
            "DEBRIEF_DATA_DIR": str(copied_state),
            "DEBRIEF_REDUCE_MOTION": "0",
            "DEBRIEF_SMOKE_EXIT_MS": str(int(args.run_seconds * 1000)),
            "DEBRIEF_USE_KEYCHAIN": "0",
            "QT_QPA_PLATFORM": "offscreen",
        })
        command = [
            str(sandbox),
            "-p",
            "(version 1)(allow default)(deny network*)",
            str(executable),
        ]
        process = subprocess.Popen(
            command,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            stdout, stderr = process.communicate(timeout=args.run_seconds + 20.0)
            exit_code = process.returncode
        except subprocess.TimeoutExpired:
            _kill_process_group(process)
            stdout, stderr = process.communicate()
            failures.append("installed App did not exit before the audit deadline")
        runtime_log = "\n".join(part for part in (stdout, stderr) if part).strip() + "\n"
        (output / "startup-diagnostics.txt").write_text(
            runtime_log,
            encoding="utf-8",
        )
        if exit_code != 0:
            failures.append(f"installed App exited with {exit_code}")
        if _FATAL_LOG_PATTERN.search(runtime_log):
            failures.append("startup diagnostics contain a fatal-severity entry")
        discovery = _DISCOVERY_PATTERN.search(runtime_log)
        if discovery:
            provider_count = int(discovery.group(1))
            project_count = int(discovery.group(2))
        discovery_time = _DISCOVERY_TIME_PATTERN.search(runtime_log)
        if discovery_time:
            discovery_seconds = float(discovery_time.group(1))

        copy_after = database_snapshot(copied_database, immutable=False)
        _write_json(output / "copy-post-run-state.json", copy_after)
        copy_change = assess_database_change(
            copy_before,
            copy_after,
            allowed_new_empty_tables=_ALLOWED_NEW_EMPTY_TABLES,
            allowed_added_nullable_columns=_ALLOWED_ADDED_NULLABLE_COLUMNS,
        )
        _write_json(output / "copy-change-assessment.json", copy_change)
        copy_curriculum_after = curriculum_cache_snapshot(copied_state)
        _write_json(
            output / "copy-post-run-curriculum-cache.json",
            copy_curriculum_after,
        )

    source_after = database_snapshot(source_database)
    _write_json(output / "source-post-run-state.json", source_after)
    source_curriculum_after = curriculum_cache_snapshot(source)
    _write_json(
        output / "source-post-run-curriculum-cache.json",
        source_curriculum_after,
    )
    if not copy_change.get("data_unchanged", False):
        failures.append("copied database user data changed during bounded startup")
    if copy_curriculum_before != copy_curriculum_after:
        failures.append("copied curriculum cache changed during bounded startup")
    if source_before != source_after:
        failures.append("source database changed during isolated audit")
    if source_curriculum_before != source_curriculum_after:
        failures.append("source curriculum cache changed during isolated audit")
    residual_processes = _running_processes()
    if residual_processes:
        failures.append("debrief process remained after bounded startup")

    crash_output = output / "native-crash-gate.json"
    crash_gate = subprocess.run(
        [
            str(Path(__file__).with_name("check-new-macos-crashes.py")),
            "--marker", str(marker),
            "--process", "debrief",
            "--process", "debrief-exercise-worker",
            "--expected-build", build,
            "--output", str(crash_output),
            "--settle-seconds", "2",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if crash_gate.returncode != 0:
        failures.append("native crash gate failed")

    report = {
        "schema_version": 1,
        "app_build": build,
        "app_version": version,
        "copy_curriculum_cache_unchanged": (
            copy_curriculum_before == copy_curriculum_after
        ),
        "copy_database_data_unchanged": bool(copy_change.get("data_unchanged")),
        "copy_database_unchanged": copy_before == copy_after,
        "copy_schema_change": copy_change,
        "discovery": {
            "project_count": project_count,
            "provider_count": provider_count,
            "seconds": discovery_seconds,
        },
        "environment_credential_keys_removed": removed_environment_keys,
        "exit_code": exit_code,
        "failures": failures,
        "native_crash_gate_passed": crash_gate.returncode == 0,
        "network_denied_by_seatbelt": True,
        "passed": not failures,
        "residual_processes": residual_processes,
        "run_seconds": args.run_seconds,
        "source_curriculum_cache_unchanged": (
            source_curriculum_before == source_curriculum_after
        ),
        "source_database_unchanged": source_before == source_after,
    }
    _write_json(output / "report.json", report)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

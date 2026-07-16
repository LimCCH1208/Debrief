#!/usr/bin/env python3
"""Fail when macOS wrote a new native crash report during a release gate."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any


_CRASH_SUFFIXES = {".crash", ".ips"}


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(Path.home().resolve())
    except ValueError:
        return str(resolved)
    return f"~/{relative}"


def _metadata(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as source:
            first_line = source.readline(64 * 1024)
    except OSError:
        return {}
    try:
        value = json.loads(first_line)
    except (json.JSONDecodeError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _candidate_reports(root: Path, process: str, marker_mtime_ns: int) -> list[Path]:
    if not root.is_dir():
        return []
    prefix = f"{process.lower()}-"
    reports: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in _CRASH_SUFFIXES:
            continue
        if not path.name.lower().startswith(prefix):
            continue
        try:
            if path.stat().st_mtime_ns > marker_mtime_ns:
                reports.append(path)
        except OSError:
            continue
    return sorted(reports)


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        dir=path.parent,
        encoding="utf-8",
        prefix=f".{path.name}.",
        delete=False,
    ) as target:
        json.dump(data, target, ensure_ascii=True, indent=2, sort_keys=True)
        target.write("\n")
        temporary = Path(target.name)
    os.replace(temporary, path)


def check(args: argparse.Namespace) -> int:
    if not args.marker.is_file():
        raise ValueError(f"crash gate marker does not exist: {args.marker}")
    if args.reports_root:
        roots = [root.expanduser().resolve() for root in args.reports_root]
        existing_roots = [root for root in roots if root.is_dir()]
        if not existing_roots:
            raise ValueError("no readable macOS DiagnosticReports directory was found")
    else:
        existing_roots = [
            (Path.home() / "Library" / "Logs" / "DiagnosticReports").resolve()
        ]
    if args.settle_seconds:
        time.sleep(args.settle_seconds)

    marker_mtime_ns = args.marker.stat().st_mtime_ns
    processes = tuple(dict.fromkeys(args.process or ["debrief"]))
    report_matches: dict[Path, set[str]] = {}
    for root in existing_roots:
        for process in processes:
            for path in _candidate_reports(root, process, marker_mtime_ns):
                report_matches.setdefault(path.resolve(), set()).add(process)
    rows = []
    for path in sorted(report_matches):
        metadata = _metadata(path)
        build = str(metadata.get("build_version") or "")
        metadata_process = str(
            metadata.get("app_name") or metadata.get("procName") or ""
        ).strip()
        matched_process = (
            metadata_process
            if metadata_process in processes
            else max(report_matches[path], key=len)
        )
        rows.append({
            "path": _display_path(path),
            "process": matched_process,
            "timestamp": str(metadata.get("timestamp") or ""),
            "build": build,
            "incident_id": str(metadata.get("incident_id") or ""),
            "expected_build": args.expected_build,
            "expected_build_match": bool(build and build == args.expected_build),
        })

    result = {
        "schema_version": 2,
        "processes": list(processes),
        "expected_build": args.expected_build,
        "marker_mtime_ns": marker_mtime_ns,
        "checked_roots": [_display_path(root) for root in existing_roots],
        "new_crash_reports": rows,
        "passed": not rows,
    }
    if args.output is not None:
        _write_json(args.output, result)
    if rows:
        for row in rows:
            print(
                f"native crash gate failed: {row['path']} "
                f"(process={row['process']}, build={row['build'] or 'unknown'})",
                file=sys.stderr,
            )
        return 1
    print(
        "native crash gate passed: no new crash reports for "
        + ", ".join(processes)
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--marker", required=True, type=Path)
    parser.add_argument("--process", action="append", default=[])
    parser.add_argument("--expected-build", required=True)
    parser.add_argument("--reports-root", action="append", type=Path, default=[])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--settle-seconds", type=float, default=2.0)
    args = parser.parse_args()
    if args.settle_seconds < 0:
        parser.error("--settle-seconds must be non-negative")
    try:
        return check(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

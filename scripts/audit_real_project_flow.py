#!/usr/bin/env python3
"""Audit a frozen debrief build against a real project in isolated local state."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
IGNORED_DIRECTORY_NAMES = frozenset({
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".idea",
    ".vscode", "build", "dist", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", "site-packages", ".tox", ".eggs", "vendor",
})
REPLAYABLE_SUFFIXES = frozenset({
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".vue", ".svelte", ".go", ".rs", ".java", ".kt", ".swift",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".cs", ".rb", ".php",
    ".html", ".css", ".scss", ".less", ".sql", ".sh", ".ps1",
    ".bat", ".lua", ".dart", ".scala", ".clj", ".ex", ".exs",
    ".yml", ".yaml", ".toml", ".md", ".mdx",
})


def _path_identity(path: str | Path) -> str:
    value = Path(path).expanduser().resolve(strict=False)
    return os.path.normcase(os.path.normpath(str(value)))


def fingerprint_project(project_dir: Path) -> dict[str, Any]:
    """Hash every replayable regular file without following project symlinks."""
    digest = hashlib.sha256()
    file_count = 0
    byte_count = 0
    for current, dirnames, filenames in os.walk(
        project_dir,
        topdown=True,
        followlinks=False,
    ):
        current_path = Path(current)
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name.casefold() not in IGNORED_DIRECTORY_NAMES
            and not (current_path / name).is_symlink()
        )
        for name in sorted(filenames):
            path = current_path / name
            if path.suffix.casefold() not in REPLAYABLE_SUFFIXES or path.is_symlink():
                continue
            try:
                relative = path.relative_to(project_dir).as_posix()
                stat = path.stat()
                if not path.is_file():
                    continue
                file_digest = hashlib.sha256()
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        file_digest.update(chunk)
            except OSError:
                continue
            digest.update(relative.encode("utf-8", errors="surrogateescape"))
            digest.update(b"\0")
            digest.update(file_digest.digest())
            file_count += 1
            byte_count += int(stat.st_size)
    return {
        "sha256": digest.hexdigest(),
        "file_count": file_count,
        "byte_count": byte_count,
    }


def _read_build(executable: Path) -> str:
    info_plist = executable.parents[1] / "Info.plist"
    if not info_plist.is_file():
        return ""
    with info_plist.open("rb") as source:
        return str(plistlib.load(source).get("CFBundleVersion") or "")


def _run_app(
    executable: Path,
    data_dir: Path,
    project_dir: Path | None,
    *,
    screenshot: Path | None = None,
    timeout_seconds: float,
    user_home: Path | None = None,
    deny_network: bool = False,
) -> tuple[float, str]:
    data_dir.mkdir(parents=True, exist_ok=True)
    if screenshot is not None:
        (data_dir / "onboarding_seen.json").write_text(
            json.dumps({"curriculum_v1": True}),
            encoding="utf-8",
        )
    command = [str(executable), "--qa-data-dir", str(data_dir)]
    if screenshot is not None:
        command.extend([
            "--qa-screenshot",
            str(screenshot),
            "--qa-screenshot-timeout-ms",
            str(max(1000, int(timeout_seconds * 1000))),
        ])
    if project_dir is not None:
        command.extend(["--import", str(project_dir)])
    if deny_network:
        sandbox = Path("/usr/bin/sandbox-exec")
        if not sandbox.is_file():
            raise RuntimeError("sandbox-exec is required for the Agent history audit")
        profile = data_dir.parent / "network-deny.sb"
        profile.write_text(
            "(version 1)\n"
            "(allow default)\n"
            "(deny network*)\n",
            encoding="utf-8",
        )
        command = [str(sandbox), "-f", str(profile), *command]
    environment = dict(os.environ)
    runtime_home = (
        user_home.expanduser().resolve()
        if user_home is not None
        else data_dir.parent
    )
    environment.update({
        "DEBRIEF_DATA_DIR": str(data_dir),
        "DEBRIEF_USE_KEYCHAIN": "0",
        "DEBRIEF_REDUCE_MOTION": "1",
        "QT_QPA_PLATFORM": "offscreen",
        "HOME": str(runtime_home),
        "USERPROFILE": str(runtime_home),
        "APPDATA": str(data_dir.parent / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(data_dir.parent / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(data_dir.parent / ".config"),
        "XDG_DATA_HOME": str(data_dir.parent / ".local" / "share"),
    })
    if screenshot is None:
        environment["DEBRIEF_SMOKE_EXIT_MS"] = "3500"
    started = time.monotonic()
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout_seconds + 20,
        check=False,
    )
    elapsed = time.monotonic() - started
    if completed.returncode != 0:
        raise RuntimeError(
            f"frozen app exited with {completed.returncode}\n{completed.stdout[-4000:]}"
        )
    return elapsed, completed.stdout


def _table_count(connection: sqlite3.Connection, table: str, project_id: int) -> int:
    row = connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    return int(row[0])


def _open_readonly_database(database_path: Path) -> sqlite3.Connection:
    pending_sidecars = [
        sidecar
        for suffix in ("-wal", "-journal")
        if (sidecar := database_path.with_name(database_path.name + suffix)).exists()
    ]
    if pending_sidecars:
        names = ", ".join(sidecar.name for sidecar in pending_sidecars)
        raise RuntimeError(
            f"real project database still has a pending write journal: {names}"
        )
    uri = f"{database_path.resolve().as_uri()}?mode=ro&immutable=1"
    return sqlite3.connect(uri, uri=True)


def inspect_import_state(data_dir: Path, project_dir: Path) -> dict[str, Any]:
    database_path = data_dir / "temp" / "debrief.db"
    if not database_path.is_file():
        raise RuntimeError("real project import did not create the local database")
    connection = _open_readonly_database(database_path)
    try:
        integrity = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
        if integrity != "ok":
            raise RuntimeError(f"imported database integrity failed: {integrity}")
        projects = connection.execute(
            "SELECT id, path FROM project ORDER BY id"
        ).fetchall()
        matching = [
            row for row in projects
            if _path_identity(str(row[1])) == _path_identity(project_dir)
        ]
        if len(matching) != 1:
            raise RuntimeError(
                f"expected one imported project row, found {len(matching)}"
            )
        project_id = int(matching[0][0])
        counts = {
            "concept_count": _table_count(connection, "concept", project_id),
            "history_count": _table_count(connection, "agent_history", project_id),
            "node_state_count": _table_count(
                connection, "learning_node_state", project_id
            ),
        }
        history_rows = connection.execute(
            "SELECT source, COUNT(*), COUNT(DISTINCT session_uuid) "
            "FROM agent_history WHERE project_id = ? "
            "GROUP BY source ORDER BY source",
            (project_id,),
        ).fetchall()
        history_sources = {
            str(source): {
                "items": int(item_count),
                "sessions": int(session_count),
            }
            for source, item_count, session_count in history_rows
        }
    finally:
        connection.close()
    if counts["concept_count"] < 1:
        raise RuntimeError("real project import produced no code concepts")

    curriculum_path = data_dir / "curriculum" / f"curriculum_{project_id}.json"
    if not curriculum_path.is_file():
        raise RuntimeError("real project import did not persist a local course route")
    curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
    if _path_identity(str(curriculum.get("project_path") or "")) != _path_identity(
        project_dir
    ):
        raise RuntimeError("persisted course route belongs to another project")
    skeleton = curriculum.get("skeleton")
    if not isinstance(skeleton, list) or len(skeleton) < 4:
        raise RuntimeError("real project course route has fewer than four lessons")
    if counts["node_state_count"] != len(skeleton):
        raise RuntimeError("persisted learning nodes do not match the course route")

    reference_count = 0
    for lesson in skeleton:
        references = lesson.get("user_code_refs") if isinstance(lesson, dict) else None
        if not isinstance(references, list) or not references:
            raise RuntimeError("a real project lesson has no code evidence reference")
        for reference in references:
            relative = Path(str(reference.get("file") or ""))
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError(f"unsafe course evidence path: {relative}")
            source = (project_dir / relative).resolve(strict=False)
            try:
                source.relative_to(project_dir)
            except ValueError as exc:
                raise RuntimeError(f"course evidence escaped the project: {relative}") from exc
            if not source.is_file():
                raise RuntimeError(f"course evidence file is missing: {relative}")
            line_count = len(source.read_text(encoding="utf-8", errors="replace").splitlines())
            lines = reference.get("lines")
            if not isinstance(lines, list) or not lines:
                raise RuntimeError(f"course evidence has no line number: {relative}")
            if any(int(line) < 1 or int(line) > line_count for line in lines):
                raise RuntimeError(f"course evidence line is out of range: {relative}")
            reference_count += 1

    if str(curriculum.get("outline_source") or "") == "local":
        project_lessons = [
            lesson for lesson in skeleton
            if isinstance(lesson, dict) and int(lesson.get("part") or 0) == 2
        ]
        titles = [str(lesson.get("title") or "") for lesson in project_lessons]
        if any(re.search(r"(?<!\w)_[A-Za-z]\w*", title) for title in titles):
            raise RuntimeError("local course exposes a private implementation symbol in a title")
        teaching_markers = (
            "变量",
            "初始化",
            "函数",
            "对象",
            "异步",
            "资源",
            "装饰器",
        )
        covered = {
            marker for marker in teaching_markers
            if any(marker in title for title in titles)
        }
        if len(project_lessons) >= 4 and len(covered) < 2:
            raise RuntimeError(
                "local course repeats project symbols without a beginner learning slope"
            )

    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    if _path_identity(str(config.get("last_project_path") or "")) != _path_identity(
        project_dir
    ):
        raise RuntimeError("real project import did not persist the active project")
    return {
        "database_integrity": integrity,
        "project_id": project_id,
        **counts,
        "history_sources": history_sources,
        "lesson_count": len(skeleton),
        "evidence_reference_count": reference_count,
        "outline_source": str(curriculum.get("outline_source") or ""),
    }


def _log_error_lines(data_dir: Path) -> list[str]:
    lines: list[str] = []
    for path in sorted((data_dir / "temp" / "logs").glob("*.log")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if " | ERROR " in line or " | CRITICAL " in line or "Traceback" in line:
                lines.append(line[-1000:])
    return lines


def audit_real_project_flow(
    executable: Path,
    project_dir: Path,
    output_dir: Path,
    *,
    expected_build: str = "",
    timeout_seconds: float = 30.0,
    include_local_agent_history: bool = False,
) -> dict[str, Any]:
    executable = executable.expanduser().resolve()
    project_dir = project_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not executable.is_file():
        raise RuntimeError(f"frozen executable is missing: {executable}")
    if not project_dir.is_dir():
        raise RuntimeError(f"real project directory is missing: {project_dir}")
    build = _read_build(executable)
    if expected_build and build != str(expected_build):
        raise RuntimeError(f"expected build {expected_build}, got {build or 'unknown'}")

    before = fingerprint_project(project_dir)
    user_home = Path.home() if include_local_agent_history else None
    with tempfile.TemporaryDirectory(prefix="debrief-real-project-audit-") as temporary:
        root = Path(temporary)
        data_dir = root / "data"
        screenshot = root / "real-project-course.png"
        import_seconds, _import_output = _run_app(
            executable,
            data_dir,
            project_dir,
            screenshot=screenshot,
            timeout_seconds=timeout_seconds,
            user_home=user_home,
            deny_network=include_local_agent_history,
        )
        state = inspect_import_state(data_dir, project_dir)
        if include_local_agent_history and int(state["history_count"]) < 1:
            raise RuntimeError(
                "real Agent history audit imported no matching local trajectory"
            )
        if not screenshot.is_file() or screenshot.stat().st_size < 10_000:
            raise RuntimeError("real project course screenshot was not captured")
        node_count_before_resume = int(state["node_state_count"])
        resume_seconds, _resume_output = _run_app(
            executable,
            data_dir,
            None,
            timeout_seconds=max(8.0, min(timeout_seconds, 20.0)),
            user_home=user_home,
            deny_network=include_local_agent_history,
        )
        resumed_state = inspect_import_state(data_dir, project_dir)
        if int(resumed_state["node_state_count"]) != node_count_before_resume:
            raise RuntimeError("restart changed the persisted course node count")
        errors = _log_error_lines(data_dir)
        if errors:
            raise RuntimeError(f"real project flow logged an application error: {errors[0]}")
        after = fingerprint_project(project_dir)
        if after != before:
            raise RuntimeError("real project flow modified replayable project files")

        report = {
            "schema_version": 1,
            "passed": True,
            "app_build": build,
            "project_name": project_dir.name,
            "project_file_count": before["file_count"],
            "project_byte_count": before["byte_count"],
            "source_fingerprint": before["sha256"],
            "source_unchanged": True,
            "local_agent_history_requested": include_local_agent_history,
            "network_denied_by_seatbelt": include_local_agent_history,
            "import_seconds": round(import_seconds, 3),
            "resume_seconds": round(resume_seconds, 3),
            "restart_preserved_course_state": True,
            "error_log_count": 0,
            **{key: value for key, value in state.items() if key != "project_id"},
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        shutil.copy2(screenshot, output_dir / "real-project-course.png")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--expected-build", default="")
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    parser.add_argument(
        "--include-local-agent-history",
        action="store_true",
        help=(
            "read matching Agent traces from the current user home while "
            "denying all network access"
        ),
    )
    args = parser.parse_args(argv)
    report = audit_real_project_flow(
        args.executable,
        args.project_dir,
        args.output_dir,
        expected_build=args.expected_build,
        timeout_seconds=max(5.0, args.timeout_seconds),
        include_local_agent_history=args.include_local_agent_history,
    )
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

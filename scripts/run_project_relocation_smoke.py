#!/usr/bin/env python3
"""Verify project-move recovery through one frozen debrief application."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from debrief.data.db import DB
from debrief.engine import project_scanner
from debrief.engine.curriculum_planner import (
    CodeRef,
    Curriculum,
    LessonSpec,
    load_curriculum,
    save_curriculum,
)


def _copy_replayable_project(source: Path, destination: Path) -> list[Path]:
    source_files = project_scanner.list_code_files(source)
    if not source_files:
        raise RuntimeError(f"source project has no replayable files: {source}")
    copied: list[Path] = []
    for source_file in source_files:
        relative = source_file.resolve().relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, target)
        copied.append(target)
    return copied


def run(
    executable: Path,
    source_project: Path,
    audit_dir: Path,
) -> dict[str, object]:
    executable = executable.expanduser().resolve()
    source_project = source_project.expanduser().resolve()
    audit_dir = audit_dir.expanduser().resolve()
    if not executable.is_file():
        raise RuntimeError(f"debrief executable is missing: {executable}")
    if not source_project.is_dir():
        raise RuntimeError(f"source project is missing: {source_project}")
    if audit_dir.exists() and any(audit_dir.iterdir()):
        raise RuntimeError(f"audit directory is not empty: {audit_dir}")

    audit_dir.mkdir(parents=True, exist_ok=True)
    workspace = audit_dir / "workspace"
    previous = workspace / "hermes-before-move"
    current = workspace / "hermes-after-move"
    previous.mkdir(parents=True)
    copied_files = _copy_replayable_project(source_project, previous)
    identity = project_scanner.fingerprint_project_files(previous, copied_files)
    if identity is None:
        raise RuntimeError("copied project fingerprint could not be computed")

    data_dir = audit_dir / "data"
    os.environ["DEBRIEF_DATA_DIR"] = str(data_dir)
    os.environ["DEBRIEF_USE_KEYCHAIN"] = "0"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "onboarding_seen.json").write_text(
        json.dumps({"curriculum_v1": True}),
        encoding="utf-8",
    )
    database = DB(data_dir / "temp" / "debrief.db")
    relative_source = copied_files[0].resolve().relative_to(previous).as_posix()
    first = database.import_project_snapshot_with_identity(
        str(previous),
        previous.name,
        [{
            "name": "entry_point",
            "file": relative_source,
            "line": 1,
            "kind": "structure",
        }],
        {},
        identity_sha256=str(identity["sha256"]),
        identity_file_count=int(identity["file_count"]),
        identity_byte_count=int(identity["byte_count"]),
    )
    project_id = first.project_id
    database.upsert_practice_draft(
        project_id,
        "Python",
        "# project move recovery draft\n",
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(previous),
        generated_at=datetime.now().astimezone().isoformat(),
        skeleton=[
            LessonSpec(
                id="entry",
                title="程序从哪里开始运行",
                part=1,
                concept_refs=["entry_point"],
                user_code_refs=[
                    CodeRef(
                        file=relative_source,
                        lines=[1],
                        why_relevant="真实项目入口证据",
                    )
                ],
                status="current",
            )
        ],
    )
    if not save_curriculum(curriculum):
        database.close()
        raise RuntimeError("seed curriculum could not be saved")
    database.close()

    previous.rename(current)
    screenshot = audit_dir / "project-move-recovered.png"
    environment = dict(os.environ)
    environment.update({
        "DEBRIEF_DATA_DIR": str(data_dir),
        "DEBRIEF_USE_KEYCHAIN": "0",
        "DEBRIEF_REDUCE_MOTION": "1",
        "QT_QPA_PLATFORM": "offscreen",
    })
    completed = subprocess.run(
        [
            str(executable),
            "--qa-data-dir",
            str(data_dir),
            "--import",
            str(current),
            "--qa-screenshot",
            str(screenshot),
            "--qa-screenshot-timeout-ms",
            "60000",
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "packaged project relocation flow failed "
            f"(exit={completed.returncode}):\n"
            f"{completed.stdout[-2000:]}\n{completed.stderr[-4000:]}"
        )
    if not screenshot.is_file() or screenshot.stat().st_size == 0:
        raise RuntimeError("packaged project relocation screenshot is missing")

    database = DB(data_dir / "temp" / "debrief.db")
    restored = database.get_project_by_path(str(current))
    old_row = database.get_project_by_path(str(previous))
    draft = database.get_practice_draft(project_id, "Python")
    projects = database.list_projects()
    database.close()
    restored_curriculum = load_curriculum(
        project_id,
        expected_project_path=current,
    )
    if restored is None or int(restored["id"]) != project_id:
        raise RuntimeError("moved project did not retain its original project id")
    if old_row is not None or len(projects) != 1:
        raise RuntimeError("moved project created a duplicate local project record")
    if draft is None or "project move recovery draft" not in str(draft.get("code") or ""):
        raise RuntimeError("moved project lost its practice draft")
    if (
        restored_curriculum is None
        or Path(restored_curriculum.project_path).resolve() != current
    ):
        raise RuntimeError("moved project lost its course cache")

    report = {
        "passed": True,
        "project_id": project_id,
        "previous_path": str(previous),
        "current_path": str(current),
        "project_count": len(projects),
        "practice_draft_restored": True,
        "curriculum_restored": True,
        "screenshot": str(screenshot),
    }
    (audit_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--audit-dir", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.executable, args.project, args.audit_dir)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

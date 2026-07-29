"""Frozen-app smoke for restart-safe curriculum progress storage."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from .curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    cache_backup_path,
    cache_path,
    load_curriculum,
    peek_curriculum_skeleton,
    save_curriculum,
)


def run_packaged_curriculum_cache_smoke() -> int:
    previous_data_dir = os.environ.get("DEBRIEF_DATA_DIR")
    try:
        with tempfile.TemporaryDirectory(prefix="debrief-curriculum-cache-smoke-") as raw:
            os.environ["DEBRIEF_DATA_DIR"] = raw
            curriculum = Curriculum(
                project_id=91072,
                project_path=str(Path(raw) / "project"),
                generated_at="2026-07-22T00:00:00",
                skeleton=[
                    LessonSpec(
                        id="lesson-1",
                        title="调用顺序",
                        status="completed",
                    )
                ],
                details={
                    "lesson-1": LessonDetail(
                        exercises=[
                            Exercise(
                                code="print(4)",
                                expected_output="4",
                                user_answer="4",
                                grade="correct",
                                runtime_status="passed",
                                runtime_stdout="4",
                                runtime_exit_code=0,
                                runtime_elapsed_ms=12,
                            )
                        ]
                    )
                },
            )
            save_curriculum(curriculum)
            primary = cache_path(curriculum.project_id)
            backup = cache_backup_path(curriculum.project_id)
            if not primary.is_file() or not backup.is_file():
                raise RuntimeError("curriculum primary/backup pair was not created")

            primary.write_text("{truncated", encoding="utf-8")
            route = peek_curriculum_skeleton(curriculum.project_id)
            restored = load_curriculum(curriculum.project_id)
            if not route or route[0].status != "completed":
                raise RuntimeError("project route did not recover completed progress")
            if restored is None:
                raise RuntimeError("curriculum did not recover from backup")
            exercise = restored.details["lesson-1"].exercises[0]
            if (
                restored.skeleton[0].status != "completed"
                or exercise.user_answer != "4"
                or exercise.grade != "correct"
                or exercise.runtime_status != "passed"
            ):
                raise RuntimeError("recovered curriculum lost learning evidence")
            json.loads(primary.read_text(encoding="utf-8"))

            stale = Curriculum(
                project_id=91073,
                project_path=str(Path(raw) / "old-project"),
                generated_at="2026-07-22T01:00:00",
                skeleton=[
                    LessonSpec(
                        id="old-lesson",
                        title="旧项目课程",
                        status="completed",
                    )
                ],
            )
            save_curriculum(stale)
            stale_primary = cache_path(stale.project_id)
            stale_backup = cache_backup_path(stale.project_id)
            stale_payload = stale_primary.read_bytes()
            expected_project = Path(raw) / "current-project"
            if peek_curriculum_skeleton(
                stale.project_id,
                expected_project_path=expected_project,
            ):
                raise RuntimeError("project route preview exposed another project's cache")
            if not stale_primary.is_file() or not stale_backup.is_file():
                raise RuntimeError("read-only preview mutated the mismatched cache")
            if load_curriculum(
                stale.project_id,
                expected_project_path=expected_project,
            ) is not None:
                raise RuntimeError("mismatched project cache was loaded")
            if stale_primary.exists() or stale_backup.exists():
                raise RuntimeError("mismatched project cache stayed on the active path")
            archived = sorted((Path(raw) / "curriculum" / "orphaned").iterdir())
            if len(archived) != 2:
                raise RuntimeError("mismatched project cache was not fully archived")
            if any(path.read_bytes() != stale_payload for path in archived):
                raise RuntimeError("archived project cache lost persisted evidence")

            current = Curriculum(
                project_id=stale.project_id,
                project_path=str(expected_project),
                generated_at="2026-07-22T02:00:00",
                skeleton=[
                    LessonSpec(
                        id="current-lesson",
                        title="当前项目课程",
                        status="current",
                    )
                ],
            )
            save_curriculum(current)
            current_loaded = load_curriculum(
                current.project_id,
                expected_project_path=expected_project,
            )
            if (
                current_loaded is None
                or current_loaded.project_path != str(expected_project)
            ):
                raise RuntimeError("current project could not replace the archived stale cache")

            rebound_project = Path(raw) / "rebound-project"
            save_curriculum(
                Curriculum(
                    project_id=91074,
                    project_path=str(Path(raw) / "id-owner-before-db-rollback"),
                    generated_at="2026-07-22T03:00:00",
                    skeleton=[LessonSpec(id="other", title="其他项目课程")],
                )
            )
            save_curriculum(
                Curriculum(
                    project_id=91075,
                    project_path=str(rebound_project),
                    generated_at="2026-07-22T04:00:00",
                    skeleton=[
                        LessonSpec(
                            id="rebound",
                            title="数据库回退后应恢复的课程",
                            status="completed",
                        )
                    ],
                )
            )
            rebound = load_curriculum(
                91074,
                expected_project_path=rebound_project,
            )
            if (
                rebound is None
                or rebound.project_id != 91074
                or rebound.project_path != str(rebound_project)
                or rebound.skeleton[0].id != "rebound"
                or rebound.skeleton[0].status != "completed"
            ):
                raise RuntimeError(
                    "database id rollback did not rebind the newer project course"
                )
    finally:
        if previous_data_dir is None:
            os.environ.pop("DEBRIEF_DATA_DIR", None)
        else:
            os.environ["DEBRIEF_DATA_DIR"] = previous_data_dir
    print("curriculum cache recovery and project identity smoke passed")
    return 0

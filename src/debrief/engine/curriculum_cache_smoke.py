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
    finally:
        if previous_data_dir is None:
            os.environ.pop("DEBRIEF_DATA_DIR", None)
        else:
            os.environ["DEBRIEF_DATA_DIR"] = previous_data_dir
    print("curriculum cache recovery smoke passed")
    return 0

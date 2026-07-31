from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


def test_forced_process_exit_restores_previous_runtime_evidence(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import load_curriculum

    data_dir = tmp_path / "data"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    child = """
import time
from debrief.engine.curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    save_curriculum,
)

exercise = Exercise(
    code="print(4)",
    expected_output="4",
    runtime_status="running",
    runtime_started_at="2026-07-31T12:00:00.000000",
    runtime_previous_evidence={
        "status": "passed",
        "stdout": "4",
        "error": "",
        "exit_code": 0,
        "elapsed_ms": 8,
        "started_at": "2026-07-30T12:00:00.000000",
    },
)
curriculum = Curriculum(
    project_id=int(os.environ["TEST_PROJECT_ID"]),
    project_path=os.environ["TEST_PROJECT_PATH"],
    generated_at="2026-07-31T00:00:00",
    skeleton=[LessonSpec(id="lesson-1", title="输出")],
    details={"lesson-1": LessonDetail(exercises=[exercise])},
)
assert save_curriculum(curriculum)
print("RUNNING_STATE_DURABLE", flush=True)
time.sleep(60)
"""
    env = os.environ.copy()
    env["DEBRIEF_DATA_DIR"] = str(data_dir)
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    env["TEST_PROJECT_ID"] = str(project_id)
    env["TEST_PROJECT_PATH"] = str(project)
    process = subprocess.Popen(
        [sys.executable, "-c", "import os\n" + child],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    assert process.stdout.readline().strip() == "RUNNING_STATE_DURABLE"
    process.kill()
    process.wait(timeout=10)
    assert process.returncode != 0

    try:
        interrupted = load_curriculum(
            project_id,
            expected_project_path=project,
        )
        assert interrupted is not None
        exercise = interrupted.details["lesson-1"].exercises[0]
        assert exercise.runtime_status == "interrupted"

        window = SimpleNamespace(
            _db=db,
            _project_id=project_id,
            _project_root=project,
            _curriculum=interrupted,
        )
        CurriculumController(window)._reconcile_runtime_receipts()
        restored = load_curriculum(
            project_id,
            expected_project_path=project,
        )
    finally:
        db.close()

    assert restored is not None
    exercise = restored.details["lesson-1"].exercises[0]
    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_exit_code == 0
    assert exercise.runtime_elapsed_ms == 8
    assert exercise.runtime_previous_evidence == {}


def test_invalid_previous_runtime_numbers_do_not_break_recovery(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    exercise = Exercise(
        code="print(4)",
        runtime_status="interrupted",
        runtime_started_at="2026-07-31T12:00:00.000000",
        runtime_previous_evidence={
            "status": "passed",
            "stdout": "4",
            "exit_code": "not-an-integer",
            "elapsed_ms": "not-an-integer",
        },
    )
    window = SimpleNamespace(
        _db=db,
        _project_id=project_id,
        _project_root=project,
        _curriculum=Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-31T00:00:00",
            skeleton=[LessonSpec(id="lesson-1", title="输出")],
            details={"lesson-1": LessonDetail(exercises=[exercise])},
        ),
    )

    try:
        CurriculumController(window)._reconcile_runtime_receipts()
    finally:
        db.close()

    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_exit_code is None
    assert exercise.runtime_elapsed_ms == 0

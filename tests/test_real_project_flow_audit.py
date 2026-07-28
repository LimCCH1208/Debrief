from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from debrief.data.db import DB
from scripts.audit_real_project_flow import (
    _open_readonly_database,
    _run_app,
    fingerprint_project,
    inspect_import_state,
)
from scripts.run_live_model_flow_smoke import (
    _validate_repair_runtime_evidence,
    validate_real_project_backend,
    validate_real_project_ui,
)


def _write_audit_state(tmp_path: Path, *, evidence_line: int = 1) -> tuple[Path, Path]:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    data_dir = tmp_path / "data"
    database = DB(data_dir / "temp" / "debrief.db")
    project_id, _concepts, _history = database.import_project_snapshot(
        str(project.resolve()),
        "project",
        [{"name": "print", "file": "app.py", "line": 1, "kind": "call"}],
        {"codex": [{
            "session_uuid": "session-1",
            "ts": "2026-07-22T12:00:00",
            "role": "assistant",
            "content": "Added the project entry point.",
            "mentioned_files": ["app.py"],
        }]},
    )
    lessons = []
    for index in range(4):
        lesson_id = f"local_{index + 1:02d}"
        lessons.append({
            "id": lesson_id,
            "title": f"Lesson {index + 1}",
            "part": index + 1,
            "user_code_refs": [{"file": "app.py", "lines": [evidence_line]}],
        })
        database.upsert_learning_node_state(
            project_id=project_id,
            lesson_id=lesson_id,
            part=index + 1,
            state="current" if index == 0 else "locked-risk",
        )
    database.close()
    curriculum_dir = data_dir / "curriculum"
    curriculum_dir.mkdir()
    (curriculum_dir / f"curriculum_{project_id}.json").write_text(
        json.dumps({
            "project_id": project_id,
            "project_path": str(project.resolve()),
            "outline_source": "local",
            "skeleton": lessons,
        }),
        encoding="utf-8",
    )
    (data_dir / "config.json").write_text(
        json.dumps({"last_project_path": str(project.resolve())}),
        encoding="utf-8",
    )
    return project, data_dir


def test_real_project_state_requires_valid_persisted_evidence(tmp_path: Path) -> None:
    project, data_dir = _write_audit_state(tmp_path)

    report = inspect_import_state(data_dir, project)

    assert report["database_integrity"] == "ok"
    assert report["concept_count"] == 1
    assert report["history_count"] == 1
    assert report["history_sources"] == {
        "codex": {"items": 1, "sessions": 1},
    }
    assert report["lesson_count"] == 4
    assert report["evidence_reference_count"] == 4


def test_readonly_audit_opens_closed_wal_database_from_path_with_spaces(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "data with spaces" / "debrief.db"
    database_path.parent.mkdir()
    connection = sqlite3.connect(database_path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
    connection.execute("INSERT INTO sample VALUES ('ready')")
    connection.commit()
    connection.close()

    readonly = _open_readonly_database(database_path)
    try:
        assert readonly.execute("SELECT value FROM sample").fetchone() == ("ready",)
    finally:
        readonly.close()


def test_readonly_audit_rejects_pending_wal_sidecar(tmp_path: Path) -> None:
    database_path = tmp_path / "debrief.db"
    sqlite3.connect(database_path).close()
    database_path.with_name("debrief.db-wal").write_bytes(b"pending")

    with pytest.raises(RuntimeError, match="pending write journal"):
        _open_readonly_database(database_path)


def test_real_agent_history_run_keeps_user_home_and_denies_network(
    monkeypatch,
    tmp_path: Path,
) -> None:
    executable = tmp_path / "debrief"
    executable.write_text("", encoding="utf-8")
    data_dir = tmp_path / "audit" / "data"
    user_home = tmp_path / "real-home"
    user_home.mkdir()
    captured: dict[str, object] = {}

    class _Completed:
        returncode = 0
        stdout = "ready"

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["environment"] = kwargs["env"]
        return _Completed()

    monkeypatch.setattr("scripts.audit_real_project_flow.subprocess.run", fake_run)

    _run_app(
        executable,
        data_dir,
        None,
        timeout_seconds=5,
        user_home=user_home,
        deny_network=True,
    )

    command = captured["command"]
    environment = captured["environment"]
    assert command[:3] == [
        "/usr/bin/sandbox-exec",
        "-f",
        str(data_dir.parent / "network-deny.sb"),
    ]
    assert environment["HOME"] == str(user_home.resolve())
    assert environment["DEBRIEF_DATA_DIR"] == str(data_dir)
    assert environment["DEBRIEF_USE_KEYCHAIN"] == "0"
    assert "(deny network*)" in (data_dir.parent / "network-deny.sb").read_text(
        encoding="utf-8"
    )


def test_real_project_state_rejects_out_of_range_evidence(tmp_path: Path) -> None:
    project, data_dir = _write_audit_state(tmp_path, evidence_line=2)

    with pytest.raises(RuntimeError, match="line is out of range"):
        inspect_import_state(data_dir, project)


def test_real_project_state_rejects_private_symbol_in_local_course_title(
    tmp_path: Path,
) -> None:
    project, data_dir = _write_audit_state(tmp_path)
    curriculum_path = next((data_dir / "curriculum").glob("curriculum_*.json"))
    curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
    curriculum["skeleton"][1]["title"] = "读懂 _NativeStruct 的职责与状态"
    curriculum_path.write_text(json.dumps(curriculum), encoding="utf-8")

    with pytest.raises(RuntimeError, match="private implementation symbol"):
        inspect_import_state(data_dir, project)


def test_real_project_state_rejects_repeated_symbol_list_without_learning_slope(
    tmp_path: Path,
) -> None:
    project, data_dir = _write_audit_state(tmp_path)
    curriculum_path = next((data_dir / "curriculum").glob("curriculum_*.json"))
    curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
    for index, lesson in enumerate(curriculum["skeleton"], 1):
        lesson["part"] = 2
        lesson["title"] = f"读懂 Service{index} 的职责与状态"
    curriculum_path.write_text(json.dumps(curriculum), encoding="utf-8")

    with pytest.raises(RuntimeError, match="beginner learning slope"):
        inspect_import_state(data_dir, project)


def test_real_project_state_rejects_mismatched_active_project(tmp_path: Path) -> None:
    project, data_dir = _write_audit_state(tmp_path)
    (data_dir / "config.json").write_text(
        json.dumps({"last_project_path": str(tmp_path / "another-project")}),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="did not persist the active project"):
        inspect_import_state(data_dir, project)


def test_project_fingerprint_ignores_build_outputs_but_detects_source_changes(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    source = project / "app.py"
    source.write_text("value = 1\n", encoding="utf-8")
    build = project / "build"
    build.mkdir()
    (build / "generated.py").write_text("value = 2\n", encoding="utf-8")
    initial = fingerprint_project(project)

    (build / "generated.py").write_text("value = 3\n", encoding="utf-8")
    assert fingerprint_project(project) == initial

    source.write_text("value = 4\n", encoding="utf-8")
    assert fingerprint_project(project)["sha256"] != initial["sha256"]


def test_real_project_model_report_requires_evidence_and_preserved_state(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    before = fingerprint_project(project)
    report_path = tmp_path / "backend.json"
    report_path.write_text(
        json.dumps({
            "passed": True,
            "real_project": True,
            "project_path": str(project),
            "lesson_count": 5,
            "evidence_lesson_count": 5,
            "evidence_reference_count": 7,
            "first_lesson_detail_reference_count": 1,
            "database_integrity": "ok",
            "restart_preserved_course": True,
            "restart_preserved_progress": True,
        }),
        encoding="utf-8",
    )

    report = validate_real_project_backend(report_path, project, before)

    assert report["source_unchanged"] is True
    assert report["source_fingerprint"] == before["sha256"]


def test_real_project_model_report_rejects_missing_lesson_evidence(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    before = fingerprint_project(project)
    report_path = tmp_path / "backend.json"
    report_path.write_text(
        json.dumps({
            "passed": True,
            "real_project": True,
            "project_path": str(project),
            "lesson_count": 5,
            "evidence_lesson_count": 4,
        }),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="without source evidence"):
        validate_real_project_backend(report_path, project, before)


def test_real_project_ui_report_requires_real_evidence_and_replay(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    report_path = tmp_path / "journey.json"
    report_path.write_text(
        json.dumps({
            "real_project": True,
            "project_path": str(project),
            "initial_model_picker_verified": True,
            "initial_model_catalog_count": 1,
                "initial_model_provider": "relay",
                "initial_model": "openai/debrief-qa-learning",
                "initial_model_max_output_tokens": 2048,
                "empty_agent_state_verified": True,
            "agent_project_entry_verified": True,
            "agent_project_entry_agent": "codex",
            "agent_project_entry_name": "project",
            "agent_project_imported": True,
            "agent_return_verified": True,
            "project_switch_verified": True,
            "switched_project_name": "switch-lab",
            "project_switch_isolated": True,
            "switched_project_first_lesson_verified": True,
            "original_project_progress_restored": True,
            "lesson_count": 5,
            "evidence_lesson_count": 5,
            "evidence_reference_count": 5,
            "first_lesson_detail_reference_count": 1,
            "project_runtime_expected": True,
            "project_runtime_attempts_verified": True,
            "project_runtime_attempt_count": 1,
            "project_runtime_lesson_ids": ["lesson-1#0"],
            "replay_file": "app.py",
            "replay_line": 1,
        }),
        encoding="utf-8",
    )

    report = validate_real_project_ui(report_path, project.resolve())

    assert report["real_project"] is True


def test_real_project_ui_report_rejects_runtime_without_lesson_owner(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    report_path = tmp_path / "report.json"
    report_path.write_text(
        json.dumps({
            "project_name": "project",
            "project_path": str(project),
            "real_project": True,
            "initial_model_picker_verified": True,
            "initial_model_catalog_count": 1,
            "initial_model_provider": "relay",
            "initial_model": "openai/debrief-qa-learning",
            "initial_model_max_output_tokens": 2048,
            "empty_agent_state_verified": True,
            "agent_project_entry_verified": True,
            "agent_project_entry_agent": "codex",
            "agent_project_entry_name": "project",
            "agent_project_imported": True,
            "agent_return_verified": True,
            "project_switch_verified": True,
            "switched_project_name": "switch-lab",
            "project_switch_isolated": True,
            "switched_project_first_lesson_verified": True,
            "original_project_progress_restored": True,
            "lesson_count": 5,
            "evidence_lesson_count": 5,
            "evidence_reference_count": 5,
            "first_lesson_detail_reference_count": 1,
            "project_runtime_expected": True,
            "project_runtime_attempts_verified": True,
            "project_runtime_attempt_count": 1,
            "project_runtime_lesson_ids": [],
            "replay_file": "app.py",
            "replay_line": 1,
        }),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="project-and-lesson-owned"):
        validate_real_project_ui(report_path, project.resolve())


def test_real_project_ui_report_accepts_honest_non_python_runtime_boundary(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.js").write_text("console.log('ready');\n", encoding="utf-8")
    report_path = tmp_path / "journey.json"
    report_path.write_text(
        json.dumps({
            "real_project": True,
            "project_path": str(project),
            "initial_model_picker_verified": True,
            "initial_model_catalog_count": 1,
            "initial_model_provider": "relay",
            "initial_model": "openai/debrief-qa-learning",
            "initial_model_max_output_tokens": 2048,
            "empty_agent_state_verified": True,
            "agent_project_entry_verified": True,
            "agent_project_entry_agent": "codex",
            "agent_project_entry_name": "project",
            "agent_project_imported": True,
            "agent_return_verified": True,
            "project_switch_verified": True,
            "switched_project_name": "switch-lab",
            "project_switch_isolated": True,
            "switched_project_first_lesson_verified": True,
            "original_project_progress_restored": True,
            "lesson_count": 5,
            "evidence_lesson_count": 5,
            "evidence_reference_count": 5,
            "first_lesson_detail_reference_count": 1,
            "project_runtime_expected": False,
            "project_runtime_attempts_verified": False,
            "project_runtime_not_applicable_verified": True,
            "project_runtime_attempt_count": 0,
            "project_runtime_lesson_ids": [],
            "replay_file": "main.js",
            "replay_line": 1,
        }),
        encoding="utf-8",
    )

    report = validate_real_project_ui(report_path, project.resolve())

    assert report["project_runtime_not_applicable_verified"] is True


def test_repair_evidence_requires_runtime_receipt_for_python() -> None:
    with pytest.raises(RuntimeError, match="did not carry sandbox runtime evidence"):
        _validate_repair_runtime_evidence(
            [{"retry_request": True, "runtime_evidence": False}],
            runtime_expected=True,
        )


def test_repair_evidence_rejects_false_runtime_receipt_for_non_python() -> None:
    with pytest.raises(RuntimeError, match="carried false sandbox runtime evidence"):
        _validate_repair_runtime_evidence(
            [{"retry_request": True, "runtime_evidence": True}],
            runtime_expected=False,
        )


def test_real_project_ui_report_rejects_skipped_initial_model_picker(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print('ready')\n", encoding="utf-8")
    report_path = tmp_path / "journey.json"
    report_path.write_text(
        json.dumps({
            "real_project": True,
            "project_path": str(project),
            "lesson_count": 5,
            "evidence_lesson_count": 5,
            "evidence_reference_count": 5,
            "first_lesson_detail_reference_count": 1,
            "replay_file": "app.py",
            "replay_line": 1,
        }),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="skipped the initial model picker"):
        validate_real_project_ui(report_path, project.resolve())


def test_real_project_ui_report_rejects_synthetic_project(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    report_path = tmp_path / "journey.json"
    report_path.write_text(
        json.dumps({"real_project": False, "project_path": str(project)}),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="synthetic project"):
        validate_real_project_ui(report_path, project.resolve())

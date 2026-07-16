from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]


def _run(
    marker: Path,
    reports: Path,
    output: Path,
    *,
    processes: tuple[str, ...] = ("debrief",),
) -> subprocess.CompletedProcess[str]:
    process_args = [item for process in processes for item in ("--process", process)]
    return subprocess.run(
        [
            ".venv/bin/python",
            "scripts/check-new-macos-crashes.py",
            "--marker",
            str(marker),
            *process_args,
            "--expected-build",
            "876",
            "--reports-root",
            str(reports),
            "--output",
            str(output),
            "--settle-seconds",
            "0",
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_native_crash_gate_ignores_reports_that_predate_the_marker(tmp_path: Path) -> None:
    reports = tmp_path / "DiagnosticReports"
    reports.mkdir()
    old_report = reports / "debrief-2026-07-16-130456.ips"
    old_report.write_text('{"app_name":"debrief","build_version":"847"}\n', encoding="utf-8")
    marker = tmp_path / "gate.marker"
    marker.write_text("build=876\n", encoding="utf-8")
    marker_ns = time.time_ns()
    os.utime(old_report, ns=(marker_ns - 10_000, marker_ns - 10_000))
    os.utime(marker, ns=(marker_ns, marker_ns))
    output = tmp_path / "gate.json"

    result = _run(marker, reports, output)

    assert result.returncode == 0, result.stdout
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["passed"] is True
    assert data["processes"] == ["debrief"]
    assert data["expected_build"] == "876"
    assert data["new_crash_reports"] == []


def test_native_crash_gate_fails_on_a_new_report_and_keeps_metadata(tmp_path: Path) -> None:
    reports = tmp_path / "DiagnosticReports"
    retired = reports / "Retired"
    retired.mkdir(parents=True)
    marker = tmp_path / "gate.marker"
    marker.write_text("build=876\n", encoding="utf-8")
    marker_ns = time.time_ns()
    os.utime(marker, ns=(marker_ns, marker_ns))
    report = retired / "debrief-2026-07-17-030000.ips"
    report.write_text(
        json.dumps({
            "app_name": "debrief",
            "timestamp": "2026-07-17 03:00:00.00 +0800",
            "build_version": "876",
            "incident_id": "incident-876",
        }) + "\n",
        encoding="utf-8",
    )
    os.utime(report, ns=(marker_ns + 10_000, marker_ns + 10_000))
    output = tmp_path / "gate.json"

    result = _run(marker, reports, output)

    assert result.returncode == 1
    assert "native crash gate failed" in result.stdout
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["passed"] is False
    assert data["new_crash_reports"] == [{
        "path": str(report.resolve()),
        "process": "debrief",
        "timestamp": "2026-07-17 03:00:00.00 +0800",
        "build": "876",
        "incident_id": "incident-876",
        "expected_build": "876",
        "expected_build_match": True,
    }]


def test_native_crash_gate_ignores_other_processes(tmp_path: Path) -> None:
    reports = tmp_path / "DiagnosticReports"
    reports.mkdir()
    marker = tmp_path / "gate.marker"
    marker.write_text("build=876\n", encoding="utf-8")
    marker_ns = time.time_ns()
    os.utime(marker, ns=(marker_ns, marker_ns))
    other = reports / "other-app-2026-07-17.ips"
    other.write_text('{"app_name":"other-app"}\n', encoding="utf-8")
    os.utime(other, ns=(marker_ns + 10_000, marker_ns + 10_000))
    output = tmp_path / "gate.json"

    result = _run(marker, reports, output)

    assert result.returncode == 0, result.stdout
    assert json.loads(output.read_text(encoding="utf-8"))["passed"] is True


def test_native_crash_gate_explicitly_covers_the_exercise_worker(tmp_path: Path) -> None:
    reports = tmp_path / "DiagnosticReports"
    reports.mkdir()
    marker = tmp_path / "gate.marker"
    marker.write_text("build=879\n", encoding="utf-8")
    marker_ns = time.time_ns()
    os.utime(marker, ns=(marker_ns, marker_ns))
    worker_report = reports / "debrief-exercise-worker-2026-07-17.ips"
    worker_report.write_text(
        json.dumps({
            "app_name": "debrief-exercise-worker",
            "build_version": "879",
            "incident_id": "worker-879",
        }) + "\n",
        encoding="utf-8",
    )
    os.utime(worker_report, ns=(marker_ns + 10_000, marker_ns + 10_000))
    output = tmp_path / "gate.json"

    result = _run(
        marker,
        reports,
        output,
        processes=("debrief", "debrief-exercise-worker"),
    )

    assert result.returncode == 1
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["processes"] == ["debrief", "debrief-exercise-worker"]
    assert data["new_crash_reports"][0]["process"] == "debrief-exercise-worker"

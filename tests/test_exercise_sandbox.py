from __future__ import annotations

import subprocess
import sys
import platform
from threading import Event, Timer
from pathlib import Path

from debrief.engine import exercise_sandbox


def test_source_runner_executes_inside_real_macos_sandbox() -> None:
    if platform.system() != "Darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        return

    result = exercise_sandbox.run_exercise_code("print(6 * 7)\n", timeout=2.0)

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "42\n"


def test_validator_blocks_common_keyword_filter_bypasses() -> None:
    assert exercise_sandbox.validate_exercise_code("import os\n") == "os"
    assert exercise_sandbox.validate_exercise_code("from pathlib import Path\n") == "pathlib"
    assert exercise_sandbox.validate_exercise_code("getattr(object, 'x')\n") == "getattr"
    assert exercise_sandbox.validate_exercise_code("print((1).__class__)\n") == "__class__"
    assert exercise_sandbox.validate_exercise_code("open('secret.txt').read()\n") == "open"
    assert exercise_sandbox.validate_exercise_code("import math, json\nprint(math.sqrt(9))\n") is None


def test_macos_profile_denies_by_default_and_only_writes_to_work_dir(tmp_path) -> None:
    executable = Path("/Applications/debrief.app/Contents/MacOS/debrief")
    profile = exercise_sandbox.macos_sandbox_profile(executable, tmp_path)

    assert "(deny default)" in profile
    assert "(allow network" not in profile
    assert f'(allow file-write* (subpath "{tmp_path}"))' in profile
    assert '(subpath "/Applications/debrief.app")' in profile
    assert '(literal "/")' in profile
    assert '(subpath "/")' not in profile
    assert '(literal "/Applications")' in profile
    assert '(subpath "/Applications")' not in profile
    assert '(subpath "/Users")' not in profile


def test_packaged_command_uses_internal_worker_inside_macos_sandbox(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(exercise_sandbox.sys, "executable", "/Applications/debrief.app/Contents/MacOS/debrief")
    command = exercise_sandbox.build_exercise_command(tmp_path / "exercise.py", tmp_path)

    assert command[0] == "/usr/bin/sandbox-exec"
    assert "(deny default)" in command[2]
    assert command[-3:] == [
        "/Applications/debrief.app/Contents/MacOS/debrief-exercise-worker",
        "--run",
        str(tmp_path / "exercise.py"),
    ]

    probe = exercise_sandbox.build_sandbox_probe_command(tmp_path / "outside.txt", tmp_path / "worker")
    assert probe[0] == "/usr/bin/sandbox-exec"
    assert probe[-3:] == [
        "/Applications/debrief.app/Contents/MacOS/debrief-exercise-worker",
        "--probe",
        str(tmp_path / "outside.txt"),
    ]

    environment = exercise_sandbox._worker_environment(tmp_path)
    assert environment["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert "_PYI_ARCHIVE_FILE" not in environment


def test_internal_worker_executes_safe_code_and_rejects_unsafe_import(tmp_path) -> None:
    safe = tmp_path / "safe.py"
    safe.write_text("import math\nprint(int(math.sqrt(81)))\n", encoding="utf-8")
    safe_run = subprocess.run(
        [sys.executable, "-I", "-m", "debrief.engine.exercise_sandbox", "--worker", str(safe)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert safe_run.returncode == 0
    assert safe_run.stdout == "9\n"

    unsafe = tmp_path / "unsafe.py"
    unsafe.write_text("from pathlib import Path\nprint(Path.home())\n", encoding="utf-8")
    unsafe_run = subprocess.run(
        [sys.executable, "-I", "-m", "debrief.engine.exercise_sandbox", "--worker", str(unsafe)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert unsafe_run.returncode == 126
    assert "pathlib" in unsafe_run.stderr


def test_parent_runner_sanitizes_secrets_and_collects_bounded_result(monkeypatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "do-not-inherit")
    monkeypatch.setattr(
        exercise_sandbox,
        "build_exercise_command",
        lambda script_path, _work_dir: [
            sys.executable,
            "-I",
            "-m",
            "debrief.engine.exercise_sandbox",
            "--worker",
            str(script_path),
        ],
    )
    result = exercise_sandbox.run_exercise_code(
        "import math\nprint(int(math.sqrt(49)))\n",
        timeout=2.0,
    )

    assert result.exit_code == 0
    assert result.stdout == "7\n"
    assert result.stderr == ""
    assert "DEEPSEEK_API_KEY" not in exercise_sandbox._worker_environment(Path("/tmp"))


def test_parent_runner_fails_closed_when_macos_sandbox_cannot_start(monkeypatch) -> None:
    monkeypatch.setattr(
        exercise_sandbox,
        "build_exercise_command",
        lambda _script_path, _work_dir: [
            sys.executable,
            "-c",
            "import sys; print('sandbox-exec: sandbox_apply: denied', file=sys.stderr); sys.exit(71)",
        ],
    )

    result = exercise_sandbox.run_exercise_code("print('never runs')", timeout=2.0)

    assert result.exit_code == 125
    assert result.stderr.startswith("sandbox-exec:")


def test_parent_runner_cancels_active_child(monkeypatch) -> None:
    monkeypatch.setattr(
        exercise_sandbox,
        "build_exercise_command",
        lambda *_args: [sys.executable, "-c", "import time; time.sleep(60)"],
    )
    stop_event = Event()
    timer = Timer(0.1, stop_event.set)
    timer.start()
    try:
        result = exercise_sandbox.run_exercise_code(
            "print('never completes')",
            timeout=5.0,
            stop_event=stop_event,
        )
    finally:
        timer.cancel()

    assert result.exit_code == 130
    assert result.stderr == "练习已取消"
    assert result.elapsed_ms < 2000


def test_packaged_sandbox_smoke_requires_safe_expected_output(monkeypatch) -> None:
    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout: exercise_sandbox.ExerciseRunResult(0, "12\n", "", 14),
    )
    monkeypatch.setattr(exercise_sandbox, "run_sandbox_boundary_probe", lambda: (True, "passed"))
    assert exercise_sandbox.run_packaged_sandbox_smoke() == 0

    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout: exercise_sandbox.ExerciseRunResult(125, "", "sandbox unavailable", 2),
    )
    assert exercise_sandbox.run_packaged_sandbox_smoke() == 1

    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout: exercise_sandbox.ExerciseRunResult(0, "12\n", "", 14),
    )
    monkeypatch.setattr(exercise_sandbox, "run_sandbox_boundary_probe", lambda: (False, "network allowed"))
    assert exercise_sandbox.run_packaged_sandbox_smoke() == 1


def test_boundary_probe_worker_fails_without_an_os_sandbox(tmp_path) -> None:
    sentinel = tmp_path / "outside.txt"
    sentinel.write_text("visible", encoding="utf-8")

    assert exercise_sandbox.run_sandbox_probe_worker(sentinel) == 1

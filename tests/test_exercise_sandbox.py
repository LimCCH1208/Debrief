from __future__ import annotations

import subprocess
import sys
import platform
from threading import Event, Timer
from pathlib import Path

import pytest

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

    probe = exercise_sandbox.build_sandbox_probe_command(
        tmp_path / "outside.txt",
        tmp_path / "worker",
        43123,
    )
    assert probe[0] == "/usr/bin/sandbox-exec"
    assert probe[-4:] == [
        "/Applications/debrief.app/Contents/MacOS/debrief-exercise-worker",
        "--probe",
        str(tmp_path / "outside.txt"),
        "43123",
    ]

    environment = exercise_sandbox._worker_environment(tmp_path)
    assert environment["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert "_PYI_ARCHIVE_FILE" not in environment


def test_packaged_linux_command_uses_bubblewrap_without_host_network(
    monkeypatch,
    tmp_path,
) -> None:
    bundle = tmp_path / "debrief"
    bundle.mkdir()
    executable = bundle / "debrief"
    worker = bundle / "debrief-exercise-worker"
    executable.touch()
    worker.touch()
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    script = work_dir / "exercise.py"
    script.write_text("print(12)\n", encoding="utf-8")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox.sys, "executable", str(executable))
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Linux")
    monkeypatch.setattr(exercise_sandbox.shutil, "which", lambda _name: "/usr/bin/bwrap")

    command = exercise_sandbox.build_exercise_command(script, work_dir)

    assert command[0] == "/usr/bin/bwrap"
    assert "--unshare-all" in command
    assert "--share-net" not in command
    assert "PYINSTALLER_RESET_ENVIRONMENT" in command
    assert ["--ro-bind", str(bundle), "/app"] == command[
        command.index(str(bundle)) - 1:command.index(str(bundle)) + 2
    ]
    assert ["--bind", str(work_dir), "/work"] == command[
        command.index(str(work_dir)) - 1:command.index(str(work_dir)) + 2
    ]
    assert command[-3:] == [
        "/app/debrief-exercise-worker",
        "--run",
        "/work/exercise.py",
    ]


def test_linux_runner_fails_closed_without_bubblewrap(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Linux")
    monkeypatch.setattr(exercise_sandbox.shutil, "which", lambda _name: None)

    with pytest.raises(exercise_sandbox.ExerciseSandboxUnavailable, match="bubblewrap"):
        exercise_sandbox.build_exercise_command(tmp_path / "exercise.py", tmp_path)


def test_windows_runner_fails_closed_until_appcontainer_is_available(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")

    with pytest.raises(exercise_sandbox.ExerciseSandboxUnavailable, match="AppContainer"):
        exercise_sandbox.build_exercise_command(tmp_path / "exercise.py", tmp_path)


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


def test_windows_packaged_contract_requires_explicit_fail_closed_result(monkeypatch) -> None:
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout: exercise_sandbox.ExerciseRunResult(
            125,
            "",
            "Windows 练习沙箱尚未接入 AppContainer",
            2,
        ),
    )

    assert exercise_sandbox.run_packaged_sandbox_contract_smoke() == 0

    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout: exercise_sandbox.ExerciseRunResult(0, "12\n", "", 14),
    )
    assert exercise_sandbox.run_packaged_sandbox_contract_smoke() == 1


def test_boundary_probe_worker_fails_without_an_os_sandbox(tmp_path) -> None:
    sentinel = tmp_path / "outside.txt"
    sentinel.write_text("visible", encoding="utf-8")

    assert exercise_sandbox.run_sandbox_probe_worker(sentinel) == 1

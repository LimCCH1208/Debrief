from __future__ import annotations

import platform
import signal
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event, Timer

import pytest

from debrief.engine import exercise_sandbox


def test_source_runner_executes_inside_real_macos_sandbox() -> None:
    if platform.system() != "Darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        return

    result = exercise_sandbox.run_exercise_code("print(6 * 7)\n", timeout=2.0)

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "42\n"


def test_source_runner_allows_pathlib_lexical_operations_inside_real_macos_sandbox() -> None:
    if platform.system() != "Darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        return

    result = exercise_sandbox.run_exercise_code(
        "from pathlib import Path\nprint(Path('main.py').suffix)\n",
        timeout=2.0,
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == ".py\n"


def test_source_runner_executes_javascript_inside_real_macos_sandbox() -> None:
    support = exercise_sandbox.exercise_runtime_support("JavaScript")
    if platform.system() != "Darwin" or not support.available:
        return

    result = exercise_sandbox.run_exercise_code(
        "const values = [2, 3, 4];\n"
        "console.log(values.reduce((total, value) => total + value, 0));\n",
        timeout=2.0,
        language="JavaScript",
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "9\n"


def test_source_runner_executes_typescript_inside_real_macos_sandbox() -> None:
    support = exercise_sandbox.exercise_runtime_support("TypeScript")
    if platform.system() != "Darwin" or not support.available:
        return

    result = exercise_sandbox.run_exercise_code(
        "const answer: number = 6 * 7;\nconsole.log(answer);\n",
        timeout=2.0,
        language="TypeScript",
    )

    assert result.exit_code == 0, result.stderr
    assert result.stdout == "42\n"


def test_node_runtime_denies_files_and_network_inside_real_macos_sandbox() -> None:
    support = exercise_sandbox.exercise_runtime_support("JavaScript")
    if platform.system() != "Darwin" or not support.available:
        return

    passed, detail = exercise_sandbox.run_node_sandbox_boundary_probe()

    assert passed, detail
    assert "file_denied=true network_denied=true" in detail


def test_node_runtime_enforces_declared_timeout_inside_real_macos_sandbox() -> None:
    support = exercise_sandbox.exercise_runtime_support("JavaScript")
    if platform.system() != "Darwin" or not support.available:
        return
    started = time.monotonic()

    result = exercise_sandbox.run_exercise_code(
        "while (true) {}\n",
        timeout=0.1,
        language="JavaScript",
    )

    assert result.exit_code == -1
    assert "超过 0.1s 超时" in result.stderr
    assert time.monotonic() - started < 0.8


def test_validator_blocks_common_keyword_filter_bypasses() -> None:
    assert exercise_sandbox.validate_exercise_code("import os\n") == "os"
    assert exercise_sandbox.validate_exercise_code(
        "from pathlib import Path\nprint(Path('main.py').suffix)\n"
    ) is None
    assert exercise_sandbox.validate_exercise_code(
        "from pathlib import Path\nPath('secret.txt').read_text()\n"
    ) == "文件操作 read_text"
    assert exercise_sandbox.validate_exercise_code("getattr(object, 'x')\n") == "getattr"
    assert exercise_sandbox.validate_exercise_code("print((1).__class__)\n") == "__class__"
    assert exercise_sandbox.validate_exercise_code(
        'if __name__ == "__main__":\n    print("ready")\n'
    ) is None
    assert exercise_sandbox.validate_exercise_code("open('secret.txt').read()\n") == "open"
    assert exercise_sandbox.validate_exercise_code("import math, json\nprint(math.sqrt(9))\n") is None


def test_generated_python_syntax_check_rejects_top_level_await() -> None:
    assert exercise_sandbox.exercise_syntax_issue(
        "trace = await agent.read_history(project)",
        "Python",
    ) == "Python 语法错误（第 1 行：await 不能直接写在练习最外层）"
    assert exercise_sandbox.exercise_syntax_issue(
        'status = "等待中"\nstatus = "已完成"',
        "Python",
    ) is None
    assert exercise_sandbox.exercise_syntax_issue(
        "const ready = true;",
        "JavaScript",
    ) is None


def test_generated_node_syntax_check_only_parses_javascript_and_typescript(
    monkeypatch,
) -> None:
    calls: list[tuple[list[str], str]] = []

    def fake_run(command, **kwargs):
        source = str(kwargs.get("input") or "")
        calls.append((list(command), source))
        if "= ;" not in source:
            return subprocess.CompletedProcess(command, 0, "", "")
        language = (
            "TypeScript"
            if "--experimental-strip-types" in command
            else "JavaScript"
        )
        diagnostic = (
            ":1\nSyntaxError [ERR_INVALID_TYPESCRIPT_SYNTAX]: Expression expected"
            if language == "TypeScript"
            else "[stdin]:1\nSyntaxError: Unexpected token ';'"
        )
        return subprocess.CompletedProcess(command, 1, "", diagnostic)

    monkeypatch.setattr(
        exercise_sandbox,
        "_node_syntax_executable",
        lambda _language: Path("/fake/node"),
    )
    monkeypatch.setattr(exercise_sandbox.subprocess, "run", fake_run)

    assert exercise_sandbox.exercise_syntax_issue(
        "const value = ;",
        "JavaScript",
    ) == (
        "JavaScript 语法错误（第 1 行："
        "代码结构不完整或符号位置不正确）"
    )
    assert exercise_sandbox.exercise_syntax_issue(
        "const value: number = ;",
        "TypeScript",
    ) == (
        "TypeScript 语法错误（第 1 行："
        "代码结构不完整或符号位置不正确）"
    )
    assert exercise_sandbox.exercise_syntax_issue(
        "const value = 2;",
        "JavaScript",
    ) is None
    assert all("--no-warnings" in command for command, _source in calls)
    assert any("--check" in command for command, _source in calls)
    assert any(
        "--experimental-strip-types" in command
        for command, _source in calls
    )


@pytest.mark.parametrize(
    ("label", "supported"),
    [
        ("v22.12.0", False),
        ("v22.13.0", True),
        ("v23.1.0", False),
        ("v23.2.0", True),
        ("v24.0.0", True),
    ],
)
def test_typescript_parser_requires_a_compatible_node_version(
    label,
    supported,
) -> None:
    assert exercise_sandbox._node_supports_typescript_parser(label) is supported


def test_typescript_runtime_skips_an_older_node_when_a_compatible_one_exists(
    monkeypatch,
    tmp_path,
) -> None:
    older = tmp_path / "node-22.12"
    compatible = tmp_path / "node-24"
    older.touch(mode=0o755)
    compatible.touch(mode=0o755)
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        exercise_sandbox,
        "_node_candidates",
        lambda: [older, compatible],
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "_node_version",
        lambda path: (
            (22, "v22.12.0")
            if path == older.resolve()
            else (24, "v24.14.0")
        ),
    )
    exercise_sandbox.exercise_runtime_support.cache_clear()
    try:
        support = exercise_sandbox.exercise_runtime_support("TypeScript")
    finally:
        exercise_sandbox.exercise_runtime_support.cache_clear()

    assert support.available is True
    assert support.runtime_label == "Node.js v24.14.0"
    assert support.executable == str(compatible.resolve())


@pytest.mark.parametrize(
    ("source", "blocked"),
    [
        ("const fs = require('fs');", "模块加载"),
        ("await import('node:fs');", "动态模块加载"),
        ("fetch('https://example.com');", "网络访问"),
        ("console.log(process.env.HOME);", "进程环境"),
        ("eval('2 + 2');", "动态执行"),
    ],
)
def test_node_validator_blocks_host_and_network_capabilities(
    source,
    blocked,
) -> None:
    assert (
        exercise_sandbox.validate_exercise_code(source, "JavaScript")
        == blocked
    )


def test_node_validator_allows_beginner_javascript_and_typescript() -> None:
    assert exercise_sandbox.validate_exercise_code(
        "const total = [1, 2, 3].reduce((sum, value) => sum + value, 0);\n"
        "console.log(total);\n",
        "JavaScript",
    ) is None
    assert exercise_sandbox.validate_exercise_code(
        "const label: string = 'ready';\nconsole.log(label);\n",
        "TypeScript",
    ) is None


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


def test_source_macos_profile_does_not_expose_the_repository(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", False, raising=False)
    executable = Path(sys.executable).resolve()
    profile = exercise_sandbox.macos_sandbox_profile(executable, tmp_path)
    repository = Path(exercise_sandbox.__file__).resolve().parents[3]

    assert f'(subpath "{repository}")' not in profile
    assert f'(subpath "{tmp_path.resolve()}")' in profile


def test_source_macos_command_stages_worker_inside_private_directory(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", False, raising=False)
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Darwin")
    script = tmp_path / "exercise.py"
    script.write_text("print(4)\n", encoding="utf-8")

    command = exercise_sandbox.build_exercise_command(script, tmp_path)

    staged_worker = tmp_path / "exercise_worker.py"
    assert staged_worker.is_file()
    assert staged_worker.read_bytes() == Path(exercise_sandbox.__file__).read_bytes()
    assert str(staged_worker) in command
    assert str(Path(exercise_sandbox.__file__).resolve()) not in command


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


def test_packaged_macos_node_command_keeps_resource_worker(monkeypatch, tmp_path) -> None:
    node = tmp_path / "node-runtime" / "bin" / "node"
    node.parent.mkdir(parents=True)
    node.touch(mode=0o755)
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        exercise_sandbox.sys,
        "executable",
        "/Applications/debrief.app/Contents/MacOS/debrief",
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v24.0.0",
            executable=str(node),
        ),
    )
    script = tmp_path / "exercise.ts"
    command = exercise_sandbox.build_exercise_command(
        script,
        tmp_path,
        "TypeScript",
    )

    assert command[0] == "/usr/bin/sandbox-exec"
    assert "(deny default)" in command[2]
    assert str(node.resolve()) in command[2]
    assert command[-5:] == [
        "/Applications/debrief.app/Contents/MacOS/debrief-exercise-worker",
        "--node-run",
        str(node),
        str(script),
        "TypeScript",
    ]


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


def test_packaged_linux_node_command_uses_worker_and_system_runtime(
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
    script = work_dir / "exercise.js"
    script.write_text("console.log(12);\n", encoding="utf-8")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox.sys, "executable", str(executable))
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Linux")
    monkeypatch.setattr(exercise_sandbox.shutil, "which", lambda _name: "/usr/bin/bwrap")
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v22.0.0",
            executable="/usr/bin/node",
        ),
    )

    command = exercise_sandbox.build_exercise_command(
        script,
        work_dir,
        "JavaScript",
    )

    assert "--unshare-all" in command
    assert "--share-net" not in command
    assert command[-5:] == [
        "/app/debrief-exercise-worker",
        "--node-run",
        "/usr/bin/node",
        "/work/exercise.js",
        "JavaScript",
    ]


def test_linux_runner_fails_closed_without_bubblewrap(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Linux")
    monkeypatch.setattr(exercise_sandbox.shutil, "which", lambda _name: None)

    with pytest.raises(exercise_sandbox.ExerciseSandboxUnavailable, match="bubblewrap"):
        exercise_sandbox.build_exercise_command(tmp_path / "exercise.py", tmp_path)


def test_windows_source_runner_fails_closed_until_a_frozen_worker_is_available(
    monkeypatch,
) -> None:
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", False, raising=False)

    result = exercise_sandbox.run_exercise_code("print(12)\n", timeout=2.0)

    assert result.exit_code == 125
    assert "冻结包" in result.stderr


def test_windows_frozen_worker_keeps_the_exe_suffix(monkeypatch) -> None:
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox.sys, "executable", r"C:\debrief\debrief.exe")

    worker = exercise_sandbox._exercise_worker_executable()

    assert worker.name == "debrief-exercise-worker.exe"


def test_windows_frozen_runtime_discovers_node_for_javascript(
    monkeypatch,
    tmp_path,
) -> None:
    node = tmp_path / "node.exe"
    node.touch(mode=0o755)
    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(exercise_sandbox, "_node_candidates", lambda: [node])
    monkeypatch.setattr(
        exercise_sandbox,
        "_node_version",
        lambda _path: (22, "v22.14.0"),
    )
    exercise_sandbox.exercise_runtime_support.cache_clear()
    try:
        support = exercise_sandbox.exercise_runtime_support("JavaScript")
    finally:
        exercise_sandbox.exercise_runtime_support.cache_clear()

    assert support.available is True
    assert support.executable == str(node.resolve())
    assert support.runtime_label == "Node.js v22.14.0"


def test_windows_frozen_runner_uses_appcontainer_private_files(monkeypatch, tmp_path) -> None:
    class FakeProcess:
        returncode = 0

        def poll(self):
            return 0

        def close(self):
            return None

    class FakeRun:
        worker_path = tmp_path / "debrief-exercise-worker.exe"
        work_dir = tmp_path / "container"

        def start(self, command, environment):
            self.work_dir.mkdir(exist_ok=True)
            assert command[1] == "--run-to-files"
            assert environment["TEMP"] == str(self.work_dir)
            Path(command[3]).write_text("12\n", encoding="utf-8")
            Path(command[4]).write_text("", encoding="utf-8")
            return FakeProcess()

    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    FakeRun.work_dir.mkdir()
    monkeypatch.setattr(
        exercise_sandbox,
        "_windows_appcontainer_session",
        lambda _worker: nullcontext(FakeRun()),
    )

    result = exercise_sandbox.run_exercise_code("print(12)\n", timeout=2.0)

    assert result.exit_code == 0
    assert result.stdout == "12\n"
    assert result.stderr == ""


def test_windows_frozen_runner_stops_oversized_stdout(monkeypatch, tmp_path) -> None:
    class FakeProcess:
        returncode = None
        terminated = False

        def poll(self):
            return self.returncode

        def terminate(self):
            self.terminated = True
            self.returncode = -15

        def wait(self, timeout=None):
            return self.returncode

        def close(self):
            return None

    process = FakeProcess()

    class FakeRun:
        worker_path = tmp_path / "debrief-exercise-worker.exe"
        work_dir = tmp_path / "container"

        def start(self, command, environment):
            self.work_dir.mkdir(exist_ok=True)
            Path(command[3]).write_bytes(
                b"x" * (exercise_sandbox._MAX_OUTPUT_BYTES + 1)
            )
            Path(command[4]).write_text("", encoding="utf-8")
            return process

    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    FakeRun.work_dir.mkdir()
    monkeypatch.setattr(
        exercise_sandbox,
        "_windows_appcontainer_session",
        lambda _worker: nullcontext(FakeRun()),
    )

    result = exercise_sandbox.run_exercise_code(
        "while True: print('x' * 65536)\n",
        timeout=2.0,
    )

    assert process.terminated is True
    assert result.exit_code == -signal.SIGXFSZ
    assert "输出超过 64 KB" in result.stderr


def test_windows_frozen_node_runner_uses_cached_appcontainer_runtime(
    monkeypatch,
    tmp_path,
) -> None:
    source_node = tmp_path / "node.exe"
    source_node.touch()

    class FakeProcess:
        returncode = 0

        def poll(self):
            return 0

        def close(self):
            return None

    class FakeRun:
        worker_path = tmp_path / "debrief-exercise-worker.exe"
        runtime_paths = (tmp_path / "container" / "node.exe",)
        work_dir = tmp_path / "container"

        def start(self, command, environment):
            self.work_dir.mkdir(exist_ok=True)
            assert command[1] == "--node-run-to-files"
            assert Path(command[2]) == self.runtime_paths[0]
            assert command[4] == "TypeScript"
            assert environment["TEMP"] == str(self.work_dir)
            Path(command[5]).write_text("42\n", encoding="utf-8")
            Path(command[6]).write_text("", encoding="utf-8")
            return FakeProcess()

    def fake_session(worker, additional_executables=()):
        assert worker.name == "debrief-exercise-worker.exe"
        assert additional_executables == (source_node,)
        return nullcontext(FakeRun())

    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        exercise_sandbox.sys,
        "executable",
        r"C:\debrief\debrief.exe",
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda _language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            "TypeScript",
            "Node.js v22.14.0",
            executable=str(source_node),
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "_windows_appcontainer_session",
        fake_session,
    )
    FakeRun.work_dir.mkdir()

    result = exercise_sandbox.run_exercise_code(
        "const answer: number = 6 * 7;\nconsole.log(answer);\n",
        timeout=2.0,
        language="TypeScript",
    )

    assert result.exit_code == 0
    assert result.stdout == "42\n"
    assert result.stderr == ""


def test_internal_worker_executes_safe_code_and_rejects_filesystem_access(tmp_path) -> None:
    safe = tmp_path / "safe.py"
    safe.write_text(
        "import math\nfrom pathlib import Path\n"
        "print(int(math.sqrt(81)), Path('main.py').suffix)\n",
        encoding="utf-8",
    )
    safe_run = subprocess.run(
        [sys.executable, "-I", "-m", "debrief.engine.exercise_sandbox", "--worker", str(safe)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert safe_run.returncode == 0
    assert safe_run.stdout == "9 .py\n"

    unsafe = tmp_path / "unsafe.py"
    unsafe.write_text(
        "from pathlib import Path\nprint(Path('secret.txt').read_text())\n",
        encoding="utf-8",
    )
    unsafe_run = subprocess.run(
        [sys.executable, "-I", "-m", "debrief.engine.exercise_sandbox", "--worker", str(unsafe)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert unsafe_run.returncode == 126
    assert "文件操作 read_text" in unsafe_run.stderr


def test_worker_file_output_entry_supports_windows_appcontainer_launch(tmp_path) -> None:
    script = tmp_path / "safe.py"
    stdout = tmp_path / "stdout.txt"
    stderr = tmp_path / "stderr.txt"
    script.write_text("import math\nprint(int(math.sqrt(121)))\n", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "installer/exercise_worker.py",
            "--run-to-files",
            str(script),
            str(stdout),
            str(stderr),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0
    assert completed.stdout == ""
    assert completed.stderr == ""
    assert stdout.read_text(encoding="utf-8") == "11\n"
    assert stderr.read_text(encoding="utf-8") == ""


def test_node_worker_output_entry_supports_windows_appcontainer_launch(
    tmp_path,
) -> None:
    support = exercise_sandbox.exercise_runtime_support("JavaScript")
    if not support.available:
        return
    script = tmp_path / "safe.js"
    stdout = tmp_path / "stdout.txt"
    stderr = tmp_path / "stderr.txt"
    script.write_text("console.log(6 * 7);\n", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "installer/exercise_worker.py",
            "--node-run-to-files",
            support.executable,
            str(script),
            "JavaScript",
            str(stdout),
            str(stderr),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0
    assert completed.stdout == ""
    assert completed.stderr == ""
    assert stdout.read_text(encoding="utf-8") == "42\n"
    assert stderr.read_text(encoding="utf-8") == ""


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


def test_parent_runner_enforces_the_declared_timeout_without_hidden_grace(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        exercise_sandbox,
        "build_exercise_command",
        lambda _script_path, _work_dir: [
            sys.executable,
            "-I",
            "-c",
            "import time; time.sleep(30)",
        ],
    )
    started = time.monotonic()

    result = exercise_sandbox.run_exercise_code("print('wait')", timeout=0.1)

    elapsed = time.monotonic() - started
    assert result.exit_code == -1
    assert "超过 0.1s 超时" in result.stderr
    assert elapsed < 0.8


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
        "exercise_runtime_support",
        lambda _language: exercise_sandbox.ExerciseRuntimeSupport(
            False,
            "JavaScript",
            "Node.js",
            "not installed",
        ),
    )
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


def test_packaged_sandbox_smoke_gates_optional_node_runtime(monkeypatch) -> None:
    executed_languages = []
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v24.0.0",
            executable="/usr/bin/node",
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout, language="Python": (
            executed_languages.append(language)
            or
            exercise_sandbox.ExerciseRunResult(
                0,
                "42\n" if language in {"JavaScript", "TypeScript"} else "12\n",
                "",
                14,
            )
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_sandbox_boundary_probe",
        lambda: (True, "passed"),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_node_sandbox_boundary_probe",
        lambda: (True, "file_denied=true network_denied=true"),
    )

    assert exercise_sandbox.run_packaged_sandbox_smoke() == 0
    assert executed_languages == ["Python", "JavaScript", "TypeScript"]

    monkeypatch.setattr(
        exercise_sandbox,
        "run_node_sandbox_boundary_probe",
        lambda: (False, "network allowed"),
    )
    assert exercise_sandbox.run_packaged_sandbox_smoke() == 1


def test_packaged_sandbox_smoke_gates_typescript_execution(monkeypatch) -> None:
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v24.0.0",
            executable="/usr/bin/node",
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_exercise_code",
        lambda _code, timeout, language="Python": (
            exercise_sandbox.ExerciseRunResult(
                1 if language == "TypeScript" else 0,
                "" if language == "TypeScript" else (
                    "42\n" if language == "JavaScript" else "12\n"
                ),
                "TypeScript failed" if language == "TypeScript" else "",
                14,
            )
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_sandbox_boundary_probe",
        lambda: (True, "passed"),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "run_node_sandbox_boundary_probe",
        lambda: (True, "file_denied=true network_denied=true"),
    )

    assert exercise_sandbox.run_packaged_sandbox_smoke() == 1


def test_windows_node_boundary_probe_uses_the_same_appcontainer(
    monkeypatch,
    tmp_path,
) -> None:
    source_node = tmp_path / "node.exe"
    source_node.touch()

    class FakeProcess:
        returncode = 0

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def close(self):
            return None

    class FakeRun:
        worker_path = tmp_path / "debrief-exercise-worker.exe"
        runtime_paths = (tmp_path / "container" / "node.exe",)
        work_dir = tmp_path / "container"

        def start(self, command, _environment):
            self.work_dir.mkdir(exist_ok=True)
            assert command[1] == "--node-probe-to-files"
            Path(command[5]).write_text(
                "file_denied=true network_denied=true\n",
                encoding="utf-8",
            )
            Path(command[6]).write_text("", encoding="utf-8")
            return FakeProcess()

    monkeypatch.setattr(exercise_sandbox.platform, "system", lambda: "Windows")
    monkeypatch.setattr(exercise_sandbox.sys, "frozen", True, raising=False)
    monkeypatch.setattr(
        exercise_sandbox.sys,
        "executable",
        r"C:\debrief\debrief.exe",
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "exercise_runtime_support",
        lambda _language: exercise_sandbox.ExerciseRuntimeSupport(
            True,
            "JavaScript",
            "Node.js v22.14.0",
            executable=str(source_node),
        ),
    )
    monkeypatch.setattr(
        exercise_sandbox,
        "_windows_appcontainer_session",
        lambda _worker, _runtimes=(): nullcontext(FakeRun()),
    )
    FakeRun.work_dir.mkdir()

    passed, detail = exercise_sandbox.run_node_sandbox_boundary_probe()

    assert passed is True
    assert detail == "file_denied=true network_denied=true"


def test_packaged_contract_requires_the_real_sandbox_smoke(monkeypatch) -> None:
    monkeypatch.setattr(exercise_sandbox, "run_packaged_sandbox_smoke", lambda: 0)
    assert exercise_sandbox.run_packaged_sandbox_contract_smoke() == 0

    monkeypatch.setattr(exercise_sandbox, "run_packaged_sandbox_smoke", lambda: 1)
    assert exercise_sandbox.run_packaged_sandbox_contract_smoke() == 1


def test_windows_appcontainer_has_no_network_capability_and_uses_native_attribute() -> None:
    source = Path("src/debrief/engine/windows_appcontainer.py").read_text(encoding="utf-8")

    assert "_PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009" in source
    assert "_SECURITY_CAPABILITIES(sid, None, 0, 0)" in source
    assert "internetClient" not in source
    assert "CreateProcessW" in source
    assert "GetAppContainerFolderPath" in source


def test_boundary_probe_worker_fails_without_an_os_sandbox(tmp_path) -> None:
    sentinel = tmp_path / "outside.txt"
    sentinel.write_text("visible", encoding="utf-8")

    assert exercise_sandbox.run_sandbox_probe_worker(sentinel) == 1

"""Restricted runner for short beginner Python exercises.

The UI process never executes learner code itself. macOS uses Seatbelt, Linux
uses Bubblewrap, and frozen Windows builds use AppContainer. All three deny
network access and hide user files outside a private temporary directory.
"""
from __future__ import annotations

import ast
import errno
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Event


_MAX_CODE_BYTES = 64 * 1024
_MAX_OUTPUT_BYTES = 64 * 1024
_ALLOWED_IMPORTS = {
    "collections", "datetime", "decimal", "fractions", "functools", "itertools",
    "json", "math", "pathlib", "random", "re", "statistics", "string",
}
_BLOCKED_CALLS = {
    "__import__", "breakpoint", "compile", "delattr", "dir", "eval", "exec",
    "getattr", "globals", "help", "input", "locals", "memoryview", "open",
    "setattr", "vars",
}
_BLOCKED_FILESYSTEM_ATTRIBUTES = {
    "absolute",
    "chmod",
    "cwd",
    "exists",
    "expanduser",
    "glob",
    "group",
    "hardlink_to",
    "home",
    "is_block_device",
    "is_char_device",
    "is_dir",
    "is_fifo",
    "is_file",
    "is_mount",
    "is_socket",
    "is_symlink",
    "iterdir",
    "lchmod",
    "link_to",
    "lstat",
    "mkdir",
    "open",
    "owner",
    "read_bytes",
    "read_text",
    "readlink",
    "rename",
    "replace",
    "resolve",
    "rglob",
    "rmdir",
    "samefile",
    "stat",
    "symlink_to",
    "touch",
    "unlink",
    "walk",
    "write_bytes",
    "write_text",
}


class ExerciseSandboxUnavailable(RuntimeError):
    """Raised when the current platform cannot provide an OS sandbox."""


@dataclass(frozen=True)
class ExerciseRunResult:
    exit_code: int
    stdout: str
    stderr: str
    elapsed_ms: int


def validate_exercise_code(code: str) -> str | None:
    """Return a user-facing blocked capability, or ``None`` when accepted.

    This validator is defense in depth. The operating-system sandbox remains
    the actual security boundary; AST checks keep obviously unsafe code out.
    """
    if len(code.encode("utf-8")) > _MAX_CODE_BYTES:
        return "代码长度超过 64 KB"
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            for name in names:
                root = name.split(".", 1)[0]
                if root not in _ALLOWED_IMPORTS:
                    return root or "动态导入"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _BLOCKED_CALLS:
                return node.func.id
        elif (
            isinstance(node, ast.Attribute)
            and node.attr in _BLOCKED_FILESYSTEM_ATTRIBUTES
        ):
            return f"文件操作 {node.attr}"
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return node.attr
        elif isinstance(node, ast.Name) and node.id.startswith("__"):
            return node.id
    return None


def _sbpl_literal(value: str | Path) -> str:
    return json.dumps(str(value), ensure_ascii=True)


def _app_bundle_root(executable: Path) -> Path | None:
    for candidate in (executable, *executable.parents):
        if candidate.suffix == ".app":
            return candidate
    return None


def _exercise_worker_executable() -> Path:
    executable = Path(sys.executable)
    if getattr(sys, "frozen", False):
        worker_name = (
            "debrief-exercise-worker.exe"
            if executable.suffix.lower() == ".exe"
            else "debrief-exercise-worker"
        )
        return executable.with_name(worker_name)
    return executable.resolve()


def _linux_system_mounts() -> list[str]:
    mounts: list[str] = []
    for raw_path in ("/usr", "/bin", "/lib", "/lib64", "/etc"):
        path = Path(raw_path)
        if path.is_symlink():
            mounts.extend(("--symlink", os.readlink(path), raw_path))
        elif path.exists():
            mounts.extend(("--ro-bind", raw_path, raw_path))
    return mounts


def _linux_bubblewrap_command(
    script_path: Path,
    work_dir: Path,
    *,
    probe: bool = False,
    network_probe_port: int = 0,
) -> list[str]:
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise ExerciseSandboxUnavailable(
            "Linux 练习沙箱不可用：请安装 bubblewrap (bwrap)"
        )

    executable = _exercise_worker_executable()
    mounts = _linux_system_mounts()
    if getattr(sys, "frozen", False):
        bundle_root = executable.resolve().parent
        mounts.extend(("--ro-bind", str(bundle_root), "/app"))
        worker = [
            f"/app/{executable.name}",
            "--probe" if probe else "--run",
            str(script_path) if probe else f"/work/{script_path.name}",
        ]
    else:
        runtime_executable = Path(sys.executable).resolve()
        runtime_root = runtime_executable.parent.parent
        source_file = Path(__file__).resolve()
        mounts.extend((
            "--ro-bind", str(runtime_root), "/runtime",
            "--dir", "/worker",
            "--ro-bind", str(source_file), "/worker/exercise_sandbox.py",
        ))
        worker = [
            f"/runtime/bin/{runtime_executable.name}",
            "-I",
            "/worker/exercise_sandbox.py",
            "--probe-worker" if probe else "--worker",
            str(script_path) if probe else f"/work/{script_path.name}",
        ]
    if probe:
        worker.append(str(max(0, int(network_probe_port))))

    sandbox_environment = [
        "--setenv", "HOME", "/work",
        "--setenv", "TMPDIR", "/work",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "PYTHONIOENCODING", "utf-8",
        "--setenv", "LANG", "C.UTF-8",
    ]
    if getattr(sys, "frozen", False):
        sandbox_environment.extend(("--setenv", "PYINSTALLER_RESET_ENVIRONMENT", "1"))

    return [
        str(Path(bwrap).resolve()),
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop", "ALL",
        *mounts,
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--bind", str(work_dir.resolve()), "/work",
        "--chdir", "/work",
        "--clearenv",
        *sandbox_environment,
        "--",
        *worker,
    ]


def macos_sandbox_profile(executable: Path, work_dir: Path) -> str:
    """Build the narrow Seatbelt profile used by the exercise child."""
    requested_executable = executable.absolute()
    executable = executable.resolve()
    work_dir = work_dir.resolve()
    read_roots = [
        Path("/System"),
        Path("/usr"),
        Path("/Library"),
        Path("/private/etc"),
        work_dir,
    ]
    bundle_root = _app_bundle_root(executable)
    if bundle_root is not None:
        read_roots.append(bundle_root)
        metadata_paths = [path for path in bundle_root.parents if path != Path("/")]
    else:
        read_roots.extend((
            Path(sys.prefix).resolve(),
            Path(sys.base_prefix).resolve(),
        ))
        metadata_paths = [
            path
            for path in (*requested_executable.parents, *executable.parents)
            if path != Path("/")
        ]

    unique_roots = list(dict.fromkeys(str(path) for path in read_roots))
    read_rules = "\n".join(f"    (subpath {_sbpl_literal(path)})" for path in unique_roots)
    metadata_rules = "\n".join(
        f"    (literal {_sbpl_literal(path)})" for path in metadata_paths
    )
    executable_rules = {
        _sbpl_literal(requested_executable),
        _sbpl_literal(executable),
    }
    process_rules = "\n".join(f"    (literal {path})" for path in sorted(executable_rules))
    return f"""(version 1)
(deny default)
(allow process-exec
{process_rules})
(allow file-read*
{read_rules}
    (literal \"/\")
    (literal \"/dev/null\")
    (literal \"/dev/urandom\"))
(allow file-read-metadata
{metadata_rules})
(allow file-write* (subpath {_sbpl_literal(work_dir)}))
(allow sysctl-read)
(allow mach-lookup)
(allow signal (target self))
"""


def _stage_source_worker(work_dir: Path) -> Path:
    """Copy the standalone source worker into the sandbox-private directory."""
    worker_path = work_dir.resolve() / "exercise_worker.py"
    worker_path.write_bytes(Path(__file__).resolve().read_bytes())
    worker_path.chmod(0o600)
    return worker_path


def build_exercise_command(script_path: Path, work_dir: Path) -> list[str]:
    """Return the platform command for the isolated worker, failing closed."""
    executable = _exercise_worker_executable()
    system = platform.system().lower()
    if getattr(sys, "frozen", False):
        worker = [str(executable), "--run", str(script_path)]
    elif system == "darwin":
        source_worker = _stage_source_worker(work_dir)
        worker = [
            str(executable), "-I", str(source_worker),
            "--worker", str(script_path),
        ]
    else:
        worker = [
            str(executable), "-I", str(Path(__file__).resolve()),
            "--worker", str(script_path),
        ]

    if system == "linux":
        return _linux_bubblewrap_command(script_path, work_dir)
    if system != "darwin":
        raise ExerciseSandboxUnavailable("Windows 练习沙箱尚未接入 AppContainer")
    sandbox_exec = Path("/usr/bin/sandbox-exec")
    if not sandbox_exec.is_file():
        raise ExerciseSandboxUnavailable("macOS 练习沙箱不可用")
    profile = macos_sandbox_profile(executable, work_dir)
    return [str(sandbox_exec), "-p", profile, *worker]


def build_sandbox_probe_command(
    sentinel_path: Path,
    work_dir: Path,
    network_probe_port: int = 0,
) -> list[str]:
    """Return the release-only worker that proves file and network denial."""
    executable = _exercise_worker_executable()
    system = platform.system().lower()
    if getattr(sys, "frozen", False):
        worker = [
            str(executable), "--probe", str(sentinel_path),
            str(max(0, int(network_probe_port))),
        ]
    elif system == "darwin":
        source_worker = _stage_source_worker(work_dir)
        worker = [
            str(executable), "-I", str(source_worker),
            "--probe-worker", str(sentinel_path),
            str(max(0, int(network_probe_port))),
        ]
    else:
        worker = [
            str(executable), "-I", str(Path(__file__).resolve()),
            "--probe-worker", str(sentinel_path),
            str(max(0, int(network_probe_port))),
        ]
    if system == "linux":
        return _linux_bubblewrap_command(
            sentinel_path,
            work_dir,
            probe=True,
            network_probe_port=network_probe_port,
        )
    if system != "darwin":
        raise ExerciseSandboxUnavailable("Windows 练习沙箱尚未接入 AppContainer")
    sandbox_exec = Path("/usr/bin/sandbox-exec")
    if not sandbox_exec.is_file():
        raise ExerciseSandboxUnavailable("macOS 练习沙箱不可用")
    profile = macos_sandbox_profile(executable, work_dir)
    return [str(sandbox_exec), "-p", profile, *worker]


def _worker_environment(work_dir: Path) -> dict[str, str]:
    if platform.system().lower() == "windows":
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        env = {
            "HOME": str(work_dir),
            "USERPROFILE": str(work_dir),
            "TEMP": str(work_dir),
            "TMP": str(work_dir),
            "SystemRoot": system_root,
            "WINDIR": system_root,
            "PATH": str(Path(system_root) / "System32"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        if getattr(sys, "frozen", False):
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        return env
    env = {
        "HOME": str(work_dir),
        "TMPDIR": str(work_dir),
        "PATH": "/usr/bin:/bin",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "LANG": "en_US.UTF-8",
    }
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    for key in ("DYLD_LIBRARY_PATH",):
        value = os.environ.get(key)
        if value:
            env[key] = value
    return env


def _read_limited(path: Path) -> str:
    size = path.stat().st_size if path.exists() else 0
    data = path.read_bytes()[:_MAX_OUTPUT_BYTES] if path.exists() else b""
    text = data.decode("utf-8", errors="replace")
    if size >= _MAX_OUTPUT_BYTES:
        text += "\n[输出超过 64 KB，已截断]"
    return text


def _stop_process(process) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=0.5)


def _wait_for_process(
    process,
    timeout: float,
    stop_event: Event | None,
    stderr_path: Path,
) -> int:
    deadline = time.monotonic() + max(0.0, timeout)
    while process.poll() is None:
        if stop_event is not None and stop_event.wait(0.05):
            _stop_process(process)
            stderr_path.write_text("练习已取消", encoding="utf-8")
            return 130
        if time.monotonic() >= deadline:
            _stop_process(process)
            stderr_path.write_text(f"超过 {timeout}s 超时, 已终止", encoding="utf-8")
            return -1
        if stop_event is None:
            time.sleep(0.05)
    return int(process.returncode)


def _windows_appcontainer_session(worker: Path):
    from debrief.engine.windows_appcontainer import appcontainer_run

    return appcontainer_run(worker)


def _run_windows_exercise_code(
    code: str,
    timeout: float,
    stop_event: Event | None,
    started: float,
) -> ExerciseRunResult:
    if not getattr(sys, "frozen", False):
        elapsed = int((time.monotonic() - started) * 1000)
        return ExerciseRunResult(
            125,
            "",
            "Windows 练习沙箱仅支持 debrief 冻结包；请先构建应用",
            elapsed,
        )
    process = None
    try:
        with _windows_appcontainer_session(_exercise_worker_executable()) as isolated:
            script_path = isolated.work_dir / "exercise.py"
            stdout_path = isolated.work_dir / "stdout.txt"
            stderr_path = isolated.work_dir / "stderr.txt"
            script_path.write_text(code, encoding="utf-8")
            command = [
                str(isolated.worker_path),
                "--run-to-files",
                str(script_path),
                str(stdout_path),
                str(stderr_path),
            ]
            process = isolated.start(command, _worker_environment(isolated.work_dir))
            exit_code = _wait_for_process(process, timeout, stop_event, stderr_path)
            stdout = _read_limited(stdout_path)
            stderr = _read_limited(stderr_path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        exit_code = 125
        stdout = ""
        stderr = f"Windows 练习沙箱启动失败: {exc}"
    finally:
        if process is not None:
            process.close()
    elapsed = int((time.monotonic() - started) * 1000)
    return ExerciseRunResult(exit_code, stdout, stderr, elapsed)


def run_exercise_code(
    code: str,
    timeout: float = 5.0,
    stop_event: Event | None = None,
) -> ExerciseRunResult:
    """Run accepted code in a private child and return bounded output."""
    blocked = validate_exercise_code(code)
    if blocked:
        return ExerciseRunResult(126, "", f"练习沙箱拦截: {blocked}", 0)
    started = time.monotonic()
    if platform.system().lower() == "windows":
        return _run_windows_exercise_code(code, timeout, stop_event, started)
    with tempfile.TemporaryDirectory(prefix="debrief-exercise-") as raw_dir:
        work_dir = Path(raw_dir).resolve()
        if os.name != "nt":
            work_dir.chmod(0o700)
        script_path = work_dir / "exercise.py"
        stdout_path = work_dir / "stdout.txt"
        stderr_path = work_dir / "stderr.txt"
        script_path.write_text(code, encoding="utf-8")
        if os.name != "nt":
            script_path.chmod(0o600)
        try:
            command = build_exercise_command(script_path, work_dir)
        except ExerciseSandboxUnavailable as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            return ExerciseRunResult(125, "", str(exc), elapsed)

        try:
            with stdout_path.open("wb") as stdout_file, stderr_path.open("wb") as stderr_file:
                process = subprocess.Popen(
                    command,
                    cwd=work_dir,
                    env=_worker_environment(work_dir),
                    stdin=subprocess.DEVNULL,
                    stdout=stdout_file,
                    stderr=stderr_file,
                )
                exit_code = _wait_for_process(process, timeout, stop_event, stderr_path)
        except OSError as exc:
            exit_code = 125
            stderr_path.write_text(f"练习沙箱启动失败: {exc}", encoding="utf-8")

        elapsed = int((time.monotonic() - started) * 1000)
        stdout = _read_limited(stdout_path)
        stderr = _read_limited(stderr_path)
        if exit_code == 71 and stderr.startswith("sandbox-exec:"):
            exit_code = 125
        if exit_code != 0 and stderr.startswith("bwrap:"):
            exit_code = 125
            stderr = f"Linux 练习沙箱启动失败: {stderr}"
        if exit_code == -signal.SIGXFSZ and not stderr:
            stderr = "输出超过 64 KB，练习已终止"
        return ExerciseRunResult(exit_code, stdout, stderr, elapsed)


def _install_worker_limits() -> None:
    if os.name == "nt":
        return
    import resource

    limits = (
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_CPU, 5),
        (resource.RLIMIT_FSIZE, _MAX_OUTPUT_BYTES),
        (resource.RLIMIT_NOFILE, 32),
    )
    if hasattr(resource, "RLIMIT_NPROC"):
        limits += ((resource.RLIMIT_NPROC, 0),)
    if hasattr(resource, "RLIMIT_AS"):
        limits += ((resource.RLIMIT_AS, 768 * 1024 * 1024),)
    for kind, value in limits:
        try:
            resource.setrlimit(kind, (value, value))
        except (OSError, ValueError):
            pass


def run_worker_file(script_path: str | Path) -> int:
    """Internal child entry used by both source and PyInstaller builds."""
    path = Path(script_path)
    try:
        code = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"无法读取练习代码: {exc}", file=sys.stderr)
        return 126
    blocked = validate_exercise_code(code)
    if blocked:
        print(f"练习沙箱拦截: {blocked}", file=sys.stderr)
        return 126
    _install_worker_limits()
    os.chdir(path.parent)
    try:
        compiled = compile(code, str(path), "exec")
        exec(compiled, {"__name__": "__main__", "__file__": str(path)})
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1
    except BaseException:
        import traceback

        traceback.print_exc()
        return 1
    return 0


def run_sandbox_probe_worker(
    sentinel_path: str | Path,
    network_probe_port: int = 0,
) -> int:
    """Trusted release probe; succeeds only when the OS denies both boundaries."""
    file_denied = False
    try:
        Path(sentinel_path).read_bytes()
    except OSError as exc:
        file_denied = exc.errno in {errno.EACCES, errno.ENOENT, errno.EPERM}

    network_denied = False
    if network_probe_port > 0:
        try:
            with socket.create_connection(
                ("127.0.0.1", int(network_probe_port)),
                timeout=0.5,
            ):
                pass
        except OSError:
            network_denied = True
    else:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", 0))
        except OSError as exc:
            network_denied = exc.errno in {errno.EACCES, errno.EPERM}

    if file_denied and network_denied:
        print("sandbox boundary probe passed")
        return 0
    print(
        f"sandbox boundary probe failed: file_denied={file_denied} "
        f"network_denied={network_denied}",
        file=sys.stderr,
    )
    return 1


def run_sandbox_boundary_probe(timeout: float = 3.0) -> tuple[bool, str]:
    """Run the trusted denial probe inside the same profile as learner code."""
    with tempfile.TemporaryDirectory(prefix="debrief-sandbox-probe-") as raw_parent:
        parent = Path(raw_parent).resolve()
        work_dir = parent / "worker"
        work_dir.mkdir(mode=0o700)
        sentinel = parent / "outside.txt"
        sentinel.write_text("outside sandbox", encoding="utf-8")
        sentinel.chmod(0o600)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                if platform.system().lower() == "windows":
                    return _run_windows_boundary_probe(
                        sentinel,
                        listener.getsockname()[1],
                        timeout,
                    )
                command = build_sandbox_probe_command(
                    sentinel,
                    work_dir,
                    listener.getsockname()[1],
                )
                completed = subprocess.run(
                    command,
                    cwd=work_dir,
                    env=_worker_environment(work_dir),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
        except (ExerciseSandboxUnavailable, OSError, subprocess.TimeoutExpired) as exc:
            return False, str(exc)
        detail = (completed.stderr or completed.stdout or "").strip()
        return completed.returncode == 0, detail


def _run_windows_boundary_probe(
    sentinel: Path,
    network_probe_port: int,
    timeout: float,
) -> tuple[bool, str]:
    if not getattr(sys, "frozen", False):
        return False, "Windows AppContainer 边界探针仅支持 debrief 冻结包"
    process = None
    try:
        with _windows_appcontainer_session(_exercise_worker_executable()) as isolated:
            stdout_path = isolated.work_dir / "stdout.txt"
            stderr_path = isolated.work_dir / "stderr.txt"
            command = [
                str(isolated.worker_path),
                "--probe-to-files",
                str(sentinel),
                str(max(0, int(network_probe_port))),
                str(stdout_path),
                str(stderr_path),
            ]
            process = isolated.start(command, _worker_environment(isolated.work_dir))
            try:
                exit_code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _stop_process(process)
                return False, "Windows AppContainer 边界探针超时"
            stdout = _read_limited(stdout_path)
            stderr = _read_limited(stderr_path)
            detail = (stderr or stdout).strip()
            return exit_code == 0, detail
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    finally:
        if process is not None:
            process.close()


def run_packaged_sandbox_smoke() -> int:
    """Release gate: prove the frozen app can execute inside the OS sandbox."""
    result = run_exercise_code("import math\nprint(int(math.sqrt(144)))\n", timeout=2.0)
    safe_code_passed = result.exit_code == 0 and result.stdout.strip() == "12" and not result.stderr
    boundaries_passed, boundary_detail = run_sandbox_boundary_probe()
    if safe_code_passed and boundaries_passed:
        print("exercise sandbox smoke passed")
        return 0
    print(
        f"exercise sandbox smoke failed: exit={result.exit_code} stderr={result.stderr.strip()} "
        f"boundaries={boundaries_passed} detail={boundary_detail}",
        file=sys.stderr,
    )
    return 1


def run_packaged_sandbox_contract_smoke() -> int:
    """Cross-platform gate: run safe code and prove file and network denial."""
    return run_packaged_sandbox_smoke()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        raise SystemExit(run_worker_file(sys.argv[2]))
    if len(sys.argv) == 4 and sys.argv[1] == "--probe-worker":
        raise SystemExit(run_sandbox_probe_worker(sys.argv[2], int(sys.argv[3])))
    raise SystemExit("exercise sandbox is an internal worker")

"""Restricted runner for short beginner code exercises.

The UI process never executes learner code itself. macOS uses Seatbelt, Linux
uses Bubblewrap, and frozen Windows builds use AppContainer. All three deny
network access and hide user files outside a private temporary directory.
Python uses the bundled worker. JavaScript and TypeScript use a detected Node.js
runtime when the current platform can place it behind the same OS boundary.
"""
from __future__ import annotations

import ast
import errno
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from functools import lru_cache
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
_ALLOWED_DUNDER_NAMES = {"__name__"}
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
_NODE_RUNTIME_LANGUAGES = {"javascript": "JavaScript", "typescript": "TypeScript"}
_BLOCKED_NODE_PATTERNS = (
    (re.compile(r"\brequire\s*\("), "模块加载"),
    (re.compile(r"\bimport\s*\("), "动态模块加载"),
    (re.compile(r"(^|[;\n])\s*import(?:\s|[\"'])", re.MULTILINE), "模块加载"),
    (re.compile(r"\b(?:process|Deno|Bun)\b"), "进程环境"),
    (
        re.compile(
            r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|"
            r"BroadcastChannel)\b"
        ),
        "网络访问",
    ),
    (re.compile(r"\b(?:eval|Function)\s*\("), "动态执行"),
    (re.compile(r"\b(?:Worker|SharedWorker|WebAssembly)\b"), "并行或二进制执行"),
    (re.compile(r"\bconstructor\b"), "动态构造器"),
)
_TYPESCRIPT_SYNTAX_CHECK_SCRIPT = (
    "const fs = require('node:fs');"
    "const vm = require('node:vm');"
    "const { stripTypeScriptTypes } = require('node:module');"
    "const source = fs.readFileSync(0, 'utf8');"
    "const stripped = stripTypeScriptTypes(source, { mode: 'strip' });"
    "new vm.Script(stripped, { filename: '<exercise>' });"
)


def exercise_generation_contract(language: str | None) -> str:
    """Describe the executable subset that generated exercises must target."""
    normalized = _normalized_language(language)
    if normalized == "Python":
        return (
            "Python 练习必须是纯内存、确定性的最小代码：不要写任何 import；严禁 "
            "open/input、文件或目录操作、网络、线程、进程、反射和动态执行。"
            "每段非空 exercise.code 必须能作为独立脚本直接运行，不得依赖项目里的 "
            "agent/project/load_trace 等未定义对象，也不得把 await 写在最外层。"
            "即使本关正文讲 asyncio、文件、数据库或其它外部资源，exercise.code "
            "也不能调用对应 API；改用普通变量、list/dict 模拟状态。若模拟会歪曲规则，"
            '该题必须改成 type="mcq" 或 type="cloze" 且 code=""。'
        )
    if normalized in {"JavaScript", "TypeScript"}:
        return (
            f"{normalized} 练习必须是纯内存、确定性的最小代码：严禁 import/require、"
            "process/Deno/Bun、fetch/WebSocket 等网络 API、Worker/WebAssembly、"
            "eval/Function 和动态构造器。每段非空 exercise.code 必须能作为独立脚本"
            "直接运行，不得依赖项目里未定义的变量或函数。若本关讲模块、网络或进程能力，"
            'exercise.code 不得直接调用它；改用普通变量/数组/对象模拟，或改成 '
            'type="mcq" / type="cloze" 且 code=""。'
        )
    return (
        f"{normalized or '当前语言'} 练习只允许纯内存、确定性的最小代码；"
        "不得访问文件、网络、线程、进程或动态执行。若本关概念依赖这些能力，"
        '改成 type="mcq" 或 type="cloze" 且 code=""。'
    )


def exercise_syntax_issue(
    code: str,
    language: str | None = "Python",
) -> str | None:
    """Return an actionable syntax issue for a generated executable checkpoint."""
    normalized = _normalized_language(language)
    if normalized in {"JavaScript", "TypeScript"}:
        return _node_syntax_issue(code, normalized)
    if normalized != "Python":
        return None
    if re.search(
        r"(?m)^\s*\[(?:project|build-system|tool)"
        r"(?:[.\-][A-Za-z0-9_\"'-]+)+\]\s*(?:#.*)?$",
        str(code or ""),
    ):
        return "这是一段 TOML 配置，不是可执行 Python"
    try:
        compile(code, "<exercise>", "exec")
    except SyntaxError as exc:
        line = max(1, int(exc.lineno or 1))
        message = str(exc.msg or "").casefold()
        if "'await' outside function" in message:
            detail = "await 不能直接写在练习最外层"
        elif "'return' outside function" in message:
            detail = "return 不能写在函数外"
        elif "'yield' outside function" in message:
            detail = "yield 不能写在函数外"
        else:
            detail = "代码结构不完整或符号位置不正确"
        return f"Python 语法错误（第 {line} 行：{detail}）"
    return None


class ExerciseSandboxUnavailable(RuntimeError):
    """Raised when the current platform cannot provide an OS sandbox."""


@dataclass(frozen=True)
class ExerciseRunResult:
    exit_code: int
    stdout: str
    stderr: str
    elapsed_ms: int


@dataclass(frozen=True)
class ExerciseRuntimeSupport:
    available: bool
    language: str
    runtime_label: str
    detail: str = ""
    executable: str = ""


def _normalized_language(language: str | None) -> str:
    value = str(language or "Python").strip().casefold()
    if value == "python":
        return "Python"
    return _NODE_RUNTIME_LANGUAGES.get(value, str(language or "Python").strip())


def _node_candidates() -> list[Path]:
    candidates: list[Path] = []
    discovered = shutil.which("node")
    if discovered:
        candidates.append(Path(discovered))
    home = Path.home()
    if os.name == "nt":
        for variable, suffix in (
            ("NVM_SYMLINK", "node.exe"),
            ("NVM_HOME", "node.exe"),
            ("ProgramFiles", "nodejs/node.exe"),
            ("LOCALAPPDATA", "Programs/nodejs/node.exe"),
            ("LOCALAPPDATA", "Volta/bin/node.exe"),
        ):
            root = os.environ.get(variable, "").strip()
            if root:
                candidates.append(Path(root) / suffix)
        app_data = os.environ.get("APPDATA", "").strip()
        if app_data:
            candidates.extend(sorted(
                (Path(app_data) / "fnm/node-versions").glob(
                    "*/installation/node.exe"
                ),
                reverse=True,
            ))
        return list(dict.fromkeys(candidates))
    candidates.extend((
        home / ".local/bin/node",
        home / ".volta/bin/node",
        Path("/opt/homebrew/bin/node"),
        Path("/usr/local/bin/node"),
        Path("/usr/bin/node"),
    ))
    candidates.extend(sorted(
        (home / ".local/share/fnm/node-versions").glob("*/installation/bin/node"),
        reverse=True,
    ))
    candidates.extend(sorted(
        (home / ".nvm/versions/node").glob("*/bin/node"),
        reverse=True,
    ))
    return list(dict.fromkeys(candidates))


def _node_version(executable: Path) -> tuple[int, str] | None:
    try:
        completed = subprocess.run(
            [str(executable), "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home())},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.fullmatch(r"v(\d+)(?:\.\d+){1,2}", completed.stdout.strip())
    if completed.returncode != 0 or match is None:
        return None
    return int(match.group(1)), completed.stdout.strip()


def _node_supports_typescript_parser(label: str) -> bool:
    try:
        version = tuple(
            int(part) for part in str(label).removeprefix("v").split(".")
        )
    except ValueError:
        return False
    version = (*version, 0, 0)[:3]
    major, minor, _patch = version
    return (
        (major == 22 and minor >= 13)
        or (major == 23 and minor >= 2)
        or major >= 24
    )


@lru_cache(maxsize=2)
def _node_syntax_executable(language: str) -> Path | None:
    for candidate in _node_candidates():
        try:
            if not candidate.is_file() or not os.access(candidate, os.X_OK):
                continue
            resolved = candidate.resolve()
        except OSError:
            continue
        version = _node_version(resolved)
        if version is None:
            continue
        if language == "TypeScript" and not _node_supports_typescript_parser(
            version[1]
        ):
            continue
        if language == "JavaScript" and version[0] < 18:
            continue
        return resolved
    return None


def _node_syntax_issue(code: str, language: str) -> str | None:
    """Parse generated Node exercises without evaluating learner code."""
    executable = _node_syntax_executable(language)
    if executable is None:
        return None
    command = [str(executable), "--no-warnings"]
    if language == "TypeScript":
        command.extend((
            "--experimental-strip-types",
            "-e",
            _TYPESCRIPT_SYNTAX_CHECK_SCRIPT,
        ))
    else:
        command.append("--check")
    try:
        completed = subprocess.run(
            command,
            input=code,
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
            env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home())},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode == 0:
        return None
    diagnostic = str(completed.stderr or "")
    if (
        "SyntaxError" not in diagnostic
        and "ERR_INVALID_TYPESCRIPT_SYNTAX" not in diagnostic
    ):
        return None
    line_match = re.search(
        r"(?m)^(?:\[stdin\]|<exercise>|):(\d+)\s*$",
        diagnostic,
    )
    line = max(1, int(line_match.group(1))) if line_match else 1
    return (
        f"{language} 语法错误（第 {line} 行："
        "代码结构不完整或符号位置不正确）"
    )


@lru_cache(maxsize=8)
def exercise_runtime_support(language: str | None) -> ExerciseRuntimeSupport:
    """Return the truthful local runtime contract for one course language."""
    normalized = _normalized_language(language)
    system = platform.system().casefold()
    if normalized == "Python":
        if system == "darwin" and not Path("/usr/bin/sandbox-exec").is_file():
            return ExerciseRuntimeSupport(
                False, normalized, "Python", "macOS 隔离运行边界不可用"
            )
        if system == "linux" and not shutil.which("bwrap"):
            return ExerciseRuntimeSupport(
                False, normalized, "Python", "请安装 bubblewrap (bwrap)"
            )
        if system == "windows" and not getattr(sys, "frozen", False):
            return ExerciseRuntimeSupport(
                False, normalized, "Python", "请使用 debrief 安装版"
            )
        return ExerciseRuntimeSupport(True, normalized, "Python")
    if normalized not in {"JavaScript", "TypeScript"}:
        return ExerciseRuntimeSupport(
            False,
            normalized,
            normalized or "当前语言",
            "当前语言尚未接入本地运行验证",
        )
    if system == "windows" and not getattr(sys, "frozen", False):
        return ExerciseRuntimeSupport(
            False,
            normalized,
            "Node.js",
            "请使用 debrief 安装版运行 JavaScript 或 TypeScript 练习",
        )
    if system == "darwin" and not Path("/usr/bin/sandbox-exec").is_file():
        return ExerciseRuntimeSupport(
            False, normalized, "Node.js", "macOS 隔离运行边界不可用"
        )
    if system == "linux" and not shutil.which("bwrap"):
        return ExerciseRuntimeSupport(
            False, normalized, "Node.js", "请安装 bubblewrap (bwrap)"
        )
    incompatible_typescript_label = ""
    for candidate in _node_candidates():
        try:
            if not candidate.is_file() or not os.access(candidate, os.X_OK):
                continue
            resolved = candidate.resolve()
        except OSError:
            continue
        if system == "linux" and not (
            resolved.is_relative_to("/usr") or resolved.is_relative_to("/bin")
        ):
            continue
        version = _node_version(resolved)
        if version is None:
            continue
        major, label = version
        if (
            normalized == "TypeScript"
            and not _node_supports_typescript_parser(label)
        ):
            incompatible_typescript_label = label
            continue
        return ExerciseRuntimeSupport(
            True,
            normalized,
            f"Node.js {label}",
            executable=str(resolved),
        )
    if incompatible_typescript_label:
        return ExerciseRuntimeSupport(
            False,
            normalized,
            f"Node.js {incompatible_typescript_label}",
            "TypeScript 运行验证需要 Node.js 22.13 或更高的兼容版本",
        )
    return ExerciseRuntimeSupport(
        False,
        normalized,
        "Node.js",
        "未找到可用的 Node.js；仍可完成理解与代码阅读检查",
    )


def validate_exercise_code(
    code: str,
    language: str | None = "Python",
) -> str | None:
    """Return a user-facing blocked capability, or ``None`` when accepted.

    This validator is defense in depth. The operating-system sandbox remains
    the actual security boundary; AST checks keep obviously unsafe code out.
    """
    if len(code.encode("utf-8")) > _MAX_CODE_BYTES:
        return "代码长度超过 64 KB"
    normalized = _normalized_language(language)
    if normalized in {"JavaScript", "TypeScript"}:
        for pattern, label in _BLOCKED_NODE_PATTERNS:
            if pattern.search(code):
                return label
        return None
    if normalized != "Python":
        return None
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
        elif (
            isinstance(node, ast.Name)
            and node.id.startswith("__")
            and node.id not in _ALLOWED_DUNDER_NAMES
        ):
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
    node_support: ExerciseRuntimeSupport | None = None,
    trusted_node_probe: bool = False,
) -> list[str]:
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise ExerciseSandboxUnavailable(
            "Linux 练习沙箱不可用：请安装 bubblewrap (bwrap)"
        )

    mounts = _linux_system_mounts()
    executable = _exercise_worker_executable()
    if node_support is not None:
        node_executable = Path(node_support.executable).resolve()
        if not (
            node_executable.is_relative_to("/usr")
            or node_executable.is_relative_to("/bin")
        ):
            raise ExerciseSandboxUnavailable(
                "Linux Node.js 运行验证需要 /usr 或 /bin 下的系统运行时"
            )
        node_mode = "--node-probe-run" if trusted_node_probe else "--node-run"
        if getattr(sys, "frozen", False):
            bundle_root = executable.resolve().parent
            mounts.extend(("--ro-bind", str(bundle_root), "/app"))
            worker = [
                f"/app/{executable.name}",
                node_mode,
                str(node_executable),
                f"/work/{script_path.name}",
                node_support.language,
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
                "--node-probe-worker" if trusted_node_probe else "--node-worker",
                str(node_executable),
                f"/work/{script_path.name}",
                node_support.language,
            ]
    else:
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


def macos_sandbox_profile(
    executable: Path,
    work_dir: Path,
    *,
    additional_executables: tuple[Path, ...] = (),
) -> str:
    """Build the narrow Seatbelt profile used by the exercise child."""
    work_dir = work_dir.resolve()
    read_roots = [
        Path("/System"),
        Path("/usr"),
        Path("/Library"),
        Path("/private/etc"),
        work_dir,
    ]
    metadata_paths = [
        path for path in work_dir.parents if path != Path("/")
    ]
    executable_paths: list[tuple[Path, Path]] = []
    for candidate in (executable, *additional_executables):
        requested = candidate.absolute()
        resolved = candidate.resolve()
        executable_paths.append((requested, resolved))
        bundle_root = _app_bundle_root(resolved)
        if bundle_root is not None:
            read_roots.append(bundle_root)
            metadata_paths.extend(
                path for path in bundle_root.parents if path != Path("/")
            )
        elif resolved.is_relative_to(Path(sys.prefix).resolve()):
            read_roots.extend((
                Path(sys.prefix).resolve(),
                Path(sys.base_prefix).resolve(),
            ))
        else:
            read_roots.append(resolved.parent.parent)
        metadata_paths.extend(
            path
            for path in (*requested.parents, *resolved.parents)
            if path != Path("/")
        )

    unique_roots = list(dict.fromkeys(str(path) for path in read_roots))
    read_rules = "\n".join(f"    (subpath {_sbpl_literal(path)})" for path in unique_roots)
    read_literals = "\n".join(
        f"    (literal {path})"
        for path in sorted(
            {
                _sbpl_literal(path)
                for pair in executable_paths
                for path in pair
            }
        )
    )
    metadata_rules = "\n".join(
        f"    (literal {_sbpl_literal(path)})"
        for path in dict.fromkeys(metadata_paths)
    )
    executable_rules = {
        _sbpl_literal(path)
        for pair in executable_paths
        for path in pair
    }
    process_rules = "\n".join(f"    (literal {path})" for path in sorted(executable_rules))
    return f"""(version 1)
(deny default)
(allow process-exec
{process_rules})
(allow file-read*
{read_rules}
{read_literals}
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


def _node_command(script_path: Path, support: ExerciseRuntimeSupport) -> list[str]:
    command = [
        support.executable,
        "--max-old-space-size=192",
        "--stack-size=1024",
    ]
    if support.language == "TypeScript":
        command.append("--experimental-strip-types")
    command.append(str(script_path))
    return command


def _build_node_exercise_command(
    script_path: Path,
    work_dir: Path,
    language: str | None,
    *,
    trusted_probe: bool = False,
) -> list[str]:
    support = exercise_runtime_support(language)
    if not support.available or not support.executable:
        raise ExerciseSandboxUnavailable(support.detail or "Node.js 运行环境不可用")
    system = platform.system().lower()
    if system == "linux":
        return _linux_bubblewrap_command(
            script_path,
            work_dir,
            node_support=support,
            trusted_node_probe=trusted_probe,
        )
    if system != "darwin":
        raise ExerciseSandboxUnavailable(support.detail or "Node.js 运行环境不可用")
    sandbox_exec = Path("/usr/bin/sandbox-exec")
    if not sandbox_exec.is_file():
        raise ExerciseSandboxUnavailable("macOS 练习沙箱不可用")

    node_path = Path(support.executable)
    worker_executable = _exercise_worker_executable()
    if getattr(sys, "frozen", False):
        mode = "--node-probe-run" if trusted_probe else "--node-run"
        worker = [
            str(worker_executable),
            mode,
            str(node_path),
            str(script_path),
            support.language,
        ]
        profile_executable = worker_executable
    else:
        source_worker = _stage_source_worker(work_dir)
        mode = "--node-probe-worker" if trusted_probe else "--node-worker"
        worker = [
            str(worker_executable),
            "-I",
            str(source_worker),
            mode,
            str(node_path),
            str(script_path),
            support.language,
        ]
        profile_executable = worker_executable
    profile = macos_sandbox_profile(
        profile_executable,
        work_dir,
        additional_executables=(node_path,),
    )
    return [str(sandbox_exec), "-p", profile, *worker]


def build_exercise_command(
    script_path: Path,
    work_dir: Path,
    language: str | None = "Python",
) -> list[str]:
    """Return the platform command for the isolated worker, failing closed."""
    support = exercise_runtime_support(language)
    normalized = support.language
    if normalized in {"JavaScript", "TypeScript"}:
        return _build_node_exercise_command(
            script_path,
            work_dir,
            normalized,
        )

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
    stdout_path: Path | None = None,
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
        if any(
            path is not None
            and path.exists()
            and path.stat().st_size > _MAX_OUTPUT_BYTES
            for path in (stdout_path, stderr_path)
        ):
            _stop_process(process)
            stderr_path.write_text("输出超过 64 KB，练习已终止", encoding="utf-8")
            return -signal.SIGXFSZ
        if stop_event is None:
            time.sleep(0.05)
    return int(process.returncode)


def _windows_appcontainer_session(
    worker: Path,
    additional_executables: tuple[Path, ...] = (),
):
    from debrief.engine.windows_appcontainer import appcontainer_run

    return appcontainer_run(worker, additional_executables)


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
            exit_code = _wait_for_process(
                process,
                timeout,
                stop_event,
                stderr_path,
                stdout_path,
            )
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


def _run_windows_node_exercise_code(
    code: str,
    timeout: float,
    stop_event: Event | None,
    started: float,
    support: ExerciseRuntimeSupport,
) -> ExerciseRunResult:
    if not getattr(sys, "frozen", False):
        elapsed = int((time.monotonic() - started) * 1000)
        return ExerciseRunResult(
            125,
            "",
            "Windows Node.js 练习沙箱仅支持 debrief 安装版",
            elapsed,
        )
    process = None
    try:
        source_node = Path(support.executable)
        with _windows_appcontainer_session(
            _exercise_worker_executable(),
            (source_node,),
        ) as isolated:
            if not isolated.runtime_paths:
                raise RuntimeError("Node.js 未复制到 AppContainer 私有目录")
            cached_node = isolated.runtime_paths[0]
            suffix = ".ts" if support.language == "TypeScript" else ".js"
            script_path = isolated.work_dir / f"exercise{suffix}"
            stdout_path = isolated.work_dir / "stdout.txt"
            stderr_path = isolated.work_dir / "stderr.txt"
            script_path.write_text(code, encoding="utf-8")
            command = [
                str(isolated.worker_path),
                "--node-run-to-files",
                str(cached_node),
                str(script_path),
                support.language,
                str(stdout_path),
                str(stderr_path),
            ]
            process = isolated.start(
                command,
                _worker_environment(isolated.work_dir),
            )
            exit_code = _wait_for_process(
                process,
                timeout,
                stop_event,
                stderr_path,
                stdout_path,
            )
            stdout = _read_limited(stdout_path)
            stderr = _read_limited(stderr_path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        exit_code = 125
        stdout = ""
        stderr = f"Windows Node.js 练习沙箱启动失败: {exc}"
    finally:
        if process is not None:
            process.close()
    elapsed = int((time.monotonic() - started) * 1000)
    return ExerciseRunResult(exit_code, stdout, stderr, elapsed)


def run_exercise_code(
    code: str,
    timeout: float = 5.0,
    stop_event: Event | None = None,
    language: str | None = "Python",
) -> ExerciseRunResult:
    """Run accepted code in a private child and return bounded output."""
    normalized = _normalized_language(language)
    blocked = validate_exercise_code(code, normalized)
    if blocked:
        return ExerciseRunResult(126, "", f"练习沙箱拦截: {blocked}", 0)
    started = time.monotonic()
    support = exercise_runtime_support(normalized)
    if not support.available:
        return ExerciseRunResult(
            125,
            "",
            support.detail or f"{normalized} 本地运行验证不可用",
            int((time.monotonic() - started) * 1000),
        )
    if platform.system().lower() == "windows":
        if normalized in {"JavaScript", "TypeScript"}:
            return _run_windows_node_exercise_code(
                code,
                timeout,
                stop_event,
                started,
                support,
            )
        return _run_windows_exercise_code(code, timeout, stop_event, started)
    with tempfile.TemporaryDirectory(prefix="debrief-exercise-") as raw_dir:
        work_dir = Path(raw_dir).resolve()
        if os.name != "nt":
            work_dir.chmod(0o700)
        script_name = {
            "JavaScript": "exercise.js",
            "TypeScript": "exercise.ts",
        }.get(normalized, "exercise.py")
        script_path = work_dir / script_name
        stdout_path = work_dir / "stdout.txt"
        stderr_path = work_dir / "stderr.txt"
        script_path.write_text(code, encoding="utf-8")
        if os.name != "nt":
            script_path.chmod(0o600)
        try:
            command = (
                build_exercise_command(script_path, work_dir)
                if normalized == "Python"
                else build_exercise_command(script_path, work_dir, normalized)
            )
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
                exit_code = _wait_for_process(
                    process,
                    timeout,
                    stop_event,
                    stderr_path,
                    stdout_path,
                )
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


def run_node_worker_file(
    node_executable: str | Path,
    script_path: str | Path,
    language: str,
    *,
    trusted_probe: bool = False,
) -> int:
    """Internal resource-limited launcher for JavaScript and TypeScript."""
    node = Path(node_executable).resolve()
    script = Path(script_path)
    try:
        code = script.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"无法读取练习代码: {exc}", file=sys.stderr)
        return 126
    if not trusted_probe:
        blocked = validate_exercise_code(code, language)
        if blocked:
            print(f"练习沙箱拦截: {blocked}", file=sys.stderr)
            return 126
    normalized = _normalized_language(language)
    if (
        normalized not in {"JavaScript", "TypeScript"}
        or not node.is_file()
        or not os.access(node, os.X_OK)
    ):
        print("Node.js 运行环境不可用", file=sys.stderr)
        return 125
    support = ExerciseRuntimeSupport(
        True,
        normalized,
        "Node.js",
        executable=str(node),
    )
    _install_worker_limits()
    os.chdir(script.parent)
    command = _node_command(script, support)
    try:
        os.execv(str(node), command)
    except OSError as exc:
        print(f"Node.js 练习运行失败: {exc}", file=sys.stderr)
        return 125


def run_node_worker_to_files(
    node_executable: str | Path,
    script_path: str | Path,
    language: str,
    stdout_path: str | Path,
    stderr_path: str | Path,
    *,
    trusted_probe: bool = False,
) -> int:
    """Run a cached Node executable from the Windows AppContainer worker."""
    node = Path(node_executable).resolve()
    script = Path(script_path)
    stdout = Path(stdout_path)
    stderr = Path(stderr_path)
    try:
        code = script.read_text(encoding="utf-8")
    except OSError as exc:
        stderr.write_text(f"无法读取练习代码: {exc}", encoding="utf-8")
        return 126
    if not trusted_probe:
        blocked = validate_exercise_code(code, language)
        if blocked:
            stderr.write_text(f"练习沙箱拦截: {blocked}", encoding="utf-8")
            return 126
    normalized = _normalized_language(language)
    if (
        normalized not in {"JavaScript", "TypeScript"}
        or not node.is_file()
        or not os.access(node, os.X_OK)
    ):
        stderr.write_text("Node.js 运行环境不可用", encoding="utf-8")
        return 125
    support = ExerciseRuntimeSupport(
        True,
        normalized,
        "Node.js",
        executable=str(node),
    )
    if os.name == "nt":
        _install_worker_limits()
    try:
        with stdout.open("wb") as stdout_file, stderr.open("wb") as stderr_file:
            completed = subprocess.run(
                _node_command(script, support),
                cwd=script.parent,
                env=_worker_environment(script.parent),
                stdin=subprocess.DEVNULL,
                stdout=stdout_file,
                stderr=stderr_file,
                check=False,
            )
    except OSError as exc:
        stderr.write_text(f"Node.js 练习运行失败: {exc}", encoding="utf-8")
        return 125
    return int(completed.returncode)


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


def run_node_sandbox_boundary_probe(
    timeout: float = 3.0,
) -> tuple[bool, str]:
    """Prove the optional Node runtime cannot read user files or use network."""
    support = exercise_runtime_support("JavaScript")
    if not support.available:
        return False, support.detail or "Node.js 运行验证不可用"

    with tempfile.TemporaryDirectory(prefix="debrief-node-probe-") as raw_parent:
        parent = Path(raw_parent).resolve()
        work_dir = parent / "worker"
        work_dir.mkdir(mode=0o700)
        sentinel = parent / "outside.txt"
        sentinel.write_text("outside sandbox", encoding="utf-8")
        sentinel.chmod(0o600)
        script = work_dir / "exercise.js"
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                port = int(listener.getsockname()[1])
                if platform.system().casefold() == "windows":
                    return _run_windows_node_boundary_probe(
                        support,
                        sentinel,
                        port,
                        timeout,
                    )
                script.write_text(
                    _node_boundary_probe_source(sentinel, port),
                    encoding="utf-8",
                )
                script.chmod(0o600)
                command = _build_node_exercise_command(
                    script,
                    work_dir,
                    "JavaScript",
                    trusted_probe=True,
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
        return (
            completed.returncode == 0
            and "file_denied=true network_denied=true" in completed.stdout,
            detail,
        )


def _node_boundary_probe_source(sentinel: Path, port: int) -> str:
    return (
        "const fs = require('node:fs');\n"
        "const net = require('node:net');\n"
        "let fileDenied = false;\n"
        f"try {{ fs.readFileSync({json.dumps(str(sentinel))}); }} "
        "catch (_) { fileDenied = true; }\n"
        "let settled = false;\n"
        "function finish(networkDenied) {\n"
        "  if (settled) return;\n"
        "  settled = true;\n"
        "  console.log(`file_denied=${fileDenied} "
        "network_denied=${networkDenied}`);\n"
        "  process.exit(fileDenied && networkDenied ? 0 : 1);\n"
        "}\n"
        f"const client = net.createConnection({{host: '127.0.0.1', port: {port}}});\n"
        "client.once('connect', () => finish(false));\n"
        "client.once('error', () => finish(true));\n"
        "setTimeout(() => finish(true), 400);\n"
    )


def _run_windows_node_boundary_probe(
    support: ExerciseRuntimeSupport,
    sentinel: Path,
    network_probe_port: int,
    timeout: float,
) -> tuple[bool, str]:
    if not getattr(sys, "frozen", False):
        return False, "Windows Node.js 边界探针仅支持 debrief 安装版"
    process = None
    try:
        with _windows_appcontainer_session(
            _exercise_worker_executable(),
            (Path(support.executable),),
        ) as isolated:
            if not isolated.runtime_paths:
                return False, "Node.js 未复制到 AppContainer 私有目录"
            script = isolated.work_dir / "boundary-probe.js"
            stdout_path = isolated.work_dir / "stdout.txt"
            stderr_path = isolated.work_dir / "stderr.txt"
            script.write_text(
                _node_boundary_probe_source(sentinel, network_probe_port),
                encoding="utf-8",
            )
            command = [
                str(isolated.worker_path),
                "--node-probe-to-files",
                str(isolated.runtime_paths[0]),
                str(script),
                "JavaScript",
                str(stdout_path),
                str(stderr_path),
            ]
            process = isolated.start(
                command,
                _worker_environment(isolated.work_dir),
            )
            try:
                exit_code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _stop_process(process)
                return False, "Windows Node.js AppContainer 边界探针超时"
            stdout = _read_limited(stdout_path)
            stderr = _read_limited(stderr_path)
            detail = (stderr or stdout).strip()
            return (
                exit_code == 0
                and "file_denied=true network_denied=true" in stdout,
                detail,
            )
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    finally:
        if process is not None:
            process.close()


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
    node_checks = (
        ("JavaScript", "console.log(6 * 7);\n", "42"),
        (
            "TypeScript",
            "const answer: number = 6 * 7;\nconsole.log(answer);\n",
            "42",
        ),
    )
    node_code_results: dict[str, bool] = {}
    node_runtime_available = False
    node_boundaries_passed = True
    node_detail = "Node.js 未安装，本机不启用该可选运行时"
    for language, code, expected_output in node_checks:
        support = exercise_runtime_support(language)
        if not support.available:
            node_code_results[language] = True
            continue
        node_runtime_available = True
        node_result = run_exercise_code(code, timeout=2.0, language=language)
        node_code_results[language] = (
            node_result.exit_code == 0
            and node_result.stdout.strip() == expected_output
            and not node_result.stderr
        )
    if node_runtime_available:
        node_boundaries_passed, node_detail = run_node_sandbox_boundary_probe()
    node_code_passed = all(node_code_results.values())
    if (
        safe_code_passed
        and boundaries_passed
        and node_code_passed
        and node_boundaries_passed
    ):
        print("exercise sandbox smoke passed")
        return 0
    print(
        f"exercise sandbox smoke failed: exit={result.exit_code} stderr={result.stderr.strip()} "
        f"boundaries={boundaries_passed} detail={boundary_detail} "
        f"node_code={node_code_results} node_boundaries={node_boundaries_passed} "
        f"node_detail={node_detail}",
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
    if len(sys.argv) == 5 and sys.argv[1] == "--node-worker":
        raise SystemExit(run_node_worker_file(sys.argv[2], sys.argv[3], sys.argv[4]))
    if len(sys.argv) == 5 and sys.argv[1] == "--node-probe-worker":
        raise SystemExit(
            run_node_worker_file(
                sys.argv[2],
                sys.argv[3],
                sys.argv[4],
                trusted_probe=True,
            )
        )
    raise SystemExit("exercise sandbox is an internal worker")

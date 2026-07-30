"""项目目录验证 + 列文件。"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

IGNORED_PROJECT_DIRECTORY_NAMES = frozenset({
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".idea", ".vscode",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages",
    ".vs", ".tox", ".eggs", "vendor",
})

_SYSTEM_DIRS = {
    "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
    "/usr", "/bin", "/sbin", "/etc",
}
_FALLBACK_GIT_PATHS = (
    Path("/usr/bin/git"),
    Path("/opt/homebrew/bin/git"),
    Path("/usr/local/bin/git"),
)
_GIT_ENVIRONMENT_OVERRIDES = frozenset({
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_GLOBAL",
    "GIT_CONFIG_NOSYSTEM",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_SYSTEM",
    "GIT_DIR",
    "GIT_EXEC_PATH",
    "GIT_INDEX_FILE",
    "GIT_NAMESPACE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_TEMPLATE_DIR",
    "GIT_WORK_TREE",
})

# 可复盘的文件类型: 主流编程语言 + Markdown/配置 (AI 也常帮写文档/配置)
PROGRAMMING_CODE_EXTENSIONS = frozenset({
    ".py", ".pyi",
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".vue", ".svelte",
    ".go", ".rs", ".java", ".kt", ".swift",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".cs",
    ".rb", ".php",
    ".html", ".css", ".scss", ".less",
    ".sql",
    ".sh", ".ps1", ".bat",
    ".lua", ".dart", ".scala", ".clj", ".ex", ".exs",
})
REPLAYABLE_CODE_EXTENSIONS = PROGRAMMING_CODE_EXTENSIONS | {
    ".yml", ".yaml", ".toml", ".md", ".mdx",
}
_CODE_EXTENSIONS = REPLAYABLE_CODE_EXTENSIONS
_GENERATED_DIRECTORY_VARIANT = re.compile(
    r"(?:^|[^a-z0-9])(?:node_modules|site-packages|dist)(?:$|[^a-z0-9])"
)


class InvalidProject(Exception):
    pass


def is_ignored_project_directory_name(name: str) -> bool:
    normalized = name.casefold()
    return (
        normalized in IGNORED_PROJECT_DIRECTORY_NAMES
        or normalized.endswith(".egg-info")
        or _GENERATED_DIRECTORY_VARIANT.search(normalized) is not None
    )


def is_supported_project_file(path: Path) -> bool:
    return (
        not path.name.casefold().startswith(".generated-")
        and path.suffix.casefold() in _CODE_EXTENSIONS
    )


def is_programming_project_file(path: Path) -> bool:
    return (
        not path.name.casefold().startswith(".generated-")
        and path.suffix.casefold() in PROGRAMMING_CODE_EXTENSIONS
    )


def _find_git_executable() -> str | None:
    discovered = shutil.which("git")
    if discovered:
        return discovered
    for candidate in _FALLBACK_GIT_PATHS:
        if candidate.is_file():
            return str(candidate)
    return None


def _git_scan_environment() -> dict[str, str]:
    """Keep project discovery independent from caller-injected Git config."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in _GIT_ENVIRONMENT_OVERRIDES
        and not key.startswith("GIT_CONFIG_KEY_")
        and not key.startswith("GIT_CONFIG_VALUE_")
    }
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "Never",
    })
    return env


def _git_project_files(root: Path) -> list[Path] | None:
    """Use Git's own ignore rules when the selected folder is a repository root."""
    if not (root / ".git").exists():
        return None
    git = _find_git_executable()
    if not git:
        return None
    try:
        result = subprocess.run(
            [
                git,
                "-c",
                "core.fsmonitor=false",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-c",
                "core.untrackedCache=false",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            check=False,
            capture_output=True,
            env=_git_scan_environment(),
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    files: list[Path] = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        relative = Path(raw.decode("utf-8", errors="surrogateescape"))
        if relative.is_absolute() or ".." in relative.parts:
            continue
        if any(is_ignored_project_directory_name(part) for part in relative.parts[:-1]):
            continue
        files.append(root / relative)
    return files


def has_git_project_evidence(path: str | Path) -> bool:
    """Return whether a Git root exposes at least one safe replayable file.

    Unlike ``has_code_files``, this never falls back to walking the directory.
    Agent discovery can therefore reject empty ``.git`` placeholders without
    blocking startup on a large or unavailable project tree.
    """
    try:
        root = Path(path)
        if not root.exists() or not root.is_dir():
            return False
        files = _git_project_files(root)
        if files is None:
            return False
        return any(
            is_supported_project_file(candidate)
            and is_safe_project_file(root, candidate)
            for candidate in files
        )
    except OSError:
        return False


def _iter_project_files(root: Path, *, max_directories: int | None = None):
    """Walk project files while pruning generated and linked directories early."""
    git_files = _git_project_files(root)
    if git_files is not None:
        visited_directories: set[Path] = set()
        for child in git_files:
            parent = child.parent
            if parent not in visited_directories:
                if max_directories is not None and len(visited_directories) >= max_directories:
                    return
                visited_directories.add(parent)
            yield child
        return

    visited_directories = 0
    for current_dir, dirnames, filenames in os.walk(
        root,
        topdown=True,
        onerror=lambda _error: None,
        followlinks=False,
    ):
        visited_directories += 1
        current = Path(current_dir)
        traversable: list[str] = []
        for name in dirnames:
            if is_ignored_project_directory_name(name):
                continue
            try:
                if (current / name).is_symlink():
                    continue
            except OSError:
                continue
            traversable.append(name)
        dirnames[:] = sorted(traversable, key=str.casefold)
        for name in sorted(filenames, key=str.casefold):
            yield current / name
        if max_directories is not None and visited_directories >= max_directories:
            return


def is_safe_project_file(root: Path, candidate: Path) -> bool:
    """Return whether a real file stays inside the selected project root."""
    try:
        if candidate.is_symlink():
            return False
        resolved_root = root.resolve()
        resolved = candidate.resolve()
        resolved.relative_to(resolved_root)
        return resolved.is_file()
    except (OSError, ValueError):
        return False


def validate(path: str | Path) -> Path:
    p = Path(path).resolve()
    if not p.exists() or not p.is_dir():
        raise InvalidProject(f"路径不存在或不是目录: {p}")
    sp = str(p)
    for sd in _SYSTEM_DIRS:
        if sp.lower().startswith(sd.lower()):
            raise InvalidProject(f"拒绝导入系统目录: {p}")
    if not any(_iter_code_files(p, limit=1)):
        raise InvalidProject(f"目录里没找到可复盘的代码/文档文件: {p}")
    return p


def _iter_code_files(
    root: Path,
    limit: int | None = None,
    *,
    max_directories: int | None = None,
):
    """遍历可复盘的代码/文档文件 (跳过 .git/.venv/node_modules 等)."""
    count = 0
    for child in _iter_project_files(root, max_directories=max_directories):
        if not is_supported_project_file(child):
            continue
        if not is_safe_project_file(root, child):
            continue
        yield child
        count += 1
        if limit is not None and count >= limit:
            return


def has_code_files(path: str | Path, *, max_directories: int = 256) -> bool:
    """快速判断目录是否含至少 1 个可复盘文件 (供 agent_discovery 预过滤)."""
    try:
        p = Path(path)
        if not p.exists() or not p.is_dir():
            return False
        return any(
            _iter_code_files(
                p,
                limit=1,
                max_directories=max_directories,
            )
        )
    except OSError:
        return False


def _iter_python_files(root: Path, limit: int | None = None):
    """保留向后兼容 (concept_extractor 仍走 Python AST)."""
    count = 0
    for child in _iter_project_files(root):
        if child.suffix.lower() != ".py":
            continue
        if not is_safe_project_file(root, child):
            continue
        yield child
        count += 1
        if limit is not None and count >= limit:
            return


def list_python_files(root: Path) -> list[Path]:
    return list(_iter_python_files(root))


def first_python_file(root: Path) -> Path | None:
    """Return the first Python evidence without materializing a large project."""
    return next(_iter_python_files(root, limit=1), None)


def list_code_files(root: Path) -> list[Path]:
    return list(_iter_code_files(root))


def fingerprint_project_files(
    root: Path,
    files: list[Path],
    *,
    stop_requested=None,
) -> dict[str, int | str] | None:
    """Return an exact, path-relative identity for one completed project scan."""
    try:
        resolved_root = root.resolve()
        candidates = sorted(
            files,
            key=lambda path: path.relative_to(resolved_root).as_posix(),
        )
    except (OSError, ValueError):
        return None

    digest = hashlib.sha256()
    file_count = 0
    byte_count = 0
    for path in candidates:
        if callable(stop_requested) and stop_requested():
            return None
        try:
            if not is_safe_project_file(resolved_root, path):
                return None
            relative = path.resolve().relative_to(resolved_root).as_posix()
            stat = path.stat()
            file_digest = hashlib.sha256()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    if callable(stop_requested) and stop_requested():
                        return None
                    file_digest.update(chunk)
        except (OSError, ValueError):
            return None
        digest.update(relative.encode("utf-8", errors="surrogateescape"))
        digest.update(b"\0")
        digest.update(file_digest.digest())
        file_count += 1
        byte_count += int(stat.st_size)
    if file_count == 0:
        return None
    return {
        "sha256": digest.hexdigest(),
        "file_count": file_count,
        "byte_count": byte_count,
    }


def list_programming_files(root: Path) -> list[Path]:
    """Return replayable source files using the same Git-aware project index."""
    return [
        path
        for path in _iter_code_files(root)
        if is_programming_project_file(path)
    ]


def _declared_python_entry_files(root: Path):
    """Yield PEP 621 console entry modules without scanning the project tree."""
    pyproject = root / "pyproject.toml"
    if not is_safe_project_file(root, pyproject):
        return
    try:
        metadata = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, TypeError, tomllib.TOMLDecodeError):
        return
    project = metadata.get("project")
    if not isinstance(project, dict):
        return
    scripts = project.get("scripts", {})
    if not isinstance(scripts, dict):
        return

    seen: set[Path] = set()
    for target in scripts.values():
        if not isinstance(target, str):
            continue
        module = target.partition(":")[0].strip()
        parts = module.split(".")
        if not parts or any(not part.isidentifier() for part in parts):
            continue
        relative = Path(*parts).with_suffix(".py")
        for candidate in (root / "src" / relative, root / relative):
            if candidate not in seen:
                seen.add(candidate)
                yield candidate


_CONVENTIONAL_ENTRY_FILES = (
    "main.py", "app.py", "run.py", "cli.py", "__main__.py",
    "src/main.py", "src/app.py", "src/run.py", "src/cli.py", "src/__main__.py",
    "index.ts", "index.js", "main.ts", "main.js",
    "src/index.ts", "src/index.js", "src/main.ts", "src/main.js",
    "main.go", "src/main.rs", "main.swift",
)


def _project_entry_files(root: Path):
    yield from _declared_python_entry_files(root)
    for relative in _CONVENTIONAL_ENTRY_FILES:
        yield root / relative


def first_entry_file(root: Path) -> Path | None:
    """Return a declared or conventional entry without guessing from traversal."""
    for child in _project_entry_files(root):
        if is_programming_project_file(child) and is_safe_project_file(root, child):
            return child
    return None


def first_code_file(root: Path) -> Path | None:
    """Prefer a declared project entry before the first traversed source file."""
    entry = first_entry_file(root)
    if entry is not None:
        return entry
    for child in _iter_project_files(root):
        if not is_programming_project_file(child):
            continue
        if is_safe_project_file(root, child):
            return child
    return None


def project_display_name(path: Path) -> str:
    return path.name or str(path)

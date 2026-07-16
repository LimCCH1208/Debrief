"""项目目录验证 + 列文件。"""
from __future__ import annotations

import os
from pathlib import Path

_SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".idea", ".vscode",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages",
}

_SYSTEM_DIRS = {
    "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
    "/usr", "/bin", "/sbin", "/etc",
}

# 可复盘的文件类型: 主流编程语言 + Markdown/JSON (AI 也常帮写文档/配置)
_CODE_EXTENSIONS = {
    ".py", ".pyi",
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".vue", ".svelte",
    ".go", ".rs", ".java", ".kt", ".swift",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".cs",
    ".rb", ".php",
    ".html", ".css", ".scss", ".less",
    ".sql",
    ".sh", ".ps1", ".bat",
    ".yml", ".yaml", ".toml",
    ".md", ".mdx",
    ".lua", ".dart", ".scala", ".clj", ".ex", ".exs",
}


class InvalidProject(Exception):
    pass


def _iter_project_files(root: Path, *, max_directories: int | None = None):
    """Walk project files while pruning generated and linked directories early."""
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
            if name in _SKIP_DIRS:
                continue
            try:
                if (current / name).is_symlink():
                    continue
            except OSError:
                continue
            traversable.append(name)
        dirnames[:] = traversable
        for name in filenames:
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
        if child.suffix.lower() not in _CODE_EXTENSIONS:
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


def project_display_name(path: Path) -> str:
    return path.name or str(path)

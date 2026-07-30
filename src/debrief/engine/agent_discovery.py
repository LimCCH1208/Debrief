"""AI 编码 agent 自动发现 + 项目历史聚合。

内置 discoverer 覆盖当前主流入口:
- Claude Code: ~/.claude/projects/<encoded>/ 子目录 = 项目, 内含 .jsonl session
- Cursor:      ~/.cursor/projects/<id>/      子目录 = 工作区 (canvases/terminals/mcps 等)
- Codex:       ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl, 按 .jsonl 里 "cwd" 字段聚合成项目
- Hermes:      G:\\.hermes\\sessions\\*.jsonl 直接 session 文件 (无 cwd 元数据, MVP 仅显示 session)
- VSCode:      三平台 Code / Insiders / VSCodium 的 storage.json 工作区记录

来源画像、缩写和图标由 agent_profiles 统一管理, 可覆盖 qoder、zcode、trae
等尚未内置深度 discoverer 的新 agent. 这类工具会走通用本地轨迹扫描:
发现 cwd/workspace/projectPath/file:// 等项目证据后, 仍然聚合成可复盘项目.

保留 v0.2 兼容: encode_project_path() / find_claude_session_files() 不变.
"""
from __future__ import annotations

import json
import os
import re
import string
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..util.platform_paths import ensure_private_directory, user_data_dir
from typing import Callable, Iterable

from loguru import logger

from .agent_profiles import AgentProfile, all_known_profiles, normalize_agent_id, profile_for_agent
from .project_scanner import is_ignored_project_directory_name


# ============================================================
# 数据模型
# ============================================================

@dataclass
class AgentProject:
    """一个 agent 带用户写过的「项目」.

    kind="folder": path 是真实文件夹, 可直接走 _import_project 导入复盘
    kind="session": path 是 session 文件名, 暂不导入 (v0.4 处理)
    """
    path: str
    name: str
    last_active: str           # ISO timestamp, "" 表示未知
    kind: str = "folder"       # "folder" | "session"
    raw: dict = field(default_factory=dict)


@dataclass
class AgentInfo:
    id: str
    name: str
    icon_path: Path | None
    projects: list[AgentProject] = field(default_factory=list)
    has_local_records: bool = False

    @property
    def project_count(self) -> int:
        return len(self.projects)


# ============================================================
# v0.2 兼容
# ============================================================

def encode_project_path(abs_path: str) -> str:
    return str(abs_path).replace(":", "-").replace("\\", "-").replace("/", "-")


def find_claude_session_files(project_path: str | Path) -> list[Path]:
    abs_p = str(Path(project_path).resolve())
    encoded = encode_project_path(abs_p)
    base = Path.home() / ".claude" / "projects"
    candidates: list[Path] = []
    if not base.exists():
        return []
    direct = base / encoded
    if direct.exists():
        candidates.append(direct)
    if encoded:
        alt_first = encoded[0].swapcase() + encoded[1:]
        alt = base / alt_first
        if alt.exists() and alt not in candidates:
            candidates.append(alt)
    if not candidates:
        target_lower = encoded.lower()
        for child in base.iterdir():
            if child.is_dir() and child.name.lower() == target_lower:
                candidates.append(child)
    files: list[Path] = []
    for c in candidates:
        files.extend(path for path in c.glob("*.jsonl") if _is_safe_trace_file(base, path))
    files.sort(key=_mtime_float, reverse=True)
    return files


# ============================================================
# 工具
# ============================================================

def _mtime_iso(p: Path) -> str:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return ""


def _mtime_float(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def _is_safe_trace_file(root: Path, candidate: Path) -> bool:
    """Keep trace discovery inside its registered state root."""
    try:
        if candidate.is_symlink():
            return False
        resolved = candidate.resolve()
        resolved.relative_to(root.resolve())
        return resolved.is_file()
    except (OSError, ValueError):
        return False


def _decode_tokens_from_root(root: Path, rest: str) -> str | None:
    tokens = [t for t in rest.split("-") if t]
    if not tokens:
        return None
    cur = root
    if not cur.exists():
        return None
    i = 0
    while i < len(tokens):
        if not cur.is_dir():
            return None
        matched = None
        # Probe only the encoded candidates. Enumerating broad folders such as
        # ~/Documents can block for minutes when a macOS File Provider is
        # unavailable, even though the target project itself is local.
        for j in range(len(tokens), i, -1):
            candidate = cur / "-".join(tokens[i:j])
            try:
                exists = candidate.is_dir()
            except (OSError, PermissionError):
                exists = False
            if exists:
                matched = candidate.name
                cur = candidate
                i = j
                break
        if matched is None:
            # 已无法继续匹配, fallback: 余下 tokens 用 '-' 拼起当一段 (即使不存在, 让上层判 exists=False)
            tail = "-".join(tokens[i:])
            return str(cur / tail)
    return str(cur)


def _decode_path(encoded: str) -> str | None:
    """Decode Claude/Cursor project directory names on Windows and POSIX.

    Hyphens are ambiguous because they represent both path separators and real
    filename characters. Probe candidate segments greedily so ``a1-6`` remains
    one directory while ``-Users-a1-6-project`` becomes a POSIX path.
    """
    if not encoded or "-" not in encoded:
        return None
    if encoded.startswith("-"):
        return _decode_tokens_from_root(Path("/"), encoded.lstrip("-"))
    first_token = encoded.split("-", 1)[0]
    if first_token.casefold() in {
        "home", "media", "mnt", "opt", "private", "tmp", "users", "var", "volumes",
    }:
        return _decode_tokens_from_root(Path("/"), encoded)
    m = re.match(r"^([A-Za-z])-+(.+)$", encoded)
    if not m:
        return None
    drive, rest = m.group(1), m.group(2)
    return _decode_tokens_from_root(Path(f"{drive.upper()}:\\"), rest)


# ============================================================
# 5 个 discoverer
# ============================================================

def discover_claude_code(icon: Path | None = None) -> AgentInfo:
    """每个 ~/.claude/projects/<encoded>/ 子目录解码 cwd, 只保留文件夹真实存在的."""
    base = Path.home() / ".claude" / "projects"
    info = AgentInfo(id="claude_code", name="Claude Code", icon_path=icon)
    if not base.exists():
        return info
    for child in base.iterdir():
        if not child.is_dir():
            continue
        info.has_local_records = True
        decoded = _decode_path(child.name)
        if not decoded or not Path(decoded).exists() or not Path(decoded).is_dir():
            continue  # 文件夹不在了 → 跳过 (不放点不开的项)
        if not _is_discoverable_user_project(Path(decoded)):
            continue  # 用户主页/Documents/空文件夹 → 不放
        info.projects.append(AgentProject(
            path=decoded,
            name=Path(decoded).name or decoded,
            last_active=_mtime_iso(child),
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def discover_cursor(icon: Path | None = None) -> AgentInfo:
    """~/.cursor/projects/<编码路径>/ 反解 cwd, 只保留真存在的文件夹."""
    base = Path.home() / ".cursor" / "projects"
    info = AgentInfo(id="cursor", name="Cursor", icon_path=icon)
    if not base.exists():
        return info
    for child in base.iterdir():
        if not child.is_dir() or child.name.isdigit():
            continue  # 时间戳目录 (没绑路径) 跳过
        info.has_local_records = True
        decoded = _decode_path(child.name)
        if not decoded or not Path(decoded).exists() or not Path(decoded).is_dir():
            continue
        if not _is_discoverable_user_project(Path(decoded)):
            continue
        info.projects.append(AgentProject(
            path=decoded,
            name=Path(decoded).name or decoded,
            last_active=_mtime_iso(child),
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def _codex_session_cwd(path: Path, max_lines: int = 40) -> str | None:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for index, line in enumerate(fh):
                if index >= max_lines:
                    break
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    obj = None
                if isinstance(obj, dict):
                    payload = obj.get("payload")
                    if isinstance(payload, dict) and isinstance(payload.get("cwd"), str):
                        return payload["cwd"]
                    if isinstance(obj.get("cwd"), str):
                        return obj["cwd"]
                match = re.search(r'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"', line)
                if match:
                    try:
                        return json.loads(f'"{match.group(1)}"')
                    except json.JSONDecodeError:
                        return match.group(1).replace("\\\\", "\\")
    except OSError:
        return None
    return None


def _scan_codex_cwds(base: Path, max_files: int = 200) -> tuple[dict[str, str], bool]:
    """扫 Codex jsonl, 拿每个文件第 1 个 "cwd" 字段, 按 cwd 聚合.

    返回 ({cwd_path: latest_jsonl_mtime_iso}, 是否发现安全的 rollout 记录)。
    """
    cwd_to_mtime: dict[str, str] = {}
    files = [path for path in base.rglob("rollout-*.jsonl") if _is_safe_trace_file(base, path)]
    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    for f in files[:max_files]:
        cwd = _codex_session_cwd(f)
        if not cwd:
            continue
        mt = _mtime_iso(f)
        if cwd not in cwd_to_mtime or mt > cwd_to_mtime[cwd]:
            cwd_to_mtime[cwd] = mt
    return cwd_to_mtime, bool(files)


def find_codex_session_files(project_path: str | Path, max_files: int = 400) -> list[Path]:
    """Return recent Codex rollouts whose recorded cwd is this project."""
    base = Path.home() / ".codex" / "sessions"
    if not base.exists():
        return []
    try:
        target = Path(project_path).resolve()
    except (OSError, ValueError):
        return []
    files = [path for path in base.rglob("rollout-*.jsonl") if _is_safe_trace_file(base, path)]
    files.sort(key=_mtime_float, reverse=True)
    matched: list[Path] = []
    for file_path in files[:max_files]:
        cwd = _codex_session_cwd(file_path)
        if not cwd:
            continue
        try:
            if Path(cwd).expanduser().resolve() == target:
                matched.append(file_path)
        except (OSError, ValueError):
            continue
    return matched


def discover_codex(icon: Path | None = None) -> AgentInfo:
    """按 jsonl 的 cwd 字段聚合 codex session → 项目, 只保留真实存在的文件夹."""
    base = Path.home() / ".codex" / "sessions"
    info = AgentInfo(id="codex", name="Codex", icon_path=icon)
    if not base.exists():
        return info
    cwds, info.has_local_records = _scan_codex_cwds(base)
    for cwd, mt in cwds.items():
        if not cwd or not Path(cwd).exists() or not Path(cwd).is_dir():
            continue
        if not _is_discoverable_user_project(Path(cwd)):
            continue
        info.projects.append(AgentProject(
            path=cwd,
            name=Path(cwd).name or cwd,
            last_active=mt,
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def _windows_drive_hermes_session_dirs(platform_name: str | None = None) -> list[Path]:
    system = platform_name or sys.platform
    if not system.startswith("win"):
        return []
    return [Path(f"{letter}:/.hermes/sessions") for letter in string.ascii_uppercase]


def _hermes_session_dirs() -> list[Path]:
    roots: list[Path] = []
    configured = os.environ.get("DEBRIEF_HERMES_SESSION_DIRS", "")
    for raw in configured.split(os.pathsep):
        if raw.strip():
            roots.append(Path(raw.strip()).expanduser())
    roots.extend([
        Path.home() / ".hermes" / "sessions",
        Path.home() / ".hermes-desktop" / "sessions",
        *_windows_drive_hermes_session_dirs(),
    ])
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


# Windows 路径: 盘符 + 至少 1 段 ([CDEFG]:\\\\... 兼容 1-8 个反斜杠 JSON 嵌套, 段名允许中文)
_WIN_PATH_RE = re.compile(
    r'([A-Za-z]):((?:\\{1,8}[^\s"\\,\[\]<>|*?:\n\r\t]+){1,15})'
)
_HERMES_PATH_DENY = {
    "windows", "program files", "program files (x86)", "programdata",
    "appdata", ".hermes", ".hermes-desktop", "system32",
}

_POSIX_PATH_RE = re.compile(
    r'((?:~|/Users|/Volumes|/home|/workspace|/private|/tmp|/var|/opt)/[^\\\s"\'\]\[{}<>|]+(?:/[^\\\s"\'\]\[{}<>|]+){0,18})'
)
_GENERIC_MEMORY_SUFFIXES = {
    ".jsonl", ".json", ".code-workspace", ".log", ".txt", ".md", ".yaml", ".yml",
    ".pbtxt",
}
_GENERIC_PATH_KEYS = {
    "cwd",
    "root",
    "rootpath",
    "project",
    "projectpath",
    "project_path",
    "workspace",
    "workspacepath",
    "workspace_path",
    "workspacefolder",
    "workspacefolders",
    "folder",
    "folderpath",
    "folderuri",
    "fileuri",
    "uri",
    "path",
    "repopath",
    "repository",
}
_GENERIC_TRACE_SKIP_DIRS = {"cache", "caches", ".system_generated"}
_GENERIC_TRACE_MAX_DIRECTORIES = 512
_PROFILE_TRACE_EXCLUDED_DIRS = {
    "gemini_cli": frozenset({"antigravity"}),
}
_PROFILE_TRACE_EXCLUDED_FILES = {
    "gemini_cli": frozenset({
        "config.json",
        "mcp_config.json",
        "settings.json",
    }),
}
_PROJECT_EVIDENCE_NAMES = (
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "requirements.txt",
    "setup.py",
    "setup.cfg",
    "pom.xml",
    "build.gradle",
    "Makefile",
    "README.md",
    "PROJECT_MEMORY.md",
    "main.py",
    "app.py",
    "index.js",
    "src",
    "app",
    "lib",
    "scripts",
    "tests",
)


def _is_generic_ignored_directory(name: str) -> bool:
    return (
        name.casefold() in _GENERIC_TRACE_SKIP_DIRS
        or is_ignored_project_directory_name(name)
    )


def _has_local_git_index(path: Path) -> bool:
    """Recognize an initialized repository without spawning Git at startup.

    A GUI-launched Git subprocess can wait on macOS protected-folder access for
    several seconds. The trace already provides the project path, so discovery
    only needs to distinguish an empty ``git init`` placeholder from a repository
    with an index. Full file validation still runs when the user enters the project.
    """
    marker = path / ".git"
    try:
        if marker.is_symlink():
            return False
        if marker.is_dir():
            index = marker / "index"
        elif marker.is_file():
            prefix, separator, value = marker.read_text(
                encoding="utf-8", errors="replace"
            )[:4096].partition(":")
            if separator != ":" or prefix.strip().casefold() != "gitdir":
                return False
            git_dir = Path(value.strip())
            if not git_dir.is_absolute():
                git_dir = path / git_dir
            index = git_dir / "index"
        else:
            return False
        return index.is_file() and index.stat().st_size >= 12
    except (OSError, ValueError):
        return False


def _has_shallow_project_evidence(path: Path) -> bool:
    """Check fixed markers or a local Git index without walking the tree."""
    for name in _PROJECT_EVIDENCE_NAMES:
        try:
            if (path / name).exists():
                return True
        except OSError:
            continue
    return _has_local_git_index(path)


def _normalize_win_path(drive: str, rest: str) -> str:
    parts = [p for p in re.split(r"\\+", rest) if p]
    if not parts:
        return ""
    return f"{drive.upper()}:\\" + "\\".join(parts)


def _clean_path_candidate(value: str) -> str:
    return value.strip().strip('"\'`').rstrip(".,;:)]}")


def _path_from_uri_or_raw(value: str) -> str | None:
    raw = _clean_path_candidate(value)
    if not raw:
        return None
    if raw.startswith("file://"):
        return _uri_to_path(raw)
    return raw


def _generic_project_for_path(value: str) -> Path | None:
    raw = _path_from_uri_or_raw(value)
    if not raw:
        return None
    try:
        p = Path(raw).expanduser()
    except (OSError, ValueError):
        return None
    if not _is_local_path_candidate(raw, p):
        return None
    if p.is_absolute() and len(p.parts) > 1:
        first_root = Path(p.anchor) / p.parts[1]
        if not first_root.exists():
            return None

    cur = p if p.exists() and p.is_dir() else p.parent
    while cur and not cur.exists():
        nxt = cur.parent
        if nxt == cur:
            return None
        cur = nxt
    if not cur or not cur.exists() or not cur.is_dir():
        return None
    if any(_is_generic_ignored_directory(part) for part in cur.parts):
        return None

    root = _git_root(cur) or _manifest_project_root(cur)
    if root and not _is_generic_root(str(root)):
        return root
    if _is_generic_root(str(cur)) or not _has_shallow_project_evidence(cur):
        return None
    return cur


def _iter_json_path_values(value: object) -> Iterable[str]:
    if isinstance(value, dict):
        for key, nested in value.items():
            key_norm = re.sub(r"[^a-z0-9]+", "", str(key).lower())
            if key_norm in _GENERIC_PATH_KEYS:
                if isinstance(nested, str):
                    yield nested
                elif isinstance(nested, list):
                    for item in nested:
                        if isinstance(item, str):
                            yield item
                        elif isinstance(item, dict):
                            yield from _iter_json_path_values(item)
                elif isinstance(nested, dict):
                    yield from _iter_json_path_values(nested)
            elif isinstance(nested, (dict, list)):
                yield from _iter_json_path_values(nested)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, (dict, list)):
                yield from _iter_json_path_values(item)


def _iter_path_candidates_from_text(text: str) -> Iterable[str]:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if parsed is not None:
        yield from _iter_json_path_values(parsed)
    for m in _WIN_PATH_RE.finditer(text):
        raw = _normalize_win_path(m.group(1), m.group(2))
        if raw:
            yield raw
    for m in _POSIX_PATH_RE.finditer(text):
        raw = _clean_path_candidate(m.group(1))
        if raw:
            yield raw


def _iter_regex_path_candidates(text: str) -> Iterable[str]:
    for match in _WIN_PATH_RE.finditer(text):
        raw = _normalize_win_path(match.group(1), match.group(2))
        if raw:
            yield raw
    for match in _POSIX_PATH_RE.finditer(text):
        raw = _clean_path_candidate(match.group(1))
        if raw:
            yield raw


def _is_local_path_candidate(raw: str, path: Path) -> bool:
    if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", raw):
        return False
    if sys.platform == "darwin" and path.is_absolute() and len(path.parts) > 1:
        return path.parts[1] in {"Users", "Volumes", "private", "tmp", "var", "opt"}
    return True


def _iter_memory_files(
    root: Path,
    max_files: int = 260,
    *,
    excluded_directory_names: frozenset[str] = frozenset(),
) -> list[Path]:
    if root.is_file():
        return [root] if _is_safe_trace_file(root.parent, root) else []
    files: list[Path] = []
    visited_directories = 0
    try:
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
                if (
                    _is_generic_ignored_directory(name)
                    or name.casefold() in excluded_directory_names
                ):
                    continue
                try:
                    if (current / name).is_symlink():
                        continue
                except OSError:
                    continue
                traversable.append(name)
            dirnames[:] = sorted(traversable, key=str.casefold)
            if visited_directories >= _GENERIC_TRACE_MAX_DIRECTORIES:
                dirnames[:] = []
            for name in sorted(filenames, key=str.casefold):
                child = current / name
                if len(files) >= max_files * 3:
                    break
                if not _is_safe_trace_file(root, child):
                    continue
                if child.suffix.lower() not in _GENERIC_MEMORY_SUFFIXES:
                    continue
                try:
                    if child.stat().st_size > 4_000_000:
                        continue
                except OSError:
                    continue
                files.append(child)
            if len(files) >= max_files * 3 or visited_directories >= _GENERIC_TRACE_MAX_DIRECTORIES:
                break
    except (OSError, PermissionError):
        return []
    files.sort(key=_mtime_float, reverse=True)
    return files[:max_files]


def _iter_profile_memory_files(
    profile: AgentProfile,
    root: Path,
    *,
    max_files: int,
) -> list[Path]:
    excluded_dirs = _PROFILE_TRACE_EXCLUDED_DIRS.get(profile.id, frozenset())
    excluded_files = _PROFILE_TRACE_EXCLUDED_FILES.get(profile.id, frozenset())
    return [
        path
        for path in _iter_memory_files(
            root,
            max_files=max_files,
            excluded_directory_names=excluded_dirs,
        )
        if path.name.casefold() not in excluded_files
    ]


def _profile_memory_roots(profile: AgentProfile) -> list[tuple[Path, bool]]:
    roots: list[tuple[Path, bool]] = []
    env_key = f"DEBRIEF_AGENT_ROOTS_{profile.id.upper()}"
    env_value = os.environ.get(env_key, "")
    for raw in env_value.split(os.pathsep):
        if raw.strip():
            roots.append((Path(os.path.expandvars(raw.strip())).expanduser(), True))
    for raw in profile.memory_roots:
        roots.extend((path, False) for path in _platform_profile_roots(raw))
    unique: list[tuple[Path, bool]] = []
    seen: set[str] = set()
    for root, configured in roots:
        key = os.path.normcase(str(root))
        if key in seen:
            continue
        seen.add(key)
        unique.append((root, configured))
    return unique


_MAC_APP_SUPPORT_PREFIX = "~/Library/Application Support/"


def _platform_profile_roots(
    raw: str,
    platform_name: str | None = None,
) -> list[Path]:
    """Translate a registered macOS app-state root to the active platform."""
    raw = raw.strip()
    if not raw:
        return []
    system = platform_name or sys.platform
    if not raw.startswith(_MAC_APP_SUPPORT_PREFIX):
        return [Path(os.path.expandvars(raw)).expanduser()]

    suffix = Path(raw[len(_MAC_APP_SUPPORT_PREFIX):])
    if system == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif system == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return [base / suffix]


_AGENT_INTERNAL_HOME_DIRS = {
    ".aider", ".claude", ".codex", ".config", ".cursor", ".gemini",
    ".hermes", ".local", ".opencode", ".qoder", ".trae", ".vscode",
    "appdata", "application data",
}


def _is_agent_internal_path(path: Path) -> bool:
    """Reject tool state/cache roots that contain code but are not user projects."""
    try:
        resolved = path.expanduser().resolve()
        relative = resolved.relative_to(Path.home().resolve())
    except (OSError, ValueError):
        return False
    if not relative.parts:
        return False
    first = relative.parts[0].lower()
    return first in _AGENT_INTERNAL_HOME_DIRS or first == "library"


def _is_system_temporary_path(path: Path) -> bool:
    try:
        resolved = path.expanduser().resolve()
    except (OSError, ValueError):
        return False
    try:
        resolved.relative_to(Path.home().resolve())
        return False
    except (OSError, ValueError):
        pass
    try:
        runtime_temp = Path(tempfile.gettempdir()).resolve()
    except (OSError, ValueError):
        runtime_temp = Path("/private/tmp")
    for root in {Path("/tmp"), Path("/private/tmp"), Path("/var/tmp"), runtime_temp}:
        try:
            resolved.relative_to(root.resolve())
            return True
        except (OSError, ValueError):
            continue
    return False


def _is_discoverable_user_project(path: Path) -> bool:
    """Validate trace-backed project paths without walking their file trees.

    Agent discovery already has direct cwd/workspace evidence. A recursive code
    check here can block startup on unavailable File Provider folders; the
    explicit import flow owns the full project-content validation instead.
    """
    try:
        resolved = path.expanduser().resolve()
    except (OSError, ValueError):
        return False
    return (
        resolved.exists()
        and resolved.is_dir()
        and not _is_generic_root(str(resolved))
        and not _is_agent_internal_path(resolved)
        and not _is_system_temporary_path(resolved)
        and _has_shallow_project_evidence(resolved)
    )


def _is_within_any_root(path: Path, roots: list[Path]) -> bool:
    try:
        resolved = path.resolve()
    except (OSError, ValueError):
        return False
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return True
        except (OSError, ValueError):
            continue
    return False


def _scan_generic_profile_projects(
    profile: AgentProfile,
    max_files: int = 260,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[dict[str, float], bool, bool]:
    project_mtimes: dict[str, float] = {}
    saw_root = False
    saw_record = False
    profile_roots = _profile_memory_roots(profile)
    memory_roots = [root for root, _configured in profile_roots if root.exists()]
    for root, configured in profile_roots:
        if cancelled and cancelled():
            break
        if not root.exists():
            continue
        saw_root = True
        if configured:
            direct = _generic_project_for_path(str(root))
            if direct is not None and _is_discoverable_user_project(direct):
                project_mtimes[str(direct)] = max(project_mtimes.get(str(direct), 0.0), _mtime_float(root))
        for file_path in _iter_profile_memory_files(
            profile,
            root,
            max_files=max_files,
        ):
            saw_record = True
            if cancelled and cancelled():
                break
            try:
                with file_path.open("r", encoding="utf-8", errors="replace") as fh:
                    for line_no, line in enumerate(fh):
                        if line_no > 280 or (cancelled and cancelled()):
                            break
                        for candidate in _iter_path_candidates_from_text(line):
                            project = _generic_project_for_path(candidate)
                            if project is None:
                                continue
                            if (
                                _is_agent_internal_path(project)
                                or _is_system_temporary_path(project)
                                or _is_within_any_root(project, memory_roots)
                            ):
                                continue
                            path = str(project)
                            project_mtimes[path] = max(project_mtimes.get(path, 0.0), _mtime_float(file_path))
            except OSError:
                continue
    return project_mtimes, saw_root, saw_record


def discover_generic_agent(
    profile: AgentProfile,
    icon: Path | None = None,
    max_files: int = 260,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> AgentInfo | None:
    """Best-effort project discovery for AI tools without a dedicated parser.

    A profile joins the source selector only when a matching local trace root
    exists and yields project evidence, or when an env-configured root points
    directly at a valid project.
    """
    project_mtimes, saw_root, saw_record = _scan_generic_profile_projects(
        profile,
        max_files=max_files,
        cancelled=cancelled,
    )
    if not project_mtimes and not saw_root:
        return None
    info = AgentInfo(
        id=profile.id,
        name=profile.name,
        icon_path=icon,
        has_local_records=saw_record,
    )
    for path, mt in project_mtimes.items():
        info.projects.append(AgentProject(
            path=path,
            name=Path(path).name or path,
            last_active=datetime.fromtimestamp(mt).isoformat(timespec="seconds") if mt else "",
            kind="folder",
            raw={"profile_family": profile.family, "generic_trace_root": saw_root},
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def _same_project_path(candidate: Path, target: Path) -> bool:
    try:
        return candidate.resolve() == target.resolve()
    except (OSError, ValueError):
        return False


def _trace_file_mentions_project(file_path: Path, target: Path) -> bool:
    try:
        with file_path.open("r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(2_000_000)
    except OSError:
        return False
    for candidate in _iter_path_candidates_from_text(text):
        project = _generic_project_for_path(candidate)
        if project is not None and _same_project_path(project, target):
            return True
    return False


def find_generic_trace_files(
    profile: AgentProfile,
    project_path: str | Path,
    max_files: int = 120,
) -> list[Path]:
    """Find local text/JSON traces that carry explicit evidence for a project."""
    try:
        target = Path(project_path).resolve()
    except (OSError, ValueError):
        return []
    matched: list[Path] = []
    seen: set[str] = set()
    for root, configured in _profile_memory_roots(profile):
        if not root.exists():
            continue
        direct_match = configured and _same_project_path(root, target)
        for file_path in _iter_profile_memory_files(
            profile,
            root,
            max_files=max_files,
        ):
            key = str(file_path)
            if key in seen:
                continue
            try:
                inside_project = file_path.resolve().is_relative_to(target)
            except (OSError, ValueError):
                inside_project = False
            if direct_match or inside_project or _trace_file_mentions_project(file_path, target):
                seen.add(key)
                matched.append(file_path)
    matched.sort(key=_mtime_float, reverse=True)
    return matched[:max_files]


def find_cursor_trace_files(project_path: str | Path, max_files: int = 120) -> list[Path]:
    base = Path.home() / ".cursor" / "projects"
    if not base.exists():
        return []
    try:
        target = Path(project_path).resolve()
    except (OSError, ValueError):
        return []
    for child in base.iterdir():
        if not child.is_dir():
            continue
        decoded = _decode_path(child.name)
        if decoded and _same_project_path(Path(decoded), target):
            return _iter_memory_files(child, max_files=max_files)
    return []


def find_project_trace_files(project_path: str | Path) -> dict[str, list[Path]]:
    """Map every locally matched agent source to the traces for one project."""
    traces: dict[str, list[Path]] = {}
    claude_files = find_claude_session_files(project_path)
    if claude_files:
        traces["claude_code"] = claude_files
    codex_files = find_codex_session_files(project_path)
    if codex_files:
        traces["codex"] = codex_files
    cursor_files = find_cursor_trace_files(project_path)
    if cursor_files:
        traces["cursor"] = cursor_files
    hermes_files = find_hermes_session_files(project_path)
    if hermes_files:
        traces["hermes"] = hermes_files

    profiles = list(all_known_profiles()) + _configured_extra_profiles()
    for profile in profiles:
        if profile.id in {"claude_code", "codex", "hermes"} or not profile.memory_roots:
            continue
        files = find_generic_trace_files(profile, project_path)
        if not files:
            continue
        current = traces.setdefault(profile.id, [])
        known = {str(path) for path in current}
        current.extend(path for path in files if str(path) not in known)
    return traces


def _git_root(path: Path) -> Path | None:
    """从 path 往上找 .git 目录, 返回项目根; 找不到返回 None."""
    cur = path if path.is_dir() else path.parent
    for _ in range(8):
        try:
            if (cur / ".git").exists():
                return cur
        except OSError:
            return None
        parent = cur.parent
        if parent == cur:
            return None
        cur = parent
    return None


def _manifest_project_root(path: Path) -> Path | None:
    """Find the nearest non-environment code manifest above a referenced file."""
    cur = path if path.is_dir() else path.parent
    markers = ("pyproject.toml", "package.json", "Cargo.toml", "go.mod")
    for _ in range(14):
        try:
            if any((cur / marker).is_file() for marker in markers):
                return cur
        except OSError:
            return None
        parent = cur.parent
        if parent == cur:
            return None
        cur = parent
    return None


_USER_GENERIC_DIRS = {
    # 用户特殊目录, 不算项目根 (即使有代码也太宽泛, 该用更深的子目录)
    str(Path.home()).lower(),
    str(Path.home() / "Documents").lower(),
    str(Path.home() / "Desktop").lower(),
    str(Path.home() / "Downloads").lower(),
    str(Path.home() / "Pictures").lower(),
    str(Path.home() / "Videos").lower(),
    str(Path.home() / "Music").lower(),
}


def _is_generic_root(path: str) -> bool:
    """是否是用户主页/Documents 这类太宽泛、不该当项目根的目录."""
    return str(Path(path)).lower() in _USER_GENERIC_DIRS


def _hermes_project_for_path(p_str: object) -> Path | None:
    """从路径字符串反推项目根: 优先 .git 根, 否则最深存在的目录且非特殊文件夹."""
    if not isinstance(p_str, str):
        return None
    try:
        p = Path(p_str).expanduser()
    except (OSError, TypeError, ValueError):
        return None
    if not _is_local_path_candidate(p_str, p):
        return None
    if not p.is_absolute() and not p.exists():
        return None
    if p.is_absolute() and len(p.parts) > 1:
        first_root = Path(p.anchor) / p.parts[1]
        if not first_root.exists():
            return None
    cur = p if p.exists() and p.is_dir() else p.parent
    while cur and not cur.exists():
        nxt = cur.parent
        if nxt == cur:
            return None
        cur = nxt
    if not cur or not cur.is_dir():
        return None
    low = str(cur).lower()
    if any(seg in low for seg in (r"\windows", r"\program files", r"\appdata\local\temp",
                                   r"\.hermes\sessions", r"\.hermes\sandboxes",
                                   r"\node_modules\\", r"\.venv\\", r"\__pycache__")):
        return None
    # 优先 git 根
    root = _git_root(cur) or _manifest_project_root(cur)
    if (
        root and len(root.parts) >= 3
        and str(root).lower() not in _USER_GENERIC_DIRS
        and not _is_agent_internal_path(root)
        and not _is_system_temporary_path(root)
    ):
        return root
    # 否则 cur 必须 ≥ 3 段 且 不是用户特殊文件夹
    if len(cur.parts) < 3:
        return None
    if low in _USER_GENERIC_DIRS:
        return None
    if _is_agent_internal_path(cur) or _is_system_temporary_path(cur):
        return None
    return cur


def _hermes_scan_session(jsonl: Path) -> Path | None:
    """扫一个 session jsonl, 返回最可能的项目根目录 (按路径出现频率)."""
    counts: dict[Path, int] = {}
    try:
        with jsonl.open("rb") as fh:
            size = jsonl.stat().st_size
            head = fh.read(256_000)
            tail = b""
            if size > len(head):
                fh.seek(max(len(head), size - 256_000))
                tail = fh.read(256_000)
            text = (head + b"\n" + tail).decode("utf-8", errors="replace")
    except OSError:
        return None
    seen: set[str] = set()
    for candidate in _iter_regex_path_candidates(text):
        if not isinstance(candidate, str):
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        if len(seen) > 300:
            break
        root = _hermes_project_for_path(candidate)
        if root is None:
            continue
        counts[root] = counts.get(root, 0) + 1
    if not counts:
        return None
    # 频率最高, 同频取路径更深的 (更具体)
    return max(counts.items(), key=lambda kv: (kv[1], len(kv[0].parts)))[0]


def _hermes_cache_path() -> Path:
    return ensure_private_directory(user_data_dir()) / "hermes_session_cache.json"


def _hermes_load_cache() -> dict[str, object]:
    try:
        p = _hermes_cache_path()
    except OSError:
        return {}
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _hermes_save_cache(cache: dict[str, object]) -> None:
    try:
        _hermes_cache_path().write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _hermes_cached_project(session: Path, cached: object) -> tuple[bool, str]:
    if not isinstance(cached, dict):
        return False, ""
    project = cached.get("project")
    if not isinstance(project, str):
        return False, ""
    try:
        stat = session.stat()
    except OSError:
        return False, ""
    valid = (
        cached.get("size") == stat.st_size
        and cached.get("mtime_ns") == stat.st_mtime_ns
    )
    return valid, project if valid else ""


def _hermes_cache_record(session: Path, project: str) -> dict[str, object]:
    try:
        stat = session.stat()
    except OSError:
        return {"project": project, "size": -1, "mtime_ns": -1}
    return {
        "project": project,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def _recent_hermes_sessions(max_sessions: int) -> list[Path]:
    sessions: list[Path] = []
    for root in _hermes_session_dirs():
        if not root.exists():
            continue
        sessions.extend(
            path
            for pattern in ("*.jsonl", "*.json")
            for path in root.glob(pattern)
            if _is_safe_trace_file(root, path) and path.name != "sessions.json"
        )
    sessions.sort(key=_mtime_float, reverse=True)
    return sessions[:max_sessions]


def find_hermes_session_files(
    project_path: str | Path,
    max_sessions: int = 150,
) -> list[Path]:
    try:
        target = Path(project_path).resolve()
    except (OSError, ValueError):
        return []
    cache = _hermes_load_cache()
    dirty = False
    matched: list[Path] = []
    for session in _recent_hermes_sessions(max_sessions):
        key = str(session)
        valid, cached_project = _hermes_cached_project(session, cache.get(key))
        if not valid:
            root = _hermes_scan_session(session)
            cached_project = str(root) if root else ""
            cache[key] = _hermes_cache_record(session, cached_project)
            dirty = True
        if cached_project and _same_project_path(Path(cached_project), target):
            matched.append(session)
    if dirty:
        _hermes_save_cache(cache)
    return matched


def discover_hermes(icon: Path | None = None, max_sessions: int = 150) -> AgentInfo:
    """扫 Hermes jsonl 里的 Windows 路径反推项目根 (.git 优先), 按文件夹聚合.

    缓存同时记录路径、大小和修改时间；持续增长的 session 会自动重新扫描。
    只扫最近 max_sessions 个 session, 已缓存的直接命中.
    """
    info = AgentInfo(id="hermes", name="Hermes", icon_path=icon)
    sessions = _recent_hermes_sessions(max_sessions)
    if not sessions:
        return info
    info.has_local_records = True
    cache = _hermes_load_cache()
    cache_dirty = False
    proj_to_mtime: dict[str, float] = {}  # path -> latest session mtime
    for s in sessions:
        key = str(s)
        valid, project_path = _hermes_cached_project(s, cache.get(key))
        if not valid:
            root = _hermes_scan_session(s)
            project_path = str(root) if root else ""
            cache[key] = _hermes_cache_record(s, project_path)
            cache_dirty = True
        elif project_path:
            validated = _hermes_project_for_path(project_path)
            if validated is None:
                root = _hermes_scan_session(s)
                project_path = str(root) if root else ""
                cache[key] = _hermes_cache_record(s, project_path)
                cache_dirty = True
            else:
                project_path = str(validated)
        if not project_path:
            continue
        # 缓存路径仍需存在；内容级验证留到用户真正进入复盘时执行。
        if not Path(project_path).exists() or not Path(project_path).is_dir():
            continue
        try:
            mt = s.stat().st_mtime
        except OSError:
            mt = 0
        if project_path not in proj_to_mtime or mt > proj_to_mtime[project_path]:
            proj_to_mtime[project_path] = mt
    if cache_dirty:
        _hermes_save_cache(cache)
    for path, mt in proj_to_mtime.items():
        if not _is_discoverable_user_project(Path(path)):
            continue
        info.projects.append(AgentProject(
            path=path,
            name=Path(path).name or path,
            last_active=datetime.fromtimestamp(mt).isoformat(timespec="seconds") if mt else "",
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def _vscode_storage_paths(platform_name: str | None = None) -> list[Path]:
    configured = os.environ.get("DEBRIEF_VSCODE_STORAGE_PATHS", "")
    paths = [
        Path(raw.strip()).expanduser()
        for raw in configured.split(os.pathsep)
        if raw.strip()
    ]
    system = platform_name or sys.platform
    products = ("Code", "Code - Insiders", "VSCodium")
    if system == "darwin":
        config_root = Path.home() / "Library" / "Application Support"
    elif system == "win32":
        config_root = Path(os.environ.get("APPDATA") or Path.home())
    else:
        config_root = Path(
            os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")
        )
    paths.extend(
        config_root / product / "User" / "globalStorage" / "storage.json"
        for product in products
    )
    return list(dict.fromkeys(paths))


def discover_vscode(icon: Path | None = None) -> AgentInfo:
    """Read recent VS Code workspaces from all installed desktop channels."""
    info = AgentInfo(id="vscode", name="VSCode", icon_path=icon)
    uris: list[str] = []
    for storage_path in _vscode_storage_paths():
        if not storage_path.is_file():
            continue
        try:
            data = json.loads(storage_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for folder in (data.get("backupWorkspaces") or {}).get("folders") or []:
            uri = folder.get("folderUri") or ""
            if uri:
                uris.append(uri)
        for uri in ((data.get("profileAssociations") or {}).get("workspaces") or {}).keys():
            if uri:
                uris.append(uri)
    info.has_local_records = bool(uris)
    seen: set[str] = set()
    for uri in uris:
        path = _uri_to_path(uri)
        if not path or path in seen:
            continue
        seen.add(path)
        if not Path(path).exists() or not Path(path).is_dir():
            continue
        if not _is_discoverable_user_project(Path(path)):
            continue
        info.projects.append(AgentProject(
            path=path, name=Path(path).name or path,
            last_active="",
            kind="folder",
        ))
    return info


def _uri_to_path(uri: str) -> str | None:
    """file:///c%3A/Users/name/project -> C:\\Users\\name\\project; macOS keeps /Users/name/project."""
    if not uri.startswith("file://"):
        return None
    from urllib.parse import unquote
    p = unquote(uri[len("file://"):])
    if p.startswith("localhost/"):
        p = p[len("localhost"):]
    if re.match(r"^/[A-Za-z]:", p):
        p = p[1:]
    if re.match(r"^[A-Za-z]:", p):
        return p.replace("/", "\\")
    return p


def _configured_extra_profiles() -> list[AgentProfile]:
    """Load optional user-defined source profiles from DEBRIEF_AGENT_SOURCES_JSON.

    Expected shape:
    [{"id": "super-agent-os", "name": "Super Agent OS", "roots": ["~/Library/..."]}]
    """
    raw = os.environ.get("DEBRIEF_AGENT_SOURCES_JSON", "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("DEBRIEF_AGENT_SOURCES_JSON 不是合法 JSON")
        return []
    if not isinstance(data, list):
        return []
    profiles: list[AgentProfile] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        source_id = normalize_agent_id(str(item.get("id") or item.get("name") or "agent"))
        base = profile_for_agent(source_id, str(item.get("name") or source_id))
        roots = item.get("roots") or item.get("memory_roots") or []
        if isinstance(roots, str):
            roots = [roots]
        root_tuple = tuple(str(root) for root in roots if str(root).strip())
        if not root_tuple:
            continue
        profiles.append(AgentProfile(
            id=base.id,
            name=str(item.get("name") or base.name),
            code=str(item.get("code") or base.code)[:2].upper(),
            accent=str(item.get("accent") or base.accent),
            blurb=str(item.get("blurb") or base.blurb),
            family=str(item.get("family") or base.family),
            asset_names=base.asset_names,
            local_paths=base.local_paths,
            memory_roots=root_tuple,
        ))
    return profiles


# ============================================================
# 主入口
# ============================================================

def discover_all(
    icons: dict[str, Path] | None = None,
    *,
    cancelled: Callable[[], bool] | None = None,
) -> list[AgentInfo]:
    icons = icons or {}
    out: list[AgentInfo] = []
    dedicated_ids: set[str] = set()
    for fn, aid in [
        (discover_hermes, "hermes"),
        (discover_claude_code, "claude_code"),
        (discover_cursor, "cursor"),
        (discover_vscode, "vscode"),
        (discover_codex, "codex"),
    ]:
        if cancelled and cancelled():
            return out
        dedicated_ids.add(aid)
        try:
            out.append(fn(icons.get(aid)))
        except Exception:
            logger.exception("discover {} 失败", aid)
            profile = profile_for_agent(aid)
            out.append(AgentInfo(id=profile.id, name=profile.name, icon_path=icons.get(aid)))

    seen = {agent.id for agent in out}
    generic_profiles = [
        profile
        for profile in all_known_profiles()
        if profile.id not in dedicated_ids and profile.id not in seen and profile.memory_roots
    ]
    generic_profiles.extend(
        profile for profile in _configured_extra_profiles() if profile.id not in dedicated_ids and profile.id not in seen
    )
    for profile in generic_profiles:
        if cancelled and cancelled():
            break
        try:
            info = discover_generic_agent(
                profile,
                icons.get(profile.id),
                cancelled=cancelled,
            )
        except Exception:
            logger.exception("discover generic {} 失败", profile.id)
            continue
        if info is None:
            continue
        out.append(info)
        seen.add(info.id)
    return out

"""AI 编码 agent 自动发现 + 项目历史聚合。

内置 discoverer 覆盖当前主流入口:
- Claude Code: ~/.claude/projects/<encoded>/ 子目录 = 项目, 内含 .jsonl session
- Cursor:      ~/.cursor/projects/<id>/      子目录 = 工作区 (canvases/terminals/mcps 等)
- Codex:       ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl, 按 .jsonl 里 "cwd" 字段聚合成项目
- Hermes:      G:\\.hermes\\sessions\\*.jsonl 直接 session 文件 (无 cwd 元数据, MVP 仅显示 session)
- VSCode:      %APPDATA%\\Code\\User\\globalStorage\\storage.json 的 backupWorkspaces.folders

来源画像、缩写和图标由 agent_profiles 统一管理, 可覆盖 qoder、zcode、trae
等尚未内置 discoverer 的新 agent, 也能给未知来源生成稳定 fallback.

保留 v0.2 兼容: encode_project_path() / find_claude_session_files() 不变.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

from loguru import logger

from .agent_profiles import profile_for_agent
from .project_scanner import has_code_files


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
        files.extend(c.glob("*.jsonl"))
    return files


# ============================================================
# 工具
# ============================================================

def _mtime_iso(p: Path) -> str:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return ""


def _decode_path(encoded: str) -> str | None:
    """C--Users-17583-feishu-bridge → C:\\Users\\17583\\feishu-bridge

    编码歧义: '-' 同时代表 ':' / '\\' / 原文 '-'. 问文件系统消歧 —— 从盘符开始,
    每层尝试把后续 tokens 用 '-' 连成最长的匹配子目录名.
    """
    if not encoded or "-" not in encoded:
        return None
    m = re.match(r"^([A-Za-z])-+(.+)$", encoded)
    if not m:
        return None
    drive, rest = m.group(1), m.group(2)
    tokens = [t for t in rest.split("-") if t]
    if not tokens:
        return None
    cur = Path(f"{drive.upper()}:\\")
    if not cur.exists():
        return None
    i = 0
    while i < len(tokens):
        if not cur.is_dir():
            return None
        try:
            children_lower = {c.name.lower(): c.name for c in cur.iterdir() if c.is_dir()}
        except (OSError, PermissionError):
            return None
        matched = None
        # 贪心: 尝试 tokens[i:j], j 从大到小, 优先最长匹配 (feishu-bridge 比 feishu 优先)
        for j in range(len(tokens), i, -1):
            cand = "-".join(tokens[i:j]).lower()
            if cand in children_lower:
                matched = children_lower[cand]
                cur = cur / matched
                i = j
                break
        if matched is None:
            # 已无法继续匹配, fallback: 余下 tokens 用 '-' 拼起当一段 (即使不存在, 让上层判 exists=False)
            tail = "-".join(tokens[i:])
            return str(cur / tail)
    return str(cur)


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
        decoded = _decode_path(child.name)
        if not decoded or not Path(decoded).exists() or not Path(decoded).is_dir():
            continue  # 文件夹不在了 → 跳过 (不放点不开的项)
        if _is_generic_root(decoded) or not has_code_files(decoded):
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
        decoded = _decode_path(child.name)
        if not decoded or not Path(decoded).exists() or not Path(decoded).is_dir():
            continue
        if _is_generic_root(decoded) or not has_code_files(decoded):
            continue
        info.projects.append(AgentProject(
            path=decoded,
            name=Path(decoded).name or decoded,
            last_active=_mtime_iso(child),
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def _scan_codex_cwds(base: Path, max_files: int = 200) -> dict[str, str]:
    """扫 Codex jsonl, 拿每个文件第 1 个 "cwd" 字段, 按 cwd 聚合.

    返回 {cwd_path: latest_jsonl_mtime_iso}
    """
    cwd_to_mtime: dict[str, str] = {}
    files = list(base.rglob("rollout-*.jsonl"))
    files.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    for f in files[:max_files]:
        try:
            with f.open("r", encoding="utf-8") as fh:
                for i, line in enumerate(fh):
                    if i > 30:    # 头 30 行内找
                        break
                    m = re.search(r'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"', line)
                    if m:
                        cwd_raw = m.group(1)
                        # JSON 解 \\ → \
                        try:
                            cwd = json.loads(f'"{cwd_raw}"')
                        except Exception:
                            cwd = cwd_raw.replace("\\\\", "\\")
                        mt = _mtime_iso(f)
                        if cwd not in cwd_to_mtime or mt > cwd_to_mtime[cwd]:
                            cwd_to_mtime[cwd] = mt
                        break
        except OSError:
            continue
    return cwd_to_mtime


def discover_codex(icon: Path | None = None) -> AgentInfo:
    """按 jsonl 的 cwd 字段聚合 codex session → 项目, 只保留真实存在的文件夹."""
    base = Path.home() / ".codex" / "sessions"
    info = AgentInfo(id="codex", name="Codex", icon_path=icon)
    if not base.exists():
        return info
    cwds = _scan_codex_cwds(base)
    for cwd, mt in cwds.items():
        if not cwd or not Path(cwd).exists() or not Path(cwd).is_dir():
            continue
        if _is_generic_root(cwd) or not has_code_files(cwd):
            continue
        info.projects.append(AgentProject(
            path=cwd,
            name=Path(cwd).name or cwd,
            last_active=mt,
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


_HERMES_SESSIONS_DIR = Path(r"G:\.hermes\sessions")
# Windows 路径: 盘符 + 至少 1 段 ([CDEFG]:\\\\... 兼容 1-8 个反斜杠 JSON 嵌套, 段名允许中文)
_WIN_PATH_RE = re.compile(
    r'([A-Za-z]):((?:\\{1,8}[^\s"\\,\[\]<>|*?:\n\r\t]+){1,15})'
)
_HERMES_PATH_DENY = {
    "windows", "program files", "program files (x86)", "programdata",
    "appdata", ".hermes", ".hermes-desktop", "system32",
}


def _normalize_win_path(drive: str, rest: str) -> str:
    parts = [p for p in re.split(r"\\+", rest) if p]
    if not parts:
        return ""
    return f"{drive.upper()}:\\" + "\\".join(parts)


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


def _hermes_project_for_path(p_str: str) -> Path | None:
    """从路径字符串反推项目根: 优先 .git 根, 否则最深存在的目录且非特殊文件夹."""
    try:
        p = Path(p_str)
    except (OSError, ValueError):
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
    root = _git_root(cur)
    if root and len(root.parts) >= 3 and str(root).lower() not in _USER_GENERIC_DIRS:
        return root
    # 否则 cur 必须 ≥ 3 段 且 不是用户特殊文件夹
    if len(cur.parts) < 3:
        return None
    if low in _USER_GENERIC_DIRS:
        return None
    return cur


def _hermes_scan_session(jsonl: Path) -> Path | None:
    """扫一个 session jsonl, 返回最可能的项目根目录 (按路径出现频率)."""
    counts: dict[Path, int] = {}
    try:
        with jsonl.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                for m in _WIN_PATH_RE.finditer(line):
                    raw = _normalize_win_path(m.group(1), m.group(2))
                    if not raw:
                        continue
                    root = _hermes_project_for_path(raw)
                    if root is None:
                        continue
                    counts[root] = counts.get(root, 0) + 1
    except OSError:
        return None
    if not counts:
        return None
    # 频率最高, 同频取路径更深的 (更具体)
    return max(counts.items(), key=lambda kv: (kv[1], len(kv[0].parts)))[0]


def _hermes_cache_path() -> Path:
    root = Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    root.mkdir(parents=True, exist_ok=True)
    return root / "hermes_session_cache.json"


def _hermes_load_cache() -> dict[str, str]:
    p = _hermes_cache_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _hermes_save_cache(cache: dict[str, str]) -> None:
    try:
        _hermes_cache_path().write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def discover_hermes(icon: Path | None = None, max_sessions: int = 150) -> AgentInfo:
    """扫 Hermes jsonl 里的 Windows 路径反推项目根 (.git 优先), 按文件夹聚合.

    缓存: %APPDATA%/debrief/hermes_session_cache.json, {session_filename: project_path}
    只扫最近 max_sessions 个 session, 已缓存的直接命中.
    """
    info = AgentInfo(id="hermes", name="Hermes", icon_path=icon)
    if not _HERMES_SESSIONS_DIR.exists():
        return info
    sessions = sorted(
        (s for s in _HERMES_SESSIONS_DIR.glob("*.jsonl") if s.is_file()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:max_sessions]
    cache = _hermes_load_cache()
    cache_dirty = False
    proj_to_mtime: dict[str, float] = {}  # path -> latest session mtime
    for s in sessions:
        key = s.name
        if key in cache:
            cached = cache[key]
            if cached == "":  # 之前确认无项目
                continue
            project_path = cached
        else:
            root = _hermes_scan_session(s)
            project_path = str(root) if root else ""
            cache[key] = project_path
            cache_dirty = True
            if not project_path:
                continue
        # 项目仍需通过 has_code_files 检查 (文件夹可能改了)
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
        if not has_code_files(path):
            continue
        info.projects.append(AgentProject(
            path=path,
            name=Path(path).name or path,
            last_active=datetime.fromtimestamp(mt).isoformat(timespec="seconds") if mt else "",
            kind="folder",
        ))
    info.projects.sort(key=lambda p: p.last_active, reverse=True)
    return info


def discover_vscode(icon: Path | None = None) -> AgentInfo:
    """读 storage.json 的 backupWorkspaces.folders + profileAssociations.workspaces.

    VSCode 最近工作区散在两处, 都读, 去重."""
    p = Path(os.environ.get("APPDATA") or "") / "Code" / "User" / "globalStorage" / "storage.json"
    info = AgentInfo(id="vscode", name="VSCode", icon_path=icon)
    if not p.exists():
        return info
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return info
    uris: list[str] = []
    for f in (data.get("backupWorkspaces") or {}).get("folders") or []:
        uri = f.get("folderUri") or ""
        if uri:
            uris.append(uri)
    for uri in ((data.get("profileAssociations") or {}).get("workspaces") or {}).keys():
        if uri:
            uris.append(uri)
    seen: set[str] = set()
    for uri in uris:
        path = _uri_to_path(uri)
        if not path or path in seen:
            continue
        seen.add(path)
        if not Path(path).exists() or not Path(path).is_dir():
            continue
        if _is_generic_root(path) or not has_code_files(path):
            continue
        info.projects.append(AgentProject(
            path=path, name=Path(path).name or path,
            last_active="",
            kind="folder",
        ))
    return info


def _uri_to_path(uri: str) -> str | None:
    """file:///c%3A/Users/17583/foo → C:\\Users\\17583\\foo"""
    if not uri.startswith("file://"):
        return None
    from urllib.parse import unquote
    p = unquote(uri[len("file://"):])
    p = p.lstrip("/")
    p = p.replace("/", "\\")
    return p


# ============================================================
# 主入口
# ============================================================

def discover_all(icons: dict[str, Path] | None = None) -> list[AgentInfo]:
    icons = icons or {}
    out: list[AgentInfo] = []
    for fn, aid in [
        (discover_hermes, "hermes"),
        (discover_claude_code, "claude_code"),
        (discover_cursor, "cursor"),
        (discover_vscode, "vscode"),
        (discover_codex, "codex"),
    ]:
        try:
            out.append(fn(icons.get(aid)))
        except Exception:
            logger.exception("discover {} 失败", aid)
            profile = profile_for_agent(aid)
            out.append(AgentInfo(id=profile.id, name=profile.name, icon_path=icons.get(aid)))
    return out

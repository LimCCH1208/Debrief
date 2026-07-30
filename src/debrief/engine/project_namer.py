"""调 LLM 给项目生成中文「这是个啥」记忆索引.

输入: 项目路径 (本地存在的目录)
输出: 标题 + 一句话用途 + 细节提示 + 记忆点, 帮用户一眼想起项目.

缓存: 平台数据目录/debrief/project_tagline_cache.json
    {<path>: {"schema": 3, "title": "...", "tagline": "...", "detail": "..."}}

LLM 失败 / 超时 / 没有 key → 返回 None, UI 退化为文件夹名显示.
"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from loguru import logger

from ..core.llm_router import LLMRouter
from ..core.outbound_privacy import redact_model_text
from ..util.platform_paths import ensure_private_directory, user_data_dir
from .project_scanner import (
    is_ignored_project_directory_name,
    is_safe_project_file,
)


_CACHE_SCHEMA = 3
_MAX_README_LINES = 60
_MAX_TREE_ENTRIES = 25
_MAX_FILE_BYTES = 6000  # 单文件读取上限
_MAX_CUE_CHARS = 36
_MAX_TECH_CHARS = 30
_MAX_DISAMBIGUATED_TITLE_CHARS = 36
_LEGACY_LIST_ITEM_CHARS = 18
_PATH_CUE_PRIORITY = (
    "main.py",
    "app.py",
    "server.py",
    "manage.py",
    "index.ts",
    "index.tsx",
    "index.js",
    "index.jsx",
    "src",
    "app",
    "lib",
    "README.md",
    "README.rst",
    "README.txt",
    "tests",
    "test",
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
)
_PATH_CUE_NOISE_NAMES = {
    "$tmp",
    "tmp",
    "temp",
    "build",
    "dist",
    "out",
    "output",
    "coverage",
    "logs",
    "node_modules",
    "__pycache__",
}
_PATH_CUE_NOISE_SUFFIXES = {
    ".lock",
    ".log",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".db",
    ".sqlite",
    ".sqlite3",
}


def _appdata() -> Path:
    return ensure_private_directory(user_data_dir())


def _cache_path() -> Path:
    return _appdata() / "project_tagline_cache.json"


def load_cache() -> dict[str, dict]:
    p = _cache_path()
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_cache(cache: dict) -> None:
    try:
        _cache_path().write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def get_cached_tagline(path: str) -> str | None:
    return load_cache().get(path, {}).get("tagline")


def cache_entry_is_complete(entry: dict | None) -> bool:
    """Return True only for a current, model-enriched memory index."""
    if not isinstance(entry, dict):
        return False
    try:
        schema = int(entry.get("schema") or 1)
    except (TypeError, ValueError):
        return False
    if schema < _CACHE_SCHEMA:
        return False
    source = str(entry.get("source") or "").strip().casefold()
    if source not in {"llm", "llm_text"} or entry.get("needs_refresh"):
        return False
    return bool(entry.get("title") and entry.get("tagline") and entry.get("detail"))


def get_cached_project_index(path: str) -> dict | None:
    """Return a normalized project index from cache, supporting old v1 entries."""
    entry = load_cache().get(path)
    if not isinstance(entry, dict):
        return None
    return _normalize_index(entry, Path(path))


def _read_head_bytes(p: Path, max_bytes: int) -> str:
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(max_bytes)
    except OSError:
        return ""


def _safe_metadata_file(root: Path, name: str) -> Path | None:
    candidate = root / name
    return candidate if is_safe_project_file(root, candidate) else None


def _iter_visible_children(path: Path) -> list[Path]:
    try:
        children = []
        for c in sorted(path.iterdir(), key=lambda x: x.name.lower()):
            if c.name.startswith(".") and c.name not in {".env.example", ".github"}:
                continue
            if c.is_dir() and is_ignored_project_directory_name(c.name):
                continue
            children.append(c)
            if len(children) >= _MAX_TREE_ENTRIES:
                break
        return children
    except OSError:
        return []


def _gather_context(path: Path) -> str:
    """收集 LLM 输入: 一级文件树 + README + pyproject/package.json/Cargo.toml 头部."""
    parts: list[str] = []

    # 1) 一级目录树
    children = _iter_visible_children(path)
    if children:
        tree = "\n".join(f"{'[dir]' if c.is_dir() else '[file]'} {c.name}" for c in children)
        parts.append(f"项目文件树 (顶层):\n{tree}")

    # 2) README
    for name in ("README.md", "readme.md", "README.rst", "README.txt"):
        f = _safe_metadata_file(path, name)
        if f is not None:
            head = _read_head_bytes(f, _MAX_FILE_BYTES)
            if head.strip():
                parts.append(f"{name}:\n{head}")
            break

    # 3) 项目元文件 (告诉语言/框架)
    for name in ("pyproject.toml", "package.json", "Cargo.toml", "go.mod", "build.gradle"):
        f = _safe_metadata_file(path, name)
        if f is not None:
            head = _read_head_bytes(f, 2000)
            if head.strip():
                parts.append(f"{name}:\n{head}")
            break

    return "\n\n---\n\n".join(parts) if parts else "(没找到 README 或元文件)"


def _first_readme(path: Path) -> tuple[str, str] | None:
    for name in (
        "README.md",
        "readme.md",
        "README.rst",
        "README.txt",
        "PROJECT_MEMORY.md",
        "CURRENT_GOAL.md",
        "CHARTER.md",
    ):
        f = _safe_metadata_file(path, name)
        if f is not None:
            head = _read_head_bytes(f, _MAX_FILE_BYTES)
            if head.strip():
                return name, head
    for child in _iter_visible_children(path):
        if child.suffix.casefold() != ".md":
            continue
        if not is_safe_project_file(path, child):
            continue
        head = _read_head_bytes(child, _MAX_FILE_BYTES)
        if head.strip():
            return child.name, head
    return None


def _compact_space(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _clip(text: str, limit: int) -> str:
    text = _compact_space(text)
    if len(text) <= limit:
        return text
    clipped = text[:limit]
    if re.search(r"[A-Za-z]", clipped):
        boundary = clipped.rfind(" ")
        if boundary >= int(limit * 0.6):
            clipped = clipped[:boundary]
    return clipped.rstrip(" ,，。.;；:：/-") + "…"


def _plain_markdown_line(line: str) -> str:
    text = line.strip()
    text = re.sub(r"^#{1,6}\s*", "", text)
    text = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", text)
    text = re.sub(r"^\s*>\s*", "", text)
    text = re.sub(r"!\[[^\]]*]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("`", "").replace("**", "").replace("__", "")
    return _compact_space(text.strip("*_~| "))


def _read_project_metadata(path: Path) -> dict:
    """Best-effort local metadata from pyproject/package/Cargo/go files."""
    pyproject = _safe_metadata_file(path, "pyproject.toml")
    if pyproject is not None:
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8", errors="replace"))
            project = data.get("project") or {}
            return {
                "name": project.get("name"),
                "description": project.get("description"),
                "dependencies": project.get("dependencies") or [],
            }
        except Exception:
            pass
    package = _safe_metadata_file(path, "package.json")
    if package is not None:
        try:
            data = json.loads(package.read_text(encoding="utf-8", errors="replace"))
            deps = list((data.get("dependencies") or {}).keys())
            deps += list((data.get("devDependencies") or {}).keys())
            return {
                "name": data.get("name"),
                "description": data.get("description"),
                "dependencies": deps,
            }
        except Exception:
            pass
    cargo = _safe_metadata_file(path, "Cargo.toml")
    if cargo is not None:
        try:
            data = tomllib.loads(cargo.read_text(encoding="utf-8", errors="replace"))
            package_data = data.get("package") or {}
            return {
                "name": package_data.get("name"),
                "description": package_data.get("description"),
                "dependencies": list((data.get("dependencies") or {}).keys()),
            }
        except Exception:
            pass
    go_mod = _safe_metadata_file(path, "go.mod")
    if go_mod is not None:
        head = _read_head_bytes(go_mod, 1000)
        m = re.search(r"^module\s+(.+)$", head, re.MULTILINE)
        return {"name": m.group(1).strip() if m else None, "description": None, "dependencies": []}
    return {}


def _read_readme_summary(path: Path) -> tuple[str | None, str | None]:
    found = _first_readme(path)
    if not found:
        return None, None
    name, text = found
    lines = [line.strip() for line in text.splitlines()[:_MAX_README_LINES]]
    title = None
    body_lines: list[str] = []
    in_code = False
    for line in lines:
        if not line:
            continue
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if title is None and line.startswith("#"):
            title = _plain_markdown_line(line)
            continue
        if (
            line.startswith("!")
            or line.startswith("[!")
            or re.match(r"^(?:updated|更新时间)\s*[:：]", line, re.IGNORECASE)
            or re.fullmatch(r"[-:| ]+", line)
        ):
            continue
        plain = _plain_markdown_line(line)
        if not plain or plain == title:
            continue
        body_lines.append(plain)
        if len(body_lines) >= 4:
            break
    if name == "PROJECT_MEMORY.md":
        return path.name, f"{path.name} 的长期项目记忆、当前目标与防复发规则"
    if name == "CURRENT_GOAL.md":
        return path.name, f"{path.name} 的当前研究目标、验收标准与下一步路线"
    if name == "CHARTER.md":
        return path.name, f"{path.name} 的项目边界、验收标准与实现约束"
    if name.casefold() not in {
        "readme.md",
        "readme.rst",
        "readme.txt",
    }:
        fallback_title = (
            "NotebookLM 课程笔记"
            if "notebooklm" in path.name.casefold()
            else path.name
        )
        return fallback_title, _compact_space(" ".join(body_lines)) or None
    return title, _compact_space(" ".join(body_lines)) or None


def _detect_tech(path: Path, dependencies: list | None = None) -> list[str]:
    children = _iter_visible_children(path)
    names = {c.name for c in children}
    deps = " ".join(map(str, dependencies or [])).lower()
    has_top_level_python = any(c.suffix.lower() == ".py" for c in children)
    has_top_level_database = any(
        c.suffix.lower() in {".db", ".sqlite", ".sqlite3"} for c in children
    )
    tech: list[str] = []
    checks = [
        ("Python", "pyproject.toml" in names or "requirements.txt" in names or has_top_level_python),
        ("PySide6", "pyside6" in deps),
        ("Qt", "pyqt" in deps or "pyside" in deps),
        ("LLM", "litellm" in deps or "openai" in deps or "anthropic" in deps),
        ("Node", "package.json" in names),
        ("React", "react" in deps or "vite" in deps or "next" in deps),
        ("Rust", "Cargo.toml" in names),
        ("Go", "go.mod" in names),
        ("SQLite", "sqlite" in deps or has_top_level_database),
        ("Docker", "Dockerfile" in names or "docker-compose.yml" in names),
        ("Tests", "tests" in names or "test" in names),
    ]
    for label, ok in checks:
        if ok and label not in tech:
            tech.append(label)
    return tech[:6]


def _path_cues(path: Path) -> list[str]:
    children = _iter_visible_children(path)
    candidates = [
        child
        for child in children
        if not child.name.startswith((".", "$"))
        and child.name.casefold() not in _PATH_CUE_NOISE_NAMES
        and child.suffix.casefold() not in _PATH_CUE_NOISE_SUFFIXES
    ]
    names = [child.name for child in candidates]
    cues: list[str] = []
    for preferred in _PATH_CUE_PRIORITY:
        if preferred in names:
            cues.append(preferred)
    for name in names:
        if len(cues) >= 4:
            break
        if name not in cues:
            cues.append(name)
    return cues[:4]


def build_local_project_index(path: str | Path) -> dict:
    """Build a no-LLM memory index from local files.

    This is intentionally cheap and deterministic; the LLM later upgrades the
    same fields with richer wording.
    """
    p = Path(path)
    metadata = _read_project_metadata(p)
    readme_title, readme_body = _read_readme_summary(p)
    display_title = _clip(str(metadata.get("name") or readme_title or p.name), 24)
    description = _clip(str(metadata.get("description") or readme_body or ""), 48)
    tech = _detect_tech(p, metadata.get("dependencies") or [])
    cues = _path_cues(p)
    if description:
        tagline = description
    elif tech:
        tagline = f"{'/'.join(tech[:3])} 项目"
    else:
        tagline = "本地代码项目"
    detail_bits = []
    if tech:
        detail_bits.append("技术: " + " / ".join(tech[:4]))
    if cues:
        detail_bits.append("入口线索: " + " / ".join(cues[:4]))
    detail = "；".join(detail_bits) or f"路径: {p}"
    return {
        "schema": _CACHE_SCHEMA,
        "title": display_title,
        "tagline": _clip(tagline, 56),
        "detail": _clip(detail, 90),
        "cues": cues,
        "tech": tech,
        "name_hint": p.name,
        "source": "local",
    }


def _startup_project_index(path: Path) -> dict:
    title = path.name or str(path)
    return {
        "schema": _CACHE_SCHEMA,
        "title": title,
        "tagline": "本地代码项目",
        "detail": f"从 {title} 的 Agent 轨迹进入代码复盘与课程路线",
        "cues": ["项目记忆", "代码证据", "课程路线"],
        "tech": [],
        "name_hint": title,
        "source": "local",
    }


def prepare_local_project_indexes(paths: list[str]) -> dict[str, dict]:
    """Prepare startup indexes without opening files inside user projects."""
    cache = load_cache()
    indexes: dict[str, dict] = {}
    invalid_keys = [key for key in cache if not str(key).strip()]
    for key in invalid_keys:
        cache.pop(key, None)
    changed = bool(invalid_keys)
    for raw_path in dict.fromkeys(str(path) for path in paths if path):
        path = Path(raw_path)
        fallback = _startup_project_index(path)
        cached = cache.get(raw_path)
        if isinstance(cached, dict):
            index = _normalize_index(cached, path, fallback=fallback)
            if index != cached:
                cache[raw_path] = index
                changed = True
        else:
            index = fallback
            cache[raw_path] = index
            changed = True
        indexes[raw_path] = index
    if changed:
        save_cache(cache)
    return indexes


def prepare_detailed_local_project_indexes(paths: list[str]) -> dict[str, dict]:
    """Build bounded local indexes after the learner opens an Agent.

    Startup discovery intentionally avoids opening project files. This second
    stage runs off the GUI thread and only reads the shallow metadata already
    bounded by ``build_local_project_index``. Existing model-enriched indexes
    remain authoritative.
    """
    cache = load_cache()
    indexes: dict[str, dict] = {}
    changed = False
    for raw_path in dict.fromkeys(str(path) for path in paths if path):
        path = Path(raw_path)
        cached = cache.get(raw_path)
        source = (
            str(cached.get("source") or "").strip().casefold()
            if isinstance(cached, dict)
            else ""
        )
        if isinstance(cached, dict) and source in {"llm", "llm_text"}:
            index = _normalize_index(cached, path)
        else:
            index = build_local_project_index(path)
            if index != cached:
                cache[raw_path] = index
                changed = True
        indexes[raw_path] = index
    if changed:
        save_cache(cache)
    duplicate_titles: dict[str, list[str]] = {}
    for raw_path, index in indexes.items():
        duplicate_titles.setdefault(str(index.get("title") or ""), []).append(raw_path)
    for same_title_paths in duplicate_titles.values():
        if len(same_title_paths) < 2:
            continue
        for raw_path in same_title_paths:
            index = dict(indexes[raw_path])
            parent = Path(raw_path).parent.name
            index["title"] = _clip(
                f"{index.get('title')} · {parent}",
                _MAX_DISAMBIGUATED_TITLE_CHARS,
            )
            indexes[raw_path] = index
    return indexes


def _clean_tagline(text: str) -> str | None:
    text = text.strip()
    # 去掉前后引号 / 中文括号 / 多余空白
    for ch in ("「", "」", "『", "』", "\"", "'", "`", "·", ":", "：", ".", "。"):
        text = text.strip(ch).strip()
    # 防止 LLM 不听话返回多句, 只取第 1 行
    text = text.split("\n", 1)[0].strip()
    if not text:
        return None
    if len(text) > 40:
        return text[:40].rstrip()
    return text


def _extract_json_object(raw: str) -> dict | None:
    """Parse a single JSON object from a sometimes-chatty LLM response."""
    if not raw:
        return None
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1)

    candidates = [text]
    start = text.find("{")
    if start >= 0:
        depth = 0
        in_string = False
        escaped = False
        for i, ch in enumerate(text[start:], start=start):
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[start:i + 1])
                    break

    for candidate in candidates:
        candidate = candidate.strip()
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _clean_str(value, limit: int) -> str:
    return _clip(str(value or ""), limit)


def _drop_unclosed_suffix(text: str) -> str:
    """Remove visibly truncated suffixes produced by the legacy 18-char limit."""
    cleaned = text
    for opener, closer in (("(", ")"), ("（", "）"), ("[", "]"), ("【", "】")):
        if cleaned.count(opener) > cleaned.count(closer):
            cleaned = cleaned.rsplit(opener, 1)[0].rstrip(" ,，。.;；:：/-")
    legacy_domain = re.fullmatch(
        r"([A-Za-z0-9][A-Za-z0-9._+-]*\.[A-Za-z]{2,})\s+[\u4e00-\u9fff]{1,3}",
        cleaned,
    )
    if len(cleaned) == _LEGACY_LIST_ITEM_CHARS and legacy_domain:
        cleaned = legacy_domain.group(1)
    return cleaned


def _clean_list(value, *, limit: int, item_limit: int = _MAX_CUE_CHARS) -> list[str]:
    if isinstance(value, str):
        parts = re.split(r"[,，/、|]\s*", value)
    elif isinstance(value, list):
        parts = value
    else:
        parts = []
    out: list[str] = []
    for part in parts:
        s = _drop_unclosed_suffix(_clean_str(part, item_limit))
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _normalize_index(raw: dict, path: Path, fallback: dict | None = None) -> dict:
    fallback_data = fallback
    try:
        raw_schema = int(raw.get("schema") or 1)
    except (TypeError, ValueError):
        raw_schema = 1

    def fb(key: str):
        nonlocal fallback_data
        if fallback_data is None:
            fallback_data = build_local_project_index(path)
        return fallback_data.get(key)

    title = _clean_str(raw.get("title") or raw.get("display_name") or fb("title") or path.name, 24)
    tagline = _clean_str(raw.get("tagline") or raw.get("summary") or fb("tagline") or "", 56)
    detail = _clean_str(raw.get("detail") or raw.get("memory_detail") or raw.get("description") or fb("detail") or "", 90)
    cues = _clean_list(
        raw.get("cues") or raw.get("memory_cues") or fb("cues"),
        limit=4,
        item_limit=_MAX_CUE_CHARS,
    )
    tech = _clean_list(
        raw.get("tech") or raw.get("tech_stack") or fb("tech"),
        limit=6,
        item_limit=_MAX_TECH_CHARS,
    )
    if not tagline:
        tagline = _clean_str(detail or title, 56)
    if not detail:
        detail = _clean_str(tagline, 90)
    source = str(raw.get("source") or "llm").strip() or "llm"
    normalized = {
        "schema": _CACHE_SCHEMA,
        "title": title,
        "tagline": tagline,
        "detail": detail,
        "cues": cues,
        "tech": tech,
        "name_hint": path.name,
        "source": source,
    }
    if raw.get("needs_refresh") or (
        raw_schema < _CACHE_SCHEMA and source.casefold() in {"llm", "llm_text"}
    ):
        normalized["needs_refresh"] = True
    return normalized


async def summarize_project_index(router: LLMRouter, path: str) -> dict | None:
    """调 LLM 生成详细项目记忆索引. 失败/无 key/超时 → None."""
    p = Path(path)
    if not p.exists() or not p.is_dir():
        return None
    local = build_local_project_index(p)
    context = _gather_context(p)
    prompt = (
        f"项目文件夹名: {p.name}\n\n"
        f"{context}\n\n"
        "请给这个项目生成一个【项目记忆索引】, 用来显示在项目列表里, 目标是: "
        "用户一眼就知道它是做什么的, 并能想起当时项目细节。\n\n"
        "严格输出 JSON 对象, 不要 markdown, 字段如下:\n"
        "{\n"
        '  "title": "8-16 字中文短标题, 不要只翻译文件夹名",\n'
        '  "tagline": "18-32 字, 说清用户/产品用途, 不是技术栈堆砌",\n'
        '  "detail": "35-70 字, 带一个能唤起记忆的实现细节/数据流/入口文件/功能场景",\n'
        '  "cues": ["2-4 个记忆点, 如入口文件/核心功能/业务对象"],\n'
        '  "tech": ["2-5 个主要技术或框架"]\n'
        "}\n\n"
        "规则:\n"
        "- 禁止空泛词: 小工具、测试项目、AI 项目、代码项目。\n"
        "- title/tagline/detail 三个字段不能互相重复。\n"
        "- 优先从 README/文件树/依赖推断真实用途; 不确定就写推断但要具体。\n"
        "- 直接输出 JSON:"
    )
    last_raw = ""
    for attempt, temp in enumerate((0.3, 0.6)):
        chunks: list[str] = []
        try:
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": prompt}],
                temperature=temp,
                max_tokens=700,
            ):
                chunks.append(chunk)
        except Exception as e:
            logger.warning("summarize_project_index failed for {} attempt {}: {}", path, attempt, e)
            continue
        raw = "".join(chunks).strip()
        last_raw = raw or last_raw
        parsed = _extract_json_object(raw)
        if parsed:
            index = _normalize_index(
                {**parsed, "schema": _CACHE_SCHEMA, "source": "llm"},
                p,
                fallback=local,
            )
            if len(index["tagline"]) >= 8 and len(index["detail"]) >= 12:
                return index
        redacted, _report = redact_model_text(raw)
        logger.info(
            "project index parse failed for {} (attempt {}): {!r}",
            path,
            attempt,
            redacted[:120],
        )
    # Backward-compatible fallback: if the model returned a plain line, keep it.
    cleaned = _clean_tagline(last_raw)
    if cleaned:
        local["tagline"] = cleaned
        local["source"] = "llm_text"
        return _normalize_index(local, p)
    return None


async def summarize_project(router: LLMRouter, path: str) -> str | None:
    """Backward-compatible API: return the detailed index tagline."""
    index = await summarize_project_index(router, path)
    return index.get("tagline") if index else None


async def summarize_and_cache(router: LLMRouter, path: str) -> str | None:
    """带缓存的 summarize. 命中 v2 cache 立即返回, 否则调 LLM + 写 cache."""
    cache = load_cache()
    cached = cache.get(path)
    if cache_entry_is_complete(cached):
        return cached.get("tagline")
    index = await summarize_project_index(router, path)
    if index:
        cache[path] = index
        save_cache(cache)
        return index.get("tagline")
    return None

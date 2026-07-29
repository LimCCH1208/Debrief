"""Normalize local AI-agent conversations and search them by source file.

JSONL schema 关键字段:
  type:      user / assistant / queue-operation / summary / ...
  message:   {role, content}    content 可能是 str 或 list[dict] (tool_use 等)
  cwd:       项目目录
  timestamp: ISO 8601
  sessionId: UUID
"""
from __future__ import annotations

import json
import re
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path

from loguru import logger

from .project_scanner import REPLAYABLE_CODE_EXTENSIONS


_VALID_TYPES = {"user", "assistant"}
_MAX_CONTENT_CHARS = 12_000
_MAX_AGENT_ROWS_PER_SESSION = 800
_MAX_AGENT_SESSION_BYTES = 4_000_000
_MAX_CODEX_ROWS_PER_SESSION = 800
_MAX_CODEX_SESSION_BYTES = 4_000_000
_MAX_PROJECT_ROWS_PER_SOURCE = 2_400
_MAX_PROJECT_SESSIONS_PER_SOURCE = 24
_ROLE_ALIASES = {
    "user": "user",
    "human": "user",
    "assistant": "assistant",
    "ai": "assistant",
    "model": "assistant",
}


def _normalize_role(value: object) -> str | None:
    return _ROLE_ALIASES.get(str(value or "").strip().lower())


def _trim_content(value: str) -> str:
    return value.strip()[:_MAX_CONTENT_CHARS]


def _stringify_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if isinstance(content.get("text"), str):
            return content["text"]
        for key in ("content", "message", "value"):
            if key in content:
                nested = _stringify_content(content[key])
                if nested:
                    return nested
        return ""
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") in {"text", "input_text", "output_text"} and block.get("text"):
                parts.append(block["text"])
            elif block.get("type") == "tool_use":
                # 工具调用塞个摘要，方便检索
                name = block.get("name", "tool")
                inp = block.get("input", {})
                try:
                    parts.append(f"[tool_use:{name}] {json.dumps(inp, ensure_ascii=False)[:400]}")
                except Exception:
                    parts.append(f"[tool_use:{name}]")
            elif block.get("type") == "tool_result":
                out = block.get("content", "")
                if isinstance(out, list):
                    out = " ".join(b.get("text", "") for b in out if isinstance(b, dict))
                parts.append(f"[tool_result] {str(out)[:400]}")
            elif isinstance(block.get("content"), (str, list, dict)):
                nested = _stringify_content(block["content"])
                if nested:
                    parts.append(nested)
        return "\n".join(parts)
    return ""


def _iter_bounded_tail_lines(
    path: Path,
    max_bytes: int,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> Iterator[str]:
    """Yield complete UTF-8 lines from a bounded tail of a trace file."""
    with path.open("rb") as source:
        size = path.stat().st_size
        offset = max(0, size - max(1, int(max_bytes)))
        source.seek(offset)
        if offset:
            source.readline()
        for raw_line in source:
            if stop_requested is not None and stop_requested():
                return
            yield raw_line.decode("utf-8", errors="replace")


def parse_session_file(
    path: Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> list[dict]:
    """返回扁平化的 message list（已去掉 queue-operation 等噪音）。"""
    rows: deque[dict] = deque(maxlen=_MAX_AGENT_ROWS_PER_SESSION)
    try:
        for line in _iter_bounded_tail_lines(
            path,
            _MAX_AGENT_SESSION_BYTES,
            stop_requested=stop_requested,
        ):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("type") not in _VALID_TYPES:
                continue
            msg = obj.get("message") or {}
            content = _trim_content(_stringify_content(msg.get("content")))
            if not content.strip():
                continue
            rows.append({
                "session_uuid": obj.get("sessionId") or path.stem,
                "ts": obj.get("timestamp"),
                "role": _normalize_role(msg.get("role") or obj.get("type")) or obj.get("type"),
                "content": content,
            })
    except OSError as e:
        logger.warning("无法读 {}: {}", path, e)
    return list(rows)


def parse_codex_session_file(
    path: Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> list[dict]:
    """Parse user prompts and final assistant answers from a Codex rollout."""
    rows: deque[dict] = deque(maxlen=_MAX_CODEX_ROWS_PER_SESSION)
    session_uuid = path.stem
    try:
        for line in _iter_bounded_tail_lines(
            path,
            _MAX_CODEX_SESSION_BYTES,
            stop_requested=stop_requested,
        ):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            payload = obj.get("payload")
            if not isinstance(payload, dict):
                continue
            if obj.get("type") == "session_meta":
                session_uuid = str(payload.get("id") or payload.get("session_id") or session_uuid)
                continue
            if obj.get("type") != "response_item":
                continue
            payload_type = str(payload.get("type") or "")
            role = _normalize_role(payload.get("role"))
            if payload_type != "message" or not role:
                continue
            phase = str(payload.get("phase") or "")
            if role == "assistant" and phase not in {"", "final", "final_answer"}:
                continue
            content = _trim_content(_stringify_content(payload.get("content")))
            if not role or not content:
                continue
            rows.append({
                "session_uuid": session_uuid,
                "ts": obj.get("timestamp") or payload.get("timestamp"),
                "role": role,
                "content": content,
            })
    except OSError as exc:
        logger.warning("无法读 Codex 轨迹 {}: {}", path, exc)
    return list(rows)


def _generic_message_rows(
    value: object,
    path: Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> list[dict]:
    rows: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()

    def visit(node: object, session_uuid: str, timestamp: object, depth: int) -> None:
        if (
            depth > 8
            or len(rows) >= _MAX_AGENT_ROWS_PER_SESSION
            or (stop_requested is not None and stop_requested())
        ):
            return
        if isinstance(node, list):
            for item in node:
                visit(item, session_uuid, timestamp, depth + 1)
            return
        if not isinstance(node, dict):
            return
        next_session = str(
            node.get("session_uuid")
            or node.get("sessionId")
            or node.get("session_id")
            or session_uuid
        )
        next_ts = (
            node.get("timestamp")
            or node.get("ts")
            or node.get("created_at")
            or node.get("createdAt")
            or node.get("session_start")
            or timestamp
        )
        role = _normalize_role(node.get("role") or node.get("author"))
        if role:
            content = _trim_content(_stringify_content(
                node.get("content")
                if "content" in node
                else node.get("message", node.get("text", ""))
            ))
            if content:
                key = (next_session, str(next_ts or ""), role, content)
                if key not in seen:
                    seen.add(key)
                    rows.append({
                        "session_uuid": next_session,
                        "ts": next_ts,
                        "role": role,
                        "content": content,
                    })
                return
        for nested in node.values():
            if isinstance(nested, (dict, list)):
                visit(nested, next_session, next_ts, depth + 1)

    visit(value, path.stem, None, 0)
    return rows


def parse_generic_session_file(
    path: Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> list[dict]:
    """Best-effort parser for Hermes and future JSON/JSONL agent traces."""
    try:
        size = path.stat().st_size
    except OSError as exc:
        logger.warning("无法读 agent 轨迹 {}: {}", path, exc)
        return []
    if size > _MAX_AGENT_SESSION_BYTES:
        rows: list[dict] = []
        try:
            for line in _iter_bounded_tail_lines(
                path,
                _MAX_AGENT_SESSION_BYTES,
                stop_requested=stop_requested,
            ):
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rows.extend(
                    _generic_message_rows(
                        item,
                        path,
                        stop_requested=stop_requested,
                    )
                )
                if len(rows) >= _MAX_AGENT_ROWS_PER_SESSION:
                    break
        except OSError as exc:
            logger.warning("无法读 agent 轨迹 {}: {}", path, exc)
            return []
        if not rows:
            logger.warning("跳过超出解析上限且不是逐行 JSON 的 agent 轨迹: {}", path)
        return rows[-_MAX_AGENT_ROWS_PER_SESSION:]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("无法读 agent 轨迹 {}: {}", path, exc)
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if parsed is not None:
        return _generic_message_rows(
            parsed,
            path,
            stop_requested=stop_requested,
        )[-_MAX_AGENT_ROWS_PER_SESSION:]
    rows: list[dict] = []
    for line in text.splitlines():
        if stop_requested is not None and stop_requested():
            break
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows.extend(
            _generic_message_rows(
                item,
                path,
                stop_requested=stop_requested,
            )
        )
        if len(rows) >= _MAX_AGENT_ROWS_PER_SESSION:
            break
    return rows[-_MAX_AGENT_ROWS_PER_SESSION:]


def parse_agent_session_file(
    path: Path,
    source: str,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> list[dict]:
    if source == "claude_code":
        return parse_session_file(path, stop_requested=stop_requested)
    if source == "codex":
        return parse_codex_session_file(path, stop_requested=stop_requested)
    return parse_generic_session_file(path, stop_requested=stop_requested)


def parse_project_agent_history(
    project_path: str | Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> tuple[dict[str, list[dict]], int]:
    """Collect normalized history for every local agent matched to a project."""
    from . import agent_discovery

    traces = agent_discovery.find_project_trace_files(project_path)
    by_source: dict[str, list[dict]] = {}
    session_count = 0
    for source, files in traces.items():
        if stop_requested is not None and stop_requested():
            break
        items: list[dict] = []
        for file_path in files[:_MAX_PROJECT_SESSIONS_PER_SOURCE]:
            if (
                len(items) >= _MAX_PROJECT_ROWS_PER_SOURCE
                or (stop_requested is not None and stop_requested())
            ):
                break
            session_count += 1
            session_items = parse_agent_session_file(
                file_path,
                source,
                stop_requested=stop_requested,
            )
            remaining = _MAX_PROJECT_ROWS_PER_SOURCE - len(items)
            items.extend(session_items[-remaining:])
        if items:
            precompute_mentioned_files(items, stop_requested=stop_requested)
            by_source[source] = items
    return by_source, session_count


_FILE_EXTENSION_PATTERN = "|".join(
    re.escape(extension.removeprefix("."))
    for extension in sorted(
        REPLAYABLE_CODE_EXTENSIONS,
        key=lambda value: (-len(value), value),
    )
)
_FILE_TOKEN = re.compile(
    rf"(?<![\w.-])(?:[\w@+.-]+[/\\])*[\w@+.-]+"
    rf"\.(?:{_FILE_EXTENSION_PATTERN})(?!\w)",
    re.IGNORECASE,
)


def precompute_mentioned_files(
    items: list[dict],
    *,
    stop_requested: Callable[[], bool] | None = None,
) -> None:
    """对每条 history 预计算它提到的文件名 (stem 列表)，写入 item['mentioned_files']。"""
    for it in items:
        if stop_requested is not None and stop_requested():
            return
        c = it.get("content", "")
        files = {
            Path(match.group(0).replace("\\", "/")).stem
            for match in _FILE_TOKEN.finditer(c)
        }
        it["mentioned_files"] = sorted(files, key=str.casefold)


def find_snippets(items: list[dict], file_stem: str, max_hits: int = 6, ctx: int = 1) -> list[str]:
    """按文件 stem 检索命中条目，每条前后各取 ctx 条作为上下文。返回文本片段列表。"""
    if not items:
        return []
    hits: list[int] = []
    for i, it in enumerate(items):
        mf = it.get("mentioned_files") or []
        if file_stem in mf or file_stem in it.get("content", ""):
            hits.append(i)
    if not hits:
        return []
    # 取最近 max_hits 个
    hits = hits[-max_hits:]
    snippets: list[str] = []
    seen: set[int] = set()
    for h in hits:
        lo = max(0, h - ctx)
        hi = min(len(items), h + ctx + 1)
        chunk_lines = []
        for j in range(lo, hi):
            if j in seen:
                continue
            seen.add(j)
            r = items[j]
            chunk_lines.append(f"[{r['role']}] {r['content'][:600]}")
        if chunk_lines:
            snippets.append("\n".join(chunk_lines))
    return snippets

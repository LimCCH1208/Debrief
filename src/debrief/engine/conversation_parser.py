"""Claude Code .jsonl 解析 + 按文件名检索片段。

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
from pathlib import Path

from loguru import logger


_VALID_TYPES = {"user", "assistant"}


def _stringify_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and block.get("text"):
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
        return "\n".join(parts)
    return ""


def parse_session_file(path: Path) -> list[dict]:
    """返回扁平化的 message list（已去掉 queue-operation 等噪音）。"""
    rows: list[dict] = []
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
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
                content = _stringify_content(msg.get("content"))
                if not content.strip():
                    continue
                rows.append({
                    "session_uuid": obj.get("sessionId") or path.stem,
                    "ts": obj.get("timestamp"),
                    "role": msg.get("role") or obj.get("type"),
                    "content": content,
                })
    except OSError as e:
        logger.warning("无法读 {}: {}", path, e)
    return rows


_FILE_TOKEN = re.compile(r"[A-Za-z_][\w]*\.py")


def precompute_mentioned_files(items: list[dict]) -> None:
    """对每条 history 预计算它提到的文件名 (stem 列表)，写入 item['mentioned_files']。"""
    for it in items:
        c = it.get("content", "")
        files = sorted({m.group(0) for m in _FILE_TOKEN.finditer(c)})
        # 转 stem 列表（去 .py 后缀）
        it["mentioned_files"] = [f[:-3] for f in files]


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

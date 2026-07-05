"""调 LLM 给项目生成中文「这是个啥」标签.

输入: 项目路径 (本地存在的目录)
输出: 10-15 字中文短描述, 如 "GUI agent 桌面助手" / "飞书消息桥接 daemon"

缓存: %APPDATA%/debrief/project_tagline_cache.json
    {<path>: {"tagline": "...", "name_hint": "<原文件夹名>"}}

LLM 失败 / 超时 / 没有 key → 返回 None, UI 退化为文件夹名显示.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from loguru import logger

from ..core.llm_router import LLMRouter


_MAX_README_LINES = 60
_MAX_TREE_ENTRIES = 25
_MAX_FILE_BYTES = 6000  # 单文件读取上限


def _appdata() -> Path:
    p = Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    p.mkdir(parents=True, exist_ok=True)
    return p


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


def _read_head_bytes(p: Path, max_bytes: int) -> str:
    try:
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(max_bytes)
    except OSError:
        return ""


def _gather_context(path: Path) -> str:
    """收集 LLM 输入: 一级文件树 + README + pyproject/package.json/Cargo.toml 头部."""
    parts: list[str] = []

    # 1) 一级目录树
    try:
        children = []
        for c in sorted(path.iterdir(), key=lambda x: x.name):
            if c.name.startswith(".") and c.name not in {".env.example"}:
                continue
            if c.name in {"node_modules", "__pycache__", "build", "dist", ".venv", "venv"}:
                continue
            children.append(c)
            if len(children) >= _MAX_TREE_ENTRIES:
                break
        if children:
            tree = "\n".join(f"{'📁' if c.is_dir() else '📄'} {c.name}" for c in children)
            parts.append(f"项目文件树 (顶层):\n{tree}")
    except OSError:
        pass

    # 2) README
    for name in ("README.md", "readme.md", "README.rst", "README.txt"):
        f = path / name
        if f.exists() and f.is_file():
            head = _read_head_bytes(f, _MAX_FILE_BYTES)
            if head.strip():
                parts.append(f"{name}:\n{head}")
            break

    # 3) 项目元文件 (告诉语言/框架)
    for name in ("pyproject.toml", "package.json", "Cargo.toml", "go.mod", "build.gradle"):
        f = path / name
        if f.exists() and f.is_file():
            head = _read_head_bytes(f, 2000)
            if head.strip():
                parts.append(f"{name}:\n{head}")
            break

    return "\n\n---\n\n".join(parts) if parts else "(没找到 README 或元文件)"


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


async def summarize_project(router: LLMRouter, path: str) -> str | None:
    """调 LLM 生成一句中文标签. 失败/无 key/超时 → None."""
    p = Path(path)
    if not p.exists() or not p.is_dir():
        return None
    context = _gather_context(p)
    # 实测: Gemini 不喜欢 "只输出标签本身, 不要前缀" 这种死命令, 容易卡在「一个」.
    # 改成例子驱动 + 单条 user 消息, 它能稳定吐 15 字内中文.
    prompt = (
        f"项目文件夹名: {p.name}\n\n"
        f"{context}\n\n"
        "给这个项目起个 10-15 字的中文标签, 直接说它是什么. "
        "例如:「人人可用的 AI 桌面屏幕助手」/「飞书消息桥接 daemon」/「AI 代码复盘平台」.\n"
        "直接输出一行标签:"
    )
    # 实测 Gemini 2.5 Pro 走 dmxapi 偶尔 stream 提前结束 (只吐 1-2 字).
    # 用「短答即重试」兜底, 最多 2 次, 每次提高 temperature 让 stream 更稳.
    last_raw = ""
    for attempt, temp in enumerate((0.5, 0.8)):
        chunks: list[str] = []
        try:
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": prompt}],
                temperature=temp,
                max_tokens=400,
            ):
                chunks.append(chunk)
        except Exception as e:
            logger.warning("summarize_project failed for {} attempt {}: {}", path, attempt, e)
            continue
        raw = "".join(chunks).strip()
        last_raw = raw or last_raw
        cleaned = _clean_tagline(raw)
        if cleaned and len(cleaned) >= 6:  # 至少 6 字才算有效标签
            return cleaned
        logger.info("tagline too short for {} (attempt {}): {!r}", path, attempt, raw)
    return _clean_tagline(last_raw)  # 兜底返回最后一次, 哪怕短


async def summarize_and_cache(router: LLMRouter, path: str) -> str | None:
    """带缓存的 summarize. 命中 cache 立即返回, 否则调 LLM + 写 cache."""
    cache = load_cache()
    hit = cache.get(path, {}).get("tagline")
    if hit:
        return hit
    tag = await summarize_project(router, path)
    if tag:
        cache[path] = {"tagline": tag, "name_hint": Path(path).name}
        save_cache(cache)
    return tag

"""每日复盘总结生成。

调 LLM 把当天的 session 对话浓缩成一段中文总结。
触发时机: 用户打开日历视图点某一天 (lazy) 或 main_window 收尾时自动跑前一天的。
"""
from __future__ import annotations

from typing import Callable

from loguru import logger

from ..core.llm_router import LLMRouter
from ..core.model_catalog import model_display_name


ProgressCallback = Callable[[dict], None]


DAILY_SUMMARY_PROMPT = """你帮用户复盘**今天 ({date}) 的代码学习**.

下面是今天持久化下来的代码对话、课程练习和学习事件，每条形如:
[evidence_type] [file:line] content

请输出 **3-5 行 markdown**:
- 第 1 行: 今天的主线 (他在搞懂哪一块代码)
- 中间 1-3 行: 真正"学到"的概念 (具体到代码符号, 不是泛泛"学了 async")
- 最后 1 行: 还没搞清楚 / 下次值得继续追的问题

【风格】
- 中文, 技术术语保留原文
- 直接, 不彩虹屁, 不"加油"
- 不超过 80 字一条
"""


def build_messages_for_day(date: str, day_messages: list[dict]) -> list[dict]:
    """构造发给 LLM 的 messages"""
    if not day_messages:
        return []
    lines: list[str] = [f"# {date} 的学习与代码复盘证据\n"]
    for m in day_messages:
        loc = f"{m.get('file_path') or '?'}:{m.get('line') or '?'}"
        content = (m.get("content") or "").replace("\n", " ")[:400]
        evidence_type = str(
            m.get("evidence_type") or m.get("role") or "evidence"
        )
        lines.append(f"[{evidence_type}] [{loc}] {content}")
    user_content = "\n".join(lines)
    return [
        {"role": "system", "content": DAILY_SUMMARY_PROMPT.format(date=date)},
        {"role": "user", "content": user_content},
    ]


def _emit_progress(
    callback: ProgressCallback | None,
    *,
    active_index: int,
    title: str,
    message: str,
    model: str = "",
    chars: int = 0,
) -> None:
    if callback is None:
        return
    labels = ("读取证据", "连接模型", "生成总结", "写入复盘")
    active = max(0, min(len(labels) - 1, int(active_index or 0)))
    event = {
        "task": "daily_summary",
        "active_index": active,
        "title": title,
        "message": message,
        "chars": max(0, int(chars or 0)),
        "queue": [
            {
                "code": f"{index + 1:02d}",
                "label": label,
                "state": "done" if index < active else "active" if index == active else "pending",
            }
            for index, label in enumerate(labels)
        ],
    }
    if model:
        event["model"] = model
    try:
        callback(event)
    except Exception:
        logger.exception("daily summary progress callback failed")


async def generate_summary(
    router: LLMRouter,
    date: str,
    day_messages: list[dict],
    progress: ProgressCallback | None = None,
) -> str:
    msgs = build_messages_for_day(date, day_messages)
    if not msgs:
        return ""
    model = str(getattr(getattr(router, "config", None), "model", "") or "")
    display_model = model_display_name(model)
    _emit_progress(
        progress,
        active_index=0,
        title="正在读取当日复盘证据",
        message=f"已整理 {len(day_messages)} 条当天证据片段。",
        model=model,
    )
    _emit_progress(
        progress,
        active_index=1,
        title="正在连接总结模型",
        message=f"等待 {display_model} 返回当日复盘总结。",
        model=model,
    )
    out: list[str] = []
    total_chars = 0
    async for chunk in router.ask_with_messages(
        msgs,
        request_priority=-10,
    ):
        out.append(chunk)
        total_chars += len(chunk or "")
        if len(out) == 1 or total_chars % 320 < len(chunk or ""):
            _emit_progress(
                progress,
                active_index=2,
                title=f"{display_model} 正在生成当日总结",
                message=f"已接收 {total_chars} 字符，正在整理当天学习主线。",
                model=model,
                chars=total_chars,
            )
    summary = "".join(out).strip()
    _emit_progress(
        progress,
        active_index=3,
        title="正在写入当日复盘",
        message=f"总结生成完成，共 {len(summary)} 字符。",
        model=model,
        chars=len(summary),
    )
    return summary

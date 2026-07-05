"""每日复盘总结生成。

调 LLM 把当天的 session 对话浓缩成一段中文总结。
触发时机: 用户打开日历视图点某一天 (lazy) 或 main_window 收尾时自动跑前一天的。
"""
from __future__ import annotations

from ..core.llm_router import LLMRouter


DAILY_SUMMARY_PROMPT = """你帮用户复盘**今天 ({date}) 的代码学习**.

下面是他今天和你 (AI 复盘伙伴) 的对话历史片段, 每条形如:
[role] [file:line] content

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
    lines: list[str] = [f"# {date} 的对话\n"]
    for m in day_messages:
        loc = f"{m.get('file_path') or '?'}:{m.get('line') or '?'}"
        content = (m.get("content") or "").replace("\n", " ")[:400]
        lines.append(f"[{m['role']}] [{loc}] {content}")
    user_content = "\n".join(lines)
    return [
        {"role": "system", "content": DAILY_SUMMARY_PROMPT.format(date=date)},
        {"role": "user", "content": user_content},
    ]


async def generate_summary(router: LLMRouter, date: str, day_messages: list[dict]) -> str:
    msgs = build_messages_for_day(date, day_messages)
    if not msgs:
        return ""
    out: list[str] = []
    async for chunk in router.ask_with_messages(msgs):
        out.append(chunk)
    return "".join(out).strip()

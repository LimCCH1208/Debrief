"""首次导入跑一次 LLM，生成知识负债摘要。

输入: 概念列表 (前 N 个高频) + 项目名
输出: 5-10 行 markdown 摘要
"""
from __future__ import annotations

from collections import Counter

from ..core.llm_router import LLMRouter


DEBT_SYSTEM_PROMPT = """你帮用户做"知识负债"复盘。

用户是 AI 时代的野路子开发者：他用 Claude Code 写完了项目，跑通了，但他知道自己其实没真正理解。
我会给你这个项目用到的关键概念清单（按频率/重要性排过序）。请你输出：

【输出格式】(纯 Markdown，不要 code block 包裹)
- **总评一句**：这个项目主要靠什么"魔法"在跑
- **知识负债 Top 5**：列 5 条 `- {{concept}}：一句话说他大概率没真正懂的是什么`
- **建议复盘顺序**：3-5 条优先级，从最值得搞懂的开始

【风格】
- 中文。
- 不要鼓励，不要"加油"，不要"恭喜"。
- 直接、克制、技术性。
- 不要假设性教学，只点出"你大概率没懂的是什么"。
"""


def build_debt_input(concepts: list[dict], project_name: str, top_k: int = 30) -> str:
    """把概念压缩成一段 prompt 输入。"""
    counter: Counter = Counter()
    by_name_kind: dict[tuple[str, str], dict] = {}
    for c in concepts:
        key = (c["name"], c.get("kind", ""))
        counter[key] += 1
        by_name_kind.setdefault(key, c)
    top = counter.most_common(top_k)
    lines = [f"# 项目: {project_name}", "## 概念清单 (name, kind, 出现次数, 示例位置)"]
    for (name, kind), n in top:
        sample = by_name_kind[(name, kind)]
        loc = f"{sample.get('file', '?')}:{sample.get('line', '?')}"
        lines.append(f"- `{name}` ({kind}) × {n} @ {loc}")
    return "\n".join(lines)


async def generate_summary(router: LLMRouter, concepts: list[dict], project_name: str) -> str:
    user_input = build_debt_input(concepts, project_name)
    messages = [
        {"role": "system", "content": DEBT_SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ]
    out: list[str] = []
    async for chunk in router.ask_with_messages(messages):
        out.append(chunk)
    return "".join(out).strip()

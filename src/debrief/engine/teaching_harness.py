"""Provider-aware prompt profiles and output checks for course generation.

The teaching contract stays identical across models. Profiles only adapt how the
contract is communicated and how a failed response is repaired.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class TeachingModelProfile:
    family: str
    label: str
    style: str
    output_strategy: str
    repair_strategy: str


@dataclass(frozen=True)
class HarnessReport:
    stage: str
    model: str
    family: str
    issues: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.issues


_PROFILES = {
    "deepseek": TeachingModelProfile(
        family="deepseek",
        label="DeepSeek",
        style="用明确的因果链逐步教学，重点说清先发生什么、为什么、所以得到什么。",
        output_strategy="完整写完所有字段再结束；不要因正文较长而截断 exercises 或 JSON 尾部。",
        repair_strategy="从头生成完整对象，逐项补齐失败字段，最后确认大括号闭合。",
    ),
    "anthropic": TeachingModelProfile(
        family="anthropic",
        label="Claude",
        style="用克制、可信的上下文叙述连接前后知识，避免空泛鼓励和过度展开。",
        output_strategy="不要在 JSON 前后加说明、标题或 Markdown 围栏；所有解释只放进规定字段。",
        repair_strategy="保留教学意图但重建结构，只输出修复后的完整 JSON，不评论修改过程。",
    ),
    "openai": TeachingModelProfile(
        family="openai",
        label="OpenAI",
        style="用清晰、行动导向的结构教学，每段都落到用户下一次可以独立执行的判断。",
        output_strategy="严格匹配字段名和数组结构，输出前静默检查必需段落与练习数量。",
        repair_strategy="按失败清单逐项修复，再重新执行结构和教学闭环检查。",
    ),
    "gemini": TeachingModelProfile(
        family="gemini",
        label="Gemini",
        style="优先使用具体、可视化但成年人不会觉得幼稚的场景，并迅速映射回真实代码。",
        output_strategy="不要省略空字段或合并数组项；只输出一个 JSON 对象，不使用 Markdown 围栏。",
        repair_strategy="重建完整对象并恢复所有固定字段，避免为了简短而省略课程段落或练习。",
    ),
    "generic": TeachingModelProfile(
        family="generic",
        label="兼容模型",
        style="采用中性、简洁、循序渐进的教学表达，以真实项目证据为准。",
        output_strategy="只输出一个完整 JSON 对象；不得添加前言、结语或 Markdown 围栏。",
        repair_strategy="从头输出符合字段约束的完整 JSON，并逐项消除失败清单。",
    ),
}


def resolve_teaching_profile(model: str) -> TeachingModelProfile:
    """Resolve official and relay-routed model names to a prompt profile."""
    lowered = (model or "").strip().lower()
    if "deepseek" in lowered:
        family = "deepseek"
    elif "claude" in lowered or lowered.startswith("anthropic/"):
        family = "anthropic"
    elif "gemini" in lowered or lowered.startswith("google/"):
        family = "gemini"
    elif (
        lowered.startswith("openai/")
        or lowered.startswith(("gpt-", "o1", "o3", "o4"))
        or "/gpt-" in lowered
    ):
        family = "openai"
    else:
        family = "generic"
    return _PROFILES[family]


def build_generation_messages(prompt: str, *, model: str, stage: str) -> list[dict[str, str]]:
    """Wrap a task prompt with a stable contract and a model-specific strategy."""
    profile = resolve_teaching_profile(model)
    stage_label = {
        "skeleton": "课程地图",
        "lesson_detail": "单关课程",
        "retry": "错题修复练习",
    }.get(stage, "课程内容")
    system = f"""你是 debrief 的{stage_label}生成引擎。

【所有模型共享的教学契约】
- 面向真正零基础用户，但不幼稚化表达。
- 课程必须从真实项目证据出发，先补前置，再解释规则，再练习验证。
- 生活类比必须映射回准确代码规则，不能替代技术解释。
- 不得虚构文件、行号、运行结果或用户已经掌握的知识。
- 保持清晰、可信、有温度的教学语气；不得使用虚拟教师人设，也不要提及模型、供应商、Prompt 或内部校验。
- 输出必须是单个合法 JSON 对象，字段和内容要求以用户消息中的 schema 为准。

【本模型的生成风格】
{profile.style}

【本模型的结构策略】
{profile.output_strategy}
"""
    return [
        {"role": "system", "content": system.strip()},
        {"role": "user", "content": prompt},
    ]


def assess_payload(
    payload: Mapping | None,
    *,
    model: str,
    stage: str,
    required_keys: Iterable[str],
    semantic_issues: Iterable[str] = (),
) -> HarnessReport:
    """Create one deterministic report from parse, schema, and semantic checks."""
    issues: list[str] = []
    if payload is None:
        issues.append("输出不是可解析的 JSON 对象")
    else:
        for key in required_keys:
            if key not in payload:
                issues.append(f"缺少顶层字段: {key}")
    for issue in semantic_issues:
        text = str(issue).strip()
        if text and text not in issues:
            issues.append(text)
    profile = resolve_teaching_profile(model)
    return HarnessReport(
        stage=stage,
        model=model,
        family=profile.family,
        issues=tuple(issues),
    )


def build_repair_prompt(original_prompt: str, report: HarnessReport) -> str:
    """Ask the same selected model to regenerate from evidence, not patch raw text."""
    profile = resolve_teaching_profile(report.model)
    failures = "\n".join(f"- {issue}" for issue in report.issues) or "- 输出未通过契约"
    targeted_requirements: list[str] = []
    if any("三个递进示例" in issue for issue in report.issues):
        targeted_requirements.append(
            "在 `## 3. 用法逐步拆` 中保留三个独立例子，并让每个例子逐字包含"
            "`> 运行结果：...`、`> 推导：先...再...所以...`、"
            "`你可以这样判断：...` 三行；三行都不能挪到例子外统一总结。"
        )
    if any("代码示例没有展示运行结果" in issue for issue in report.issues):
        targeted_requirements.append(
            "每个代码块后立刻写 `> 运行结果：...`；即使没有输出语句，也要写明"
            "变量、对象或执行位置发生了什么变化。"
        )
    if any("安全沙箱拦截" in issue for issue in report.issues):
        blocked_capabilities = tuple(
            issue.rsplit(":", 1)[-1].strip()
            for issue in report.issues
            if "安全沙箱拦截" in issue and ":" in issue
        )
        blocked_list = "、".join(dict.fromkeys(blocked_capabilities)) or "失败清单里的 API"
        targeted_requirements.append(
            "失败的是练习代码，不是课程正文。正文和项目证据仍可解释真实文件、数据库、"
            "网络、线程或异步 API；但所有 `predict_output` / `describe_state` 练习代码"
            "必须改成纯内存、无副作用的最小代码。严禁 import、open、input、文件读写、"
            "网络、线程、进程和动态执行。资源生命周期题请用变量模拟，例如先写 "
            '`resource_status = "使用中"`，再写 `resource_status = "已关闭"`，让用户判断'
            f"最终状态。已拦截能力是：{blocked_list}；这些名称不得再次出现在任何 "
            "exercise.code 中。若不用该能力就无法准确出题，必须把对应练习改为 "
            '`type: "mcq"` 或 `type: "cloze"`，并令 `code: ""`；不得再次调用失败清单里的 API。'
        )
    if any(
        "代码无法运行" in issue or "Python 语法错误" in issue
        for issue in report.issues
    ):
        targeted_requirements.append(
            "失败的是模型生成的练习代码，不是用户作答。所有非空 exercise.code 必须能"
            "作为独立脚本直接执行，不得依赖项目中的 agent、project、load_trace 等"
            "未定义对象；await/return/yield 不能写在练习最外层。异步执行顺序请用普通"
            "状态变量模拟。JavaScript/TypeScript 代码也必须符合对应语言语法，不能"
            "留下缺失表达式、括号或初始化值的片段。若去掉项目上下文会歪曲规则，"
            "必须把对应练习改为 "
            '`type: "mcq"` 或 `type: "cloze"`，并令 `code: ""`。'
        )
    targeted_block = (
        "\n".join(f"- {requirement}" for requirement in targeted_requirements)
        if targeted_requirements
        else "- 按失败清单逐项修复，不省略原 schema 的任何字段。"
    )
    return f"""{original_prompt}

【debrief harness 验收未通过】
{failures}

【定向修复】
{profile.repair_strategy}
{targeted_block}
不要解释验收结果，不要引用上一次输出，不要降低教学内容质量。严格按原 schema 从头生成。
"""

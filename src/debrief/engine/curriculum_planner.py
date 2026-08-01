"""Step 2f: 项目复盘路线生成器 + JSON 缓存.

工艺:
- 阶段 A (generate_skeleton): 生成当前课季的主线 lesson 标题/前置/概念引用
- 阶段 B (generate_lesson_detail): 用户点开 lesson N 时按需调 LLM 出详情 (content_md + predict output 例题)
- 阶段 C (grade_exercise): 用户答完判分

缓存: 平台数据目录/debrief/curriculum/curriculum_<project_id>.json
所有 LLM 调用都用 JSON mode + 失败兜底 parse.
"""
from __future__ import annotations

import asyncio
import ast
import hashlib
import json
import os
import re
import tempfile
import tomllib
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Awaitable, Callable, TypeVar

from loguru import logger

from ..core.llm_router import LLMRouter
from ..core.model_catalog import model_display_name
from ..core.outbound_privacy import redact_model_text
from ..util.platform_paths import ensure_private_directory, user_data_dir
from . import debrief_prompter
from .exercise_sandbox import (
    exercise_generation_contract,
    exercise_syntax_issue,
    validate_exercise_code,
)
from .project_scanner import (
    first_code_file,
    first_entry_file,
    is_ignored_project_directory_name,
    is_safe_project_file,
)
from .project_language import (
    detect_project_language,
    profile_for_language,
)
from .teaching_harness import (
    HarnessReport,
    assess_payload,
    build_generation_messages,
    build_repair_prompt,
)


# =============== 数据结构 ===============

_MAX_DEBUG_DUMP_CHARS = 16 * 1024
_MAX_DEBUG_DUMP_FILES = 8
_T = TypeVar("_T")
_EVIDENCE_CODE_FENCES = {
    ".cfg": "ini",
    ".ini": "ini",
    ".json": "json",
    ".md": "markdown",
    ".toml": "toml",
    ".txt": "text",
    ".yaml": "yaml",
    ".yml": "yaml",
}


@dataclass
class CodeRef:
    file: str
    lines: list[int]
    why_relevant: str = ""


@dataclass
class Exercise:
    type: str = "predict_output"
    intro: str = ""
    code: str = ""
    expected_output: str = ""
    hint: str = ""
    explanation: str = ""
    options: list[str] = field(default_factory=list)  # MCQ 4 个选项, 其它题型空
    user_answer: str = ""
    draft_answer: str = ""
    grade: str = ""  # "correct" / "partial" / "wrong" / ""
    feedback: str = ""
    graded_at: str = ""
    checkpoint_role: str = ""  # understanding / practice / transfer / repair / review
    concept_refs: list[str] = field(default_factory=list)
    repair_for: int | None = None
    review: bool = False
    language: str = "Python"
    runtime_status: str = ""  # running / passed / failed / timeout / blocked / interrupted
    runtime_stdout: str = ""
    runtime_error: str = ""
    runtime_exit_code: int | None = None
    runtime_elapsed_ms: int = 0
    runtime_started_at: str = ""
    runtime_previous_evidence: dict[str, object] = field(default_factory=dict)


@dataclass
class LessonDetail:
    content_md: str = ""
    user_code_refs: list[CodeRef] = field(default_factory=list)
    exercise: Exercise | None = None  # 旧字段, 兼容已有缓存
    exercises: list[Exercise] = field(default_factory=list)  # Step 2g: 多道例题


@dataclass
class LessonSpec:
    id: str
    title: str
    part: int = 1  # 1=语言入门 / 2=你项目里的 / 3=进阶 / 4=综合复盘
    prereqs: list[str] = field(default_factory=list)
    concept_refs: list[str] = field(default_factory=list)
    user_code_refs: list[CodeRef] = field(default_factory=list)
    estimated_minutes: int = 5
    status: str = "pending"  # pending / current / completed


def _bounded_runtime_text(value: str, *, limit: int) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _runtime_error_summary(stderr: str) -> str:
    lines = [line.strip() for line in str(stderr or "").splitlines() if line.strip()]
    return _bounded_runtime_text(lines[-1] if lines else "", limit=180)


def _first_runtime_divergence(prediction: str, result: str) -> str:
    predicted_lines = str(prediction or "").strip().split("\n")
    result_lines = str(result or "").strip().split("\n")
    for line_index in range(max(len(predicted_lines), len(result_lines))):
        predicted = predicted_lines[line_index] if line_index < len(predicted_lines) else ""
        actual = result_lines[line_index] if line_index < len(result_lines) else ""
        if predicted == actual:
            continue
        shared = min(len(predicted), len(actual))
        column = next((i for i in range(shared) if predicted[i] != actual[i]), shared)
        return f"第 {line_index + 1} 行第 {column + 1} 个字符开始不同"
    return "预测与真实输出一致"


def record_runtime_evidence(
    exercise: Exercise,
    *,
    stdout: str,
    stderr: str,
    exit_code: int,
    elapsed_ms: int,
) -> None:
    """Attach only bounded sandbox evidence to a persisted exercise."""
    code = int(exit_code)
    exercise.runtime_exit_code = code
    exercise.runtime_elapsed_ms = max(0, int(elapsed_ms or 0))
    exercise.runtime_stdout = _bounded_runtime_text(stdout, limit=220)
    exercise.runtime_error = _runtime_error_summary(stderr)
    if code == 0 and not str(stderr or "").strip():
        exercise.runtime_status = "passed"
    elif code == -1:
        exercise.runtime_status = "timeout"
    elif code in {125, 126}:
        exercise.runtime_status = "blocked"
    elif code == 130:
        exercise.runtime_status = "cancelled"
    else:
        exercise.runtime_status = "failed"


def runtime_evidence_block(exercise: Exercise, user_answer: str) -> str:
    """Provider-neutral runtime facts for adaptive repair generation."""
    status = str(exercise.runtime_status or "").strip().lower()
    exercise_type = str(exercise.type or "").strip().lower()
    if (
        exercise_type not in {"predict_output", "describe_state"}
        or exercise.language.casefold()
        not in {"python", "javascript", "typescript"}
    ):
        return "未执行：当前题型或项目语言没有启用本地安全运行验证。"
    if status == "passed":
        actual = exercise.runtime_stdout or "（没有标准输出）"
        if exercise_type == "describe_state":
            return (
                "来源：debrief 本地安全沙箱 + 课程模型 + 项目证据\n"
                f"状态：代码运行通过，{exercise.runtime_elapsed_ms}ms\n"
                f"真实 stdout：{actual}\n"
                "判定边界：沙箱只证明代码能够执行；对象状态的含义"
                "仍由课程模型结合项目证据核对。"
            )
        return (
            "来源：debrief 本地安全沙箱（事实优先于课程预设答案）\n"
            f"状态：运行通过，{exercise.runtime_elapsed_ms}ms\n"
            f"真实 stdout：{actual}\n"
            f"首处分歧：{_first_runtime_divergence(user_answer, actual)}"
        )
    if status in {"failed", "timeout", "blocked", "cancelled"}:
        label = {
            "failed": "运行失败",
            "timeout": "运行超时",
            "blocked": "被安全策略拦截",
            "cancelled": "运行被取消",
        }[status]
        return (
            "来源：debrief 本地安全沙箱\n"
            f"状态：{label}，{exercise.runtime_elapsed_ms}ms\n"
            f"错误摘要：{exercise.runtime_error or '没有返回错误说明'}\n"
            "约束：这不是学习者的错误，不得据此责备学习者；修复题应使用可运行的最小代码。"
        )
    if status == "interrupted":
        return "本次本地运行在应用关闭时中断；不得声称已获得真实输出。"
    return "本题没有可用的本地运行证据；不得虚构 stdout 或执行结果。"


def _exercise_from_cache(data: dict, language: str) -> Exercise:
    allowed = Exercise.__dataclass_fields__.keys()
    values = {key: value for key, value in data.items() if key in allowed}
    values["language"] = str(values.get("language") or language)
    raw_concepts = values.get("concept_refs")
    values["concept_refs"] = (
        [str(item).strip() for item in raw_concepts if str(item).strip()]
        if isinstance(raw_concepts, list)
        else []
    )
    previous_evidence = values.get("runtime_previous_evidence")
    values["runtime_previous_evidence"] = (
        dict(previous_evidence)
        if isinstance(previous_evidence, dict)
        else {}
    )
    runtime_status = str(values.get("runtime_status") or "").lower()
    if runtime_status == "running":
        values["runtime_status"] = "interrupted"
    elif runtime_status != "interrupted":
        values["runtime_previous_evidence"] = {}
    return Exercise(**values)


def _lesson_detail_from_data(data: dict, language: str = "Python") -> LessonDetail:
    code_refs = [
        CodeRef(
            file=str(row.get("file") or ""),
            lines=row.get("lines", []) if isinstance(row.get("lines"), list) else [],
            why_relevant=str(row.get("why_relevant") or ""),
        )
        for row in (data.get("user_code_refs") or [])
        if isinstance(row, dict)
    ]
    exercises_raw = data.get("exercises") or []
    if not exercises_raw and data.get("exercise"):
        exercises_raw = [data["exercise"]]
    exercises = [
        Exercise(
            type=str(row.get("type") or "predict_output"),
            intro=str(row.get("intro") or ""),
            code=str(row.get("code") or ""),
            expected_output=str(row.get("expected_output") or ""),
            hint=str(row.get("hint") or ""),
            explanation=str(row.get("explanation") or ""),
            options=[str(option) for option in row.get("options", []) if option]
            if isinstance(row.get("options"), list) else [],
            checkpoint_role=str(row.get("checkpoint_role") or "").strip().lower(),
            concept_refs=[
                str(item).strip()
                for item in row.get("concept_refs", [])
                if str(item).strip()
            ] if isinstance(row.get("concept_refs"), list) else [],
            language=language,
        )
        for row in exercises_raw
        if isinstance(row, dict)
    ]
    return LessonDetail(
        content_md=str(data.get("content_md") or ""),
        user_code_refs=code_refs,
        exercise=exercises[0] if exercises else None,
        exercises=exercises,
    )


def _numbered_lesson_section(content: str, number: int) -> str:
    match = re.search(
        rf"(?ms)^## {number}\..*?\n(.*?)(?=^## \d+\.|\Z)",
        content,
    )
    return match.group(1).strip() if match else ""


def _lesson_example_blocks(section: str) -> list[str]:
    """Extract numbered worked examples so each one can be checked on its own."""
    labelled_marker = (
        r"(?:例子|示例)\s*"
        r"(?:\d+|[一二三四五六七八九十]+)"
        r"\s*(?:\*\*)?\s*[：:.、-]"
    )
    labelled = [
        match.group(0).strip()
        for match in re.finditer(
            rf"(?ms)^[ \t]*(?:#{{1,4}}\s*)?(?:[-*+]\s*)?(?:\*\*)?{labelled_marker}.*?"
            rf"(?=^[ \t]*(?:#{{1,4}}\s*)?(?:[-*+]\s*)?(?:\*\*)?{labelled_marker}|\Z)",
            section,
        )
    ]
    if len(labelled) >= 3:
        return labelled

    # Models also naturally write "第一个例子", "第一步" or "1. 最小情况".
    # Section 3 is already the worked-example section, so accept those ordered
    # headings while keeping the per-block result and reasoning gates below.
    ordered_marker = (
        r"(?:"
        r"第\s*(?:\d+|[一二三四五六七八九十]+)\s*"
        r"(?:个\s*)?(?:例子|示例|步)"
        r"|(?:\d+|[一二三四五六七八九十]+)\s*[.、：:]"
        r")"
    )
    return [
        match.group(0).strip()
        for match in re.finditer(
            rf"(?ms)^[ \t]*(?:#{{1,4}}\s*)?(?:[-*+]\s*)?(?:\*\*)?{ordered_marker}.*?"
            rf"(?=^[ \t]*(?:#{{1,4}}\s*)?(?:[-*+]\s*)?(?:\*\*)?{ordered_marker}|\Z)",
            section,
        )
    ]


_CHECKPOINT_ROLES = {"understanding", "practice", "transfer", "repair", "review"}


def _normalize_checkpoint_roles(exercises: list[Exercise]) -> bool:
    """Repair cached checkpoint topology without losing learner state."""
    changed = False
    roots = [
        index for index, exercise in enumerate(exercises)
        if exercise.repair_for is None and not exercise.review
    ]
    root_order = {index: order for order, index in enumerate(roots)}
    for index, exercise in enumerate(exercises):
        role = str(exercise.checkpoint_role or "").strip().lower()
        if exercise.review:
            role = "review"
        elif exercise.repair_for is not None:
            role = "repair"
        elif len(roots) >= 2:
            order = root_order.get(index, 0)
            if order == 0:
                role = "understanding"
            elif order == len(roots) - 1:
                role = "transfer"
            else:
                role = "practice"
        elif role not in _CHECKPOINT_ROLES:
            role = "understanding"
        if exercise.checkpoint_role != role:
            exercise.checkpoint_role = role
            changed = True
    return changed


def _backfill_cached_exercise_concept_refs(
    detail: LessonDetail,
    spec: LessonSpec,
) -> bool:
    """Bind legacy cached checks to their lesson without changing learner evidence."""
    lesson_concepts = [
        str(concept).strip()
        for concept in spec.concept_refs
        if str(concept).strip()
    ]
    if not lesson_concepts:
        return False

    changed = False
    seen: set[int] = set()
    exercises = [detail.exercise, *detail.exercises]
    for exercise in exercises:
        if exercise is None or id(exercise) in seen:
            continue
        seen.add(id(exercise))
        if exercise.concept_refs:
            continue
        exercise.concept_refs = list(lesson_concepts)
        changed = True
    return changed


def _core_lesson_exercises(detail: LessonDetail) -> list[Exercise]:
    """Return authored checkpoints, excluding runtime repair and review rows."""
    exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
    return [
        exercise for exercise in exercises
        if exercise.repair_for is None and not exercise.review
    ]


def _concept_binding_key(value: str) -> str:
    """Normalize one model-authored concept id without translating it."""
    return re.sub(r"[\s_-]+", "", str(value or "").strip().casefold())


def canonical_concept_refs(
    values: list[str] | tuple[str, ...],
    allowed_values: list[str] | tuple[str, ...],
) -> list[str]:
    """Resolve model-authored refs to the lesson's canonical concept ids."""
    allowed = {
        _concept_binding_key(concept): str(concept).strip()
        for concept in allowed_values
        if _concept_binding_key(concept)
    }
    resolved: list[str] = []
    seen: set[str] = set()
    for value in values:
        canonical = allowed.get(_concept_binding_key(value))
        if canonical is None or canonical in seen:
            continue
        seen.add(canonical)
        resolved.append(canonical)
    return resolved


def _exercise_concept_binding_issues(
    exercise: Exercise,
    spec: LessonSpec,
    *,
    index: int,
) -> list[str]:
    """Require every core check to name concepts from the current lesson."""
    allowed = {
        _concept_binding_key(concept): str(concept).strip()
        for concept in spec.concept_refs
        if _concept_binding_key(concept)
    }
    if not allowed:
        return []
    declared = [
        str(concept).strip()
        for concept in exercise.concept_refs
        if str(concept).strip()
    ]
    if not declared:
        return [f"练习 {index} 没有标明正在验证的本关概念"]
    outside = [
        concept
        for concept in declared
        if _concept_binding_key(concept) not in allowed
    ]
    if outside:
        return [
            f"练习 {index} 绑定了本关之外的概念: {', '.join(outside)}"
        ]
    return []


def _normalized_scenario_text(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", str(value or "").casefold())


def _scenario_anchors(value: str) -> set[str]:
    text = str(value or "")
    anchors = {
        _normalized_scenario_text(match)
        for pattern in (
            r"“([^”]{2,})”",
            r"‘([^’]{2,})’",
            r'"([^"\n]{2,})"',
            r"'([^'\n]{2,})'",
        )
        for match in re.findall(pattern, text)
    }
    return {anchor for anchor in anchors if len(anchor) >= 2}


def _transfer_reuses_worked_example(exercise: Exercise, walkthrough: str) -> bool:
    """Reject a transfer check that merely repeats a worked example."""
    lesson_signal = _normalized_scenario_text(walkthrough)
    code_signal = _normalized_scenario_text(exercise.code)
    intro_signal = _normalized_scenario_text(exercise.intro)
    if code_signal and len(code_signal) >= 8 and code_signal in lesson_signal:
        return True
    if intro_signal and len(intro_signal) >= 24 and intro_signal in lesson_signal:
        return True
    intro_segments = {
        _normalized_scenario_text(segment)
        for segment in re.split(r"[，。；：！？,.!?:;\n]+", exercise.intro)
    }
    if any(
        len(segment) >= 8 and segment in lesson_signal
        for segment in intro_segments
    ):
        return True
    anchors = _scenario_anchors(f"{exercise.intro}\n{exercise.code}")
    return len(anchors) >= 2 and all(anchor in lesson_signal for anchor in anchors)


def _runtime_exercise_quality_issue(
    *,
    exercise_type: str,
    language: str,
    code: str,
) -> str | None:
    """Reject generated checks that an available local verifier cannot run."""
    normalized_language = str(language or "Python").strip().casefold()
    if (
        str(exercise_type or "").strip().lower()
        not in {"predict_output", "describe_state"}
        or normalized_language not in {"python", "javascript", "typescript"}
        or not str(code or "").strip()
    ):
        return None
    syntax_issue = exercise_syntax_issue(str(code), language)
    if syntax_issue:
        return f"无法运行: {syntax_issue}"
    blocked = validate_exercise_code(str(code), language)
    if blocked:
        return f"会被安全沙箱拦截: {blocked}"
    return None


def _convert_blocked_runtime_checks_to_read_only_mcq(
    detail: LessonDetail,
) -> list[tuple[int, str]]:
    """Keep sound teaching while preventing blocked generated code from running."""
    converted: list[tuple[int, str]] = []
    exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
    for index, exercise in enumerate(exercises, start=1):
        if (
            str(exercise.type or "").strip().lower()
            not in {"predict_output", "describe_state"}
            or not str(exercise.code or "").strip()
            or exercise_syntax_issue(exercise.code, exercise.language)
        ):
            continue
        blocked = validate_exercise_code(exercise.code, exercise.language)
        if not blocked:
            continue
        expected = " ".join(str(exercise.expected_output or "").split())
        if not expected:
            continue
        exercise.type = "mcq"
        exercise.intro = (
            str(exercise.intro or "").strip()
            + f"\n这道题只检查你对代码行为的判断，不会在本机执行受限的 {blocked} 调用。"
            "请选择最符合预期结果的一项。"
        ).strip()
        exercise.options = [
            f"A. {expected}",
            "B. 这段代码不会执行任何一步",
            "C. 每一步会同时发生，无法判断先后",
            "D. 必须真的访问外部资源后才能判断代码规则",
        ]
        exercise.expected_output = "A"
        converted.append((index, blocked))
    if detail.exercises:
        detail.exercise = detail.exercises[0]
    return converted


def _has_reproducible_exercise_explanation(
    exercise_type: str,
    explanation: str,
    *,
    minimum_reasoning_markers: int = 1,
) -> bool:
    text = str(explanation or "").strip()
    if len(text) < 24:
        return False
    if sum(marker in text for marker in _REASONING_MARKERS) >= max(
        1,
        int(minimum_reasoning_markers),
    ):
        return True
    if str(exercise_type or "").strip().lower() != "mcq":
        return False
    compared_options = set(
        re.findall(r"(?<![A-Za-z])[A-D](?![A-Za-z])", text.upper())
    )
    return len(compared_options) >= 3


def _python_none_return_claim_issue(content: str) -> bool:
    """Reject a concrete ``-> None`` signature described as returning a result."""
    for signature in re.finditer(
        r"(?:async\s+)?def\s+[A-Za-z_][A-Za-z0-9_]*\s*"
        r"\([^)\n]*\)\s*->\s*None\s*:",
        content,
    ):
        sentence_start = max(
            content.rfind(marker, 0, signature.start())
            for marker in ("。", "！", "？", "\n")
        ) + 1
        sentence_ends = [
            content.find(marker, signature.end())
            for marker in ("。", "！", "？", "\n")
        ]
        sentence_end = min(
            (position for position in sentence_ends if position >= 0),
            default=len(content),
        )
        sentence = content[sentence_start:sentence_end]
        if any(
            marker in sentence
            for marker in (
                "不会返回",
                "不返回",
                "没有返回值",
                "无返回值",
                "返回 `None`",
                "返回 None",
                "得到 `None`",
                "得到 None",
                "结果是 `None`",
                "结果是 None",
            )
        ):
            continue
        if re.search(
            r"(?:会|将|能|可以)?\s*(?:返回|得到|产生|输出)"
            r"(?:一个|具体的?|实际的?|有用的?)?\s*(?:结果|返回值|值)",
            sentence,
        ):
            return True
    return False


def _concepts_include_output(
    concepts: list[str] | tuple[str, ...],
    output_markers: tuple[str, ...],
) -> bool:
    return any(
        marker.casefold() in str(concept or "").casefold()
        for concept in concepts
        for marker in output_markers
    )


def lesson_detail_quality_issues(
    detail: LessonDetail,
    spec: LessonSpec,
    *,
    is_first_lesson: bool = False,
    output_taught: bool | None = None,
) -> list[str]:
    """Return beginner-facing teaching defects that require regeneration."""
    content = detail.content_md.strip()
    core_exercises = _core_lesson_exercises(detail)
    issues: list[str] = []
    obvious_repetitions = (
        "执行后，执行后",
        "你可以这样判断：你可以这样判断",
        "先先",
        "再再",
        "然后然后",
        "所以所以",
    )
    if any(marker in content for marker in obvious_repetitions):
        issues.append("课程正文出现明显的机械重复表达")
    if (
        "把 `==` 写成 `=`" in content
        and "永远为真" in content
    ):
        issues.append("Python 条件赋值错误被误说成条件永远为真")
    if _python_none_return_claim_issue(content):
        issues.append("标注为 -> None 的函数被误说成会返回结果")
    if (
        "sys.path" in content
        and "第一个元素通常是空字符串，代表当前目录" in content
    ):
        issues.append("sys.path 首项被误说成通常固定为空字符串")
    if (
        "sys.path[0]" in content
        and any(
            marker in content
            for marker in (
                "输出当前脚本所在目录",
                "第一个元素是脚本所在目录",
            )
        )
    ):
        issues.append("sys.path[0] 被误说成固定指向脚本目录")
    if "每次调用函数都会重新导入" in content:
        issues.append("函数内 import 被误说成每次都会重新执行模块")
    if (
        "pyproject.toml" in content
        and "Python 在运行你的项目前，会先读这份清单" in content
    ):
        issues.append("pyproject.toml 被误说成 Python 运行前自动安装依赖")
    if (
        "pyproject.toml" in content
        and (
            "`[dependencies]` 下面的条目" in content
            or "`[dependencies]` 是一个“表头”" in content
        )
    ):
        issues.append("dependencies 被误说成独立的 [dependencies] 表")
    if (
        "pyproject.toml" in content
        and "通配符在 TOML 里不标准" in content
    ):
        issues.append("Python 依赖版本规则被误说成 TOML 语法规则")
    if (
        "[project.entry-points]" in content
        and any(marker in content for marker in ("不是标准写法", "不是标准配置"))
    ):
        issues.append("[project.entry-points] 被误说成非标准项目元数据")
    if re.search(
        r"(?:第一个参数|首个参数)[^。！？\n]{0,28}"
        r"(?:必须(?:是|写成|写)|固定(?:要)?写(?:成)?)\s*`?self`?",
        content,
    ):
        issues.append("self 被误说成 Python 语法强制的参数名")
    if any(
        marker in content
        for marker in (
            "打印出这个对象的内存地址",
            "输出对象的内存地址",
            "会打印内存地址",
        )
    ):
        issues.append("对象默认显示被误说成真实内存地址")
    if re.search(
        r"模块路径写错[^。！？\n]{0,80}函数[^。！？\n]{0,80}ModuleNotFoundError",
        content,
    ):
        issues.append("模块不存在和入口函数不存在被误说成同一种异常")
    bound_python_paths = {
        str(ref.file or "").replace("\\", "/")
        for ref in spec.user_code_refs
        if str(ref.file or "").casefold().endswith((".py", ".pyi"))
    }
    if (
        spec.part >= 4
        and any(marker in spec.title for marker in ("真实代码", "综合复盘"))
        and not spec.user_code_refs
    ):
        issues.append("综合关卡缺少真实项目代码证据")
    for path_match in re.finditer(r"`([^`\n]+\.pyi?)`", content):
        claimed_path = path_match.group(1)
        normalized = claimed_path.replace("\\", "/").lstrip("./")
        line_start = content.rfind("\n", 0, path_match.start()) + 1
        line_end = content.find("\n", path_match.end())
        if line_end < 0:
            line_end = len(content)
        nearby = content[line_start:line_end]
        if any(
            marker in nearby
            for marker in ("是错的", "是错误", "错误写法", "不要写", "不能写", "而不是")
        ):
            continue
        if (
            normalized not in bound_python_paths
            and any(
                Path(normalized).name == Path(bound).name
                for bound in bound_python_paths
            )
        ):
            issues.append("项目模块名被武断换算成了错误的源码相对路径")
            break
    if len(content) < 800:
        issues.append("课程正文不足 800 字，无法构成完整微课")
    required_sections = (
        "## 0.", "## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.",
    )
    missing = [heading for heading in required_sections if heading not in content]
    if missing:
        issues.append("缺少课程段落: " + ", ".join(missing))
    opening_section = _numbered_lesson_section(content, 0)
    if is_first_lesson:
        if "## 0. 从这里开始" not in content:
            issues.append("第一课必须用“从这里开始”，不能伪造上一课")
        if any(
            marker in opening_section
            for marker in ("接上一课", "上一课我们", "上一关我们")
        ):
            issues.append("第一课虚构了不存在的上一课")
    analogy_section = _numbered_lesson_section(content, 2)
    walkthrough_section = _numbered_lesson_section(content, 3)
    goal_section = _numbered_lesson_section(content, 1)
    if output_taught is False and re.search(r"\bprint\s*\(", walkthrough_section):
        issues.append("课程示例提前使用了尚未学习的 print()")
    if len(goal_section) < 30 or "学完" not in goal_section or "能" not in goal_section:
        issues.append("学习目标没有说明学完后能独立完成什么")
    if len(analogy_section) < 120:
        issues.append("生活类比过于简略，没有形成完整事件过程")
    if analogy_section.count("→") < 3:
        issues.append("生活类比没有完成角色、动作、结果三行映射")
    returns_to_code_rule = (
        all(
            marker in analogy_section
            for marker in ("类比只帮助建立直觉", "真正执行规则")
        )
        or (
            "类比" in analogy_section
            and any(
                marker in analogy_section
                for marker in ("代码", "Python")
            )
            and any(
                marker in analogy_section
                for marker in ("规则", "执行", "运行")
            )
        )
    )
    if not returns_to_code_rule:
        issues.append("生活类比没有明确回到真实代码规则")
    example_blocks = _lesson_example_blocks(walkthrough_section)
    if len(example_blocks) < 3:
        issues.append("缺少三个递进示例")
    checked_examples = example_blocks[:3]
    result_markers = (
        "> 输出:",
        "> 输出：",
        "> 运行结果:",
        "> 运行结果：",
        "执行后",
        "运行后",
        "运行结果",
        "输出为",
        "结果:",
        "结果：",
        "最后得到",
        "最终得到",
        "结果是",
        "结果为",
        "会得到",
        "会变成",
        "此时",
        "现在装的是",
        "装的是",
    )

    def has_observable_result(block: str) -> bool:
        if any(marker in block for marker in result_markers):
            return True
        if re.search(
            r"`[^`]+`\s*(?:装|保存|变成|等于)\s*`?[^，。；\n]+",
            block,
        ):
            return True
        return (
            any(marker in block for marker in ("执行", "运行"))
            and any(
                marker in block
                for marker in ("顺序", "依次", "逐行", "从上到下", "第一行")
            )
        )

    if len(checked_examples) == 3 and any(
        not has_observable_result(block)
        for block in checked_examples
    ):
        issues.append("三个递进示例没有逐一展示运行结果或状态变化")
    if len(checked_examples) == 3 and any(
        "你可以这样判断" not in block for block in checked_examples
    ):
        issues.append("三个递进示例没有逐一教会独立判断方法")
    reasoning_markers = ("先", "再", "然后", "因为", "所以", "这意味着")
    sequence_pairs = (
        ("第一行", "第二行"),
        ("第一步", "第二步"),
        ("前一行", "后一行"),
        ("开始", "最后"),
        ("起点", "结束"),
    )

    def has_reproducible_reasoning(block: str) -> bool:
        if sum(marker in block for marker in reasoning_markers) >= 2:
            return True
        if any(
            first in block and second in block
            for first, second in sequence_pairs
        ):
            return True
        prose = re.sub(r"(?ms)```.*?```", "", block)
        sentences = [
            sentence.strip()
            for sentence in re.split(r"[。！？\n]+", prose)
            if len(sentence.strip()) >= 12
        ]
        return (
            len(prose.strip()) >= 120
            and len(sentences) >= 3
            and has_observable_result(block)
            and "你可以这样判断" in block
        )

    if len(checked_examples) == 3 and any(
        not has_reproducible_reasoning(block)
        for block in checked_examples
    ):
        issues.append("三个递进示例没有逐一解释结果是怎样推出来的")
    if "```" in content and not has_observable_result(content):
        issues.append("代码示例没有展示运行结果或状态变化")
    if spec.user_code_refs:
        if not detail.user_code_refs:
            issues.append("没有把课程落回用户项目代码证据")
        allowed_refs = {
            (ref.file.strip(), tuple(int(line) for line in ref.lines))
            for ref in spec.user_code_refs
            if ref.file.strip()
        }
        detail_refs = {
            (ref.file.strip(), tuple(int(line) for line in ref.lines))
            for ref in detail.user_code_refs
            if ref.file.strip()
        }
        if detail_refs - allowed_refs:
            issues.append("课程引用了项目扫描未提供的文件或行号")
        cited_allowed_ref = any(
            ref.file.strip() in content
            and any(str(int(line)) in content for line in ref.lines)
            for ref in spec.user_code_refs
            if ref.file.strip() and ref.lines
        )
        if not cited_allowed_ref:
            issues.append("项目讲解没有在正文中标出真实文件和行号")
        project_section = _numbered_lesson_section(content, 4)
        if any(
            marker in project_section
            for marker in (
                "很可能",
                "可能会",
                "可能调用",
                "也许",
                "或许",
                "大概",
                "推测",
                "猜测",
                "应该会",
                "似乎",
                "看起来会",
            )
        ):
            issues.append("项目证据段包含无法由代码片段直接证明的推测")
        if (
            "entry_point" in spec.concept_refs
            and any(
                int(line) > 1
                for ref in spec.user_code_refs
                for line in ref.lines
            )
        ):
            if any(
                marker in project_section
                for marker in (
                    "第一行实际代码",
                    "第一行可执行代码",
                    "第一条实际代码",
                    "程序启动后最先执行",
                    "程序运行后最先执行",
                )
            ):
                issues.append("项目入口讲解把证据行误说成文件最先执行的代码")
    if not core_exercises:
        issues.append("没有可验证练习")
    elif len(core_exercises) < 2:
        issues.append("少于两道递进验证，无法确认用户真正理解")
    elif (
        spec.part >= 3
        and {"class", "object", "instance", "method"}
        & {
            _concept_binding_key(concept)
            for concept in spec.concept_refs
        }
        and len(core_exercises) < 5
    ):
        issues.append("类与对象属于复杂概念，至少需要五道递进验证")
    elif core_exercises[0].checkpoint_role != "understanding":
        issues.append("第一道检查点没有标记为理解验证")
    elif core_exercises[-1].checkpoint_role != "transfer":
        issues.append("最后一道检查点没有标记为新场景迁移验证")
    else:
        middle_roles = {
            exercise.checkpoint_role for exercise in core_exercises[1:-1]
        }
        if middle_roles - {"practice"}:
            issues.append("理解与迁移之间的检查点没有标记为递进练习")
        if _transfer_reuses_worked_example(core_exercises[-1], walkthrough_section):
            issues.append("迁移检查复用了正文示例，没有换到新的代码或生活场景")
    for index, exercise in enumerate(core_exercises, start=1):
        issues.extend(_exercise_concept_binding_issues(exercise, spec, index=index))
        runtime_issue = _runtime_exercise_quality_issue(
            exercise_type=exercise.type,
            language=exercise.language,
            code=exercise.code,
        )
        if runtime_issue:
            issues.append(
                f"练习 {index} 的 {exercise.language} 代码{runtime_issue}"
            )
        missing_fields = [
            name for name, value in (
                ("题面", exercise.intro),
                ("标准答案", exercise.expected_output),
                ("提示", exercise.hint),
                ("错因解释", exercise.explanation),
            ) if not value.strip()
        ]
        if exercise.type == "mcq" and len(exercise.options) != 4:
            missing_fields.append("四个选项")
        if exercise.type == "cloze":
            blank_count = exercise.code.count("___")
            if blank_count != 1:
                issues.append(
                    f"练习 {index} 的填空题必须且只能包含一个 ___ 占位符"
                )
            target = _explicit_cloze_target_identifier(exercise.intro)
            expected = exercise.expected_output.strip()
            if (
                target
                and expected.isidentifier()
                and target != expected
            ):
                issues.append(
                    f"练习 {index} 的题干目标变量与标准答案冲突"
                )
        if exercise.explanation.strip() and not _has_reproducible_exercise_explanation(
            exercise.type,
            exercise.explanation,
        ):
            issues.append(f"练习 {index} 的错因解释没有给出可复现的推理步骤")
        if missing_fields:
            issues.append(f"练习 {index} 缺少: {', '.join(missing_fields)}")
    return issues


def _detail_has_learning_activity(detail: LessonDetail) -> bool:
    """Return whether invalid cached teaching still contains learner evidence."""
    exercises = list(detail.exercises)
    if detail.exercise is not None:
        exercises.append(detail.exercise)
    return any(
        bool(
            exercise.draft_answer.strip()
            or exercise.user_answer.strip()
            or exercise.grade.strip()
            or exercise.feedback.strip()
            or exercise.runtime_status.strip()
            or exercise.runtime_stdout.strip()
            or exercise.runtime_error.strip()
            or exercise.runtime_exit_code is not None
            or exercise.runtime_elapsed_ms
        )
        for exercise in exercises
    )


_RECOVERY_ACTIVITY_FIELDS = (
    "draft_answer",
    "user_answer",
    "grade",
    "feedback",
    "graded_at",
    "runtime_status",
    "runtime_stdout",
    "runtime_error",
    "runtime_exit_code",
    "runtime_elapsed_ms",
)


def _exercise_payload_has_learning_activity(payload: dict) -> bool:
    return any(
        payload.get(field_name) not in ("", None, 0)
        for field_name in _RECOVERY_ACTIVITY_FIELDS
    )


def curriculum_recovery_activity(
    curriculum: Curriculum,
    *,
    invalidate_runtime: bool,
) -> dict[str, list[dict]]:
    """Extract only learner-created state from a course that must be rebuilt."""
    recovered: dict[str, list[dict]] = {}
    lesson_titles = {
        str(lesson.id): str(lesson.title or "").strip()
        for lesson in curriculum.skeleton
        if str(lesson.id or "").strip()
    }
    for lesson_id, entries in curriculum.recovery_activity.items():
        if not isinstance(entries, list):
            continue
        copied_entries = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            copied = dict(entry)
            copied.setdefault(
                "source_lesson_title",
                lesson_titles.get(str(lesson_id), ""),
            )
            if invalidate_runtime:
                copied["invalidate_runtime"] = True
            copied_entries.append(copied)
        if copied_entries:
            recovered[str(lesson_id)] = copied_entries
    for lesson_id, detail in curriculum.details.items():
        exercises = list(detail.exercises)
        if not exercises and detail.exercise is not None:
            exercises = [detail.exercise]
        entries = []
        for index, exercise in enumerate(exercises):
            payload = asdict(exercise)
            if not _exercise_payload_has_learning_activity(payload):
                continue
            entries.append(
                {
                    "source_index": index,
                    "source_lesson_title": lesson_titles.get(str(lesson_id), ""),
                    "invalidate_runtime": bool(invalidate_runtime),
                    "exercise": payload,
                }
            )
        if entries:
            destination = recovered.setdefault(str(lesson_id), [])
            known = {
                json.dumps(
                    entry,
                    ensure_ascii=False,
                    sort_keys=True,
                    default=str,
                )
                for entry in destination
            }
            for entry in entries:
                fingerprint = json.dumps(
                    entry,
                    ensure_ascii=False,
                    sort_keys=True,
                    default=str,
                )
                if fingerprint not in known:
                    destination.append(entry)
                    known.add(fingerprint)
    return recovered


def _recovery_activity_from_payload(
    data: dict,
    *,
    invalidate_runtime: bool,
) -> dict[str, list[dict]]:
    recovered: dict[str, list[dict]] = {}
    lesson_titles = {
        str(lesson.get("id") or ""): str(lesson.get("title") or "").strip()
        for lesson in (data.get("skeleton") or [])
        if isinstance(lesson, dict) and str(lesson.get("id") or "").strip()
    }
    details = data.get("details")
    if not isinstance(details, dict):
        return recovered
    for lesson_id, detail in details.items():
        if not isinstance(detail, dict):
            continue
        exercises = detail.get("exercises")
        if not isinstance(exercises, list) or not exercises:
            legacy = detail.get("exercise")
            exercises = [legacy] if isinstance(legacy, dict) else []
        entries = []
        for index, exercise in enumerate(exercises):
            if not isinstance(exercise, dict):
                continue
            payload = dict(exercise)
            if not _exercise_payload_has_learning_activity(payload):
                continue
            entries.append(
                {
                    "source_index": index,
                    "source_lesson_title": lesson_titles.get(str(lesson_id), ""),
                    "invalidate_runtime": bool(invalidate_runtime),
                    "exercise": payload,
                }
            )
        if entries:
            recovered[str(lesson_id)] = entries
    return recovered


def apply_curriculum_recovery_activity(
    curriculum: Curriculum,
    lesson_id: str,
    detail: LessonDetail,
) -> int:
    """Restore learner state onto newly generated checkpoints without old teaching."""
    entries = list(curriculum.recovery_activity.get(str(lesson_id), []))
    if not entries:
        return 0
    if not detail.exercises and detail.exercise is not None:
        detail.exercises = [detail.exercise]
    targets = detail.exercises
    used_targets: set[int] = set()
    restored = 0
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        payload = entry.get("exercise")
        if not isinstance(payload, dict):
            continue
        previous = _exercise_from_cache(payload, curriculum.language)
        source_index = entry.get("source_index")
        try:
            source_index = int(source_index)
        except (TypeError, ValueError):
            source_index = -1
        target_index = next(
            (
                index
                for index, target in enumerate(targets)
                if index not in used_targets
                and previous.checkpoint_role
                and target.checkpoint_role == previous.checkpoint_role
            ),
            None,
        )
        if target_index is None and 0 <= source_index < len(targets):
            if source_index not in used_targets:
                target_index = source_index
        if (
            target_index is None
            or previous.repair_for is not None
            or previous.review
        ):
            targets.append(previous)
            target_index = len(targets) - 1
        target = targets[target_index]
        used_targets.add(target_index)
        for field_name in _RECOVERY_ACTIVITY_FIELDS:
            setattr(target, field_name, getattr(previous, field_name))
        if bool(entry.get("invalidate_runtime")) and (
            target.runtime_status
            or target.runtime_stdout
            or target.runtime_error
            or target.runtime_exit_code is not None
            or target.runtime_elapsed_ms
        ):
            target.runtime_status = "interrupted"
            target.runtime_stdout = ""
            target.runtime_error = (
                "项目代码已更新；此前运行回执已保留为历史，"
                "请在当前代码上重新运行验证。"
            )
            target.runtime_exit_code = None
            target.runtime_elapsed_ms = 0
        restored += 1
    return restored


def clear_curriculum_recovery_activity(
    curriculum: Curriculum,
    lesson_id: str,
) -> None:
    curriculum.recovery_activity.pop(str(lesson_id), None)


_SUPPORTED_EXERCISE_TYPES = {"predict_output", "cloze", "mcq", "describe_state"}
_REASONING_MARKERS = ("先", "再", "然后", "因为", "所以", "这意味着")
_RETRY_CODE_CONCEPT_PATTERNS: dict[str, tuple[str, ...]] = {
    "await": (r"\bawait\b",),
    "async": (r"\basync\b",),
    "异步任务": (r"\bawait\b", r"\basync\b"),
    "entrypoint": (r"\bmain\s*\(", r"__name__", r"程序入口", r"入口\s*[-=]*>"),
    "variable": (
        r"\b(?:var|let|const)\s+[A-Za-z_]",
        r"\b[A-Za-z_][A-Za-z0-9_]*\s*=(?!=)",
    ),
    "assignment": (r"(?<![=!<>])=(?!=)",),
    "function": (r"\b(?:def|function|fn)\s+[A-Za-z_]",),
    "call": (r"\b[A-Za-z_][A-Za-z0-9_.]*\s*\(",),
    "return": (r"\breturn\b",),
    "import": (r"\b(?:import|from|require)\b",),
    "print": (r"\bprint\s*\(",),
}


def _retry_code_concept_patterns(concepts: list[str]) -> tuple[str, ...]:
    patterns: list[str] = []
    for concept in concepts:
        keys = {
            _concept_binding_key(concept),
            *(
                _concept_binding_key(part)
                for part in re.split(r"[\s_./-]+", concept)
                if _concept_binding_key(part)
            ),
        }
        for key in keys:
            patterns.extend(_RETRY_CODE_CONCEPT_PATTERNS.get(key, ()))
    return tuple(dict.fromkeys(patterns))


def retry_exercise_quality_issues(
    payload: dict,
    old_exercise: Exercise,
    *,
    expected_type: str,
    retry_level: int,
    lesson_concepts: list[str] | tuple[str, ...] = (),
) -> list[str]:
    """Reject parseable repair exercises that would not actually teach."""
    issues: list[str] = []
    level = max(1, int(retry_level))
    exercise_type = str(payload.get("type") or "").strip()
    intro = str(payload.get("intro") or "").strip()
    code = str(payload.get("code") or "").strip()
    expected = str(payload.get("expected_output") or "").strip()
    hint = str(payload.get("hint") or "").strip()
    explanation = str(payload.get("explanation") or "").strip()
    options_raw = payload.get("options") or []
    options = [str(option).strip() for option in options_raw if str(option).strip()] \
        if isinstance(options_raw, list) else []
    concept_refs_raw = payload.get("concept_refs") or []
    concept_refs = [
        str(concept).strip()
        for concept in concept_refs_raw
        if str(concept).strip()
    ] if isinstance(concept_refs_raw, list) else []

    if exercise_type not in _SUPPORTED_EXERCISE_TYPES:
        issues.append("修复题使用了不支持的题型")
    if exercise_type != expected_type:
        issues.append(f"修复题必须保持原题型 {expected_type}")
    runtime_issue = _runtime_exercise_quality_issue(
        exercise_type=exercise_type,
        language=old_exercise.language,
        code=code,
    )
    if runtime_issue:
        issues.append(f"修复题的 {old_exercise.language} 代码{runtime_issue}")
    missing = [
        label for label, value in (
            ("题面", intro),
            ("代码", code),
            ("标准答案", expected),
            ("提示", hint),
            ("错因解释", explanation),
        ) if not value
    ]
    if missing:
        issues.append("修复题缺少: " + ", ".join(missing))

    old_intro = str(old_exercise.intro or "").strip()
    old_code = str(old_exercise.code or "").strip()
    if code and old_code and code == old_code:
        issues.append("修复题重复了原题代码，没有更换证据")
    if intro and code and intro == old_intro and code == old_code:
        issues.append("修复题与原题没有实质变化")

    if exercise_type == "cloze" and "___" not in code:
        issues.append("填空修复题没有唯一占位符 ___")
    if exercise_type == "mcq":
        expected_count = 2 if level >= 4 else 4
        if len(options) != expected_count:
            issues.append(f"当前支持档位的选择题必须有 {expected_count} 个选项")
        expected_labels = tuple("AB" if level >= 4 else "ABCD")
        if expected.upper() not in expected_labels:
            issues.append("选择题标准答案必须对应现有选项字母")
        for index, option in enumerate(options):
            label = expected_labels[index] if index < len(expected_labels) else ""
            if label and not option.startswith(f"{label}."):
                issues.append("选择题选项必须按顺序使用字母标签")
                break

    if hint and expected and hint.casefold() == expected.casefold():
        issues.append("提示直接泄露了标准答案")
    if explanation and not _has_reproducible_exercise_explanation(
        exercise_type,
        explanation,
        minimum_reasoning_markers=2,
    ):
        issues.append("修复题解释没有给出可复现的推理步骤")

    allowed_concepts = [
        str(concept).strip()
        for concept in lesson_concepts
        if str(concept).strip()
    ]
    if allowed_concepts:
        allowed_keys = {
            _concept_binding_key(concept): concept
            for concept in allowed_concepts
            if _concept_binding_key(concept)
        }
        if not concept_refs:
            issues.append("修复题没有标明正在继续验证的本关概念")
        else:
            outside = [
                concept
                for concept in concept_refs
                if _concept_binding_key(concept) not in allowed_keys
            ]
            if outside:
                issues.append("修复题绑定了本关之外的概念: " + ", ".join(outside))
            bound = canonical_concept_refs(concept_refs, allowed_concepts)
            semantic_text = _normalized_scenario_text(
                "\n".join((intro, code, explanation))
            )
            concept_signals = {
                token
                for concept in bound
                for token in (
                    _concept_binding_key(concept),
                    *(
                        _normalized_scenario_text(part)
                        for part in re.split(r"[\s_./-]+", concept)
                    ),
                )
                if len(token) >= 2
            }
            if bound and concept_signals and not any(
                signal in semantic_text for signal in concept_signals
            ):
                issues.append(
                    "修复题虽然标注了本关概念，但题面、代码和解释没有出现可核对的概念证据"
                )
            code_patterns = _retry_code_concept_patterns(bound)
            if code_patterns and not any(
                re.search(pattern, code, flags=re.IGNORECASE)
                for pattern in code_patterns
            ):
                issues.append("修复题代码没有体现所标注的本关概念")

    if level >= 2:
        if not any(marker in intro for marker in ("只看", "只观察", "先找", "只需要")):
            issues.append("连续卡住后的题面没有给出单一观察锚点")
        old_lines = len([line for line in old_code.splitlines() if line.strip()])
        new_lines = len([line for line in code.splitlines() if line.strip()])
        if old_lines > 1 and new_lines >= old_lines:
            issues.append("连续卡住后没有缩短代码范围")
    if level >= 4 and len([line for line in code.splitlines() if line.strip()]) > 3:
        issues.append("微练习最多保留三行代码")
    return issues


CURRICULUM_PROMPT_VERSION = 12  # v12: Python 项目先补齐变量、输出和函数基础闭包
CURRICULUM_DETAIL_PROMPT_VERSION = 13  # v13: 沙箱修复题改用无副作用状态模拟
_LEGACY_ROUTE_MIGRATION_MAX_LESSONS = 16

ProgressCallback = Callable[[dict], None]

_PROGRESS_QUEUE_LABELS = {
    "skeleton": ("扫描证据", "连接模型", "接收路线", "解析缓存"),
    "lesson_detail": ("读取证据", "连接模型", "生成节点", "解析缓存"),
    "grade": ("读取答案", "模型判分", "解析反馈"),
    "retry": ("读取错题", "模型出题", "写回练习"),
}


class CurriculumModelError(RuntimeError):
    """A recoverable model failure that must not become learning evidence."""

    def __init__(
        self,
        message: str,
        *,
        stage: str,
        kind: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.stage = stage
        self.kind = kind
        self.status_code = status_code
        self.partial_output = ""


def _model_status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _model_call_error(stage: str, exc: BaseException) -> CurriculumModelError:
    status = _model_status_code(exc)
    if status in {401, 403}:
        message = "API Key 无效，或当前账号没有使用该模型的权限。"
        kind = "authentication"
    elif status == 429:
        message = "模型服务请求较多，自动重试后仍未恢复。"
        kind = "rate_limit"
    elif status == 408 or isinstance(exc, TimeoutError):
        if bool(getattr(exc, "emitted_content", False)):
            message = "模型生成途中停顿过久，当前节点尚未写入。"
        else:
            message = "模型响应超时，自动重试后仍未完成。"
        kind = "timeout"
    elif status in {500, 502, 503, 504} or isinstance(exc, (ConnectionError, OSError)):
        message = "模型连接暂时不可用，自动重试后仍未恢复。"
        kind = "connection"
    else:
        message = "模型没有完成这次请求，请稍后重试或切换模型。"
        kind = "request"
    logger.error(
        "curriculum model call failed: stage={} kind={} status={} type={}",
        stage,
        kind,
        status,
        type(exc).__name__,
    )
    return CurriculumModelError(
        message,
        stage=stage,
        kind=kind,
        status_code=status,
    )


def _invalid_model_response(stage: str, label: str) -> CurriculumModelError:
    return CurriculumModelError(
        f"{label}返回格式不完整，请重新尝试。",
        stage=stage,
        kind="invalid_response",
    )


def _fast_model_for(router: LLMRouter) -> str:
    """Keep curriculum work on the model the learner explicitly selected."""
    return str(router.config.model or "").strip()


def _configured_output_tokens(router: LLMRouter, requested: int) -> int:
    """Mirror the router's output cap so prompts fit the model users configured."""
    configured = getattr(router.config, "max_tokens", requested)
    model_limit = getattr(router.config, "model_max_output_tokens", 0)
    try:
        effective = min(max(1, int(configured or requested)), int(requested))
    except (TypeError, ValueError):
        effective = int(requested)
    try:
        model_limit_value = int(model_limit or 0)
    except (TypeError, ValueError):
        model_limit_value = 0
    if model_limit_value > 0:
        effective = min(effective, model_limit_value)
    return effective


def _structured_output_budget(router: LLMRouter, *, stage: str) -> str:
    requested = 16000 if stage == "skeleton" else 8000
    effective = _configured_output_tokens(router, requested)
    if stage == "skeleton":
        compact_rule = (
            "每个 title 不超过 34 个中文字符，concept_refs 最多 4 项，"
            "user_code_refs 最多 2 项；只保留 schema 要求的字段。"
        )
    elif effective <= 4096:
        compact_rule = (
            "content_md 控制在 800-1000 个中文字符；exercises 恰好 2 道；"
            "每道题的 intro、hint、explanation 各不超过 100 个中文字符；"
            "完整 JSON 总体尽量控制在 3000 个中文字符以内。"
        )
    else:
        compact_rule = (
            "content_md 控制在 800-1300 个中文字符；exercises 恰好 2 道；"
            "每道题保持短而完整，不重复正文。"
        )
    return (
        "\n\n【结构化输出容量预算】\n"
        f"- 当前请求可用输出上限约 {effective} tokens。\n"
        f"- {compact_rule}\n"
        "- 完整性优先于铺陈：必须先保证 JSON 最后的括号闭合，"
        "不得在 JSON 外输出解释、Markdown 围栏或省略号。"
    )


def _generation_stage_timeout_seconds(stage: str) -> float:
    defaults = {"skeleton": 240.0, "lesson_detail": 150.0}
    default = defaults.get(stage, 150.0)
    env_name = f"DEBRIEF_{stage.upper()}_TIMEOUT_SECONDS"
    try:
        value = float(os.environ.get(env_name, default))
    except (TypeError, ValueError):
        value = default
    return max(0.01, min(value, 600.0))


async def _await_generation_call(
    factory: Callable[[], Awaitable[_T]],
    *,
    stage: str,
    deadline: float,
) -> _T:
    remaining = deadline - asyncio.get_running_loop().time()
    if remaining <= 0:
        raise _model_call_error(stage, TimeoutError("generation stage deadline reached"))
    try:
        return await asyncio.wait_for(factory(), timeout=remaining)
    except CurriculumModelError:
        raise
    except TimeoutError as exc:
        raise _model_call_error(stage, exc) from exc


def _queue_snapshot(task: str, active_index: int) -> list[dict[str, str]]:
    labels = _PROGRESS_QUEUE_LABELS.get(task, ())
    active = max(0, min(max(0, len(labels) - 1), int(active_index or 0)))
    rows = []
    for index, label in enumerate(labels):
        if index < active:
            state = "done"
        elif index == active:
            state = "active"
        else:
            state = "pending"
        rows.append({
            "code": f"{index + 1:02d}",
            "label": label,
            "state": state,
        })
    return rows


def _emit_progress(
    callback: ProgressCallback | None,
    *,
    task: str,
    active_index: int,
    title: str,
    message: str,
    model: str | None = None,
    chars: int | None = None,
    lesson_id: str | None = None,
) -> None:
    if callback is None:
        return
    event = {
        "task": task,
        "active_index": max(0, int(active_index or 0)),
        "title": title,
        "message": message,
        "queue": _queue_snapshot(task, active_index),
    }
    if model:
        event["model"] = model
    if chars is not None:
        event["chars"] = max(0, int(chars))
    if lesson_id:
        event["lesson_id"] = lesson_id
    try:
        callback(event)
    except Exception:
        logger.exception("progress callback failed for {}", task)


def _retry_progress_callback(
    progress: ProgressCallback | None,
    *,
    task: str,
    active_index: int,
    display_model: str,
    lesson_id: str | None = None,
) -> ProgressCallback | None:
    if progress is None:
        return None

    reason_labels = {
        "rate_limit": "请求较多",
        "timeout": "响应超时",
        "connection": "连接中断",
        "service_unavailable": "服务暂不可用",
    }

    def report(event: dict) -> None:
        reason = reason_labels.get(str(event.get("kind") or ""), "连接波动")
        delay = float(event.get("delay_seconds") or 0)
        next_attempt = int(event.get("next_attempt") or 1)
        max_attempts = int(event.get("max_attempts") or next_attempt)
        wait_text = f"{delay:g} 秒后" if delay else "立即"
        _emit_progress(
            progress,
            task=task,
            active_index=active_index,
            title=f"正在重新连接 {display_model}",
            message=f"{reason}，{wait_text}进行第 {next_attempt}/{max_attempts} 次连接。",
            model=str(event.get("model") or ""),
            lesson_id=lesson_id,
        )

    return report


@dataclass
class Curriculum:
    project_id: int
    project_path: str
    generated_at: str
    language: str = "Python"
    prompt_version: int = CURRICULUM_PROMPT_VERSION
    detail_prompt_version: int = CURRICULUM_DETAIL_PROMPT_VERSION
    outline_source: str = "model"
    skeleton: list[LessonSpec] = field(default_factory=list)
    details: dict[str, LessonDetail] = field(default_factory=dict)
    prefetch_suppressed: list[str] = field(default_factory=list)
    source_revision: dict[str, dict[str, int | str]] = field(default_factory=dict)
    recovery_activity: dict[str, list[dict]] = field(default_factory=dict)


# =============== 缓存路径 ===============

def _appdata() -> Path:
    root = ensure_private_directory(user_data_dir())
    return ensure_private_directory(root / "curriculum")


def cache_path(project_id: int) -> Path:
    return _appdata() / f"curriculum_{project_id}.json"


def cache_backup_path(project_id: int) -> Path:
    return cache_path(project_id).with_suffix(".json.bak")


def cache_discard_path(project_id: int) -> Path:
    return cache_path(project_id).with_suffix(".json.discarded")


def cache_source_change_path(project_id: int) -> Path:
    return cache_path(project_id).with_suffix(".json.source-changed")


def discard_curriculum_cache(project_id: int) -> None:
    """Invalidate both recovery copies before an intentional regeneration."""
    marker = cache_discard_path(project_id)
    _atomic_write_text(
        marker,
        json.dumps(
            {
                "project_id": int(project_id),
                "discarded_at": datetime.now().astimezone().isoformat(),
            },
            ensure_ascii=False,
        ),
    )
    for candidate in (cache_path(project_id), cache_backup_path(project_id)):
        try:
            candidate.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning(
                "discard curriculum cache failed for {}: {}",
                candidate.name,
                exc,
            )
    try:
        cache_source_change_path(project_id).unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("clear curriculum source-change marker failed: {}", exc)


def _project_path_identity(value: str | Path) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if re.match(r"^[A-Za-z]:[\\/]", raw) or raw.startswith("\\\\"):
        return f"windows:{PureWindowsPath(raw).as_posix().casefold()}"
    try:
        resolved = Path(raw).expanduser().resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        resolved = Path(raw).expanduser()
    return f"native:{os.path.normcase(os.path.normpath(str(resolved)))}"


def _curriculum_matches_project_path(data: dict, expected_project_path: str | Path) -> bool:
    cached = _project_path_identity(str(data.get("project_path") or ""))
    expected = _project_path_identity(expected_project_path)
    return bool(cached and expected and cached == expected)


def relocate_curriculum_project_path(
    project_id: int,
    previous_project_path: str | Path,
    current_project_path: str | Path,
) -> bool:
    """Keep one verified project's course cache attached after a folder move."""
    previous_identity = _project_path_identity(previous_project_path)
    current_identity = _project_path_identity(current_project_path)
    if (
        not previous_identity
        or not current_identity
        or previous_identity == current_identity
    ):
        return False
    try:
        current_value = str(
            Path(current_project_path).expanduser().resolve(strict=False)
        )
    except (OSError, RuntimeError, ValueError):
        current_value = str(current_project_path)

    changed = False
    for source in (cache_path(project_id), cache_backup_path(project_id)):
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            continue
        if not isinstance(payload, dict) or not _curriculum_matches_project_path(
            payload,
            previous_project_path,
        ):
            continue
        payload["project_path"] = current_value
        try:
            _atomic_write_text(
                source,
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
            changed = True
        except OSError as exc:
            logger.warning(
                "relocate curriculum cache path failed for {}: {}",
                source.name,
                exc,
            )

    marker_path = cache_source_change_path(project_id)
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        marker = None
    if isinstance(marker, dict):
        replacement = marker.get("replacement_route")
        if (
            isinstance(replacement, dict)
            and _curriculum_matches_project_path(
                replacement,
                previous_project_path,
            )
        ):
            updated_marker = dict(marker)
            updated_marker["replacement_route"] = {
                **replacement,
                "project_path": current_value,
            }
            try:
                _atomic_write_text(
                    marker_path,
                    json.dumps(updated_marker, ensure_ascii=False, indent=2),
                )
                changed = True
            except OSError as exc:
                logger.warning(
                    "relocate curriculum replacement marker failed: {}",
                    exc,
                )
    if changed:
        logger.info(
            "relocated curriculum cache for project {}: {} -> {}",
            project_id,
            previous_project_path,
            current_value,
        )
    return changed


def _archive_mismatched_curriculum_cache(
    project_id: int,
    cached_project_path: str,
) -> list[Path]:
    """Preserve a cache whose numeric project id was reused by another path."""
    archive_dir = ensure_private_directory(_appdata() / "orphaned")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    identity = hashlib.sha256(
        _project_path_identity(cached_project_path).encode("utf-8")
    ).hexdigest()[:10]
    archived: list[Path] = []
    for source in (
        cache_path(project_id),
        cache_backup_path(project_id),
        cache_source_change_path(project_id),
        cache_discard_path(project_id),
    ):
        if not source.exists():
            continue
        target = archive_dir / f"{source.name}.{stamp}-{identity}"
        try:
            os.replace(source, target)
            archived.append(target)
        except OSError as exc:
            logger.warning("archive mismatched curriculum cache failed: {}", exc)
    return archived


def _recover_rebound_curriculum_cache(
    project_id: int,
    expected_project_path: str | Path,
) -> bool:
    """Rebind a path-matching cache after SQLite restored an older project id map."""
    candidates: list[tuple[int, int, dict]] = []
    pattern = re.compile(r"^curriculum_(\d+)\.json(?:\.bak)?$")
    for candidate in _appdata().glob("curriculum_*.json*"):
        match = pattern.fullmatch(candidate.name)
        if match is None:
            continue
        source_id = int(match.group(1))
        if source_id == int(project_id) or cache_discard_path(source_id).exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            modified = candidate.stat().st_mtime_ns
        except (OSError, json.JSONDecodeError, TypeError):
            continue
        if not isinstance(data, dict) or not _curriculum_matches_project_path(
            data,
            expected_project_path,
        ):
            continue
        candidates.append((modified, source_id, data))
    if not candidates:
        return False

    _, source_id, data = max(candidates, key=lambda item: item[0])
    rebound = dict(data)
    rebound["project_id"] = int(project_id)
    payload = json.dumps(rebound, ensure_ascii=False, indent=2)
    saved = False
    for destination in (cache_backup_path(project_id), cache_path(project_id)):
        try:
            _atomic_write_text(destination, payload)
            saved = True
        except OSError as exc:
            logger.warning(
                "rebind curriculum cache write failed for {}: {}",
                destination.name,
                exc,
            )
    if not saved:
        return False

    marker = read_curriculum_source_change(source_id)
    source_can_be_archived = True
    if marker is not None:
        rebound_marker = dict(marker)
        rebound_marker["project_id"] = int(project_id)
        replacement = rebound_marker.get("replacement_route")
        if isinstance(replacement, dict):
            rebound_marker["replacement_route"] = {
                **replacement,
                "project_id": int(project_id),
            }
        try:
            _atomic_write_text(
                cache_source_change_path(project_id),
                json.dumps(rebound_marker, ensure_ascii=False, indent=2),
            )
        except OSError as exc:
            source_can_be_archived = False
            logger.warning("rebind curriculum replacement marker failed: {}", exc)

    if source_can_be_archived:
        _archive_mismatched_curriculum_cache(
            source_id,
            str(expected_project_path),
        )
    logger.warning(
        "rebound curriculum cache from project id {} to {} for {}",
        source_id,
        project_id,
        expected_project_path,
    )
    return True


def _safe_source_relative_path(project_root: Path, value: str) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw or Path(raw).is_absolute():
        return ""
    candidate = project_root / raw
    try:
        resolved_root = project_root.resolve()
        resolved = candidate.resolve(strict=False)
        resolved.relative_to(resolved_root)
    except (OSError, RuntimeError, ValueError):
        return ""
    if candidate.is_symlink():
        return ""
    return Path(raw).as_posix()


def _payload_source_paths(data: dict) -> set[str]:
    project_root = Path(str(data.get("project_path") or ""))
    paths: set[str] = set()
    for lesson in data.get("skeleton", []):
        if not isinstance(lesson, dict):
            continue
        for ref in lesson.get("user_code_refs", []):
            if not isinstance(ref, dict):
                continue
            relative = _safe_source_relative_path(
                project_root,
                str(ref.get("file") or ""),
            )
            if relative:
                paths.add(relative)
    for detail in data.get("details", {}).values():
        if not isinstance(detail, dict):
            continue
        for ref in detail.get("user_code_refs", []):
            if not isinstance(ref, dict):
                continue
            relative = _safe_source_relative_path(
                project_root,
                str(ref.get("file") or ""),
            )
            if relative:
                paths.add(relative)
    entry = first_entry_file(project_root) if project_root.is_dir() else None
    if entry is not None:
        try:
            paths.add(entry.relative_to(project_root).as_posix())
        except ValueError:
            pass
    return paths


def _curriculum_source_paths(curriculum: Curriculum) -> set[str]:
    return _payload_source_paths(
        {
            "project_path": curriculum.project_path,
            "skeleton": [asdict(spec) for spec in curriculum.skeleton],
            "details": {
                lesson_id: asdict(detail)
                for lesson_id, detail in curriculum.details.items()
            },
        }
    )


def _source_file_revision(project_root: Path, relative: str) -> dict[str, int | str]:
    candidate = project_root / relative
    safe_relative = _safe_source_relative_path(project_root, relative)
    if not safe_relative or not candidate.is_file():
        return {"missing": 1}
    try:
        stat = candidate.stat()
        digest = hashlib.sha256()
        with candidate.open("rb") as source:
            for chunk in iter(lambda: source.read(256 * 1024), b""):
                digest.update(chunk)
        return {
            "size": int(stat.st_size),
            "mtime_ns": int(stat.st_mtime_ns),
            "sha256": digest.hexdigest(),
        }
    except OSError:
        return {"missing": 1}


def _ensure_curriculum_source_revision(curriculum: Curriculum) -> None:
    project_root = Path(curriculum.project_path)
    previous = dict(curriculum.source_revision or {})
    curriculum.source_revision = {
        relative: (
            dict(previous[relative])
            if isinstance(previous.get(relative), dict)
            else _source_file_revision(project_root, relative)
        )
        for relative in sorted(_curriculum_source_paths(curriculum))
    }


def _source_revision_changes_for(
    project_root: Path,
    revision: object,
    current_paths: set[str],
) -> list[str]:
    if not isinstance(revision, dict) or not revision:
        return []
    changed: list[str] = []
    for relative in sorted(set(revision).union(current_paths)):
        baseline = revision.get(relative)
        if not isinstance(baseline, dict):
            changed.append(relative)
            continue
        current = _source_file_revision(project_root, relative)
        if current.get("missing"):
            if not baseline.get("missing"):
                changed.append(relative)
            continue
        if baseline.get("missing"):
            changed.append(relative)
            continue
        if (
            int(current.get("size") or -1) == int(baseline.get("size") or -2)
            and int(current.get("mtime_ns") or -1)
            == int(baseline.get("mtime_ns") or -2)
        ):
            continue
        if str(current.get("sha256") or "") != str(baseline.get("sha256") or ""):
            changed.append(relative)
    return changed


def _source_revision_changes(data: dict) -> list[str]:
    return _source_revision_changes_for(
        Path(str(data.get("project_path") or "")),
        data.get("source_revision"),
        _payload_source_paths(data),
    )


def invalidate_curriculum_if_source_changed(curriculum: Curriculum) -> list[str]:
    """Retire an in-memory route when its referenced project evidence changed."""
    changed = _source_revision_changes_for(
        Path(curriculum.project_path),
        curriculum.source_revision,
        _curriculum_source_paths(curriculum),
    )
    if changed:
        _archive_source_changed_curriculum_cache(
            curriculum.project_id,
            changed,
            route_lessons=[asdict(spec) for spec in curriculum.skeleton],
            recovery_activity=curriculum_recovery_activity(
                curriculum,
                invalidate_runtime=True,
            ),
        )
    return changed


def _archive_source_changed_curriculum_cache(
    project_id: int,
    changed_files: list[str],
    *,
    route_lessons: list[dict] | None = None,
    recovery_activity: dict[str, list[dict]] | None = None,
    refresh_reason: str = "source_changed",
) -> None:
    if route_lessons is None:
        for candidate in (cache_path(project_id), cache_backup_path(project_id)):
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8"))
                rows = payload.get("skeleton") if isinstance(payload, dict) else None
                if isinstance(rows, list):
                    route_lessons = [dict(row) for row in rows if isinstance(row, dict)]
                    if recovery_activity is None:
                        recovery_activity = _recovery_activity_from_payload(
                            payload,
                            invalidate_runtime=refresh_reason == "source_changed",
                        )
                    break
            except (OSError, json.JSONDecodeError, TypeError):
                continue
    archive_dir = ensure_private_directory(_appdata() / "outdated")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for source in (cache_path(project_id), cache_backup_path(project_id)):
        if not source.exists():
            continue
        target = archive_dir / f"{source.name}.{stamp}-source-changed"
        try:
            os.replace(source, target)
        except OSError as exc:
            logger.warning("archive source-changed curriculum cache failed: {}", exc)
    _atomic_write_text(
        cache_source_change_path(project_id),
        json.dumps(
            {
                "project_id": int(project_id),
                "detected_at": datetime.now().astimezone().isoformat(),
                "refresh_reason": refresh_reason,
                "changed_files": changed_files,
                "route_lessons": route_lessons or [],
                "recovery_activity": recovery_activity or {},
            },
            ensure_ascii=False,
            indent=2,
        ),
    )


def read_curriculum_source_change(project_id: int) -> dict | None:
    marker = cache_source_change_path(project_id)
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def begin_curriculum_route_replacement(
    curriculum: Curriculum,
    *,
    refresh_reason: str = "manual_regeneration",
) -> bool:
    """Persist the old route before a replacement can overwrite its cache."""
    return begin_curriculum_route_replacement_snapshot(
        curriculum.project_id,
        [asdict(spec) for spec in curriculum.skeleton],
        curriculum_recovery_activity(
            curriculum,
            invalidate_runtime=False,
        ),
        refresh_reason=refresh_reason,
    )


def begin_curriculum_route_replacement_snapshot(
    project_id: int,
    route_lessons: list[dict],
    recovery_activity: dict[str, list[dict]],
    *,
    refresh_reason: str,
) -> bool:
    try:
        _atomic_write_text(
            cache_source_change_path(project_id),
            json.dumps(
                {
                    "project_id": int(project_id),
                    "detected_at": datetime.now().astimezone().isoformat(),
                    "refresh_reason": str(refresh_reason or "manual_regeneration"),
                    "changed_files": [],
                    "route_lessons": route_lessons,
                    "recovery_activity": recovery_activity,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        return True
    except OSError as exc:
        logger.warning("begin curriculum route replacement failed: {}", exc)
        return False


def _curriculum_route_identity(curriculum: Curriculum) -> dict:
    return {
        "project_id": int(curriculum.project_id),
        "project_path": _project_path_identity(curriculum.project_path),
        "generated_at": str(curriculum.generated_at or ""),
        "lesson_ids": [str(spec.id or "") for spec in curriculum.skeleton],
    }


def stage_curriculum_route_replacement(curriculum: Curriculum) -> bool:
    """Record the exact replacement before its cache is committed."""
    marker = read_curriculum_source_change(curriculum.project_id)
    if marker is None:
        return False
    marker["replacement_route"] = _curriculum_route_identity(curriculum)
    marker["replacement_staged_at"] = datetime.now().astimezone().isoformat()
    try:
        _atomic_write_text(
            cache_source_change_path(curriculum.project_id),
            json.dumps(marker, ensure_ascii=False, indent=2),
        )
        return True
    except OSError as exc:
        logger.warning("stage curriculum route replacement failed: {}", exc)
        return False


def curriculum_route_replacement_matches(
    curriculum: Curriculum,
) -> bool:
    marker = read_curriculum_source_change(curriculum.project_id)
    if marker is None:
        return False
    replacement = marker.get("replacement_route")
    return (
        isinstance(replacement, dict)
        and replacement == _curriculum_route_identity(curriculum)
    )


def clear_curriculum_source_change(project_id: int) -> None:
    marker = cache_source_change_path(project_id)
    try:
        marker.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("clear curriculum source-change marker failed: {}", exc)


def consume_curriculum_source_change(project_id: int) -> dict | None:
    data = read_curriculum_source_change(project_id)
    clear_curriculum_source_change(project_id)
    return data


def curriculum_source_change_pending(project_id: int) -> bool:
    return cache_source_change_path(project_id).is_file()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw_temporary = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    temporary = Path(raw_temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _read_curriculum_payload(
    project_id: int,
    *,
    expected_project_path: str | Path | None = None,
) -> tuple[dict, Path] | None:
    if cache_discard_path(project_id).exists():
        return None
    primary = cache_path(project_id)
    candidates = [primary, cache_backup_path(project_id)]
    existing: list[tuple[int, Path]] = []
    for candidate in candidates:
        try:
            existing.append((candidate.stat().st_mtime_ns, candidate))
        except OSError:
            continue
    mismatched: tuple[dict, Path] | None = None
    for _, candidate in sorted(existing, key=lambda item: item[0], reverse=True):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise TypeError("curriculum cache root must be an object")
            if (
                expected_project_path is not None
                and not _curriculum_matches_project_path(
                    data,
                    expected_project_path,
                )
            ):
                if mismatched is None:
                    mismatched = (data, candidate)
                continue
            if candidate != primary:
                logger.warning(
                    "recover curriculum {} from backup {}",
                    project_id,
                    candidate.name,
                )
            return data, candidate
        except (OSError, json.JSONDecodeError, TypeError) as exc:
            logger.warning(
                "ignore unreadable curriculum cache {}: {}",
                candidate.name,
                exc,
            )
    return mismatched


def peek_curriculum_skeleton(
    project_id: int,
    *,
    expected_project_path: str | Path | None = None,
) -> list[LessonSpec]:
    """Read the current route for project-list progress without repairing its cache."""
    lessons, _source_changes = inspect_curriculum_route(
        project_id,
        expected_project_path=expected_project_path,
    )
    return lessons


def inspect_curriculum_route(
    project_id: int,
    *,
    expected_project_path: str | Path | None = None,
) -> tuple[list[LessonSpec], list[str]]:
    """Preview a cached route and explain when its bound source has changed."""
    lessons, source_changes, _refresh_reason, _cached_lesson_count = (
        inspect_curriculum_route_status(
            project_id,
            expected_project_path=expected_project_path,
        )
    )
    return lessons, source_changes


def inspect_curriculum_route_status(
    project_id: int,
    *,
    expected_project_path: str | Path | None = None,
) -> tuple[list[LessonSpec], list[str], str, int]:
    """Preview route state without mistaking an upgradeable course for no course."""
    loaded = _read_curriculum_payload(
        project_id,
        expected_project_path=expected_project_path,
    )
    if loaded is None:
        return [], [], "", 0
    try:
        data, _source = loaded
        if (
            expected_project_path is not None
            and not _curriculum_matches_project_path(data, expected_project_path)
        ):
            return [], [], "", 0
        skeleton_rows = [
            item
            for item in data.get("skeleton", [])
            if isinstance(item, dict) and item.get("id") and item.get("title")
        ]
        cached_lesson_count = len(skeleton_rows)
        source_changes = _source_revision_changes(data)
        if source_changes:
            return [], source_changes, "source_changed", cached_lesson_count
        cached_version = int(data.get("prompt_version", 0))
        if (
            cached_version < CURRICULUM_PROMPT_VERSION
            and not _can_migrate_python_v7(data)
        ):
            return [], [], "prompt_upgrade", cached_lesson_count
        return (
            [
                LessonSpec(
                    id=str(item["id"]),
                    title=str(item["title"]),
                    part=int(item.get("part", 1)),
                    prereqs=list(item.get("prereqs", [])),
                    concept_refs=list(item.get("concept_refs", [])),
                    user_code_refs=[
                        CodeRef(**ref)
                        for ref in item.get("user_code_refs", [])
                        if isinstance(ref, dict)
                    ],
                    estimated_minutes=int(item.get("estimated_minutes", 5)),
                    status=str(item.get("status", "pending")),
                )
                for item in skeleton_rows
            ],
            [],
            "",
            cached_lesson_count,
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        logger.warning("peek curriculum route failed for project {}: {}", project_id, exc)
        return [], [], "", 0


def inspect_cached_lesson_checkpoint(
    project_id: int,
    lesson_id: str,
    *,
    checkpoint_index: int = 1,
    expected_project_path: str | Path | None = None,
) -> tuple[bool, bool]:
    """Report whether a cached lesson and its pending answer really exist."""
    loaded = _read_curriculum_payload(
        project_id,
        expected_project_path=expected_project_path,
    )
    if loaded is None:
        return False, False
    data, _source = loaded
    if (
        expected_project_path is not None
        and not _curriculum_matches_project_path(data, expected_project_path)
    ):
        return False, False
    details = data.get("details")
    if not isinstance(details, dict):
        return False, False
    detail = details.get(str(lesson_id or ""))
    if not isinstance(detail, dict):
        return False, False
    exercises = detail.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        legacy = detail.get("exercise")
        exercises = [legacy] if isinstance(legacy, dict) else []
    index = max(0, int(checkpoint_index or 1) - 1)
    exercise = exercises[index] if 0 <= index < len(exercises) else None
    answer_saved = bool(
        isinstance(exercise, dict)
        and str(exercise.get("user_answer") or "").strip()
    )
    return True, answer_saved


def _cached_language(data: dict) -> str:
    explicit = str(data.get("language") or "").strip()
    if explicit:
        return profile_for_language(explicit).name
    evidence = [
        {"file": str(ref.get("file") or "")}
        for lesson in data.get("skeleton", [])
        if isinstance(lesson, dict)
        for ref in lesson.get("user_code_refs", [])
        if isinstance(ref, dict) and ref.get("file")
    ]
    return detect_project_language(data.get("project_path") or "", evidence).name


def _can_migrate_python_v7(data: dict) -> bool:
    """Keep bounded Python v7 routes; oversized legacy courses must be rebuilt."""
    lessons = [
        item
        for item in data.get("skeleton", [])
        if isinstance(item, dict) and item.get("id") and item.get("title")
    ]
    return (
        int(data.get("prompt_version", 0)) == 7
        and _cached_language(data) == "Python"
        and 0 < len(lessons) <= _LEGACY_ROUTE_MIGRATION_MAX_LESSONS
    )


_ABSTRACT_EVIDENCE_CONCEPTS = frozenset({
    "assignment",
    "boolean",
    "call",
    "comparison",
    "condition",
    "control_flow",
    "data",
    "entry_point",
    "error",
    "execution",
    "float",
    "flow",
    "function",
    "function_call",
    "application",
    "chain",
    "instruction",
    "int",
    "number",
    "object",
    "output",
    "program",
    "return_value",
    "state",
    "start",
    "string",
    "type",
    "value",
    "variable",
})
_SHORT_LITERAL_CODE_TERMS = frozenset({"if"})


def _lesson_literal_code_terms(spec: LessonSpec) -> list[str]:
    """Return concrete syntax anchors that must be visible in project evidence."""
    terms: list[str] = []
    for concept in spec.concept_refs or []:
        for term in re.findall(
            r"[A-Za-z_][A-Za-z0-9_.]*",
            str(concept or "").casefold(),
        ):
            if term in _ABSTRACT_EVIDENCE_CONCEPTS:
                continue
            if len(term) < 3 and term not in _SHORT_LITERAL_CODE_TERMS:
                continue
            if term not in terms:
                terms.append(term)
    return terms


def _code_ref_supports_lesson(
    project_path: str | Path,
    ref: CodeRef,
    spec: LessonSpec,
) -> bool:
    """Reject a real line when it does not support the lesson's concrete syntax."""
    terms = _lesson_literal_code_terms(spec)
    if not terms:
        return True
    snippet = _read_code_snippet(
        str(project_path),
        str(ref.file or ""),
        list(ref.lines or []),
        context_each_side=2,
    ).casefold()
    if not snippet:
        return False
    return any(
        re.search(
            rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])",
            snippet,
        )
        for term in terms
    )


def _replace_project_lesson_section(content: str, section: str) -> str:
    existing = re.search(
        r"(?ms)^## 4\..*?(?=^## \d+\.|\Z)",
        content,
    )
    if existing:
        return (
            content[:existing.start()]
            + section
            + content[existing.end():]
        ).strip()
    next_heading = re.search(r"(?m)^## 5\.", content)
    if next_heading:
        return (
            content[:next_heading.start()]
            + section
            + content[next_heading.start():]
        ).strip()
    return (content + "\n\n" + section.rstrip()).strip()


def _project_search_method_section(spec: LessonSpec) -> str:
    concepts = "、".join(
        str(concept).strip()
        for concept in spec.concept_refs
        if str(concept).strip()
    ) or "本关规则"
    terms = _lesson_literal_code_terms(spec)
    if terms:
        formatted = "、".join(f"`{term}`" for term in terms[:3])
        search_step = (
            f"在 IDE 里全局搜索 {formatted}。只有搜索结果里的真实代码，"
            "才能用来判断它在这个项目中做了什么。"
        )
    else:
        search_step = (
            "先在项目中寻找与本关规则对应的真实语句，再沿相邻代码确认输入、"
            "动作和结果。"
        )
    return (
        "## 4. 把这条判断带回你的项目\n"
        f"这是一节前置基础课。当前项目索引没有提供能直接支持「{concepts}」"
        "的代码片段，因此 debrief 不会拿无关文件或行号充当项目证据。\n\n"
        f"{search_step}\n\n"
        "如果没有搜索结果，也只说明当前项目没有提供这条直接证据，"
        "不影响先用本关练习掌握基础规则。\n\n"
    )


def _evidence_code_fence(file_rel: str, fallback: str) -> str:
    """Choose syntax highlighting for the evidence file, not the project."""
    suffix = Path(str(file_rel or "")).suffix.casefold()
    return _EVIDENCE_CODE_FENCES.get(suffix, fallback)


def _verified_project_evidence_section(
    spec: LessonSpec,
    project_path: str,
    language: str,
) -> str:
    """Render project evidence from local files instead of model prose."""
    evidence_blocks = []
    profile = profile_for_language(language)
    capstone_lesson = (
        spec.part >= 4
        and any(marker in spec.title for marker in ("真实代码", "综合复盘"))
    )
    evidence_limit = 3 if capstone_lesson else 2
    for ref in (spec.user_code_refs or [])[:evidence_limit]:
        file_rel = str(ref.file or "").strip()
        lines = []
        for raw_line in ref.lines or []:
            try:
                line = int(raw_line)
            except (TypeError, ValueError):
                continue
            if line > 0:
                lines.append(line)
        if not file_rel or not lines:
            continue
        snippet = _read_code_snippet(
            project_path,
            file_rel,
            lines,
            context_each_side=3,
        )
        if not snippet:
            continue
        locations = "、".join(str(line) for line in lines[:4])
        reason = str(ref.why_relevant or "本关扫描到的真实项目证据").strip()
        code_fence = _evidence_code_fence(file_rel, profile.code_fence)
        evidence_blocks.append(
            f"### `{file_rel}` · 第 {locations} 行\n"
            f"项目索引把这里标记为：{reason}。\n\n"
            f"```{code_fence}\n{snippet}\n```"
        )
    if not evidence_blocks:
        return ""
    concepts = "、".join(
        str(concept).strip()
        for concept in spec.concept_refs
        if str(concept).strip()
    ) or "本关规则"
    if capstone_lesson:
        introduction = (
            "下面是 debrief 从本地项目直接读取的复盘检查点。按顺序先确认"
            "程序从哪里进入，再看状态或数据怎样交给下一个模块；每一步都只"
            "使用片段实际出现的内容。\n\n"
        )
    else:
        introduction = (
            f"下面是 debrief 从本地项目直接读取的证据。本关用「{concepts}」"
            "的判断方法来读它，但只把片段实际出现的内容当成项目事实。\n\n"
        )
    return (
        "## 4. 沿真实代码完成综合复盘\n"
        if capstone_lesson
        else "## 4. 把这条判断带回你的项目\n"
    ) + (
        introduction
        + "\n\n".join(evidence_blocks)
        + "\n\n片段没有出现的函数、调用或运行结果，不视为已经证实。"
        "需要继续确认时，沿片段中的函数名打开定义，或在项目中找到对应关键字的真实代码后再下结论。\n\n"
    )


def _ground_cached_lesson_detail(
    detail: LessonDetail,
    spec: LessonSpec,
    *,
    project_path: str = "",
    language: str = "Python",
) -> bool:
    """Repair an old started lesson with scanner-verified project evidence."""
    changed = _repair_metadata_exercise_runtime(detail)
    refs = (
        _verified_lesson_code_refs(
            Path(project_path),
            list(spec.user_code_refs or []),
        )
        if project_path
        else list(spec.user_code_refs or [])
    )

    changed = (
        changed
        or spec.user_code_refs != refs
        or detail.user_code_refs != refs
    )
    if spec.user_code_refs != refs:
        spec.user_code_refs = refs
    if changed:
        detail.user_code_refs = refs

    content = str(detail.content_md or "").strip()
    if not refs:
        if project_path and spec.part == 1:
            grounded_content = _replace_project_lesson_section(
                content,
                _project_search_method_section(spec),
            )
            if grounded_content != content:
                detail.content_md = grounded_content
                changed = True
        return changed

    verified_section = (
        _verified_project_evidence_section(
            spec,
            project_path,
            language,
        )
        if project_path
        else ""
    )
    if verified_section:
        grounded_content = _replace_project_lesson_section(
            content,
            verified_section,
        )
        if grounded_content != content:
            detail.content_md = grounded_content
            changed = True
        return changed

    cited = any(
        ref.file in content and any(str(line) in content for line in ref.lines)
        for ref in refs
    )
    if cited:
        return changed

    evidence_rows = []
    for ref in refs[:3]:
        locations = "、".join(str(line) for line in ref.lines[:4])
        reason = ref.why_relevant or "本关扫描到的真实项目证据"
        evidence_rows.append(f"- `{ref.file}` 第 {locations} 行：{reason}")
    section = (
        "## 4. 把这条判断带回你的项目\n"
        "这关不只停留在通用例子。回到你的项目，先打开以下证据：\n\n"
        + "\n".join(evidence_rows)
        + "\n\n先用本课的判断方法预测这一行会让程序做什么，再查看它前后相邻的代码，"
        "确认输入从哪里来、结果接着去了哪里。\n\n"
    )
    existing_section = re.search(
        r"(?ms)^## 4\..*?(?=^## \d+\.|\Z)",
        content,
    )
    if existing_section:
        content = (
            content[:existing_section.start()]
            + section
            + content[existing_section.end():]
        )
    else:
        next_heading = re.search(r"(?m)^## 5\.", content)
        if next_heading:
            content = content[:next_heading.start()] + section + content[next_heading.start():]
        else:
            content = content + "\n\n" + section.rstrip()
    detail.content_md = content.strip()
    return True


def _repair_metadata_exercise_runtime(detail: LessonDetail) -> bool:
    """Keep configuration checks as evidence reading, never executable code."""
    changed = False
    exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
    for exercise in exercises:
        if (
            str(exercise.language or "Python").strip().casefold() == "python"
            and exercise_syntax_issue(exercise.code, "Python")
            == "这是一段 TOML 配置，不是可执行 Python"
        ):
            exercise.language = "TOML"
            changed = True
        if str(exercise.language or "").strip().casefold() != "toml":
            continue
        if any(
            (
                exercise.runtime_status,
                exercise.runtime_stdout,
                exercise.runtime_error,
                exercise.runtime_exit_code is not None,
                exercise.runtime_elapsed_ms,
                exercise.runtime_started_at,
            )
        ):
            exercise.runtime_status = ""
            exercise.runtime_stdout = ""
            exercise.runtime_error = ""
            exercise.runtime_exit_code = None
            exercise.runtime_elapsed_ms = 0
            exercise.runtime_started_at = ""
            changed = True
    if detail.exercises:
        detail.exercise = detail.exercises[0]
    return changed


def _ground_generated_lesson_detail(
    detail: LessonDetail,
    spec: LessonSpec,
    *,
    project_path: str = "",
    language: str = "Python",
) -> bool:
    """Replace model-proposed evidence with scanner-verified project references."""
    detail.user_code_refs = []
    changed = _ground_cached_lesson_detail(
        detail,
        spec,
        project_path=project_path,
        language=language,
    )
    return _repair_bound_python_source_paths(detail, spec) or changed


def _repair_bound_python_source_paths(
    detail: LessonDetail,
    spec: LessonSpec,
) -> bool:
    """Replace positive guessed src-layout paths with scanner-bound paths."""
    content = str(detail.content_md or "")
    repaired = content
    for ref in spec.user_code_refs:
        bound = str(ref.file or "").replace("\\", "/").lstrip("./")
        if not bound.startswith("src/") or not bound.casefold().endswith((".py", ".pyi")):
            continue
        guessed = bound.removeprefix("src/")
        pattern = re.compile(rf"`{re.escape(guessed)}`")

        def replace(match: re.Match[str]) -> str:
            line_start = repaired.rfind("\n", 0, match.start()) + 1
            line_end = repaired.find("\n", match.end())
            if line_end < 0:
                line_end = len(repaired)
            nearby = repaired[line_start:line_end]
            if any(
                marker in nearby
                for marker in (
                    "是错的",
                    "是错误",
                    "错误写法",
                    "不要写",
                    "不能写",
                    "而不是",
                )
            ):
                return match.group(0)
            return f"`{bound}`"

        repaired = pattern.sub(replace, repaired)
    if repaired == content:
        return False
    detail.content_md = repaired
    return True


def _repair_obvious_prose_repetitions(detail: LessonDetail) -> bool:
    """Repair only unambiguous legacy generation artifacts in cached prose."""
    content = str(detail.content_md or "")
    repaired = content
    replacements = (
        ("执行后，执行后，", "执行后，"),
        ("执行后，执行后", "执行后"),
        ("你可以这样判断：你可以这样判断：", "你可以这样判断："),
        ("先先", "先"),
        ("再再", "再"),
        ("然后然后", "然后"),
        ("所以所以", "所以"),
    )
    for duplicate, replacement in replacements:
        repaired = repaired.replace(duplicate, replacement)
    if repaired == content:
        return False
    detail.content_md = repaired
    return True


def _repair_known_python_teaching_errors(detail: LessonDetail) -> bool:
    """Correct narrow, deterministic misconceptions in preserved model prose."""
    content = str(detail.content_md or "")
    replacements = (
        (
            "写错会导致条件永远为真或报错。",
            "在 Python 的 if 条件里这样写通常会直接触发 SyntaxError。",
        ),
        (
            "第一个元素通常是空字符串，代表当前目录。",
            "第一个元素取决于启动方式：运行脚本时通常是脚本所在目录；"
            "交互式运行或 `python -c` 时常是空字符串，表示当前工作目录。",
        ),
        (
            "> 运行结果：输出当前脚本所在目录的路径，例如 `/home/user/my_project`",
            "> 运行结果：取决于启动方式；直接运行脚本时通常是脚本目录，"
            "交互式运行或 `python -c` 时常是空字符串",
        ),
        (
            "`sys.path` 是一个列表，第一个元素是脚本所在目录，所以输出该路径。",
            "`sys.path` 是模块搜索路径列表，首项取决于启动方式，"
            "所以不能脱离实际启动命令承诺一个固定目录。",
        ),
        (
            "看到 `import xxx`，就知道 Python 会去标准库或当前目录找 `xxx.py`，"
            "把里面的代码执行一遍，然后名字 `xxx` 就能用了。",
            "看到 `import xxx`，先判断模块是否已加载：首次导入会查找并执行模块顶层代码，"
            "之后通常复用 `sys.modules` 缓存，再把名字 `xxx` 绑定到当前作用域。",
        ),
        (
            "把 `import` 写在函数里面：虽然语法允许，"
            "但每次调用函数都会重新导入，拖慢速度，而且不符合习惯。",
            "把 `import` 写在函数里面：每次调用都会执行导入语句和缓存查找，"
            "但已加载模块通常直接从 `sys.modules` 复用，模块顶层代码不会反复执行；"
            "是否放在函数内要看延迟加载、可选依赖等实际目的。",
        ),
        (
            "循环导入：A 导入 B，B 又导入 A，会导致程序卡住或报错。",
            "循环导入：A 导入 B，B 又导入 A 时，某个模块可能仍处于部分初始化状态，"
            "常见结果是导入错误或属性尚不存在，不能把它笼统说成一定会卡住。",
        ),
        (
            "比如看到 `\"PySide6>=6.6\"`，你知道它告诉 Python："
            "“运行这个项目前，必须装好 PySide6，版本至少 6.6。”",
            "比如看到 `\"PySide6>=6.6\"`，你知道它声明："
            "“这个项目需要 PySide6，允许安装 6.6 或更高版本。”",
        ),
        (
            "Python 在运行你的项目前，会先读这份清单，自动去“零件仓库”"
            "（PyPI，Python 包索引）把列出的包下载安装好。",
            "安装或环境管理工具在你运行 `pip install .`、`uv sync` 等命令时，"
            "会读取这份清单，再从“零件仓库”（PyPI，Python 包索引）"
            "解析并安装需要的包。直接运行 `python main.py` 不会自动安装缺失依赖。",
        ),
        (
            "- 零件列表 → `[dependencies]` 下面的条目",
            "- 零件列表 → `[project]` 表里的 `dependencies = [...]` 字段",
        ),
        (
            "- 仓库管理员按单备货 → `pip install` 读取 `pyproject.toml` 并安装依赖",
            "- 仓库管理员按单备货 → `pip install .` 或 `uv sync` "
            "读取依赖声明并准备环境",
        ),
        (
            "`[dependencies]` 是一个“表头”，下面每一行都是一个字符串，"
            "写明了需要的包名和版本要求。",
            "`[project]` 是项目信息表；`dependencies = [...]` 是其中的依赖字段，"
            "列表里的每个字符串写明包名和可选版本要求。",
        ),
        (
            "`>=6.6.*` 这种通配符在 TOML 里不标准，可能报错。",
            "`>=6.6.*` 不符合 Python 依赖版本说明符的规则；"
            "这里应写成 `>=6.6` 或其他合法约束。",
        ),
        (
            "列表里的每一项都必须用双引号括起来，"
            "写成 `PySide6>=6.6` 会语法错误。",
            "列表里的每一项必须是 TOML 字符串；这个项目统一使用双引号。"
            "完全不加引号会触发 TOML 语法错误。",
        ),
        (
            "- 缺依赖程序无法启动",
            "- 缺依赖会在导入时暴露",
        ),
        (
            "`[project.entry-points]` 不是标准写法",
            "`[project.entry-points]` 是标准元数据，但它用于自定义入口点分组；"
            "这里要声明 GUI 命令，应选择 `[project.gui-scripts]`",
        ),
        (
            "右边 `\"debrief.__main__:main\"` 必须对应真实存在的文件和函数，"
            "否则运行时会报 `ModuleNotFoundError`。",
            "右边的模块必须能被导入、函数也必须存在：模块不存在通常会触发 "
            "`ModuleNotFoundError`，入口属性不存在则通常会触发 `AttributeError`。",
        ),
        (
            "最后 `print(my_cup)` 打印出这个对象的内存地址。",
            "最后 `print(my_cup)` 显示对象的默认表示；它通常包含类型和身份标识，"
            "但不应把这段文本当成可依赖的真实内存地址。",
        ),
        (
            "注意方法定义时第一个参数必须是 `self`，"
            "它代表“调用这个方法的那个具体对象”。",
            "按 Python 的强约定，实例方法通常把第一个参数命名为 `self`；"
            "这个参数接收“调用方法的那个具体对象”，但 `self` 本身不是保留字。",
        ),
        (
            "类里面的函数叫方法，第一个参数固定写 `self`，"
            "它会在调用时自动接收对象本身。",
            "类里面的函数叫方法；实例方法的第一个参数接收调用它的对象，"
            "社区通常按约定把这个参数命名为 `self`。",
        ),
        (
            "方法定义里第一个参数必须写 `self`，虽然调用时不用传，"
            "但定义时漏掉会导致调用出错。",
            "实例方法需要留出第一个参数接收调用对象，通常按约定命名为 `self`；"
            "调用时不用手动传入，完全漏掉这个参数会导致参数数量不匹配。",
        ),
        (
            "方法定义第一个参数是 `self`。",
            "实例方法首个参数接收当前对象，通常命名为 `self`。",
        ),
        (
            "- 定义方法时忘记写 `self` 参数：`def fill():` 会报错，"
            "因为 Python 需要知道这个方法是属于哪个对象的。",
            "- 实例方法必须留出一个参数接收当前对象，通常按约定写成 `self`。"
            "若写成 `def fill():`，通过对象调用时会因为自动传入实例而参数数量不匹配。",
        ),
        (
            "- `方法` 是类里的函数，第一个参数必须是 `self`",
            "- `方法` 是类里的函数；实例方法首个参数接收当前对象，通常命名为 `self`",
        ),
    )
    repaired = content
    for misconception, correction in replacements:
        repaired = repaired.replace(misconception, correction)
    changed = repaired != content
    if changed:
        detail.content_md = repaired

    exercise_replacements = (
        (
            "方法定义时第一个参数必须是什么？它代表调用方法的那个对象。",
            "实例方法通常把接收当前对象的第一个参数按约定写成什么？",
        ),
        (
            "Python 规定实例方法的第一个参数必须明确写出，且习惯上命名为 `self`。",
            "Python 会把实例传给实例方法的第一个参数；社区强约定把它命名为 "
            "`self`，而本题方法体也正通过 `self.name` 访问属性。",
        ),
    )
    exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
    for exercise in exercises:
        for field_name in ("intro", "hint", "explanation"):
            value = str(getattr(exercise, field_name, "") or "")
            repaired_value = value
            for misconception, correction in exercise_replacements:
                repaired_value = repaired_value.replace(misconception, correction)
            if repaired_value != value:
                setattr(exercise, field_name, repaired_value)
                changed = True
    if detail.exercises:
        detail.exercise = detail.exercises[0]
    return changed


def _repair_unanswered_reused_transfer(
    detail: LessonDetail,
    spec: LessonSpec,
    project_path: str,
) -> bool:
    """Replace only an untouched transfer check that repeats the walkthrough."""
    core_indices = [
        index for index, exercise in enumerate(detail.exercises)
        if exercise.repair_for is None and not exercise.review
    ]
    if len(core_indices) < 2:
        return False
    transfer_index = core_indices[-1]
    transfer = detail.exercises[transfer_index]
    if (
        transfer.checkpoint_role != "transfer"
        or str(transfer.draft_answer or "").strip()
        or str(transfer.user_answer or "").strip()
        or str(transfer.grade or "").strip()
    ):
        return False
    walkthrough = _numbered_lesson_section(detail.content_md, 3)
    if not _transfer_reuses_worked_example(transfer, walkthrough):
        return False

    ref = next(
        (
            item for item in (spec.user_code_refs or [])
            if str(item.file or "").strip() and list(item.lines or [])
        ),
        None,
    )
    if ref is None:
        return False
    try:
        line = max(1, int(ref.lines[0]))
    except (TypeError, ValueError):
        return False
    file_rel = str(ref.file or "").strip()
    snippet = _read_code_snippet(
        project_path,
        file_rel,
        [line],
        context_each_side=0,
    )
    if not snippet:
        return False

    reason = str(ref.why_relevant or spec.title or "本关真实代码证据").strip()
    replacement = Exercise(
        type="describe_state",
        intro=(
            f"换到你自己的项目：请看 `{file_rel}` 第 {line} 行。"
            f"不要复述正文例子，请说明它怎样证明「{spec.title}」，以及程序接下来会怎么走。"
        ),
        code=snippet,
        expected_output=(
            f"这段证据说明：{reason}。从第 {line} 行出发，"
            "再沿相邻代码说明下一步执行关系。"
        ),
        hint=(
            f"先定位箭头标出的第 {line} 行，再找它交给下一步的动作；"
            "用“先……再……”组织答案。"
        ),
        explanation=(
            f"先看 `{file_rel}` 第 {line} 行承担的动作，项目扫描把它标记为“{reason}”。"
            "再沿这一行后面的调用或控制关系追踪下一步，所以答案需要同时说清当前作用和后续去向。"
        ),
        checkpoint_role="transfer",
        concept_refs=list(spec.concept_refs),
        language=str(transfer.language or detail.exercises[0].language or "Python"),
    )
    if _transfer_reuses_worked_example(replacement, walkthrough):
        return False
    detail.exercises[transfer_index] = replacement
    return True


def _explicit_cloze_target_identifier(intro: str) -> str:
    match = re.search(
        r"(?:想让|要让|使)\s*`?([A-Za-z_][A-Za-z0-9_]*)`?"
        r"[^。！？\n]{0,40}?(?:装着|保存|等于|变成)",
        str(intro or ""),
    )
    return match.group(1) if match else ""


def _repair_unanswered_variable_cloze(
    detail: LessonDetail,
    spec: LessonSpec,
) -> bool:
    """Replace a contradictory untouched variable cloze without losing progress."""
    lesson_concepts = {
        _concept_binding_key(concept)
        for concept in spec.concept_refs
        if _concept_binding_key(concept)
    }
    if not lesson_concepts.intersection({"variable", "assignment", "变量", "赋值"}):
        return False

    changed = False
    for exercise in detail.exercises:
        if (
            str(exercise.type or "").strip().lower() != "cloze"
            or _exercise_payload_has_learning_activity(asdict(exercise))
        ):
            continue
        target = _explicit_cloze_target_identifier(exercise.intro)
        expected = str(exercise.expected_output or "").strip()
        invalid_blank_count = str(exercise.code or "").count("___") != 1
        target_mismatch = (
            bool(target)
            and expected.isidentifier()
            and expected != target
        )
        if not (invalid_blank_count or target_mismatch):
            continue
        number_match = re.search(
            r"(?:数字|等于|保存|装着)\s*`?(-?\d+(?:\.\d+)?)`?",
            str(exercise.intro or ""),
        )
        if not target or number_match is None:
            continue
        value = number_match.group(1)
        exercise.intro = (
            f"我们想创建变量 `{target}`，让它保存数字 {value}。"
            "横线处该填什么变量名？"
        )
        exercise.code = f"___ = {value}\nprint({target})"
        exercise.expected_output = target
        exercise.hint = (
            "等号左边要写变量名；再看 print() 使用的是哪个名字。"
        )
        exercise.explanation = (
            f"先看右边的数字 {value}，再看最后一行读取的是变量 `{target}`，"
            f"所以等号左边应填写 `{target}`。这样赋值后，print() 会输出 {value}。"
        )
        changed = True
    if changed and detail.exercises:
        detail.exercise = detail.exercises[0]
    return changed


def load_curriculum(
    project_id: int,
    *,
    expected_project_path: str | Path | None = None,
) -> Curriculum | None:
    p = cache_path(project_id)
    loaded = _read_curriculum_payload(
        project_id,
        expected_project_path=expected_project_path,
    )
    if (
        loaded is not None
        and expected_project_path is not None
        and not _curriculum_matches_project_path(loaded[0], expected_project_path)
    ):
        archived = _archive_mismatched_curriculum_cache(
            project_id,
            str(loaded[0].get("project_path") or ""),
        )
        logger.warning(
            "ignore curriculum {} for another project path; archived {} file(s)",
            project_id,
            len(archived),
        )
        loaded = None
    if (
        loaded is None
        and expected_project_path is not None
        and _recover_rebound_curriculum_cache(
            project_id,
            expected_project_path,
        )
    ):
        loaded = _read_curriculum_payload(
            project_id,
            expected_project_path=expected_project_path,
        )
    if loaded is None:
        return None
    try:
        data, source = loaded
        recovered_from_backup = source != p
        changed_files = _source_revision_changes(data)
        if changed_files:
            _archive_source_changed_curriculum_cache(
                project_id,
                changed_files,
                route_lessons=[
                    dict(row)
                    for row in data.get("skeleton", [])
                    if isinstance(row, dict)
                ],
                recovery_activity=_recovery_activity_from_payload(
                    data,
                    invalidate_runtime=True,
                ),
            )
            logger.info(
                "curriculum source changed for project {}: {}",
                project_id,
                ", ".join(changed_files),
            )
            return None
        # prompt 版本不匹配 → 自动作废, 强制 regenerate
        cached_ver = int(data.get("prompt_version", 0))
        cached_language = _cached_language(data)
        migrating_python_v7 = _can_migrate_python_v7(data)
        if cached_ver < CURRICULUM_PROMPT_VERSION:
            if migrating_python_v7:
                logger.info("preserve Python curriculum cache v7 and add language metadata")
                cached_ver = CURRICULUM_PROMPT_VERSION
                data["prompt_version"] = cached_ver
                data["language"] = "Python"
            else:
                logger.info("curriculum cache v{} < current v{}, auto-regen",
                            cached_ver, CURRICULUM_PROMPT_VERSION)
                _archive_source_changed_curriculum_cache(
                    project_id,
                    [],
                    route_lessons=[
                        dict(row)
                        for row in data.get("skeleton", [])
                        if isinstance(row, dict)
                    ],
                    recovery_activity=_recovery_activity_from_payload(
                        data,
                        invalidate_runtime=False,
                    ),
                    refresh_reason="prompt_upgrade",
                )
                return None
        # 反序列化嵌套结构
        skeleton = [
            LessonSpec(
                id=l["id"],
                title=l["title"],
                part=int(l.get("part", 1)),
                prereqs=l.get("prereqs", []),
                concept_refs=l.get("concept_refs", []),
                user_code_refs=[CodeRef(**r) for r in l.get("user_code_refs", [])],
                estimated_minutes=l.get("estimated_minutes", 5),
                status=l.get("status", "pending"),
            )
            for l in data.get("skeleton", [])
        ]
        cached_detail_ver = int(data.get("detail_prompt_version", 0))
        details_data = data.get("details", {})
        cache_repaired = (
            recovered_from_backup
            or not cache_backup_path(project_id).exists()
            or not isinstance(data.get("source_revision"), dict)
        )
        detail_cache_requires_regeneration = (
            cached_detail_ver < CURRICULUM_DETAIL_PROMPT_VERSION
        )
        migrating_detail_roles = cached_detail_ver == 8 or (
            migrating_python_v7 and cached_detail_ver == 7
        )
        if migrating_detail_roles:
            cached_detail_ver = CURRICULUM_DETAIL_PROMPT_VERSION
            data["detail_prompt_version"] = cached_detail_ver
        elif cached_detail_ver < CURRICULUM_DETAIL_PROMPT_VERSION:
            logger.info(
                "curriculum detail cache v{} < current v{}, preserve learning activity and repair lessons",
                cached_detail_ver,
                CURRICULUM_DETAIL_PROMPT_VERSION,
            )
            data["prefetch_suppressed"] = []
            cache_repaired = True
        details = {}
        for lid, d in details_data.items():
            ex_data = d.get("exercise")
            ex = _exercise_from_cache(ex_data, cached_language) if ex_data else None
            exercises = [
                _exercise_from_cache(e, cached_language)
                for e in d.get("exercises", [])
                if isinstance(e, dict)
            ]
            if exercises:
                if _normalize_checkpoint_roles(exercises):
                    cache_repaired = True
            elif ex is not None:
                if _normalize_checkpoint_roles([ex]):
                    cache_repaired = True
            details[lid] = LessonDetail(
                content_md=d.get("content_md", ""),
                user_code_refs=[CodeRef(**r) for r in d.get("user_code_refs", [])],
                exercise=ex,
                exercises=exercises,
            )
        recovery_activity = (
            {
                str(lesson_id): [
                    dict(entry)
                    for entry in entries
                    if isinstance(entry, dict)
                ]
                for lesson_id, entries in data["recovery_activity"].items()
                if isinstance(entries, list)
            }
            if isinstance(data.get("recovery_activity"), dict)
            else {}
        )
        specs_by_id = {spec.id: spec for spec in skeleton}
        output_taught_by_lesson: dict[str, bool | None] = {}
        taught_concepts: list[str] = []
        output_markers = profile_for_language(cached_language).output_markers
        for spec in skeleton:
            taught_concepts.extend(spec.concept_refs)
            output_taught_by_lesson[spec.id] = (
                _concepts_include_output(taught_concepts, output_markers)
                if cached_language == "Python"
                else None
            )
        for lesson_id, detail in list(details.items()):
            spec = specs_by_id.get(lesson_id)
            if spec is None:
                continue
            if _repair_obvious_prose_repetitions(detail):
                cache_repaired = True
            if _repair_known_python_teaching_errors(detail):
                cache_repaired = True
            if _backfill_cached_exercise_concept_refs(detail, spec):
                cache_repaired = True
            if _ground_cached_lesson_detail(
                detail,
                spec,
                project_path=str(data.get("project_path") or ""),
                language=cached_language,
            ):
                cache_repaired = True
            if _repair_bound_python_source_paths(detail, spec):
                cache_repaired = True
            if _repair_unanswered_reused_transfer(
                detail,
                spec,
                str(data.get("project_path") or ""),
            ):
                cache_repaired = True
            if _repair_unanswered_variable_cloze(detail, spec):
                cache_repaired = True
            issues = lesson_detail_quality_issues(
                detail,
                spec,
                is_first_lesson=bool(skeleton and skeleton[0].id == lesson_id),
                output_taught=output_taught_by_lesson.get(lesson_id),
            )
            if not issues:
                continue
            if _detail_has_learning_activity(detail):
                if not detail_cache_requires_regeneration:
                    logger.warning(
                        "preserve current lesson {} because it contains learner activity: {}",
                        lesson_id,
                        "; ".join(issues),
                    )
                    continue
                recovered = _recovery_activity_from_payload(
                    {
                        "skeleton": [asdict(spec)],
                        "details": {lesson_id: asdict(detail)},
                    },
                    invalidate_runtime=False,
                ).get(lesson_id, [])
                destination = recovery_activity.setdefault(lesson_id, [])
                known = {
                    json.dumps(
                        entry,
                        ensure_ascii=False,
                        sort_keys=True,
                        default=str,
                    )
                    for entry in destination
                }
                for entry in recovered:
                    fingerprint = json.dumps(
                        entry,
                        ensure_ascii=False,
                        sort_keys=True,
                        default=str,
                    )
                    if fingerprint not in known:
                        destination.append(entry)
                        known.add(fingerprint)
                logger.warning(
                    "drop stale lesson {} but preserve learner activity for regeneration: {}",
                    lesson_id,
                    "; ".join(issues),
                )
            else:
                logger.info(
                    "drop stale unstarted lesson {} and regenerate on demand: {}",
                    lesson_id,
                    "; ".join(issues),
                )
            details.pop(lesson_id, None)
            cache_repaired = True
        valid_lesson_ids = {spec.id for spec in skeleton}
        prefetch_suppressed = [
            str(lesson_id)
            for lesson_id in data.get("prefetch_suppressed", [])
            if str(lesson_id) in valid_lesson_ids and str(lesson_id) not in details
        ]
        curriculum = Curriculum(
            project_id=data["project_id"],
            project_path=data["project_path"],
            generated_at=data["generated_at"],
            language=cached_language,
            prompt_version=cached_ver,
            detail_prompt_version=CURRICULUM_DETAIL_PROMPT_VERSION,
            outline_source=str(data.get("outline_source") or "model"),
            skeleton=skeleton,
            details=details,
            prefetch_suppressed=prefetch_suppressed,
            source_revision={
                str(relative): dict(revision)
                for relative, revision in (data.get("source_revision") or {}).items()
                if isinstance(revision, dict)
            },
            recovery_activity=recovery_activity,
        )
        for lesson_id, detail in curriculum.details.items():
            if apply_curriculum_recovery_activity(
                curriculum,
                lesson_id,
                detail,
            ):
                clear_curriculum_recovery_activity(curriculum, lesson_id)
                cache_repaired = True
        if migrating_detail_roles or cache_repaired:
            save_curriculum(curriculum)
        return curriculum
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
        logger.warning("load_curriculum failed: {}", e)
        return None


def save_curriculum(c: Curriculum) -> bool:
    """Persist the course to at least one recoverable cache copy."""
    _ensure_curriculum_source_revision(c)
    data = {
        "project_id": c.project_id,
        "project_path": c.project_path,
        "generated_at": c.generated_at,
        "language": c.language,
        "prompt_version": c.prompt_version,
        "detail_prompt_version": c.detail_prompt_version,
        "outline_source": c.outline_source,
        "skeleton": [asdict(s) for s in c.skeleton],
        "details": {lid: asdict(d) for lid, d in c.details.items()},
        "prefetch_suppressed": sorted(set(c.prefetch_suppressed)),
        "source_revision": c.source_revision,
        "recovery_activity": c.recovery_activity,
    }
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    backup = cache_backup_path(c.project_id)
    primary = cache_path(c.project_id)
    backup_saved = False
    primary_saved = False
    try:
        _atomic_write_text(backup, payload)
        backup_saved = True
    except OSError as e:
        logger.warning("save curriculum backup failed: {}", e)
    try:
        _atomic_write_text(primary, payload)
        primary_saved = True
    except OSError as e:
        logger.warning("save curriculum primary failed: {}", e)
    if not (backup_saved or primary_saved):
        logger.error(
            "save curriculum failed for both primary and backup: project_id={}",
            c.project_id,
        )
        return False
    try:
        cache_discard_path(c.project_id).unlink(missing_ok=True)
    except OSError as e:
        logger.warning("clear curriculum discard marker failed: {}", e)
    return True


# =============== 项目元信息收集 ===============

def _build_file_tree(project_path: Path, max_files: int = 40) -> str:
    """顶层 + 一级子目录 + 入口文件列表, 限制总条目数."""
    lines = []
    try:
        items = sorted(project_path.iterdir(), key=lambda p: (not p.is_dir(), p.name))
        for it in items[:max_files]:
            if it.name.startswith(".") or (
                it.is_dir() and is_ignored_project_directory_name(it.name)
            ):
                continue
            lines.append(f"{'📁' if it.is_dir() else '📄'} {it.name}")
    except OSError:
        pass
    return "\n".join(lines) or "(空目录)"


def _gather_entry_code(project_path: Path, max_chars: int = 4000) -> str:
    """收集主要入口文件的前 50 行内容, 给 LLM 看项目长啥样."""
    candidates = [
        "main.py", "app.py", "__main__.py", "run.py",
        "src/main.py", "src/__main__.py",
        "index.js", "index.ts", "server.js", "server.ts",
        "main.go", "cmd/main.go", "src/main.rs", "main.rs",
        "Main.java", "src/Main.java", "main.swift", "Program.cs",
        "Cargo.toml", "pyproject.toml", "package.json",
    ]
    out = []
    used = 0
    for rel in candidates:
        f = project_path / rel
        if not is_safe_project_file(project_path, f):
            continue
        try:
            with f.open("r", encoding="utf-8", errors="replace") as fh:
                head = "".join(fh.readline() for _ in range(50))
            chunk = f"### {rel} (前 50 行)\n```\n{head}\n```\n"
            if used + len(chunk) > max_chars:
                break
            out.append(chunk)
            used += len(chunk)
        except OSError:
            continue
    return "\n".join(out) or "(没找到典型入口文件)"


def _format_concept_list(concepts: list[dict], max_items: int = 40) -> str:
    """简短的"项目里有这些概念"列表, 让 LLM 知道边界."""
    if not concepts:
        return "(暂无概念扫描结果)"
    seen = set()
    lines = []
    for c in concepts:
        n = (c.get("name") or "").strip()
        if not n or n in seen:
            continue
        seen.add(n)
        kind = c.get("kind", "")
        lines.append(f"- {n} ({kind})")
        if len(lines) >= max_items:
            break
    return "\n".join(lines)


_LOCAL_OUTLINE_KIND_PRIORITY = {
    "variable": 0,
    "function_def": 1,
    "def": 1,
    "call": 2,
    "class_def": 3,
    "async_def": 4,
    "context_mgr": 5,
    "decorator": 6,
    "import": 9,
}

_LOCAL_OUTLINE_TEACHING_STAGES = (
    ("variable",),
    ("function_def", "def"),
    ("call",),
    ("class_def",),
    ("async_def",),
    ("context_mgr",),
    ("decorator",),
)

_LOCAL_OUTLINE_AUXILIARY_PREFIXES = (
    ".github/",
    "docs/",
    "installer/",
    "scripts/",
    "test/",
    "tests/",
    "tools/",
)

_LOCAL_OUTLINE_AUXILIARY_FILE_MARKERS = (
    "_flow_smoke.",
    "_smoke.",
)

_LOCAL_OUTLINE_FILL_KIND_ORDER = (
    "class_def",
    "async_def",
    "class_def",
    "async_def",
    "call",
    "context_mgr",
    "decorator",
    "function_def",
    "def",
    "variable",
)


def _local_outline_file(concept: dict) -> str:
    return str(concept.get("file") or concept.get("file_path") or "").strip()


def _local_outline_is_auxiliary(concept: dict) -> bool:
    file = _local_outline_file(concept).replace("\\", "/")
    return (
        file.startswith(_LOCAL_OUTLINE_AUXILIARY_PREFIXES)
        or any(
            marker in Path(file).name
            for marker in _LOCAL_OUTLINE_AUXILIARY_FILE_MARKERS
        )
    )


def _local_outline_name(concept: dict) -> str:
    name = str(concept.get("name") or "").strip()
    for prefix in ("async def ", "def ", "class "):
        if name.startswith(prefix):
            name = name[len(prefix):].strip()
            break
    name = name.split("(", 1)[0].strip()
    return name.rsplit(".", 1)[-1].strip() or name


def _local_outline_is_teachable(concept: dict) -> bool:
    name = _local_outline_name(concept)
    return bool(name) and (not name.startswith("_") or name == "__init__")


def _python_function_contract(
    project_root: Path,
    concept: dict,
) -> tuple[bool, bool] | None:
    """Return ``(has_parameters, explicitly_returns_none)`` when visible."""
    file = _local_outline_file(concept)
    source_path = project_root / file
    if source_path.suffix.casefold() not in {".py", ".pyi"}:
        return None
    if not is_safe_project_file(project_root, source_path):
        return None
    try:
        line_number = max(1, int(concept.get("line") or 1))
        source_line = source_path.read_text(
            encoding="utf-8",
            errors="replace",
        ).splitlines()[line_number - 1]
    except (IndexError, OSError, TypeError, ValueError):
        return None
    match = re.match(
        r"\s*(?:async\s+)?def\s+\w+\s*\(([^)]*)\)"
        r"\s*(?:->\s*([^:]+))?\s*:",
        source_line,
    )
    if match is None:
        return None
    parameters = str(match.group(1) or "").strip()
    return_annotation = str(match.group(2) or "").strip()
    return bool(parameters), return_annotation in {"None", "NoneType"}


def _local_outline_ref(concept: dict, why: str) -> CodeRef | None:
    file = _local_outline_file(concept)
    try:
        line = max(1, int(concept.get("line") or 1))
    except (TypeError, ValueError):
        line = 1
    if not file:
        return None
    return CodeRef(
        file=file,
        lines=[line],
        why_relevant=str(concept.get("why_relevant") or why),
    )


def _entry_line(path: Path) -> int:
    """Return a useful entry line without inventing source evidence."""
    if path.suffix.casefold() not in {".py", ".pyi"}:
        return 1
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
        if len(source) > 1_048_576:
            return 1
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, ValueError):
        return 1
    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare):
            values = [node.test.left, *node.test.comparators]
            if any(isinstance(value, ast.Name) and value.id == "__name__" for value in values) and any(
                isinstance(value, ast.Constant) and value.value == "__main__"
                for value in values
            ):
                return max(1, int(node.lineno))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main":
            return max(1, int(node.lineno))
    return 1


def _python_entry_route_rows(
    project_root: Path,
    entry_path: Path,
    *,
    limit: int = 3,
) -> list[dict]:
    """Trace a small, source-backed Python route from an executable entry."""
    if entry_path.suffix.casefold() not in {".py", ".pyi"} or limit < 1:
        return []

    parsed: dict[Path, tuple[str, ast.Module]] = {}

    def parse(path: Path) -> tuple[str, ast.Module] | None:
        if path in parsed:
            return parsed[path]
        if not is_safe_project_file(project_root, path):
            return None
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
            if len(source) > 1_048_576:
                return None
            tree = ast.parse(source, filename=str(path))
        except (OSError, SyntaxError, ValueError):
            return None
        parsed[path] = (source, tree)
        return parsed[path]

    def scoped_nodes(scope: ast.AST, wanted: type[ast.AST]) -> list[ast.AST]:
        found: list[ast.AST] = []

        class _Visitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                if node is scope:
                    self.generic_visit(node)

            def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
                if node is scope:
                    self.generic_visit(node)

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                if node is scope:
                    self.generic_visit(node)

            def generic_visit(self, node: ast.AST) -> None:
                if isinstance(node, wanted):
                    found.append(node)
                super().generic_visit(node)

        _Visitor().visit(scope)
        return found

    def module_candidate(
        current_path: Path,
        import_node: ast.ImportFrom,
    ) -> Path | None:
        module_parts = [
            part for part in str(import_node.module or "").split(".") if part
        ]
        current_rel = current_path.relative_to(project_root)
        if import_node.level:
            package_parts = list(current_rel.with_suffix("").parts[:-1])
            ascend = max(0, int(import_node.level) - 1)
            if ascend > len(package_parts):
                return None
            base_parts = package_parts[: len(package_parts) - ascend]
            relative_parts = [*base_parts, *module_parts]
            candidates = [
                project_root.joinpath(*relative_parts).with_suffix(".py"),
                project_root.joinpath(*relative_parts, "__init__.py"),
            ]
        else:
            candidates = []
            for prefix in ((), ("src",)):
                parts = [*prefix, *module_parts]
                if not parts:
                    continue
                candidates.extend([
                    project_root.joinpath(*parts).with_suffix(".py"),
                    project_root.joinpath(*parts, "__init__.py"),
                ])
        for candidate in candidates:
            if is_safe_project_file(project_root, candidate):
                return candidate
        return None

    def imported_symbols(
        current_path: Path,
        tree: ast.Module,
        scope: ast.AST,
    ) -> dict[str, tuple[Path, str]]:
        imports = [
            node
            for node in [*tree.body, *scoped_nodes(scope, ast.ImportFrom)]
            if isinstance(node, ast.ImportFrom)
        ]
        symbols: dict[str, tuple[Path, str]] = {}
        for import_node in imports:
            target_path = module_candidate(current_path, import_node)
            if target_path is None:
                continue
            for alias in import_node.names:
                if alias.name == "*":
                    continue
                symbols[str(alias.asname or alias.name)] = (
                    target_path,
                    str(alias.name),
                )
        return symbols

    def top_level_definition(
        tree: ast.Module,
        name: str,
    ) -> ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | None:
        return next(
            (
                node
                for node in tree.body
                if isinstance(
                    node,
                    (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
                )
                and node.name == name
            ),
            None,
        )

    entry_parsed = parse(entry_path)
    if entry_parsed is None:
        return []
    entry_line = _entry_line(entry_path)
    rows = [{
        "name": "entry_point",
        "kind": "call",
        "file": entry_path.relative_to(project_root).as_posix(),
        "line": entry_line,
        "why_relevant": "程序实际进入项目并触发第一步调用的位置",
    }]
    current_path = entry_path
    _source, current_tree = entry_parsed
    current_scope: ast.AST = current_tree
    visited: set[tuple[str, str]] = set()

    while len(rows) < limit:
        definitions = {
            node.name: node
            for node in current_tree.body
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
            )
        }
        imports = imported_symbols(current_path, current_tree, current_scope)
        resolved = []
        for call in scoped_nodes(current_scope, ast.Call):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                continue
            called_name = call.func.id
            if called_name in definitions:
                target_path = current_path
                target_node = definitions[called_name]
            elif called_name in imports:
                target_path, target_name = imports[called_name]
                target_parsed = parse(target_path)
                if target_parsed is None:
                    continue
                target_node = top_level_definition(target_parsed[1], target_name)
                if target_node is None:
                    continue
            else:
                continue
            target_key = (
                target_path.relative_to(project_root).as_posix(),
                target_node.name,
            )
            if target_key in visited:
                continue
            resolved.append((call, called_name, target_path, target_node))
        if not resolved:
            break
        if current_scope is current_tree:
            call, called_name, target_path, target_node = min(
                resolved,
                key=lambda item: (
                    int(getattr(item[0], "lineno", 1)) < entry_line,
                    abs(int(getattr(item[0], "lineno", 1)) - entry_line),
                ),
            )
        else:
            call, called_name, target_path, target_node = max(
                resolved,
                key=lambda item: (
                    any(
                        marker in item[1].casefold()
                        for marker in ("window", "app", "controller", "view")
                    ),
                    item[2] != current_path,
                    int(getattr(item[0], "lineno", 1)),
                ),
            )
        target_rel = target_path.relative_to(project_root).as_posix()
        visited.add((target_rel, target_node.name))
        rows.append({
            "name": target_node.name,
            "kind": (
                "class_def"
                if isinstance(target_node, ast.ClassDef)
                else "async_def"
                if isinstance(target_node, ast.AsyncFunctionDef)
                else "function_def"
            ),
            "file": target_rel,
            "line": max(1, int(getattr(target_node, "lineno", 1))),
            "why_relevant": (
                f"上一处代码调用 `{called_name}` 后进入的本地定义"
            ),
        })
        target_parsed = parse(target_path)
        if target_parsed is None:
            break
        _source, current_tree = target_parsed
        current_path = target_path
        current_scope = target_node
    return rows


def _python_script_manifest_refs(
    project_root: Path,
    spec: LessonSpec,
) -> list[CodeRef]:
    """Bind command-entry lessons to the PEP 621 declaration that creates them."""
    signal = " ".join([spec.title, *spec.concept_refs]).casefold()
    if not any(
        marker in signal
        for marker in (
            "gui-scripts",
            "gui_scripts",
            "console_scripts",
            "console script",
            "命令入口",
            "入口脚本",
        )
    ):
        return []
    manifest = project_root / "pyproject.toml"
    if not is_safe_project_file(project_root, manifest):
        return []
    try:
        source = manifest.read_text(encoding="utf-8")
        metadata = tomllib.loads(source)
    except (OSError, TypeError, tomllib.TOMLDecodeError):
        return []
    project = metadata.get("project")
    if not isinstance(project, dict):
        return []

    preferred_tables = (
        ("gui-scripts",)
        if any(marker in signal for marker in ("gui-scripts", "gui_scripts"))
        else ("scripts", "gui-scripts")
    )
    table_name = ""
    scripts: dict = {}
    for candidate in preferred_tables:
        value = project.get(candidate)
        if isinstance(value, dict) and value:
            table_name = candidate
            scripts = value
            break
    if not scripts:
        return []

    command = next(
        (
            str(name)
            for name in scripts
            if str(name).casefold() in signal
        ),
        str(next(iter(scripts))),
    )
    lines = source.splitlines()
    header_pattern = re.compile(
        rf"^\s*\[\s*project\s*\.\s*{re.escape(table_name)}\s*\]\s*(?:#.*)?$",
        re.IGNORECASE,
    )
    command_pattern = re.compile(
        rf"^\s*(?:{re.escape(command)}|\"{re.escape(command)}\"|"
        rf"'{re.escape(command)}')\s*=",
        re.IGNORECASE,
    )
    header_line = None
    manifest_ref = None
    for index, line in enumerate(lines, 1):
        if header_pattern.match(line):
            header_line = index
            continue
        if header_line is None:
            continue
        if line.lstrip().startswith("["):
            break
        if command_pattern.match(line):
            manifest_ref = CodeRef(
                file="pyproject.toml",
                lines=[index],
                why_relevant=(
                    f"`{command}` 命令映射到 Python 调用目标的真实声明"
                ),
            )
            break
    if manifest_ref is None:
        if header_line is None:
            return []
        manifest_ref = CodeRef(
            file="pyproject.toml",
            lines=[header_line],
            why_relevant=f"`[project.{table_name}]` 的真实命令入口声明",
        )

    refs = [manifest_ref]
    target = scripts.get(command)
    if not isinstance(target, str) or ":" not in target:
        return refs
    module_name, callable_name = (
        part.strip() for part in target.split(":", 1)
    )
    if not module_name or not callable_name:
        return refs
    module_rel = Path(*module_name.split("."))
    candidates = [
        module_rel.with_suffix(".py"),
        module_rel / "__init__.py",
        Path("src") / module_rel.with_suffix(".py"),
        Path("src") / module_rel / "__init__.py",
    ]
    function_name = callable_name.split(".", 1)[0].strip()
    for relative in candidates:
        source_path = project_root / relative
        if not is_safe_project_file(project_root, source_path):
            continue
        try:
            tree = ast.parse(
                source_path.read_text(encoding="utf-8", errors="replace"),
                filename=str(source_path),
            )
        except (OSError, SyntaxError, ValueError):
            continue
        for node in tree.body:
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == function_name
            ):
                refs.append(
                    CodeRef(
                        file=relative.as_posix(),
                        lines=[max(1, int(node.lineno))],
                        why_relevant=(
                            f"`{command}` 命令最终调用的 `{function_name}` 函数定义"
                        ),
                    )
                )
                return refs
    return refs


def _entry_semantic_ref(project_root: Path, path: Path, spec: LessonSpec) -> CodeRef | None:
    if path.suffix.casefold() not in {".py", ".pyi"}:
        return None
    signal = " ".join([spec.title, *spec.concept_refs]).casefold()
    prefer_last = False
    if any(marker in signal for marker in ("variable", "state", "变量", "状态")):
        node_types = (ast.Assign, ast.AnnAssign, ast.AugAssign)
        why = "项目入口中的状态赋值"
    elif any(marker in signal for marker in ("function", "call", "函数", "调用")):
        node_types = (ast.Call,)
        why = "项目入口中的函数调用"
        prefer_last = True
    else:
        return None
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
        if len(source) > 262_144:
            return None
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError, ValueError):
        return None
    matches = [item for item in ast.walk(tree) if isinstance(item, node_types)]
    if not matches:
        return None
    node = max(matches, key=lambda item: int(getattr(item, "lineno", 1))) if prefer_last else matches[0]
    return CodeRef(
        file=path.relative_to(project_root).as_posix(),
        lines=[max(1, int(getattr(node, "lineno", 1)))],
        why_relevant=why,
    )


def _verified_concept_rows(project_root: Path, concepts: list[dict]) -> list[dict]:
    rows: list[dict] = []
    seen: set[tuple[str, int]] = set()
    valid_files: dict[str, bool] = {}
    for concept in concepts or []:
        file = _local_outline_file(concept).replace("\\", "/")
        if not file:
            continue
        candidate = project_root / file
        if file not in valid_files:
            valid_files[file] = is_safe_project_file(project_root, candidate)
        if not valid_files[file]:
            continue
        try:
            line = max(1, int(concept.get("line") or 1))
        except (TypeError, ValueError):
            line = 1
        key = (file, line)
        if key in seen:
            continue
        seen.add(key)
        row = dict(concept)
        row["file"] = file
        row["line"] = line
        rows.append(row)
    return rows


def _verified_lesson_code_refs(
    project_root: Path,
    refs: list[CodeRef],
    spec: LessonSpec | None = None,
) -> list[CodeRef]:
    """Keep only references that still resolve to real lines in this project."""
    verified: list[CodeRef] = []
    seen: set[tuple[str, tuple[int, ...]]] = set()
    for ref in refs or []:
        file_rel = str(ref.file or "").strip().replace("\\", "/")
        if not file_rel:
            continue
        candidate = project_root / file_rel
        if not is_safe_project_file(project_root, candidate):
            continue
        requested: list[int] = []
        for raw_line in ref.lines or []:
            try:
                line = int(raw_line)
            except (TypeError, ValueError):
                continue
            if line > 0 and line not in requested:
                requested.append(line)
        if not requested:
            continue
        try:
            source_lines = candidate.read_text(
                encoding="utf-8",
                errors="replace",
            ).splitlines()
        except OSError:
            continue
        lines = [
            line
            for line in requested
            if line <= len(source_lines) and source_lines[line - 1].strip()
        ]
        if not lines:
            continue
        if spec is not None:
            terms = [
                term
                for term in _lesson_literal_code_terms(spec)
                if term not in {"def", "if"}
            ]
            if terms:
                patterns = {
                    term: re.compile(
                        rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])",
                        re.IGNORECASE,
                    )
                    for term in terms
                }
                nearby = range(
                    max(1, min(lines) - 2),
                    min(len(source_lines), max(lines) + 2) + 1,
                )
                matches = {
                    line: {
                        term
                        for term, pattern in patterns.items()
                        if (
                            not source_lines[line - 1].lstrip().startswith(
                                ("#", "//", "/*", "*", "<!--")
                            )
                            and pattern.search(source_lines[line - 1])
                        )
                    }
                    for line in nearby
                }
                precise = [line for line in lines if matches.get(line)]
                covered = {
                    term
                    for line in precise
                    for term in matches.get(line, set())
                }
                for term in terms:
                    if term in covered:
                        continue
                    candidates = [
                        line for line in nearby if term in matches.get(line, set())
                    ]
                    if not candidates:
                        continue
                    closest = min(
                        candidates,
                        key=lambda line: (
                            min(abs(line - requested_line) for requested_line in lines),
                            -len(matches.get(line, set())),
                            line,
                        ),
                    )
                    if closest not in precise:
                        precise.append(closest)
                    covered.update(matches.get(closest, set()))
                for term in (term for term in terms if "." in term):
                    action_pattern = re.compile(
                        rf"(?<![A-Za-z0-9_]){re.escape(term)}"
                        r"\s*(?:\.\s*[A-Za-z_][A-Za-z0-9_]*\s*\(|"
                        r"(?:\[[^\]\n]+\])?\s*=)",
                        re.IGNORECASE,
                    )
                    action_candidates = [
                        line
                        for line in nearby
                        if (
                            matches.get(line)
                            and action_pattern.search(source_lines[line - 1])
                        )
                    ]
                    if not action_candidates:
                        continue
                    closest_action = min(
                        action_candidates,
                        key=lambda line: (
                            min(abs(line - requested_line) for requested_line in lines),
                            line,
                        ),
                    )
                    if closest_action not in precise:
                        precise.append(closest_action)
                if precise:
                    lines = sorted(precise)
        key = (file_rel, tuple(lines))
        if key in seen:
            continue
        seen.add(key)
        verified_ref = CodeRef(
            file=file_rel,
            lines=lines,
            why_relevant=str(ref.why_relevant or "").strip(),
        )
        if spec is not None and not _code_ref_supports_lesson(
            project_root,
            verified_ref,
            spec,
        ):
            continue
        verified.append(verified_ref)
    return verified


def _lesson_evidence_kinds(spec: LessonSpec) -> tuple[str, ...]:
    signal = " ".join([spec.title, *spec.concept_refs]).casefold()
    groups = (
        (("variable", "state", "变量", "状态"), ("variable",)),
        (("async", "await", "异步", "等待"), ("async_def", "context_mgr", "call")),
        (("function", "call", "函数", "调用"), ("function_def", "async_def", "call")),
        (("class", "object", "类", "对象"), ("class_def", "interface_def", "struct_def")),
        (("import", "module", "依赖", "模块"), ("import",)),
        (("test", "verify", "测试", "验证"), ("function_def", "async_def", "call")),
        (
            ("control_flow", "执行路线", "完整执行", "复盘完整"),
            ("async_def", "function_def", "call", "context_mgr"),
        ),
    )
    for markers, kinds in groups:
        if any(marker in signal for marker in markers):
            return kinds
    return ()


def bind_curriculum_evidence(curriculum: Curriculum, concepts: list[dict]) -> bool:
    """Upgrade an existing route with verified local file-and-line evidence.

    Model-generated caches may keep valid progress while carrying no code refs.
    This binder only uses files that still exist inside the selected project.
    """
    project_root = Path(curriculum.project_path)
    if not project_root.is_dir():
        return False
    rows = _verified_concept_rows(project_root, concepts)
    entry_path = first_entry_file(project_root)
    entry_ref = None
    if entry_path is not None and is_safe_project_file(project_root, entry_path):
        entry_ref = CodeRef(
            file=entry_path.relative_to(project_root).as_posix(),
            lines=[_entry_line(entry_path)],
            why_relevant="项目的实际启动入口",
        )
    primary_code_path: Path | None = None
    primary_code_checked = False

    def get_primary_code_path() -> Path | None:
        nonlocal primary_code_path, primary_code_checked
        if not primary_code_checked:
            primary_code_path = first_code_file(project_root)
            primary_code_checked = True
        return primary_code_path

    def sync_detail(spec: LessonSpec) -> None:
        detail = curriculum.details.get(spec.id)
        if detail is not None:
            _ground_cached_lesson_detail(
                detail,
                spec,
                project_path=str(project_root),
                language=curriculum.language,
            )

    def row_rank(row: dict, kinds: tuple[str, ...]) -> tuple[int, int, int, str, int]:
        file = _local_outline_file(row).replace("\\", "/")
        kind = str(row.get("kind") or "")
        if file.startswith("src/"):
            lane = 0
        elif not _local_outline_is_auxiliary(row):
            lane = 1
        elif file.startswith(("tests/", "test/")):
            lane = 2
        else:
            lane = 3
        kind_index = kinds.index(kind) if kind in kinds else len(kinds)
        return lane, kind_index, len(Path(file).parts), file.casefold(), int(row.get("line") or 1)

    def named_main_ref() -> CodeRef | None:
        candidates = []
        for row in rows:
            kind = str(row.get("kind") or "")
            if kind not in {"function_def", "async_def"}:
                continue
            name = _local_outline_name(row).casefold()
            name = re.sub(r"^(?:async\s+def\s+|async\s+|def\s+)", "", name)
            if name != "main":
                continue
            candidates.append(row)
        if not candidates:
            return None
        kinds = ("async_def", "function_def")
        row = min(candidates, key=lambda item: row_rank(item, kinds))
        return _local_outline_ref(
            row,
            "项目中明确命名为 main 的执行入口候选",
        )

    changed = False
    for index, spec in enumerate(curriculum.skeleton):
        signal = " ".join([spec.title, *spec.concept_refs]).casefold()
        capstone_lesson = (
            spec.part >= 4
            and any(marker in spec.title for marker in ("真实代码", "综合复盘"))
        )
        manifest_refs = _python_script_manifest_refs(project_root, spec)
        if manifest_refs:
            refs = _verified_lesson_code_refs(
                project_root,
                manifest_refs,
            )
            if refs and refs != spec.user_code_refs:
                spec.user_code_refs = refs
                sync_detail(spec)
                changed = True
            continue
        verified_refs = _verified_lesson_code_refs(
            project_root,
            spec.user_code_refs,
            None if capstone_lesson and spec.status == "completed" else spec,
        )
        if verified_refs != spec.user_code_refs:
            spec.user_code_refs = verified_refs
            sync_detail(spec)
            changed = True
        explicit_entry_lesson = (
            not capstone_lesson
            and any(
                marker in signal
                for marker in (
                    "entry",
                    "入口",
                    "开始运行",
                    "control_flow",
                    "执行路线",
                    "execution flow",
                    "application start",
                    "执行顺序",
                    "启动",
                )
            )
        )
        entry_lesson = index == 0 or explicit_entry_lesson
        if (
            explicit_entry_lesson
            and entry_ref is not None
            and _code_ref_supports_lesson(project_root, entry_ref, spec)
        ):
            has_current_entry = any(
                str(ref.file or "").replace("\\", "/") == entry_ref.file
                and str(entry_ref.lines[0]) in {str(line).strip() for line in ref.lines}
                for ref in spec.user_code_refs
            )
            if not has_current_entry:
                spec.user_code_refs = [entry_ref]
                sync_detail(spec)
                changed = True
            continue
        if spec.user_code_refs:
            continue
        refs: list[CodeRef] = [entry_ref] if entry_lesson and entry_ref is not None else []
        if not refs and entry_lesson:
            main_ref = named_main_ref()
            if main_ref is not None:
                refs.append(main_ref)
        if not refs:
            candidate = get_primary_code_path()
            semantic_ref = (
                _entry_semantic_ref(project_root, candidate, spec)
                if candidate is not None
                and is_safe_project_file(project_root, candidate)
                else None
            )
            if semantic_ref is not None:
                refs.append(semantic_ref)
        if not refs:
            kinds = _lesson_evidence_kinds(spec)
            candidates = [row for row in rows if str(row.get("kind") or "") in kinds]
            if candidates:
                row = min(candidates, key=lambda item: row_rank(item, kinds))
                ref = _local_outline_ref(row, f"项目索引中与「{spec.title}」对应的代码位置")
                if ref is not None:
                    refs.append(ref)
        refs = _verified_lesson_code_refs(project_root, refs, spec)
        if refs:
            spec.user_code_refs = refs
            sync_detail(spec)
            changed = True
    return changed


def build_local_curriculum_outline(
    project_id: int,
    project_path: str,
    concepts: list[dict],
) -> Curriculum:
    """Build a truthful course map from the completed local project index.

    The outline gives learners the full route before credentials are configured.
    Lesson explanations and exercises remain model-generated and are never faked.
    """
    language = detect_project_language(project_path, concepts)
    rows: list[dict] = []
    seen: set[tuple[str, str, int]] = set()
    for concept in concepts or []:
        name = str(concept.get("name") or "").strip()
        file = _local_outline_file(concept)
        if not name or not file:
            continue
        try:
            line = max(1, int(concept.get("line") or 1))
        except (TypeError, ValueError):
            line = 1
        key = (name, file, line)
        if key in seen:
            continue
        seen.add(key)
        row = dict(concept)
        row["file"] = file
        row["line"] = line
        rows.append(row)

    def source_rank(row: dict) -> tuple[int, int, str, int, str]:
        file = _local_outline_file(row).replace("\\", "/")
        kind = str(row.get("kind") or "")
        if file.startswith("src/"):
            lane = 0
        elif not _local_outline_is_auxiliary(row):
            lane = 1
        elif file.startswith(("tests/", "test/")):
            lane = 2
        else:
            lane = 3
        return (
            lane,
            _LOCAL_OUTLINE_KIND_PRIORITY.get(kind, 7),
            file.casefold(),
            int(row.get("line") or 1),
            str(row.get("name") or "").casefold(),
        )

    rows.sort(key=source_rank)
    meaningful = [
        row for row in rows
        if str(row.get("kind") or "") != "import"
    ] or rows

    project_root = Path(project_path)
    entry_path = first_entry_file(project_root) if project_root.is_dir() else None
    entry: dict | None = None
    if entry_path is not None:
        entry_file = entry_path.relative_to(project_root).as_posix()
        entry_line = _entry_line(entry_path)
        entry_candidates = [
            row for row in rows
            if _local_outline_file(row).replace("\\", "/") == entry_file
        ]
        anchored_candidates = [
            row for row in entry_candidates
            if str(row.get("kind") or "") != "import"
            and (
                _local_outline_name(row).casefold() == "main"
                or int(row.get("line") or 1) == entry_line
            )
        ]
        if anchored_candidates:
            entry = min(
                anchored_candidates,
                key=lambda row: (
                    _local_outline_name(row).casefold() != "main",
                    abs(int(row.get("line") or 1) - entry_line),
                    source_rank(row),
                ),
            )
        else:
            entry = {
                "name": "entry_point",
                "kind": "structure",
                "file": entry_file,
                "line": entry_line,
            }
    elif meaningful:
        entry = meaningful[0]
    lessons: list[LessonSpec] = []

    def append_lesson(
        title: str,
        part: int,
        selected: list[dict],
        minutes: int,
        *,
        semantic_concepts: tuple[str, ...] = (),
        concept_name_limit: int = 4,
    ) -> None:
        index = len(lessons) + 1
        unique_selected: list[dict] = []
        selected_keys: set[tuple[str, str]] = set()
        for row in selected:
            key = (
                str(row.get("name") or ""),
                _local_outline_file(row),
            )
            if key in selected_keys:
                continue
            selected_keys.add(key)
            unique_selected.append(row)
        refs = [
            ref for row in unique_selected[:3]
            if (ref := _local_outline_ref(row, title)) is not None
        ]
        concepts_for_lesson = list(dict.fromkeys(
            [
                str(value or "").strip()
                for value in semantic_concepts
                if str(value or "").strip()
            ]
            + [
                _local_outline_name(row)
                for row in unique_selected[:concept_name_limit]
                if _local_outline_is_teachable(row)
                and _local_outline_name(row) != "__init__"
                and str(row.get("kind") or "") != "import"
            ]
        ))
        spec = LessonSpec(
            id=f"local_{index:02d}",
            title=title,
            part=part,
            prereqs=[lessons[-1].id] if lessons else [],
            concept_refs=concepts_for_lesson,
            user_code_refs=refs,
            estimated_minutes=minutes,
            status="current" if not lessons else "pending",
        )
        if any(
            is_safe_project_file(project_root, project_root / ref.file)
            for ref in refs
        ):
            spec.user_code_refs = _verified_lesson_code_refs(
                project_root,
                refs,
                spec,
            )
        lessons.append(spec)

    entry_title = (
        f"从 {language.name} 项目入口读懂执行顺序"
        if entry_path is not None
        else f"从 {_local_outline_name(entry)} 看懂一段真实执行路径"
        if entry is not None
        else f"从 {language.name} 代码看懂执行顺序"
    )
    append_lesson(
        entry_title,
        1,
        [entry] if entry else [],
        6,
        semantic_concepts=("entry_point",),
    )

    if language.name == "Python":
        def foundation_row(*kinds: str, name: str = "") -> dict | None:
            candidates = [
                row
                for row in meaningful
                if str(row.get("kind") or "") in kinds
                and not _local_outline_is_auxiliary(row)
                and _local_outline_is_teachable(row)
                and (not name or _local_outline_name(row).casefold() == name)
            ]
            return min(candidates, key=source_rank) if candidates else None

        variable_row = foundation_row("variable")
        print_row = foundation_row("call", name="print")
        function_row = foundation_row("function_def", "def")
        append_lesson(
            "先看懂值和变量怎样保存项目状态",
            1,
            [variable_row] if variable_row else [],
            6,
            semantic_concepts=("value", "variable", "assignment"),
            concept_name_limit=0,
        )
        append_lesson(
            "先看懂 Python 怎样显示可见结果",
            1,
            [print_row] if print_row else [],
            6,
            semantic_concepts=("print",),
            concept_name_limit=0,
        )
        append_lesson(
            "先看懂函数怎样被定义和调用",
            1,
            [function_row] if function_row else [],
            7,
            semantic_concepts=("function", "def", "call"),
            concept_name_limit=0,
        )

    picked: list[dict] = []
    used_areas: set[str] = set()
    used_files: set[str] = set()
    used_names: set[str] = set()
    if len(meaningful) >= 500:
        project_lesson_target = 8 if language.name == "Python" else 10
    elif len(meaningful) >= 100:
        project_lesson_target = 6 if language.name == "Python" else 8
    elif len(meaningful) >= 30:
        project_lesson_target = 5 if language.name == "Python" else 6
    else:
        project_lesson_target = max(1, min(4, len(meaningful)))
    primary_rows = [
        row
        for row in meaningful
        if not _local_outline_is_auxiliary(row)
        and _local_outline_is_teachable(row)
    ]
    selection_groups = [primary_rows]
    if len(primary_rows) < project_lesson_target:
        selection_groups.append([
            row for row in meaningful
            if _local_outline_is_teachable(row)
        ])

    def row_area(row: dict) -> str:
        file = _local_outline_file(row).replace("\\", "/")
        parts = Path(file).parts
        if len(parts) >= 3 and parts[0] == "src":
            return parts[2]
        return parts[0] if parts else file

    def add_candidate(row: dict) -> bool:
        file = _local_outline_file(row).replace("\\", "/")
        area = row_area(row)
        name = _local_outline_name(row)
        if not _local_outline_is_teachable(row) or name in used_names:
            return False
        picked.append(row)
        used_areas.add(area)
        used_files.add(file)
        used_names.add(name)
        return True

    for stage_kinds in _LOCAL_OUTLINE_TEACHING_STAGES:
        if len(picked) >= project_lesson_target:
            break
        stage_rows = [
            row for row in primary_rows
            if str(row.get("kind") or "") in stage_kinds
            and _local_outline_name(row) not in used_names
        ]
        if not stage_rows:
            continue
        if stage_kinds == ("call",):
            stage_rows = [
                row for row in stage_rows
                if "." not in str(row.get("name") or "")
            ]
            if not stage_rows:
                continue
        stage_rows.sort(key=source_rank)
        add_candidate(stage_rows[0])

    for kind in _LOCAL_OUTLINE_FILL_KIND_ORDER:
        if len(picked) >= project_lesson_target:
            break
        kind_rows = [
            row for row in primary_rows
            if str(row.get("kind") or "") == kind
            and _local_outline_name(row) not in used_names
        ]
        kind_rows.sort(key=lambda row: (
            row_area(row) in used_areas,
            _local_outline_file(row).replace("\\", "/") in used_files,
            source_rank(row),
        ))
        if kind_rows:
            add_candidate(kind_rows[0])

    for candidates in selection_groups:
        if len(picked) >= project_lesson_target:
            break
        for prefer_new_area, prefer_new_file in (
            (True, False),
            (False, True),
            (False, False),
        ):
            for row in candidates:
                file = _local_outline_file(row).replace("\\", "/")
                area = row_area(row)
                name = _local_outline_name(row)
                if not _local_outline_is_teachable(row) or name in used_names:
                    continue
                if prefer_new_area and area in used_areas:
                    continue
                if prefer_new_file and file in used_files:
                    continue
                add_candidate(row)
                if len(picked) >= project_lesson_target:
                    break
            if len(picked) >= project_lesson_target:
                break
        if len(picked) >= project_lesson_target:
            break

    title_templates: dict[str, tuple[str, tuple[str, ...]]] = {
        "variable": (
            "从 {name} 看懂变量怎样保存和传递数据",
            ("变量", "状态", "赋值"),
        ),
        "function_def": (
            "从 {name} 看懂函数怎样定义和调用",
            ("函数", "定义", "调用"),
        ),
        "def": (
            "从 {name} 看懂函数怎样定义和调用",
            ("函数", "定义", "调用"),
        ),
        "call": (
            "看懂程序怎样调用一个现成工具",
            ("函数调用", "输入", "返回值"),
        ),
        "class_def": (
            "在 {name} 里分清对象的状态和职责",
            ("对象", "状态", "职责"),
        ),
        "async_def": (
            "看懂程序为什么会等待后台任务",
            ("异步任务", "等待", "执行顺序"),
        ),
        "context_mgr": (
            "看懂文件和资源为什么要及时关闭",
            ("资源生命周期", "打开", "关闭"),
        ),
        "decorator": (
            "看懂一层包装如何改变函数行为",
            ("装饰器", "包装", "行为"),
        ),
    }
    kind_occurrences: dict[str, int] = {}
    for row in picked:
        name = _local_outline_name(row)
        kind = str(row.get("kind") or "")
        kind_occurrences[kind] = kind_occurrences.get(kind, 0) + 1
        if name == "__init__":
            title = "从初始化开始看懂对象怎样保存状态"
            semantic_concepts = ("对象", "初始化", "状态")
        else:
            template, semantic_concepts = title_templates.get(
                kind,
                (
                    "从 {name} 看懂这段代码在项目里的作用",
                    ("代码作用", "执行顺序"),
                ),
            )
            title = template.format(name=name)
            if kind in {"function_def", "def"}:
                contract = _python_function_contract(project_root, row)
                if contract == (False, True):
                    title = f"从 {name} 看懂无参数函数怎样完成一项操作"
                    semantic_concepts = ("函数", "调用", "无返回值")
                elif contract is not None and contract[1]:
                    title = f"从 {name} 看懂函数怎样接收输入并完成一项操作"
                    semantic_concepts = ("函数", "输入", "无返回值")
            elif kind == "async_def" and kind_occurrences[kind] == 2:
                title = "追踪后台任务怎样返回结果"
            elif kind == "async_def" and kind_occurrences[kind] >= 3:
                title = "把多个异步步骤串成完整流程"
        related = [
            item for item in meaningful
            if _local_outline_file(item) == _local_outline_file(row)
            and _local_outline_is_teachable(item)
        ]
        related.sort(
            key=lambda item: abs(
                int(item.get("line") or 1) - int(row.get("line") or 1)
            )
        )
        append_lesson(
            title,
            2,
            [row, *related],
            8,
            semantic_concepts=semantic_concepts,
            concept_name_limit=1,
        )

    cross_file = picked[:3] or meaningful[:3]
    append_lesson("沿模块边界追踪数据如何流动", 3, cross_file, 10)
    test_rows = [
        row for row in meaningful
        if _local_outline_file(row).replace("\\", "/").startswith(("tests/", "test/"))
    ]
    if test_rows:
        validation_rows: list[dict] = []
        validation_files: set[str] = set()
        for row in test_rows:
            file = _local_outline_file(row)
            if file in validation_files:
                continue
            validation_files.add(file)
            validation_rows.append(row)
            if len(validation_rows) == 3:
                break
        append_lesson("用测试与错误路径验证项目行为", 3, validation_rows, 9)
    capstone_rows = (
        _python_entry_route_rows(project_root, entry_path, limit=3)
        if entry_path is not None
        else []
    )
    if len(capstone_rows) < 2:
        capstone_rows = []
        capstone_files: set[str] = set()
        for row in ([entry] if entry else []) + picked + meaningful:
            file = _local_outline_file(row).replace("\\", "/")
            if not file or file in capstone_files:
                continue
            capstone_rows.append(row)
            capstone_files.add(file)
            if len(capstone_rows) == 3:
                break
    append_lesson(
        "用真实代码完成一次综合复盘",
        4,
        capstone_rows,
        8,
        semantic_concepts=("control_flow",),
        concept_name_limit=0,
    )

    return Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at=datetime.now().isoformat(timespec="seconds"),
        language=language.name,
        outline_source="local",
        skeleton=lessons,
    )


def reconcile_generated_curriculum_evidence(
    curriculum: Curriculum,
    concepts: list[dict],
) -> bool:
    """Replace unsupported model lessons with truthful local-project lessons."""
    def preserve_activity(spec: LessonSpec) -> None:
        previous_detail = curriculum.details.get(spec.id)
        if previous_detail is None or not _detail_has_learning_activity(
            previous_detail
        ):
            return
        recovered = curriculum_recovery_activity(
            Curriculum(
                project_id=curriculum.project_id,
                project_path=curriculum.project_path,
                generated_at=curriculum.generated_at,
                language=curriculum.language,
                skeleton=[spec],
                details={spec.id: previous_detail},
            ),
            invalidate_runtime=False,
        ).get(spec.id, [])
        if recovered:
            curriculum.recovery_activity[spec.id] = recovered

    changed = False
    for spec in curriculum.skeleton:
        if (
            spec.part >= 4
            and any(marker in spec.title for marker in ("真实代码", "综合复盘"))
            and spec.concept_refs != ["control_flow"]
        ):
            if spec.status == "completed":
                continue
            preserve_activity(spec)
            spec.concept_refs = ["control_flow"]
            curriculum.details.pop(spec.id, None)
            changed = True

    changed = bind_curriculum_evidence(curriculum, concepts) or changed
    # Part 1 may legitimately teach a prerequisite before it can point at one
    # exact project line. Later parts promise project evidence, but repairing
    # them must stay inside the same part or the validated route topology can
    # become invalid after generation.
    project_root = Path(curriculum.project_path)
    entry_path = first_entry_file(project_root) if project_root.is_dir() else None
    entry_file = (
        entry_path.relative_to(project_root).as_posix()
        if entry_path is not None
        else ""
    )
    available_files = {
        _local_outline_file(row).replace("\\", "/")
        for row in _verified_concept_rows(project_root, concepts)
        if _local_outline_file(row)
    }
    cross_file_capstone = len(available_files) >= 2

    unsupported = []
    for spec in curriculum.skeleton:
        capstone_lesson = (
            spec.part >= 4
            and any(marker in spec.title for marker in ("真实代码", "综合复盘"))
        )
        referenced_files = {
            str(ref.file or "").replace("\\", "/")
            for ref in spec.user_code_refs
            if str(ref.file or "").strip()
        }
        capstone_missing_route = capstone_lesson and (
            not referenced_files
            or (cross_file_capstone and len(referenced_files) < 2)
            or (entry_file and entry_file not in referenced_files)
        )
        if spec.part > 1 and (
            not spec.user_code_refs
            or capstone_missing_route
        ):
            if spec.status == "completed":
                continue
            unsupported.append(spec)
    if not unsupported:
        return changed

    local = build_local_curriculum_outline(
        curriculum.project_id,
        curriculum.project_path,
        concepts,
    )
    candidates = [spec for spec in local.skeleton if spec.user_code_refs]
    if not candidates:
        return changed

    used_refs = {
        (ref.file, tuple(ref.lines))
        for spec in curriculum.skeleton
        if spec.user_code_refs
        for ref in spec.user_code_refs
    }
    remaining = list(candidates)
    for spec in unsupported:
        same_part = [
            candidate for candidate in remaining
            if candidate.part == spec.part
        ]
        if not same_part:
            continue

        def candidate_rank(candidate: LessonSpec) -> tuple[int, int, int]:
            ref_keys = {
                (ref.file, tuple(ref.lines))
                for ref in candidate.user_code_refs
            }
            return (
                len(ref_keys - used_refs),
                len(ref_keys),
                len(candidate.concept_refs),
            )

        replacement = max(same_part, key=candidate_rank)
        remaining.remove(replacement)
        preserve_activity(spec)
        spec.title = replacement.title
        spec.concept_refs = list(replacement.concept_refs)
        spec.user_code_refs = list(replacement.user_code_refs)
        spec.estimated_minutes = replacement.estimated_minutes
        curriculum.details.pop(spec.id, None)
        used_refs.update(
            (ref.file, tuple(ref.lines))
            for ref in replacement.user_code_refs
        )
        changed = True
    return changed


# =============== JSON 解析容错 ===============

def _extract_json(raw: str) -> dict | None:
    """LLM 可能在 JSON 外面加各种废话, 容错抠 JSON 出来. 多种 fallback 顺序尝试."""
    raw = (raw or "").strip()
    if not raw:
        return None

    # Try 1: 直接 parse (LLM 严格模式时)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Try 2: 剥 markdown 代码块 ```json...``` 或 ```...```
    for pattern in (r"```json\s*(\{.*?\})\s*```", r"```\s*(\{.*?\})\s*```"):
        m = re.search(pattern, raw, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass

    # Try 3: 找第一个 { 配对的 } (考虑嵌套, 计数法)
    first = raw.find("{")
    if first == -1:
        logger.warning("_extract_json: no `{` in raw")
        return None
    depth = 0
    in_string = False
    escape = False
    end = -1
    for i in range(first, len(raw)):
        ch = raw[i]
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end != -1:
        try:
            return json.loads(raw[first:end + 1])
        except json.JSONDecodeError as e:
            logger.warning("_extract_json balanced-brace fail: {}", e)

    # Try 4: 最后冒险 — 第一个 { 到最后一个 } (旧逻辑)
    last = raw.rfind("}")
    if last > first:
        try:
            return json.loads(raw[first:last + 1])
        except json.JSONDecodeError as e:
            logger.warning("_extract_json wide-span fail: {}", e)

    # Try 5: 截断恢复 — LLM reasoning 把 token 吃光, JSON 写一半被切, 自动补尾
    # 策略: 从 first 开始扫描, 跟踪 string/object/array 栈, 在最近的"安全切点"(逗号或对象/数组开始)截掉,
    # 然后按栈倒序补 ] } 关闭
    recovered = _recover_truncated_json(raw[first:])
    if recovered:
        try:
            return json.loads(recovered)
        except json.JSONDecodeError as e:
            logger.warning("_extract_json truncation-recover fail: {}", e)
    return None


def _recover_truncated_json(s: str) -> str | None:
    """LLM 输出在 JSON 字符串/数组/对象中间被切, 把尾巴砍到上一个安全点 + 补关闭符号."""
    stack: list[str] = []  # 栈, 元素是 '{', '[', '"'
    in_string = False
    escape = False
    last_safe = -1  # 最后一个"安全"位置 (顶层在 array/object 内部的元素分隔点之后)
    for i, ch in enumerate(s):
        if escape:
            escape = False
            continue
        if in_string:
            if ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
                stack.pop()  # 弹出 '"'
            continue
        if ch == '"':
            in_string = True
            stack.append('"')
            continue
        if ch == "{":
            stack.append("{")
            last_safe = i + 1  # 进入对象后, 位置就安全
        elif ch == "[":
            stack.append("[")
            last_safe = i + 1
        elif ch == "}":
            if stack and stack[-1] == "{":
                stack.pop()
                last_safe = i + 1
            else:
                return None
        elif ch == "]":
            if stack and stack[-1] == "[":
                stack.pop()
                last_safe = i + 1
            else:
                return None
        elif ch == "," and not in_string:
            # 逗号在 object/array 顶层 = 一个 element 结束, 安全
            if stack and stack[-1] in ("{", "["):
                last_safe = i  # 注意: 不包括逗号, 后面要补关闭符号
    # 如果到末尾仍在 string 里, 砍掉这段未关闭字符串
    if in_string and last_safe > 0:
        truncated = s[:last_safe]
    else:
        truncated = s[:last_safe] if last_safe > 0 else s
    # 找到上面 truncate 点后仍未闭合的栈, 用闭合符号补尾
    rebuilt = truncated
    # 重新算栈 (这里 truncated 是 s 的前缀, 简单重算)
    stack2 = []
    in_str2 = False
    esc2 = False
    for ch in rebuilt:
        if esc2:
            esc2 = False; continue
        if in_str2:
            if ch == "\\": esc2 = True
            elif ch == '"': in_str2 = False
            continue
        if ch == '"': in_str2 = True
        elif ch == "{": stack2.append("{")
        elif ch == "[": stack2.append("[")
        elif ch == "}":
            if stack2 and stack2[-1] == "{": stack2.pop()
        elif ch == "]":
            if stack2 and stack2[-1] == "[": stack2.pop()
    # 倒序补
    closer = {"{": "}", "[": "]"}
    suffix = "".join(closer[c] for c in reversed(stack2))
    return rebuilt + suffix


# =============== 阶段 A: 生成骨架 ===============

def _dump_raw_for_debug(stage: str, model: str, raw: str) -> Path | None:
    """Persist one bounded, redacted model diagnostic after a parse failure."""
    try:
        root = _appdata()
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_stage = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(stage)).strip(".-")
        safe_model = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(model)).strip(".-")
        safe_stage = safe_stage[:48] or "generation"
        safe_model = safe_model[:80] or "model"
        redacted, report = redact_model_text(str(raw or ""))
        truncated = len(redacted) > _MAX_DEBUG_DUMP_CHARS
        excerpt = redacted[:_MAX_DEBUG_DUMP_CHARS]
        if truncated:
            excerpt = excerpt.rstrip() + "\n[diagnostic truncated at 16 KB]"
        payload = (
            f"stage={safe_stage}\n"
            f"model={safe_model}\n"
            f"original_chars={len(str(raw or ''))}\n"
            f"redactions={report.total}\n"
            f"truncated={str(truncated).lower()}\n\n"
            f"{excerpt}"
        )
        p = root / f"dump_{safe_stage}_{safe_model}_{ts}.txt"
        _atomic_write_text(p, payload)
        if os.name != "nt":
            p.chmod(0o600)
        dumps = sorted(
            root.glob("dump_*.txt"),
            key=lambda candidate: candidate.stat().st_mtime_ns,
            reverse=True,
        )
        for stale in dumps[_MAX_DEBUG_DUMP_FILES:]:
            try:
                stale.unlink()
            except OSError as exc:
                logger.warning("remove stale model diagnostic failed: {}", exc)
        logger.warning("模型解析诊断已安全写入: {}", p)
        return p
    except (OSError, ValueError):
        return None


async def _try_skeleton_one(
    router: LLMRouter,
    prompt: str,
    model: str,
    max_tokens: int,
    progress: ProgressCallback | None = None,
) -> tuple[dict | None, str]:
    """单次 LLM 调用 + JSON 解析. 返回 (parsed_dict_or_None, raw_text)."""
    chunks: list[str] = []
    display_model = model_display_name(model)
    _emit_progress(
        progress,
        task="skeleton",
        active_index=1,
        title=f"正在连接 {display_model}",
        message=f"{display_model} 已收到复盘路线请求，等待流式输出。",
        model=model,
    )
    total_chars = 0
    try:
        async for c in router.ask_with_messages(
            build_generation_messages(prompt, model=model, stage="skeleton"),
            model=model,
            temperature=0.5,
            max_tokens=max_tokens,
            json_mode=True,
            retry_callback=_retry_progress_callback(
                progress,
                task="skeleton",
                active_index=1,
                display_model=display_model,
            ),
        ):
            chunks.append(c)
            total_chars += len(c or "")
            if len(chunks) == 1 or total_chars % 1400 < len(c or ""):
                _emit_progress(
                    progress,
                    task="skeleton",
                    active_index=2,
                    title=f"{display_model} 正在返回复盘路线",
                    message=f"已接收 {total_chars} 字符, 正在拼接 lesson JSON。",
                    model=model,
                    chars=total_chars,
                )
    except Exception as exc:
        error = _model_call_error("skeleton", exc)
        error.partial_output = "".join(chunks)
        raise error from exc
    raw = "".join(chunks)
    _emit_progress(
        progress,
        task="skeleton",
        active_index=3,
        title="正在解析复盘路线 JSON",
        message=f"{display_model} 输出完成，共 {len(raw)} 字符，正在校验节点结构。",
        model=model,
        chars=len(raw),
    )
    data = _extract_json(raw)
    if not isinstance(data, dict) or "lessons" not in data:
        return None, raw
    return data, raw


def _raw_contains_complete_json_object(raw: str) -> bool:
    """Return whether raw contains one syntactically complete JSON object."""
    source = str(raw or "")
    first = source.find("{")
    if first < 0:
        return False
    depth = 0
    in_string = False
    escape = False
    for index in range(first, len(source)):
        char = source[index]
        if escape:
            escape = False
            continue
        if char == "\\" and in_string:
            escape = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return isinstance(
                        json.loads(source[first:index + 1]),
                        dict,
                    )
                except json.JSONDecodeError:
                    return False
    return False


def _skeleton_payload_issues(
    data: dict | None,
    *,
    raw: str = "",
) -> list[str]:
    if data is None:
        return []
    lessons = data.get("lessons")
    if not isinstance(lessons, list) or not lessons:
        return ["lessons 必须是非空数组"]
    issues: list[str] = []
    if len(lessons) > 16:
        issues.append(
            f"当前课程地图最多 16 关，实际生成 {len(lessons)} 关；"
            "请只保留理解项目主流程所需的最小前置闭包"
        )
    if len(lessons) < 3 and raw and not _raw_contains_complete_json_object(raw):
        issues.append("课程地图输出中途截断，不能把残缺关卡写入学习路线")
    seen_ids: set[str] = set()
    previous_part = 0
    for index, lesson in enumerate(lessons, start=1):
        if not isinstance(lesson, dict):
            issues.append(f"lesson {index} 不是对象")
            continue
        missing = [key for key in ("id", "title", "part") if not lesson.get(key)]
        if missing:
            issues.append(f"lesson {index} 缺少: {', '.join(missing)}")
        lesson_id = str(lesson.get("id") or "").strip()
        if lesson_id:
            if lesson_id in seen_ids:
                issues.append(f"lesson {index} 的 id 重复: {lesson_id}")
            seen_ids.add(lesson_id)
        try:
            part = int(lesson.get("part"))
        except (TypeError, ValueError):
            part = 0
        if part not in {1, 2, 3, 4}:
            issues.append(f"lesson {index} 的 part 必须是 1-4")
        elif previous_part and part < previous_part:
            issues.append(f"lesson {index} 的 part 倒退，课程顺序不稳定")
        if part:
            previous_part = max(previous_part, part)
        prereqs = lesson.get("prereqs", [])
        if not isinstance(prereqs, list):
            issues.append(f"lesson {index} 的 prereqs 不是数组")
        else:
            invalid_prereqs = [
                str(prereq or "").strip()
                for prereq in prereqs
                if not str(prereq or "").strip()
                or str(prereq or "").strip() not in seen_ids - {lesson_id}
            ]
            if invalid_prereqs:
                issues.append(
                    f"lesson {index} 的 prereqs 必须只引用前面已出现的 lesson id"
                )
        if not isinstance(lesson.get("concept_refs", []), list):
            issues.append(f"lesson {index} 的 concept_refs 不是数组")
        if not isinstance(lesson.get("user_code_refs", []), list):
            issues.append(f"lesson {index} 的 user_code_refs 不是数组")
    return issues


async def generate_skeleton(
    router: LLMRouter,
    project_id: int,
    project_path: str,
    concepts: list[dict],
    user_profile: dict | None = None,
    cross_mastered: list[str] | None = None,
    cross_learning: list[str] | None = None,
    progress: ProgressCallback | None = None,
    persist: bool = True,
) -> Curriculum | None:
    """生成 lesson 骨架. 三段 fallback 链:
       1. 用户选择的模型 — 不在后台替换为其他型号
       2. router.config.model (用户选的, 通常 v4-pro) — 复杂项目 flash 吐不出合法 JSON 时兜底
       3. 都挂就 None, 但前两次的 raw 输出都 dump 到 appdata 便于复盘
    """
    p = Path(project_path)
    project_name = p.name
    _emit_progress(
        progress,
        task="skeleton",
        active_index=0,
        title="正在扫描项目证据",
        message=f"读取 {project_name} 的文件树、入口代码和概念扫描结果。",
    )
    file_tree = _build_file_tree(p)
    entry_code = _gather_entry_code(p)
    concept_list = _format_concept_list(concepts)
    profile_block = debrief_prompter.format_user_profile_block(user_profile)
    cross_block = debrief_prompter.format_cross_project_block(
        cross_mastered or [], cross_learning or [],
    )
    language = detect_project_language(p, concepts)
    template = (
        debrief_prompter.CURRICULUM_SKELETON_PROMPT
        if language.name == "Python"
        else debrief_prompter.MULTILANGUAGE_CURRICULUM_SKELETON_PROMPT
    )
    prompt = template.format(
        project_name=project_name,
        project_path=project_path,
        file_tree=file_tree,
        entry_code=entry_code,
        concept_list=concept_list,
        user_profile_block=profile_block,
        cross_project_mastered_block=cross_block,
        language_name=language.name,
        language_basics=language.basics,
        language_advanced=language.advanced,
        language_syntax_note=language.syntax_note,
    )
    prompt += _structured_output_budget(router, stage="skeleton")
    deadline = (
        asyncio.get_running_loop().time()
        + _generation_stage_timeout_seconds("skeleton")
    )

    primary_model = _fast_model_for(router)
    stream_interrupted = False
    try:
        data, raw = await _await_generation_call(
            lambda: _try_skeleton_one(
                router, prompt, primary_model, 16000, progress,
            ),
            stage="skeleton",
            deadline=deadline,
        )
    except CurriculumModelError as exc:
        raw = str(exc.partial_output or "")
        if not raw:
            raise
        data = _extract_json(raw)
        stream_interrupted = not _raw_contains_complete_json_object(raw)
        _emit_progress(
            progress,
            task="skeleton",
            active_index=1,
            title="课程地图输出中断，正在自动重建",
            message=(
                f"已安全保留 {len(raw)} 个已接收字符作为诊断证据；"
                "将使用同一模型从头返回完整 JSON。"
            ),
            model=primary_model,
            chars=len(raw),
        )
    report = assess_payload(
        data,
        model=primary_model,
        stage="skeleton",
        required_keys=("lessons",),
        semantic_issues=(
            (
                ["课程地图流式输出中断，必须从头生成完整对象"]
                if stream_interrupted
                else []
            )
            + _skeleton_payload_issues(data, raw=raw)
        ),
    )
    if not report.passed:
        _dump_raw_for_debug("skeleton_primary", primary_model, raw)
        retry_model = str(router.config.model or primary_model)
        retry_prompt = build_repair_prompt(
            prompt,
            HarnessReport(
                stage=report.stage,
                model=retry_model,
                family=report.family,
                issues=report.issues,
            ),
        )
        fallback_name = model_display_name(retry_model)
        _emit_progress(
            progress,
            task="skeleton",
            active_index=1,
            title=f"正在用 {fallback_name} 修复课程地图",
            message="；".join(report.issues[:3]),
            model=retry_model,
        )
        data, raw2 = await _await_generation_call(
            lambda: _try_skeleton_one(
                router, retry_prompt, retry_model, 16000, progress,
            ),
            stage="skeleton",
            deadline=deadline,
        )
        retry_report = assess_payload(
            data,
            model=retry_model,
            stage="skeleton",
            required_keys=("lessons",),
            semantic_issues=_skeleton_payload_issues(data, raw=raw2),
        )
        if not retry_report.passed:
            _dump_raw_for_debug("skeleton_repair", retry_model, raw2)
            logger.error("skeleton harness 两次验收均失败: {}", "; ".join(retry_report.issues))
            return None
        logger.info("skeleton harness 修复成功: {}", retry_model)

    skeleton: list[LessonSpec] = []
    for i, l in enumerate(data["lessons"]):
        try:
            lid = l.get("id") or f"lesson_{i+1:02d}"
            refs = [CodeRef(file=r.get("file", ""), lines=r.get("lines", []))
                    for r in l.get("user_code_refs", [])]
            earlier_ids = {item.id for item in skeleton}
            prereqs = [
                str(prereq)
                for prereq in l.get("prereqs", [])
                if str(prereq) in earlier_ids
            ]
            if skeleton and skeleton[-1].id not in prereqs:
                prereqs.append(skeleton[-1].id)
            skeleton.append(LessonSpec(
                id=lid,
                title=l.get("title", lid),
                part=int(l.get("part", 1)),
                prereqs=prereqs,
                concept_refs=l.get("concept_refs", []),
                user_code_refs=refs,
                estimated_minutes=l.get("estimated_minutes", 5),
                status="pending",
            ))
        except (TypeError, KeyError, ValueError) as e:
            logger.warning("skip malformed lesson #{}: {}", i, e)
    if not skeleton:
        logger.error("skeleton 解析到的 lessons 全 malformed")
        return None

    # The harness already rejects routes over 16 lessons. Keep the lower-bound
    # warning because tiny projects can legitimately need fewer than eight.
    n = len(skeleton)
    if n < 3:
        logger.warning("skeleton 只解析到 {} 节, 异常偏少, 仍保留交给用户判断", n)

    curr = Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at=datetime.now().isoformat(timespec="seconds"),
        language=language.name,
        skeleton=skeleton,
    )
    _emit_progress(
        progress,
        task="skeleton",
        active_index=3,
        title="正在写入复盘路线缓存",
        message=f"已生成 {len(skeleton)} 个复盘节点，正在落盘并刷新复盘路线。",
    )
    if persist:
        save_curriculum(curr)
    return curr


# =============== 阶段 B: 生成单 lesson 详情 ===============

def _read_code_snippet(project_path: str, file_rel: str, lines: list[int],
                       context_each_side: int = 3) -> str:
    """按 lesson 引用的 (file, lines) 读源代码片段."""
    if not lines:
        return ""
    root = Path(project_path)
    f = root / file_rel
    if not is_safe_project_file(root, f):
        return ""
    try:
        src = f.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    targets = sorted({
        int(line) - 1
        for line in lines[:5]
        if str(line).strip().isdigit() and 0 < int(line) <= len(src)
    })
    if not targets:
        return ""
    windows: list[tuple[int, int]] = []
    for idx in targets:
        lo = max(0, idx - context_each_side)
        hi = min(len(src), idx + context_each_side + 1)
        if windows and lo <= windows[-1][1]:
            windows[-1] = (windows[-1][0], max(windows[-1][1], hi))
        else:
            windows.append((lo, hi))
    target_set = set(targets)
    out = []
    for lo, hi in windows:
        block = []
        for i in range(lo, hi):
            mark = "→" if i in target_set else " "
            block.append(f"{i+1:4d} {mark} {src[i].rstrip()}")
        out.append("\n".join(block))
    return "\n---\n".join(out)


async def _request_lesson_detail_json(
    router: LLMRouter,
    user_message: str,
    *,
    progress: ProgressCallback | None,
    display_model: str,
    lesson_id: str,
    lesson_title: str,
    attempt: int,
) -> tuple[dict | None, str]:
    action = "重新生成" if attempt > 1 else "生成"
    _emit_progress(
        progress,
        task="lesson_detail",
        active_index=1,
        title=f"正在连接 {display_model}",
        message=f"{display_model} 正在{action} {lesson_title} 的节点说明和练习。",
        model=router.config.model,
        lesson_id=lesson_id,
    )
    chunks: list[str] = []
    total_chars = 0
    try:
        async for chunk in router.ask_with_messages(
            build_generation_messages(
                user_message,
                model=str(router.config.model or ""),
                stage="lesson_detail",
            ),
            temperature=0.5,
            max_tokens=8000,
            json_mode=True,
            retry_callback=_retry_progress_callback(
                progress,
                task="lesson_detail",
                active_index=1,
                display_model=display_model,
                lesson_id=lesson_id,
            ),
        ):
            chunks.append(chunk)
            total_chars += len(chunk or "")
            if len(chunks) == 1 or total_chars % 1200 < len(chunk or ""):
                _emit_progress(
                    progress,
                    task="lesson_detail",
                    active_index=2,
                    title=f"{display_model} 正在{action}节点内容",
                    message=f"已接收 {total_chars} 字符，正在拼接节点说明、证据引用和练习。",
                    model=router.config.model,
                    chars=total_chars,
                    lesson_id=lesson_id,
                )
    except Exception as exc:
        raise _model_call_error("lesson_detail", exc) from exc

    raw = "".join(chunks)
    _emit_progress(
        progress,
        task="lesson_detail",
        active_index=3,
        title="正在解析节点 JSON",
        message=f"{display_model} 输出完成，共 {len(raw)} 字符，正在校验教学质量和练习结构。",
        model=router.config.model,
        chars=len(raw),
        lesson_id=lesson_id,
    )
    data = _extract_json(raw)
    if not isinstance(data, dict) or not data:
        redacted, _report = redact_model_text(raw)
        logger.warning("lesson detail 拿不到 JSON: {!r}", redacted[:300])
        return None, raw
    return data, raw


async def generate_lesson_detail(
    router: LLMRouter,
    curriculum: Curriculum,
    lesson_id: str,
    user_profile: dict | None = None,
    progress: ProgressCallback | None = None,
    persist: bool = True,
) -> LessonDetail | None:
    """LLM 调用 — 给定骨架, 生成 lesson 详情 (content_md + predict output 例题)."""
    spec = next((s for s in curriculum.skeleton if s.id == lesson_id), None)
    if spec is None:
        logger.warning("lesson_id 不存在: {}", lesson_id)
        return None
    language = profile_for_language(curriculum.language)

    _emit_progress(
        progress,
        task="lesson_detail",
        active_index=0,
        title="正在读取节点证据",
        message=f"读取 {spec.title} 的概念、前置路径和项目代码片段。",
        lesson_id=lesson_id,
    )
    code_snippets = []
    for r in spec.user_code_refs:
        snippet = _read_code_snippet(curriculum.project_path, r.file, r.lines)
        if snippet:
            code_fence = _evidence_code_fence(r.file, language.code_fence)
            code_snippets.append(
                f"### {r.file}\n```{code_fence}\n{snippet}\n```"
            )
    code_refs_for_prompt = json.dumps(
        [{"file": r.file, "lines": r.lines} for r in spec.user_code_refs],
        ensure_ascii=False,
    )

    mastered = (user_profile or {}).get("mastered", [])
    learning = (user_profile or {}).get("learning", [])
    pending = (user_profile or {}).get("pending", [])

    # Step 2j+: 算出"截止本课, 用户应该已经学过的所有概念"
    # 严格控制后续例题的 token, 不让 LLM 偷用未教过的运算符 / 内置函数
    taught_so_far: list[str] = []
    prev_lesson_id = ""
    prev_lesson_title = ""
    for s in curriculum.skeleton:
        if s.id == spec.id:
            break
        taught_so_far.extend(s.concept_refs)
        prev_lesson_id = s.id
        prev_lesson_title = s.title
    # 去重保序
    seen = set()
    taught_so_far_uniq = []
    for c in taught_so_far:
        if c and c not in seen:
            seen.add(c)
            taught_so_far_uniq.append(c)
    this_lesson_concepts = ", ".join(spec.concept_refs) or "(无)"
    taught_so_far_str = ", ".join(taught_so_far_uniq) or "(空, 这是第一课)"
    # 判断本课或之前是否教过当前语言的可观察输出语句。
    output_taught = _concepts_include_output(
        taught_so_far_uniq + spec.concept_refs,
        language.output_markers,
    )
    # 上一课的描述 (用于 callback 段)
    if prev_lesson_id:
        prev_lesson_desc = f"{prev_lesson_id} 「{prev_lesson_title}」"
        lesson_opening_title = "接上一课"
        lesson_opening_rule = (
            "先用 1 句话回顾上一课关键概念，再用 1 句话说明本课怎样接着向前。"
            "不要把两课说成互不相关的知识卡片。"
        )
        lesson_bridge_sequence = "回顾上一关并说明本关怎样承接"
    else:
        prev_lesson_desc = "(这是第一课, 没有上一课, 直接进入正题)"
        lesson_opening_title = "从这里开始"
        lesson_opening_rule = (
            "这是第一课，不得出现“上一课我们”或虚构前置课程。"
            "用 1-2 句话说明为什么从这个概念开始，以及它会给后续路线打下什么基础。"
        )
        lesson_bridge_sequence = "说明为什么课程从这里开始"

    template = (
        debrief_prompter.CURRICULUM_LESSON_DETAIL_PROMPT
        if language.name == "Python"
        else debrief_prompter.MULTILANGUAGE_CURRICULUM_LESSON_DETAIL_PROMPT
    )
    output_taught_flag = (
        f"✅ 用户已经学过 {language.output_markers[0]}，可以用它展示真实结果"
        if output_taught
        else f"❌ 用户还没学过 {language.output_markers[0]}；先用 describe_state 描述执行后的状态"
    )
    prompt = template.format(
        lesson_id=spec.id,
        lesson_title=spec.title,
        part=spec.part,
        concept_refs=this_lesson_concepts,
        taught_so_far=taught_so_far_str,
        print_taught_flag=(
            "✅ 用户已经学过 print, 例题 1 (predict_output) 的 code **必须** 包含 print() 调用并产生真实输出"
            if output_taught
            else "❌ 用户**还没学过 print()**. 例题 1 不能用 print, 改成 type=\"describe_state\" 让用户用中文描述变量执行后装的是什么"
        ),
        output_taught_flag=output_taught_flag,
        prev_lesson_desc=prev_lesson_desc,
        lesson_opening_title=lesson_opening_title,
        lesson_opening_rule=lesson_opening_rule,
        lesson_bridge_sequence=lesson_bridge_sequence,
        user_code_refs_json=code_refs_for_prompt,
        mastered_list=", ".join(mastered[:10]) or "(无)",
        learning_list=", ".join(learning[:10]) or "(无)",
        pending_list=", ".join(pending[:10]) or "(无)",
        language_name=language.name,
        language_basics=language.basics,
        language_advanced=language.advanced,
        language_syntax_note=language.syntax_note,
        code_fence=language.code_fence,
        exercise_runtime_contract=exercise_generation_contract(language.name),
    )
    # 把代码片段附加到 user message 末尾
    from .teaching_policy import teaching_voice_block
    user_msg = (
        teaching_voice_block(surface="课程节点讲解")
        + "\n\n"
        + prompt
        + "\n\n【lesson 涉及的真实代码片段】\n"
        + ("\n\n".join(code_snippets) or "(无)")
        + _structured_output_budget(router, stage="lesson_detail")
    )

    display_model = model_display_name(router.config.model)
    is_first_lesson = bool(
        curriculum.skeleton and curriculum.skeleton[0].id == lesson_id
    )
    request_message = user_msg
    detail = LessonDetail()
    deadline = (
        asyncio.get_running_loop().time()
        + _generation_stage_timeout_seconds("lesson_detail")
    )
    for attempt in range(1, 4):
        data, raw = await _await_generation_call(
            lambda: _request_lesson_detail_json(
                router,
                request_message,
                progress=progress,
                display_model=display_model,
                lesson_id=lesson_id,
                lesson_title=spec.title,
                attempt=attempt,
            ),
            stage="lesson_detail",
            deadline=deadline,
        )
        detail = _lesson_detail_from_data(data or {}, language.name)
        _ground_generated_lesson_detail(
            detail,
            spec,
            project_path=curriculum.project_path,
            language=curriculum.language,
        )
        _repair_unanswered_reused_transfer(
            detail,
            spec,
            curriculum.project_path,
        )
        converted = _convert_blocked_runtime_checks_to_read_only_mcq(detail)
        structural_issues = []
        if raw and not _raw_contains_complete_json_object(raw):
            structural_issues.append(
                "节点 JSON 输出中途截断，必须重新生成完整对象"
            )
        report = assess_payload(
            data,
            model=str(router.config.model or ""),
            stage="lesson_detail",
            required_keys=("content_md", "exercises"),
            semantic_issues=structural_issues + (
                lesson_detail_quality_issues(
                    detail,
                    spec,
                    is_first_lesson=is_first_lesson,
                    output_taught=(
                        output_taught if language.name == "Python" else None
                    ),
                )
                if data
                else []
            ),
        )
        if report.passed:
            if converted:
                converted_label = "、".join(
                    f"练习 {index}（{blocked}）"
                    for index, blocked in converted
                )
                logger.warning(
                    "lesson {} 的 {} 已转为只读判断题并通过完整教学验收",
                    lesson_id,
                    converted_label,
                )
                _emit_progress(
                    progress,
                    task="lesson_detail",
                    active_index=2,
                    title="受限练习已转换为只读判断题",
                    message=(
                        f"{converted_label} 不会在本机执行；课程正文、项目证据和"
                        "检查点结构已重新验收。"
                    ),
                    model=router.config.model,
                    lesson_id=lesson_id,
                )
            break

        issues = list(report.issues)
        if attempt == 3:
            if raw:
                _dump_raw_for_debug(
                    f"lesson_detail_{lesson_id}_final",
                    str(router.config.model or ""),
                    raw,
                )
            logger.warning(
                "lesson {} 两次自动重做后仍未达标: {}",
                lesson_id,
                "; ".join(issues),
            )
            return None

        logger.warning(
            "lesson {} {}: {}",
            lesson_id,
            (
                "教学质量未达标，自动重做"
                if attempt == 1
                else "第一次自动重做仍未达标，最后重试"
            ),
            "; ".join(issues),
        )
        _emit_progress(
            progress,
            task="lesson_detail",
            active_index=2,
            title=(
                "教学质量校验未通过，正在自动重做"
                if attempt == 1
                else "自动重做仍未通过，正在最后重试"
            ),
            message="；".join(issues[:3]),
            model=router.config.model,
            lesson_id=lesson_id,
        )
        request_message = build_repair_prompt(user_msg, report)
        if raw and not _raw_contains_complete_json_object(raw):
            request_message += (
                "\n\n【上次输出中断】\n"
                "上次响应在 JSON 闭合前结束。不要续写残片；从头返回一个更短、"
                "字段齐全且括号完整的新 JSON 对象。"
            )

    curriculum.details[lesson_id] = detail
    _emit_progress(
        progress,
        task="lesson_detail",
        active_index=3,
        title="正在写回节点缓存",
        message=f"{spec.title} 已生成，正在写回复盘路线缓存。",
        lesson_id=lesson_id,
    )
    if persist:
        save_curriculum(curriculum)
    return detail


# =============== 阶段 C: 判分 ===============

# =============== 阶段 D: 答错重出同型题 (Task C) ===============

def _compute_taught_so_far(curriculum: "Curriculum", lesson_id: str) -> list[str]:
    """跟 generate_lesson_detail 一致: 截止本课用户应该学过的概念 (含本课新教)."""
    taught: list[str] = []
    spec_self = None
    for s in curriculum.skeleton:
        if s.id == lesson_id:
            spec_self = s
            break
        taught.extend(s.concept_refs)
    if spec_self is not None:
        # 本课自己新教的也算 taught_so_far (用户已经看过讲解了)
        taught.extend(spec_self.concept_refs)
    # 去重保序
    seen = set()
    out = []
    for c in taught:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


async def _try_retry_one(
    router: LLMRouter,
    prompt: str,
    model: str | None,
    max_tokens: int,
    progress: ProgressCallback | None = None,
    lesson_id: str | None = None,
) -> tuple[dict | None, str]:
    """单次 LLM 调用 + JSON 解析. model=None 走 router 默认 (config.model)."""
    chunks: list[str] = []
    active_model = model or router.config.model
    display_model = model_display_name(active_model)
    _emit_progress(
        progress,
        task="retry",
        active_index=1,
        title=f"正在连接 {display_model}",
        message=f"{display_model} 正在根据错题生成同型新题。",
        model=active_model,
        lesson_id=lesson_id,
    )
    total_chars = 0
    try:
        kwargs = {
            "temperature": 0.6,
            "max_tokens": max_tokens,
            "json_mode": True,
        }
        if model:
            kwargs["model"] = model
        async for c in router.ask_with_messages(
            build_generation_messages(
                prompt,
                model=str(active_model or ""),
                stage="retry",
            ),
            retry_callback=_retry_progress_callback(
                progress,
                task="retry",
                active_index=1,
                display_model=display_model,
                lesson_id=lesson_id,
            ),
            **kwargs,
        ):
            chunks.append(c)
            total_chars += len(c or "")
            if len(chunks) == 1 or total_chars % 900 < len(c or ""):
                _emit_progress(
                    progress,
                    task="retry",
                    active_index=1,
                    title=f"{display_model} 正在生成新题",
                    message=f"已接收 {total_chars} 字符, 正在等待完整练习 JSON。",
                    model=active_model,
                    chars=total_chars,
                    lesson_id=lesson_id,
                )
    except Exception as exc:
        raise _model_call_error("retry", exc) from exc
    raw = "".join(chunks)
    _emit_progress(
        progress,
        task="retry",
        active_index=2,
        title="正在解析新题 JSON",
        message=f"{display_model} 输出完成，共 {len(raw)} 字符，正在写入练习队列。",
        model=active_model,
        chars=len(raw),
        lesson_id=lesson_id,
    )
    data = _extract_json(raw)
    return data, raw


# Task C: 答错时, 用 lesson 上下文重出同目标不同证据的新题
# 提供 5 题/lesson 上限的"出题"环节; 上限本身在 controller 强制.
async def generate_retry_exercise(
    router: LLMRouter,
    curriculum: "Curriculum",
    lesson_id: str,
    old_exercise: Exercise,
    user_answer: str,
    grade_feedback: str,
    progress: ProgressCallback | None = None,
    retry_level: int = 1,
) -> Exercise | None:
    """根据 lesson 内容 + 错题 + 用户答案, 出一道同目标不同证据的新题.

    返回 None 表示 LLM 两次都没出合法 JSON, 上层 (controller) 自己降级.
    """
    spec = next((s for s in curriculum.skeleton if s.id == lesson_id), None)
    if spec is None:
        logger.warning("generate_retry_exercise: lesson_id 不存在 {}", lesson_id)
        return None
    _emit_progress(
        progress,
        task="retry",
        active_index=0,
        title="正在读取错题证据",
        message=f"整理 {spec.title} 的旧题、用户答案和反馈, 准备重出题。",
        lesson_id=lesson_id,
    )
    detail = curriculum.details.get(lesson_id)
    lesson_content_md = (detail.content_md if detail else "") or "(本课复盘内容暂缺)"
    # 截断防 token 爆炸 (跟 risks 列表 mitigation 对齐)
    if len(lesson_content_md) > 4000:
        lesson_content_md = lesson_content_md[:4000] + "\n...(后略)"

    taught_so_far = _compute_taught_so_far(curriculum, lesson_id)
    taught_so_far_block = ", ".join(taught_so_far[:30]) or "(空, 这是第一课新教内容)"
    lesson_concepts = canonical_concept_refs(
        old_exercise.concept_refs,
        spec.concept_refs,
    ) or list(spec.concept_refs)
    lesson_concepts_block = ", ".join(lesson_concepts) or "(本关未声明概念)"

    # old_exercise 序列化为 JSON 喂给 LLM
    old_ex_dict = {
        "type": old_exercise.type,
        "intro": old_exercise.intro,
        "code": old_exercise.code,
        "options": list(old_exercise.options or []),
        "expected_output": old_exercise.expected_output,
        "explanation": old_exercise.explanation,
        "concept_refs": list(old_exercise.concept_refs or []),
    }
    old_exercise_json = json.dumps(old_ex_dict, ensure_ascii=False, indent=2)
    ex_type = old_exercise.type or "predict_output"
    language = profile_for_language(curriculum.language)

    prompt = debrief_prompter.CURRICULUM_EXERCISE_RETRY_PROMPT.format(
        lesson_title=spec.title,
        lesson_content_md=lesson_content_md,
        old_exercise_json=old_exercise_json,
        user_answer=(user_answer or "").strip() or "(空)",
        grade_feedback=(grade_feedback or "").strip() or "(无)",
        runtime_evidence_block=runtime_evidence_block(old_exercise, user_answer),
        ex_type=ex_type,
        taught_so_far_block=taught_so_far_block,
        lesson_concepts_block=lesson_concepts_block,
        language_name=language.name,
        language_syntax_note=language.syntax_note,
    )
    from .teaching_policy import teaching_voice_block
    level = max(1, int(retry_level))
    if level >= 4:
        support = (
            "这是连续卡住后的微练习。只验证一个代码行为；缩短代码，去掉无关分支，"
            "最多保留两个选项，并在 intro 给一个不泄露答案的观察锚点。难度不得提高。"
        )
    elif level >= 2:
        support = (
            "用户已经连续卡住。保持同一知识目标，但缩短代码和问题范围，减少干扰项，"
            "在 intro 明确只需要观察哪一个行为。不要泄露答案，难度不得提高。"
        )
    else:
        support = "这是第一次再练。保持同型同难度和同一知识目标，只更换代码证据。"
    prompt = (
        teaching_voice_block(surface="错题再练")
        + f"\n\n【低挫败支持档位 {level}】{support}\n\n"
        + prompt
    )

    primary_model = _fast_model_for(router)
    data, raw = await _try_retry_one(router, prompt, primary_model, 3000, progress, lesson_id)
    report = assess_payload(
        data,
        model=str(primary_model or router.config.model or ""),
        stage="retry",
        required_keys=(
            "type", "intro", "code", "expected_output", "hint",
            "explanation", "concept_refs",
        ),
        semantic_issues=(
            retry_exercise_quality_issues(
                data,
                old_exercise,
                expected_type=ex_type,
                retry_level=level,
                lesson_concepts=lesson_concepts,
            ) if data else ()
        ),
    )
    if not report.passed:
        _dump_raw_for_debug("retry_primary", primary_model, raw)
        logger.warning("retry exercise 教学质量未通过，正在用所选链路修复: {}", "; ".join(report.issues))
        fallback_name = model_display_name(router.config.model)
        _emit_progress(
            progress,
            task="retry",
            active_index=1,
            title=f"{fallback_name} 正在重做修复题",
            message="新题没有通过教学质量校验，正在缩小范围并重新生成。",
            model=router.config.model,
            lesson_id=lesson_id,
        )
        repair_prompt = build_repair_prompt(prompt, report)
        data, raw2 = await _try_retry_one(router, repair_prompt, None, 3000, progress, lesson_id)
        repaired_report = assess_payload(
            data,
            model=str(router.config.model or ""),
            stage="retry",
            required_keys=(
                "type", "intro", "code", "expected_output", "hint",
                "explanation", "concept_refs",
            ),
            semantic_issues=(
                retry_exercise_quality_issues(
                    data,
                    old_exercise,
                    expected_type=ex_type,
                    retry_level=level,
                    lesson_concepts=lesson_concepts,
                ) if data else ()
            ),
        )
        if not repaired_report.passed:
            _dump_raw_for_debug("retry_pro_fallback", router.config.model, raw2)
            logger.error("retry exercise 两次教学验收均失败: {}", "; ".join(repaired_report.issues))
            return None

    try:
        new_type = data.get("type") or ex_type
        opts_raw = data.get("options") or []
        options = [str(o) for o in opts_raw if o] if isinstance(opts_raw, list) else []
        new_ex = Exercise(
            type=new_type,
            intro=str(data.get("intro", "")),
            code=str(data.get("code", "")),
            expected_output=str(data.get("expected_output", "")),
            hint=str(data.get("hint", "")),
            explanation=str(data.get("explanation", "")),
            options=options,
            concept_refs=canonical_concept_refs(
                data.get("concept_refs", []),
                spec.concept_refs,
            ),
            language=old_exercise.language,
        )
        _emit_progress(
            progress,
            task="retry",
            active_index=2,
            title="新题已写回练习队列",
            message=f"{spec.title} 已追加一道 {new_type} 新题。",
            lesson_id=lesson_id,
        )
        return new_ex
    except (TypeError, ValueError) as e:
        logger.warning("retry exercise 实例化 Exercise 失败: {}", e)
        return None


def build_local_repair_exercise(
    old_exercise: Exercise,
    user_answer: str,
) -> Exercise | None:
    """Build a grounded two-choice repair when model output fails validation."""
    expected = " ".join(str(old_exercise.expected_output or "").split())
    if not expected:
        return None
    answer = " ".join(str(user_answer or "").split())
    if not answer:
        answer = "当前回答没有给出可核对的结果"
    if answer.casefold() == expected.casefold():
        answer = "当前回答的推理过程仍缺少代码证据"

    def _choice(value: str) -> str:
        return value if len(value) <= 180 else value[:179].rstrip() + "…"

    expected = _choice(expected)
    answer = _choice(answer)
    expected_first = (
        hashlib.sha256(
            f"{old_exercise.code}\0{expected}\0{answer}".encode("utf-8")
        ).digest()[0]
        % 2
        == 0
    )
    ordered = [expected, answer] if expected_first else [answer, expected]
    correct_label = "A" if expected_first else "B"
    explanation = str(old_exercise.explanation or "").strip()
    if not explanation:
        explanation = (
            "先按代码顺序逐行定位变化，再对照最后留下的值、返回值或输出，"
            "所以应选择能被当前代码直接支持的结果。"
        )
    return Exercise(
        type="mcq",
        intro=(
            "先把问题缩到一个判断：按当前代码的执行顺序，"
            "下面哪个结果能被题目证据直接支持？"
        ),
        code=str(old_exercise.code or "").strip(),
        expected_output=correct_label,
        hint="先逐行看发生了什么，再检查最后留下的值、返回值或输出。",
        explanation=explanation,
        options=[
            f"A. {ordered[0]}",
            f"B. {ordered[1]}",
        ],
        checkpoint_role="repair",
        concept_refs=list(old_exercise.concept_refs or []),
        language=old_exercise.language,
    )


# 中文 IME 标点 → 英文直标点. 这里不用于放水判 correct, 只用于判断
# "思路对了但用了中文标点" 这种真实代码会语法错误的教学场景.
_CN_TO_EN_PUNCT = str.maketrans({
    "“": '"', "”": '"',  # 弯双引号 " "
    "‘": "'", "’": "'",  # 弯单引号 ' '
    "，": ",",                  # 中文逗号 ,
    "。": ".",                  # 中文句号 。
    "：": ":",                  # 中文冒号 :
    "；": ";",                  # 中文分号 ;
    "？": "?",                  # 中文问号 ?
    "！": "!",                  # 中文感叹号 !
    "（": "(",                  # 中文左括号 (
    "）": ")",                  # 中文右括号 )
    "【": "[",                  # 中文左方括号 【
    "】": "]",                  # 中文右方括号 】
    "｛": "{",                  # 全角左花括号 {
    "｝": "}",                  # 全角右花括号 }
    "　": " ",                  # 全角空格 → 半角空格
})


def _normalize_cn_punct(s: str) -> str:
    """规范化中文 IME 标点 → 英文直标点. 不动其他字符."""
    return s.translate(_CN_TO_EN_PUNCT)


_CN_PUNCT_NAMES = {
    "“": '双引号 "', "”": '双引号 "',
    "‘": "单引号 '", "’": "单引号 '",
    "，": "逗号 ,", "。": "句号 .", "：": "冒号 :", "；": "分号 ;",
    "？": "问号 ?", "！": "感叹号 !",
    "（": "左括号 (", "）": "右括号 )",
    "【": "左方括号 [", "】": "右方括号 ]",
    "｛": "左花括号 {", "｝": "右花括号 }",
    "　": "全角空格",
}


def _detect_cn_punct(s: str) -> str:
    """返回用户答案里出现的中文标点的友好描述。"""
    seen: list[str] = []
    seen_set: set[str] = set()
    for ch in s:
        name = _CN_PUNCT_NAMES.get(ch)
        if name and name not in seen_set:
            seen.append(name)
            seen_set.add(name)
    if not seen:
        return ""
    return "中文" + " / ".join(seen)


async def grade_exercise(
    router: LLMRouter,
    exercise: Exercise,
    user_answer: str,
    progress: ProgressCallback | None = None,
) -> tuple[str, str]:
    """返回 (grade, feedback). grade ∈ correct / partial / wrong. 失败 fallback 字符串比对."""
    # 先做最简字符串相等兜底, 之后用 LLM 精判
    ua = (user_answer or "").strip()
    ea = (exercise.expected_output or "").strip()
    grading_answer = ua
    grading_expected = ea
    if exercise.type == "predict_output":
        grading_expected = grading_expected.replace("\r\n", "\n")
        grading_answer = grading_answer.replace("\r\n", "\n")
        if "\n" in grading_expected:
            grading_answer = grading_answer.replace("\\n", "\n")
    if grading_answer == grading_expected:
        _emit_progress(
            progress,
            task="grade",
            active_index=2,
            title="本地判分已命中",
            message="答案与预期输出完全一致，不需要请求远程模型。",
        )
        from .teaching_policy import local_grade_feedback
        return "correct", local_grade_feedback("correct")
    language = profile_for_language(exercise.language)
    # 中文 IME 标点检测: 如果用户答案归一化后跟期望相等 = 仅差在中文标点。
    # 主流编程语言都不能把中文引号 / 中文逗号当作代码标点。
    ua_norm = _normalize_cn_punct(grading_answer)
    ea_norm = _normalize_cn_punct(grading_expected)
    if ua_norm == ea_norm and grading_answer != ua_norm:
        problems = _detect_cn_punct(ua)
        _emit_progress(
            progress,
            task="grade",
            active_index=2,
            title="本地标点检查已命中",
            message=f"发现 {problems}，不需要请求远程模型。",
        )
        return "wrong", (
            f"思路对了，但你用了中文标点 {problems}。真实 {language.name} 代码里这些会造成"
            "语法错误（常见提示是 SyntaxError）。切到英文输入法，用英文标点重做一次。"
        )

    prompt = debrief_prompter.CURRICULUM_GRADE_PROMPT.format(
        exercise_type=exercise.type,
        exercise_intro=exercise.intro,
        exercise_options="\n".join(exercise.options) or "(无)",
        exercise_code=exercise.code,
        code_fence=language.code_fence,
        language_name=language.name,
        expected_output=ea,
        user_answer=grading_answer,
    )
    from .teaching_policy import teaching_voice_block
    prompt = teaching_voice_block(surface="练习判分反馈") + "\n\n" + prompt
    chunks: list[str] = []
    grade_model = _fast_model_for(router)
    display_model = model_display_name(grade_model)
    _emit_progress(
        progress,
        task="grade",
        active_index=1,
        title=f"正在连接 {display_model}",
        message=f"{display_model} 正在对照预期输出判断答案。",
        model=grade_model,
    )
    total_chars = 0
    try:
        # DeepSeek 路由走快速模型；其他供应商保持用户选择的模型。
        async for c in router.ask_with_messages(
            [{"role": "user", "content": prompt}],
            model=grade_model,
            temperature=0.2,
            max_tokens=2000,
            json_mode=True,
            retry_callback=_retry_progress_callback(
                progress,
                task="grade",
                active_index=1,
                display_model=display_model,
            ),
        ):
            chunks.append(c)
            total_chars += len(c or "")
            if len(chunks) == 1 or total_chars % 500 < len(c or ""):
                _emit_progress(
                    progress,
                    task="grade",
                    active_index=1,
                    title=f"{display_model} 正在返回判分反馈",
                    message=f"已接收 {total_chars} 字符, 等待完整 feedback JSON。",
                    model=grade_model,
                    chars=total_chars,
                )
    except Exception as exc:
        raise _model_call_error("grade", exc) from exc

    raw = "".join(chunks)
    _emit_progress(
        progress,
        task="grade",
        active_index=2,
        title="正在解析判分反馈",
        message=f"{display_model} 输出完成，共 {len(raw)} 字符。",
        model=grade_model,
        chars=len(raw),
    )
    data = _extract_json(raw)
    if not isinstance(data, dict):
        raise _invalid_model_response("grade", "判分模型")
    grade = str(data.get("grade") or "").strip().lower()
    feedback = str(data.get("feedback") or "").strip()
    if grade not in ("correct", "partial", "wrong") or not feedback:
        raise _invalid_model_response("grade", "判分模型")
    return grade, feedback

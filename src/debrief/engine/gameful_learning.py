"""Pure gameful-learning state decisions, independent from Qt rendering."""
from __future__ import annotations

import ast
from dataclasses import dataclass
import re

from .exercise_sandbox import exercise_runtime_support, exercise_syntax_issue


NODE_STATES = {
    "locked-risk",
    "available",
    "observing",
    "predicting",
    "validating",
    "repairing",
    "verified",
    "archived",
    "review_due",
}

@dataclass(frozen=True)
class MicroGoal:
    state: str
    label: str
    action: str
    support_level: int = 0


@dataclass(frozen=True)
class CheckpointProgress:
    total: int
    resolved: int
    transfer_required: bool = False
    transfer_verified: bool = False
    transfer_missing: bool = False
    runtime_pending: int = 0
    runtime_failed: int = 0

    @property
    def pending(self) -> int:
        return max(0, self.total - self.resolved)

    @property
    def complete(self) -> bool:
        return (
            self.total > 0
            and self.resolved == self.total
            and (not self.transfer_required or self.transfer_verified)
        )


@dataclass(frozen=True)
class CourseQuestBrief:
    lesson_id: str
    title: str
    position: int
    total: int
    part: int
    estimated_minutes: int
    concepts: tuple[str, ...]
    evidence_count: int
    state: str
    micro_goal: str
    action_label: str


@dataclass(frozen=True)
class ProjectCourseStatus:
    phase: str
    action_label: str
    status_label: str
    detail: str
    position: int = 0
    total: int = 0
    lesson_id: str = ""


@dataclass(frozen=True)
class DailyQuestSignal:
    completed: int
    target: int
    done: bool
    title: str
    body: str
    progress_label: str
    streak_label: str
    tone: str


@dataclass(frozen=True)
class QuestBeat:
    """One visible story beat in a lesson run."""

    kind: str
    eyebrow: str
    title: str
    body: str
    tone: str
    duration_ms: int
    stage_details: tuple[str, str, str] = ()
    stage_labels: tuple[str, str, str] = ()
    action_label: str = ""


def daily_quest_signal(progress: dict | None = None) -> DailyQuestSignal:
    """Turn persisted daily progress into one low-pressure learning cue."""
    values = progress or {}
    completed = max(0, int(values.get("completed") or 0))
    target = max(1, int(values.get("target") or 1))
    done = bool(values.get("done")) or completed >= target
    streak = max(0, int(values.get("current_streak") or 0))
    visible_completed = min(completed, target)
    if done:
        title = "今日路线已点亮"
        body = "一次真实验证已归档；今天停在这里也算完成。"
        tone = "complete"
    else:
        remaining = max(1, target - visible_completed)
        title = "今天只推进一个检查点" if target == 1 else f"今天再完成 {remaining} 个检查点"
        body = "完成一次预测或代码验证，点亮今天的路线。"
        tone = "active"
    return DailyQuestSignal(
        completed=visible_completed,
        target=target,
        done=done,
        title=title,
        body=body,
        progress_label=f"{visible_completed}/{target}",
        streak_label=f"连续 {streak} 天" if streak else "从今天开始",
        tone=tone,
    )


@dataclass(frozen=True)
class ExecutionTrace:
    """One evidence-bound comparison shown after a checkpoint is graded."""

    grade: str
    prediction: str
    validated_result: str
    divergence: str
    explanation: str
    next_action: str
    source_label: str
    tone: str
    runtime_status: str
    runtime_label: str
    code_lines: tuple[str, ...] = ()
    scene_kind: str = "flow"
    scene_label: str = "执行路径"
    scene_cues: tuple[str, ...] = ()


@dataclass(frozen=True)
class RuntimeReceipt:
    """Bounded evidence returned by the local exercise sandbox."""

    status: str
    output: str
    detail: str
    elapsed_ms: int


def _compact_trace_value(value: str, *, fallback: str, limit: int = 180) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return fallback
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _first_text_divergence(prediction: str, result: str) -> str:
    predicted_lines = prediction.split("\n")
    result_lines = result.split("\n")
    for line_index in range(max(len(predicted_lines), len(result_lines))):
        predicted_line = predicted_lines[line_index] if line_index < len(predicted_lines) else ""
        result_line = result_lines[line_index] if line_index < len(result_lines) else ""
        if predicted_line == result_line:
            continue
        shared = min(len(predicted_line), len(result_line))
        column = next(
            (index for index in range(shared) if predicted_line[index] != result_line[index]),
            shared,
        )
        return f"第 {line_index + 1} 行第 {column + 1} 个字符开始不同"
    return "未发现文本分岔"


def _runtime_error_summary(stderr: str) -> str:
    lines = [line.strip() for line in str(stderr or "").splitlines() if line.strip()]
    return _compact_trace_value(
        lines[-1] if lines else "",
        fallback="运行没有返回错误说明",
        limit=180,
    )


def _trace_code_lines(code: str, *, limit: int = 4) -> tuple[str, ...]:
    """Keep a few meaningful source lines for the visible execution route."""
    lines: list[str] = []
    for raw in str(code or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        lines.append(_compact_trace_value(line, fallback="", limit=54))
        if len(lines) >= max(1, limit):
            break
    return tuple(lines)


_SCENE_LABELS = {
    "state": "状态变化",
    "branch": "条件分岔",
    "loop": "循环回路",
    "call": "调用传递",
    "flow": "执行路径",
}


def _node_text(node: ast.AST, *, fallback: str) -> str:
    try:
        value = ast.unparse(node)
    except (AttributeError, ValueError, TypeError):
        value = fallback
    return _compact_trace_value(value, fallback=fallback, limit=34)


def _python_scene(code: str) -> tuple[str, tuple[str, ...]] | None:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, TypeError):
        return None

    control_nodes: list[tuple[int, str, ast.AST]] = []
    state_nodes: list[ast.AST] = []
    call_nodes: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While, ast.comprehension)):
            control_nodes.append((int(getattr(node, "lineno", 10**6)), "loop", node))
        elif isinstance(node, (ast.If, ast.IfExp, ast.Match)):
            control_nodes.append((int(getattr(node, "lineno", 10**6)), "branch", node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            state_nodes.append(node)
        elif isinstance(node, (ast.Call, ast.Await)):
            call_nodes.append(node)

    if control_nodes:
        _, kind, node = min(control_nodes, key=lambda item: (item[0], item[1] != "loop"))
        if kind == "loop":
            if isinstance(node, (ast.For, ast.AsyncFor)):
                cue = f"{_node_text(node.target, fallback='item')} in {_node_text(node.iter, fallback='items')}"
            elif isinstance(node, ast.While):
                cue = f"while {_node_text(node.test, fallback='条件')}"
            else:
                cue = "逐项产生结果"
        elif isinstance(node, ast.Match):
            cue = f"match {_node_text(node.subject, fallback='值')}"
        else:
            cue = f"if {_node_text(node.test, fallback='条件')}"
        return kind, (cue,)

    if state_nodes:
        cues: list[str] = []
        for node in sorted(state_nodes, key=lambda item: int(getattr(item, "lineno", 10**6)))[:3]:
            if isinstance(node, ast.Assign):
                target = _node_text(node.targets[0], fallback="value")
                value = _node_text(node.value, fallback="新值")
                cues.append(f"{target} <- {value}")
            elif isinstance(node, ast.AnnAssign):
                cues.append(
                    f"{_node_text(node.target, fallback='value')} <- "
                    f"{_node_text(node.value, fallback='新值') if node.value is not None else '待赋值'}"
                )
            elif isinstance(node, ast.AugAssign):
                operator = {
                    ast.Add: "+=", ast.Sub: "-=", ast.Mult: "*=", ast.Div: "/=",
                }.get(type(node.op), "更新")
                cues.append(
                    f"{_node_text(node.target, fallback='value')} {operator} "
                    f"{_node_text(node.value, fallback='增量')}"
                )
            elif isinstance(node, ast.NamedExpr):
                cues.append(
                    f"{_node_text(node.target, fallback='value')} <- "
                    f"{_node_text(node.value, fallback='新值')}"
                )
        return "state", tuple(cues)

    if call_nodes:
        cues: list[str] = []
        for node in sorted(call_nodes, key=lambda item: int(getattr(item, "lineno", 10**6))):
            call = node.value if isinstance(node, ast.Await) else node
            if not isinstance(call, ast.Call):
                continue
            name = _node_text(call.func, fallback="函数") + "()"
            if name not in cues:
                cues.append(name)
            if len(cues) >= 3:
                break
        return "call", tuple(cues)
    return "flow", ()


def _code_scene(code: str) -> tuple[str, str, tuple[str, ...]]:
    """Describe source structure without claiming which path executed."""
    text = str(code or "").strip()
    if not text:
        return "flow", _SCENE_LABELS["flow"], ()
    detected = _python_scene(text)
    if detected is not None:
        kind, cues = detected
        return kind, _SCENE_LABELS[kind], cues

    if re.search(r"\b(for|while)\b\s*(?:\(|\w)|\.forEach\s*\(", text, re.IGNORECASE):
        kind = "loop"
    elif re.search(r"\b(if|else if|switch|case)\b\s*(?:\(|\w|:)", text, re.IGNORECASE):
        kind = "branch"
    elif re.search(r"\b(?:const|let|var)\s+[$A-Za-z_]\w*\s*=|(?<![=!<>])=(?!=)", text):
        kind = "state"
    elif re.search(r"[$A-Za-z_]\w*(?:\.[$A-Za-z_]\w*)*\s*\(", text):
        kind = "call"
    else:
        kind = "flow"
    cue = next((line.strip() for line in text.splitlines() if line.strip()), "")
    cues = (_compact_trace_value(cue, fallback="", limit=34),) if cue else ()
    return kind, _SCENE_LABELS[kind], cues


def build_runtime_receipt(
    *,
    exit_code: int,
    stdout: str,
    stderr: str,
    elapsed_ms: int,
) -> RuntimeReceipt:
    """Normalize a sandbox result without leaking an unbounded traceback."""
    elapsed = max(0, int(elapsed_ms or 0))
    out = _compact_trace_value(stdout, fallback="（没有标准输出）", limit=220)
    error = _runtime_error_summary(stderr)
    if exit_code == 0 and not str(stderr or "").strip():
        return RuntimeReceipt("passed", out, f"安全沙箱通过 · {elapsed}ms", elapsed)
    if exit_code == -1:
        return RuntimeReceipt("timeout", error, f"安全沙箱超时 · {elapsed}ms", elapsed)
    if exit_code in {125, 126}:
        return RuntimeReceipt("blocked", error, "安全沙箱未执行", elapsed)
    if exit_code == 130:
        return RuntimeReceipt("cancelled", error, "安全运行已取消", elapsed)
    return RuntimeReceipt(
        "failed",
        error,
        f"安全沙箱退出码 {int(exit_code)} · {elapsed}ms",
        elapsed,
    )


def build_execution_trace(
    *,
    exercise_type: str,
    user_answer: str,
    expected_output: str,
    grade: str,
    feedback: str = "",
    explanation: str = "",
    source_label: str = "课程模型 + 项目证据",
    runtime_receipt: RuntimeReceipt | None = None,
    code: str = "",
) -> ExecutionTrace:
    """Build an honest causal receipt without claiming unexecuted code ran."""
    normalized_grade = str(grade or "").strip().lower()
    prediction = _compact_trace_value(user_answer, fallback="未记录预测")
    result = _compact_trace_value(expected_output, fallback="无输出")
    kind = str(exercise_type or "predict_output").strip().lower()
    runtime_status = runtime_receipt.status if runtime_receipt is not None else ""
    runtime_label = runtime_receipt.detail if runtime_receipt is not None else ""
    runtime_verified = runtime_status == "passed"
    if runtime_verified and kind == "predict_output":
        result = runtime_receipt.output
        source_label = "安全沙箱 + 课程模型 + 项目证据"
    elif runtime_verified:
        source_label = "安全沙箱 + 课程模型 + 项目证据"
    elif runtime_status in {"failed", "timeout"} and kind == "predict_output":
        result = runtime_receipt.output
        source_label = "安全沙箱 + 课程模型 + 项目证据"
    elif runtime_status == "blocked" and kind == "predict_output":
        result = "安全沙箱未执行"

    if normalized_grade == "correct":
        if (
            runtime_verified
            and kind == "predict_output"
            and _first_text_divergence(prediction, result) == "未发现文本分岔"
        ):
            divergence = "安全沙箱输出一致 · 预测已被执行证实"
        elif runtime_verified and kind == "describe_state":
            divergence = "课程判分通过 · 代码已在安全沙箱执行"
        elif runtime_verified:
            divergence = "课程判分通过 · 沙箱输出已记录"
        else:
            divergence = "课程判分通过 · 含义与证据一致"
        next_action = "解释为什么成立，再继续下一项"
        tone = "success"
    elif kind == "mcq":
        divergence = f"你的选择 {prediction} · 课程证据指向 {result}"
        next_action = "回到选项依据，修复第一个错误判断"
        tone = "repair"
    elif kind in {"predict_output", "cloze"}:
        divergence = _first_text_divergence(prediction, result)
        next_action = "只修复第一处分岔，再完成一个更小检查点"
        tone = "repair"
    else:
        divergence = "解释链与项目证据之间仍缺少一个连接"
        next_action = "补上缺失的因果连接，再重新验证"
        tone = "repair"

    if normalized_grade == "correct" and runtime_status == "blocked":
        divergence = "概念判断已通过 · 代码示例被安全策略拦截"
        next_action = "正在换成不访问系统资源的最小验证题"
        tone = "runtime-repair"
    elif runtime_status in {"failed", "timeout"}:
        divergence = "安全运行在产生预期输出前停止"
        next_action = "保留当前判断，换成可运行代码后再验证"
        tone = "repair"
    elif runtime_status == "blocked":
        divergence = "安全策略阻止了这段代码自动运行"
        next_action = "保留当前判断，改用不访问系统资源的最小例子"
        tone = "repair"

    detail = _compact_trace_value(
        explanation or feedback,
        fallback="课程验证已经完成，沿上方轨迹继续。",
        limit=260,
    )
    scene_kind, scene_label, scene_cues = _code_scene(code)
    return ExecutionTrace(
        grade=normalized_grade or "unknown",
        prediction=prediction,
        validated_result=result,
        divergence=divergence,
        explanation=detail,
        next_action=next_action,
        source_label=_compact_trace_value(source_label, fallback="课程验证", limit=80),
        tone=tone,
        runtime_status=runtime_status,
        runtime_label=runtime_label,
        code_lines=_trace_code_lines(code),
        scene_kind=scene_kind,
        scene_label=scene_label,
        scene_cues=scene_cues,
    )


def lesson_concept_label(value: object) -> str:
    """Return a learner-facing label without changing persisted concept keys."""
    raw = str(value or "").strip()
    return {
        "entry_point": "项目启动入口",
    }.get(raw.casefold(), raw or "代码行为")


def lesson_story_beat(lesson: object, *, position: int, total: int) -> QuestBeat:
    """Build a short project-specific opening without another model request."""
    title = str(getattr(lesson, "title", "") or "当前关卡")
    refs = list(getattr(lesson, "user_code_refs", []) or [])
    concepts = [str(value) for value in (getattr(lesson, "concept_refs", []) or []) if value]
    evidence = f"{len(refs)} 处项目证据" if refs else "当前概念"
    concept = lesson_concept_label(concepts[0] if concepts else "")
    location = " / ".join(
        str(getattr(ref, "file", "") or "").strip()
        for ref in refs[:1]
        if str(getattr(ref, "file", "") or "").strip()
    )
    trail = (
        f"线索藏在 {location}。"
        if location
        else "当前项目索引还没有提供可定位的文件行号。"
    )
    return QuestBeat(
        kind="story_intro",
        eyebrow=f"MISSION {max(1, position):02d} / {max(1, total):02d}",
        title=title,
        body=(
            f"{trail} 这次不背定义：先沿 {evidence}追踪「{concept}」"
            "在这条路径里实际做了什么，"
            "再用一次最小实验证明判断，让结果点亮下一段路线。"
        ),
        tone="focus",
        duration_ms=1800,
    )


def quest_beat_for_grade(
    grade: str,
    *,
    correct_chain: int = 0,
    support_level: int = 0,
    repaired: bool = False,
) -> QuestBeat:
    """Translate grading into one calm, motivating, state-driven beat."""
    normalized = (grade or "").strip().lower()
    if normalized == "correct":
        if repaired:
            return QuestBeat(
                "repair_complete", "ROUTE RESTORED", "断点已接回",
                "你没有绕过错误，而是把原因真正修通了。下一段证据已经亮起。",
                "success", 1900,
            )
        if correct_chain >= 3:
            return QuestBeat(
                "correct_chain", f"CHAIN {correct_chain:02d}", "连续验证成立",
                "判断、证据和结果连续对上了。漂亮，这已经不是碰运气。",
                "bright", 2200,
            )
        return QuestBeat(
            "checkpoint_clear", "EVIDENCE LOCKED", "这一点，你证实了",
            "项目里的真实行为已经和你的判断对齐。继续沿证据往前。",
            "success", 1700,
        )
    if normalized == "partial":
        return QuestBeat(
            "repair_open", "REPAIR ROUTE", "方向对了，只差一个连接",
            "答案不会清零。下一题只聚焦刚才缺失的那一步。",
            "repair", 1350,
        )
    return QuestBeat(
        "repair_open", "REPAIR ROUTE", "这里值得慢半拍",
        "失败不会把你踢出关卡。我们缩小范围，只验证一个行为。"
        if support_level >= 2 else "先保留这次判断，再从代码证据里找出分岔点。",
        "repair", 1350,
    )


def lesson_settlement_beat(
    lesson: object,
    *,
    exercises: list[object] | tuple[object, ...] = (),
    xp: int = 0,
    course_complete: bool = False,
    next_title: str = "",
) -> QuestBeat:
    refs = list(getattr(lesson, "user_code_refs", []) or [])
    concepts = [str(value) for value in (getattr(lesson, "concept_refs", []) or []) if value]
    proof = f"{len(refs)} 处项目证据" if refs else "本关练习证据"
    learned = " / ".join(lesson_concept_label(value) for value in concepts[:2])
    learned = learned or "当前代码行为"
    evidence_detail = proof
    if refs:
        first_ref = refs[0]
        source_file = str(getattr(first_ref, "file", "") or "")
        source_name = re.split(r"[\\/]", source_file)[-1] or "项目代码"
        lines = list(getattr(first_ref, "lines", []) or [])
        line_label = f":L{max(1, int(lines[0]))}" if lines else ""
        evidence_detail = f"{source_name}{line_label}"
    next_detail = (
        "整条课程已完成"
        if course_complete
        else (str(next_title).strip() or "下一关已解锁")
    )
    transfer_cue = transfer_checkpoint_evidence(exercises)
    stage_labels = ("EVIDENCE", "MASTERY", "NEXT ROUTE")
    if transfer_cue:
        mastery_detail = f"{learned} · 新场景迁移通过"
    else:
        mastery_detail = learned
    if course_complete:
        body = f"你已经把「{learned}」变成可复用的理解，整条课程路径完成。"
        headline = "路线完整闭环"
        action_label = "查看完成路线"
    else:
        body = f"你已经把「{learned}」变成可复用的理解。"
        headline = "关卡完成"
        action_label = "继续下一关"
    if xp:
        body = f"{body}  +{max(0, int(xp))} XP"
    return QuestBeat(
        "lesson_complete", "MISSION COMPLETE", headline, body,
        "bright", 2400, (evidence_detail, mastery_detail, next_detail), stage_labels,
        action_label,
    )


def review_settlement_beat(lesson: object) -> QuestBeat:
    concepts = [
        str(value)
        for value in (getattr(lesson, "concept_refs", []) or [])
        if value
    ]
    learned = " / ".join(lesson_concept_label(value) for value in concepts[:2])
    learned = learned or "当前代码行为"
    return QuestBeat(
        "review_complete",
        "REVIEW COMPLETE",
        "这段记忆仍然有效",
        f"你再次从项目证据推出了「{learned}」。掌握度已更新，下一次复习会按计划出现。",
        "success",
        2200,
        ("主动回忆", learned, "已安排"),
        ("RECALL", "MASTERY", "NEXT REVIEW"),
        "返回课程地图",
    )


def current_quest_brief(
    lessons: list[object] | tuple[object, ...],
    states: dict[str, dict] | None = None,
) -> CourseQuestBrief | None:
    """Select the one actionable course quest from persisted progress."""
    items = list(lessons or ())
    if not items:
        return None
    by_id = states or {}
    selected: tuple[int, object, str, dict] | None = None
    due_review: tuple[int, object, str, dict] | None = None
    for index, lesson in enumerate(items):
        lesson_id = str(getattr(lesson, "id", "") or "")
        row = dict(by_id.get(lesson_id) or {})
        state = str(row.get("state") or "").strip()
        if not state:
            status = str(getattr(lesson, "status", "pending") or "pending")
            state = "archived" if status == "completed" else "available" if status == "current" else "locked-risk"
        if state == "review_due":
            if due_review is None:
                due_review = (index, lesson, state, row)
            continue
        if state not in {"archived", "locked-risk"}:
            selected = (index, lesson, state, row)
            break
    if selected is None:
        selected = due_review
    if selected is None:
        for index, lesson in enumerate(items):
            if str(getattr(lesson, "status", "pending") or "pending") != "completed":
                lesson_id = str(getattr(lesson, "id", "") or "")
                row = dict(by_id.get(lesson_id) or {})
                selected = (index, lesson, "available", row)
                break
    if selected is None:
        return None

    index, lesson, state, row = selected
    lesson_id = str(getattr(lesson, "id", "") or "")
    support_level = int(row.get("support_level") or 0)
    goal = micro_goal_for(state, support_level=support_level)
    micro_goal = str(row.get("micro_goal") or goal.label).strip()
    if state == "review_due":
        action_label = f"复习第 {index + 1} 关"
    elif state == "available":
        action_label = f"开始第 {index + 1} 关"
    else:
        action_label = f"继续第 {index + 1} 关"
    return CourseQuestBrief(
        lesson_id=lesson_id,
        title=str(getattr(lesson, "title", "") or "当前关卡"),
        position=index + 1,
        total=len(items),
        part=max(1, int(getattr(lesson, "part", 1) or 1)),
        estimated_minutes=max(1, int(getattr(lesson, "estimated_minutes", 5) or 5)),
        concepts=tuple(
            lesson_concept_label(value)
            for value in (getattr(lesson, "concept_refs", []) or [])
            if value
        ),
        evidence_count=len(getattr(lesson, "user_code_refs", []) or []),
        state=goal.state,
        micro_goal=micro_goal,
        action_label=action_label,
    )


def project_course_status(
    lessons: list[object] | tuple[object, ...],
    states: dict[str, dict] | None = None,
    runs: dict[str, dict] | None = None,
) -> ProjectCourseStatus:
    """Summarize the persisted course state before a learner opens a project."""
    items = list(lessons or ())
    if not items:
        return ProjectCourseStatus(
            "new",
            "生成课程",
            "尚未生成",
            "选择后读取项目证据并编排课程",
        )

    by_id = states or {}
    run_by_id = runs or {}
    archived = 0
    for lesson in items:
        lesson_id = str(getattr(lesson, "id", "") or "")
        state = str((by_id.get(lesson_id) or {}).get("state") or "").strip()
        status = str(getattr(lesson, "status", "pending") or "pending")
        if state == "archived" or (not state and status == "completed"):
            archived += 1
    if archived == len(items):
        return ProjectCourseStatus(
            "completed",
            "查看成果",
            "课程已完成",
            f"{len(items)}/{len(items)} 关已归档",
            len(items),
            len(items),
        )

    brief = current_quest_brief(items, by_id)
    if brief is None:
        return ProjectCourseStatus(
            "ready",
            "查看课程",
            "课程已就绪",
            f"{archived}/{len(items)} 关已归档",
            min(len(items), archived + 1),
            len(items),
        )

    run = dict(run_by_id.get(brief.lesson_id) or {})
    beat = str(run.get("beat") or "").strip()
    if beat == "waiting_model_grade":
        return ProjectCourseStatus(
            "waiting_model",
            f"继续第 {brief.position} 关",
            "等待模型",
            f"第 {brief.position}/{brief.total} 关 · 答案已保存",
            brief.position,
            brief.total,
            brief.lesson_id,
        )
    if brief.state == "review_due":
        return ProjectCourseStatus(
            "review_due",
            f"复习第 {brief.position} 关",
            "待复习",
            f"第 {brief.position}/{brief.total} 关 · {brief.micro_goal}",
            brief.position,
            brief.total,
            brief.lesson_id,
        )

    state = str((by_id.get(brief.lesson_id) or {}).get("state") or "").strip()
    started = bool(run) or state not in {"", "available", "locked-risk"}
    if started:
        return ProjectCourseStatus(
            "active",
            f"继续第 {brief.position} 关",
            "学习中",
            f"第 {brief.position}/{brief.total} 关 · {brief.micro_goal}",
            brief.position,
            brief.total,
            brief.lesson_id,
        )
    if archived:
        return ProjectCourseStatus(
            "active",
            f"开始第 {brief.position} 关",
            "继续学习",
            f"已完成 {archived}/{brief.total} 关 · 第 {brief.position} 关待开始",
            brief.position,
            brief.total,
            brief.lesson_id,
        )
    return ProjectCourseStatus(
        "ready",
        f"开始第 {brief.position} 关",
        "课程已就绪",
        f"共 {brief.total} 关 · {brief.micro_goal}",
        brief.position,
        brief.total,
        brief.lesson_id,
    )


def checkpoint_resolved(
    index: int,
    exercise: object,
    items: list[object],
) -> bool:
    if (
        str(getattr(exercise, "grade", "") or "").lower() == "correct"
        and checkpoint_runtime_verified(exercise)
    ):
        return True
    return any(
        getattr(candidate, "repair_for", None) == index
        and str(getattr(candidate, "grade", "") or "").lower() == "correct"
        and checkpoint_runtime_verified(candidate)
        for candidate in items
    )


def checkpoint_runtime_required(exercise: object) -> bool:
    language = str(
        getattr(exercise, "language", "Python") or "Python"
    ).strip()
    code = str(getattr(exercise, "code", "") or "").strip()
    language_supported = (
        language.casefold() == "python"
        or (
            language.casefold() in {"javascript", "typescript"}
            and exercise_runtime_support(language).available
        )
    )
    return bool(
        not getattr(exercise, "review", False)
        and str(getattr(exercise, "type", "") or "").lower()
        in {"predict_output", "describe_state"}
        and language_supported
        and code
        and exercise_syntax_issue(code, language) is None
    )


def checkpoint_runtime_verified(exercise: object) -> bool:
    return (
        not checkpoint_runtime_required(exercise)
        or str(getattr(exercise, "runtime_status", "") or "").lower() == "passed"
    )


def _compact_checkpoint_cue(exercise: object) -> str:
    value = str(getattr(exercise, "intro", "") or "").strip()
    if not value:
        value = str(getattr(exercise, "code", "") or "").strip()
    cue = re.sub(r"\s+", " ", value).strip(" `#")
    if len(cue) > 44:
        cue = f"{cue[:43].rstrip()}…"
    return cue


def transfer_checkpoint_evidence(
    exercises: list[object] | tuple[object, ...],
) -> str:
    """Return the verified transfer scenario used by the mastery receipt."""
    items = list(exercises or ())
    for index, exercise in enumerate(items):
        if getattr(exercise, "repair_for", None) is not None:
            continue
        role = str(getattr(exercise, "checkpoint_role", "") or "").strip().lower()
        if role == "transfer" and checkpoint_resolved(index, exercise, items):
            return _compact_checkpoint_cue(exercise) or "新的代码场景"
    return ""


def checkpoint_progress(exercises: list[object] | tuple[object, ...]) -> CheckpointProgress:
    """Return required-checkpoint progress, including generated repair chains."""
    items = list(exercises or ())
    roots = [
        (index, exercise)
        for index, exercise in enumerate(items)
        if getattr(exercise, "repair_for", None) is None
    ]
    resolved = 0
    transfer_required = False
    transfer_verified = False
    transfer_present = False
    runtime_pending = 0
    runtime_failed = 0
    explicit_roles = {
        str(getattr(exercise, "checkpoint_role", "") or "").strip().lower()
        for _, exercise in roots
    } - {""}
    for index, exercise in roots:
        role = str(getattr(exercise, "checkpoint_role", "") or "").strip().lower()
        is_resolved = checkpoint_resolved(index, exercise, items)
        candidates = [
            exercise,
            *[
                candidate
                for candidate in items
                if getattr(candidate, "repair_for", None) == index
            ],
        ]
        correct_runtime_candidates = [
            candidate
            for candidate in candidates
            if str(getattr(candidate, "grade", "") or "").lower() == "correct"
            and checkpoint_runtime_required(candidate)
            and not checkpoint_runtime_verified(candidate)
        ]
        if not is_resolved and correct_runtime_candidates:
            failed_statuses = {
                "failed",
                "timeout",
                "blocked",
                "cancelled",
                "interrupted",
            }
            if any(
                str(getattr(candidate, "runtime_status", "") or "").lower()
                in failed_statuses
                for candidate in correct_runtime_candidates
            ):
                runtime_failed += 1
            else:
                runtime_pending += 1
        if is_resolved:
            resolved += 1
        if role == "transfer":
            transfer_present = True
            transfer_required = True
            transfer_verified = is_resolved
    # Role-aware lessons with multiple checkpoints must include a transfer gate.
    # Role-less legacy exercises retain their historical completion behavior.
    if explicit_roles and len(roots) >= 2:
        transfer_required = True
    return CheckpointProgress(
        total=len(roots),
        resolved=resolved,
        transfer_required=transfer_required,
        transfer_verified=transfer_verified,
        transfer_missing=transfer_required and not transfer_present,
        runtime_pending=runtime_pending,
        runtime_failed=runtime_failed,
    )


def checkpoint_block_message(progress: CheckpointProgress) -> str:
    """Explain the single reason a lesson cannot be archived yet."""
    if progress.total <= 0:
        return "当前关卡缺少可验证练习。请重新生成当前关卡后再归档。"
    if progress.runtime_failed:
        return "模型判断已保存，但本地代码验证未通过。重新运行验证后再归档。"
    if progress.runtime_pending:
        return "模型判断已保存，本地代码验证尚未完成。验证完成后再归档。"
    if progress.transfer_missing:
        return "当前关卡缺少迁移检查。请重新生成当前关卡；已有答案会保留。"
    if progress.transfer_required and not progress.transfer_verified:
        return "最后一道迁移检查还未通过。先在新场景里验证一次，再解锁下一关。"
    return f"还差 {progress.pending} 个检查点。验证完成后，才会解锁下一关。"


def active_checkpoint_index(exercises: list[object] | tuple[object, ...]) -> int | None:
    """Return the single exercise that should be actionable right now."""
    items = list(exercises or ())
    roots = [
        (index, exercise)
        for index, exercise in enumerate(items)
        if getattr(exercise, "repair_for", None) is None
    ]
    for root_index, root in roots:
        root_grade = str(getattr(root, "grade", "") or "").lower()
        repairs = [
            (index, candidate)
            for index, candidate in enumerate(items)
            if getattr(candidate, "repair_for", None) == root_index
        ]
        if checkpoint_resolved(root_index, root, items):
            continue
        for index, candidate in repairs:
            if not str(getattr(candidate, "grade", "") or "").strip():
                return index
        if repairs:
            return repairs[-1][0]
        return root_index
    return None


def state_for_grade(grade: str) -> str:
    normalized = (grade or "").strip().lower()
    if normalized == "correct":
        return "verified"
    if normalized in {"partial", "wrong"}:
        return "repairing"
    return "validating"


def micro_goal_for(state: str, *, support_level: int = 0) -> MicroGoal:
    normalized = state if state in NODE_STATES else "available"
    level = max(0, int(support_level))
    if normalized == "repairing":
        if level >= 4:
            return MicroGoal(normalized, "只验证一个行为", "完成当前微练习", level)
        if level >= 2:
            return MicroGoal(normalized, "范围已经缩小", "观察唯一变化点", level)
        return MicroGoal(normalized, "修复当前断点", "回看代码证据", level)
    goals = {
        "locked-risk": ("完成前一关后解锁", "查看前置要求"),
        "available": ("开始这条路径", "查看项目证据"),
        "observing": ("找到变化位置", "阅读高亮代码"),
        "predicting": ("先作出预测", "写下预期结果"),
        "validating": ("验证你的判断", "运行或提交答案"),
        "verified": ("解释为什么成立", "复述代码行为"),
        "archived": ("保持这条记忆", "等待间隔复习"),
        "review_due": ("确认记忆仍然有效", "完成迁移复习"),
    }
    label, action = goals[normalized]
    return MicroGoal(normalized, label, action, level)


def review_interval_days(mastery_level: int) -> int:
    level = max(0, min(3, int(mastery_level or 0)))
    return {0: 1, 1: 1, 2: 3, 3: 14}[level]

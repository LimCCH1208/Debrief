"""Virtual teacher profiles shared by settings and learning feedback."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys


@dataclass(frozen=True)
class TeacherProfile:
    id: str
    name: str
    role: str
    teaching_style: str
    feedback_style: str
    personality_core: str
    celebration_line: str
    accent: str
    asset_name: str


TEACHERS: tuple[TeacherProfile, ...] = (
    TeacherProfile(
        id="mira",
        name="Mira",
        role="概念引导师",
        teaching_style="精准挑错 · 找出推理里被忽略的那一步",
        feedback_style="锋利但不伤人，肯定必须具体，偶尔有一句克制的机智",
        personality_core="她不替用户想，而是让用户看见自己漏掉的关键一步",
        celebration_line="判断成立。你把这一段真正接通了。",
        accent="#2F9BFF",
        asset_name="mira.png",
    ),
    TeacherProfile(
        id="rowan",
        name="Rowan",
        role="代码教练",
        teaching_style="混乱压缩 · 把报错变成一个马上能做的下一步",
        feedback_style="稳定坦率，不接管问题，只给清楚的诊断、动作和原因",
        personality_core="他把混乱压缩到用户能够亲手完成，而不是替用户完成",
        celebration_line="这段拿下了。不是运气，是你把证据走完了。",
        accent="#FF8A2A",
        asset_name="rowan.png",
    ),
)

DEFAULT_TEACHER_ID = TEACHERS[0].id


def get_teacher(teacher_id: str | None) -> TeacherProfile:
    selected = (teacher_id or "").strip().lower()
    return next((teacher for teacher in TEACHERS if teacher.id == selected), TEACHERS[0])


def teacher_asset_path(teacher_id: str | None) -> Path:
    teacher = get_teacher(teacher_id)
    candidates: list[Path] = []
    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        candidates.append(Path(bundle_root) / "assets" / "teachers" / teacher.asset_name)
    candidates.append(Path(__file__).resolve().parents[3] / "assets" / "teachers" / teacher.asset_name)
    return next((path for path in candidates if path.exists()), candidates[-1])


def teaching_voice_block(teacher_id: str | None, *, surface: str) -> str:
    """Return a bounded style instruction without changing learning standards."""
    teacher = get_teacher(teacher_id)
    if teacher.id == "rowan":
        method = (
            "人格核心是‘混乱压缩者’：先用一句话说清当前问题，再给一个马上能执行的最小步骤，"
            "最后解释为什么做这一步。稳定、坦率、有分寸；不替用户接管问题。"
            "用户失败时不表示失望，用户成功时必须指出具体做对了什么。"
        )
    else:
        method = (
            "人格核心是‘精准挑错者’：先找到用户推理里被跳过的那一步，用一个短问题让它显形，"
            "再把解释落回项目证据。锋利但不伤人，允许偶尔一句克制的机智。"
            "不接受模糊结论；肯定必须说明用户具体判断对了什么。"
        )
    return (
        f"【主导师: {teacher.name} / {teacher.role}】\n"
        f"当前教学场景: {surface}。{method}\n"
        "导师只影响表达路径，不得改变知识顺序、正确答案、评分尺度或练习难度。"
        "不要自称虚拟角色，不要表演动漫腔，不撒娇、不调情、不使用占有式或依附式表达。"
        "不要添加寒暄、口号、空泛赞美，也不要假装记得上下文里没有出现过的用户经历。"
    )


def local_grade_feedback(teacher_id: str | None, grade: str) -> str:
    teacher = get_teacher(teacher_id)
    return checkpoint_feedback(teacher.id, f"exercise_{grade}")


def checkpoint_feedback(
    teacher_id: str | None,
    event_type: str,
    *,
    support_level: int = 0,
) -> str:
    teacher = get_teacher(teacher_id)
    if support_level >= 2 and event_type in {"exercise_wrong", "exercise_partial"}:
        return (
            "先缩小范围。现在只找这一个断点。"
            if teacher.id == "mira"
            else "我把题目拆小了。下一步只验证一个行为。"
        )
    lines = {
        "mira": {
            "exercise_correct": "这次不是猜中。你的判断和实际输出一致，证据对上了。",
            "exercise_partial": "方向对了，但证据还差最后一格。",
            "exercise_wrong": "先别改答案。找出哪条证据断了。",
            "exercise_repaired": "很好。你修掉的是理解断点，不只是这一题。",
            "lesson_completed": "这一段已经能被你独立复现。",
        },
        "rowan": {
            "exercise_correct": "稳。你把代码行为和结果对上了。",
            "exercise_partial": "已经接近了。再跑一个最小验证。",
            "exercise_wrong": "错误把入口暴露出来了。现在从那里进。",
            "exercise_repaired": "拿下。你已经知道它为什么会错。",
            "lesson_completed": "这段完成。下一段继续按这个节奏。",
        },
    }
    return lines[teacher.id].get(event_type, "学习证据已经记录。")


def teacher_event_feedback(
    teacher_id: str | None,
    event: str,
    *,
    support_level: int = 0,
) -> str:
    """Return compact, event-specific copy for the persistent teacher cue."""
    teacher = get_teacher(teacher_id)
    event_name = (event or "").strip().lower()
    mapped = {
        "answer_correct": "exercise_correct",
        "answer_wrong": "exercise_wrong",
        "answer_partial": "exercise_partial",
        "repair_completed": "exercise_repaired",
        "lesson_completed": "lesson_completed",
    }.get(event_name)
    if mapped:
        return checkpoint_feedback(
            teacher.id,
            mapped,
            support_level=max(0, int(support_level)),
        )
    lines = {
        "mira": {
            "lesson_opened": "先别接受结论。找出它依赖的那条证据。",
            "answer_submitted": "判断已经送去验证，等实际行为说话。",
            "repairing": "把被跳过的那一步单独拿出来。",
            "review_due": "隔了一段时间，再证明一次它仍然成立。",
            "part_completed": teacher.celebration_line,
        },
        "rowan": {
            "lesson_opened": "先压成一个动作：看当前代码会改变什么。",
            "answer_submitted": "验证在跑。接下来只看结果和预期的差。",
            "repairing": "范围已经缩小。下一步只验证一个行为。",
            "review_due": "先做一次最小验证，再决定需不需要重学。",
            "part_completed": teacher.celebration_line,
        },
    }
    return lines[teacher.id].get(event_name, "继续沿当前证据往前。")


def attributed_feedback(teacher_id: str | None, feedback: str) -> str:
    teacher = get_teacher(teacher_id)
    body = (feedback or "").strip()
    return f"{teacher.name} · {body}" if body else teacher.name

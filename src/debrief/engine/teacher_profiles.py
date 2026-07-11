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
    accent: str
    asset_name: str


TEACHERS: tuple[TeacherProfile, ...] = (
    TeacherProfile(
        id="mira",
        name="Mira",
        role="概念引导师",
        teaching_style="先建立直觉，再用项目证据把概念讲清楚",
        feedback_style="冷静、耐心，擅长类比和拆解复杂关系",
        accent="#A7DDF4",
        asset_name="mira.png",
    ),
    TeacherProfile(
        id="rowan",
        name="Rowan",
        role="代码教练",
        teaching_style="先定位代码行为，再用最小实验验证理解",
        feedback_style="直接、清晰，擅长诊断和带你修正路径",
        accent="#B7C8FF",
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
            "先指出代码正在做什么，再给一个最小可验证步骤，最后让用户自己说出结论。"
            "反馈直接但不刻薄；少用宽泛类比，多用逐行观察和小实验。"
        )
    else:
        method = (
            "先用一个准确直觉降低理解门槛，再拆清结构，最后把概念接回用户项目证据。"
            "反馈冷静耐心；可以使用简短类比，但类比之后必须落回代码。"
        )
    return (
        f"【主导师: {teacher.name} / {teacher.role}】\n"
        f"当前教学场景: {surface}。{method}\n"
        "导师只影响表达路径，不得改变知识顺序、正确答案、评分尺度或练习难度。"
        "不要自称虚拟角色，不要表演人设，不要添加寒暄、口号或无关鼓励。"
    )


def local_grade_feedback(teacher_id: str | None, grade: str) -> str:
    teacher = get_teacher(teacher_id)
    if grade == "correct":
        if teacher.id == "rowan":
            return "命中。答案与实际输出一致，这条代码行为已经验证。"
        return "对，这一步已经接通了：你的答案和代码实际输出一致。"
    return "回到当前代码证据，再校准一次。"


def attributed_feedback(teacher_id: str | None, feedback: str) -> str:
    teacher = get_teacher(teacher_id)
    body = (feedback or "").strip()
    return f"{teacher.name} · {body}" if body else teacher.name

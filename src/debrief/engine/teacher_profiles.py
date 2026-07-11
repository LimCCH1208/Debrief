"""Virtual teacher profiles shared by settings and learning feedback."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TeacherProfile:
    id: str
    name: str
    role: str
    teaching_style: str
    feedback_style: str
    accent: str


TEACHERS: tuple[TeacherProfile, ...] = (
    TeacherProfile(
        id="mira",
        name="Mira",
        role="概念引导师",
        teaching_style="先建立直觉，再用项目证据把概念讲清楚",
        feedback_style="冷静、耐心，擅长类比和拆解复杂关系",
        accent="#A7DDF4",
    ),
    TeacherProfile(
        id="rowan",
        name="Rowan",
        role="代码教练",
        teaching_style="先定位代码行为，再用最小实验验证理解",
        feedback_style="直接、清晰，擅长诊断和带你修正路径",
        accent="#B7C8FF",
    ),
)

DEFAULT_TEACHER_ID = TEACHERS[0].id


def get_teacher(teacher_id: str | None) -> TeacherProfile:
    selected = (teacher_id or "").strip().lower()
    return next((teacher for teacher in TEACHERS if teacher.id == selected), TEACHERS[0])


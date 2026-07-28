"""Evidence-backed scoring policy for the learning progression loop."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ProgressAward:
    event_type: str
    grade: str
    xp: int
    inserted: bool
    repaired: bool
    progress: dict


GRADE_XP = {
    "correct": 10,
    "partial": 3,
    "wrong": 0,
}
REPAIR_BONUS_XP = 5
LESSON_COMPLETED_XP = 30
CHECKPOINT_XP = 100


def checkpoint_state(total_xp: int) -> dict:
    total = max(0, int(total_xp or 0))
    checkpoint_index = total // CHECKPOINT_XP + 1
    within = total % CHECKPOINT_XP
    return {
        "index": checkpoint_index,
        "current_xp": within,
        "target_xp": CHECKPOINT_XP,
        "remaining_xp": CHECKPOINT_XP - within,
        "progress": within / CHECKPOINT_XP,
    }


def _grade_key(project_id: int, lesson_key: str, grade: str) -> str:
    return f"project:{int(project_id)}:lesson:{lesson_key}:grade:{grade}"


def grade_event_recorded(
    db,
    *,
    project_id: int,
    lesson_key: str,
    grade: str,
) -> bool:
    """Return whether this exact checkpoint grade has been committed."""
    normalized = (grade or "").strip().lower()
    lesson = (lesson_key or "").strip()
    if normalized not in GRADE_XP or not lesson:
        return False
    return db.has_learning_event(_grade_key(project_id, lesson, normalized))


def record_grade(
    db,
    *,
    project_id: int,
    lesson_key: str,
    grade: str,
    occurred_at: str | None = None,
    busy_timeout_ms: int | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> ProgressAward:
    normalized = (grade or "").strip().lower()
    if normalized not in GRADE_XP:
        raise ValueError(f"unsupported grade: {grade}")
    lesson = (lesson_key or "").strip()
    if not lesson:
        raise ValueError("lesson_key is required")

    had_miss = db.has_lesson_learning_event(
        project_id=project_id,
        lesson_id=lesson,
        grades=("wrong", "partial"),
    )
    repair_already_awarded = db.has_lesson_learning_event(
        project_id=project_id,
        lesson_id=lesson,
        event_types=("exercise_repaired",),
    )
    repaired = normalized == "correct" and had_miss and not repair_already_awarded
    xp = GRADE_XP[normalized] + (REPAIR_BONUS_XP if repaired else 0)
    event_type = "exercise_repaired" if repaired else f"exercise_{normalized}"
    event_kwargs = {
        "event_type": event_type,
        "evidence_key": _grade_key(project_id, lesson, normalized),
        "project_id": project_id,
        "lesson_id": lesson,
        "grade": normalized,
        "xp": xp,
        "meaningful": normalized in {"correct", "partial"},
        "occurred_at": occurred_at,
    }
    if busy_timeout_ms is not None:
        event_kwargs["busy_timeout_ms"] = max(0, int(busy_timeout_ms))
    if cancelled is not None:
        event_kwargs["cancelled"] = cancelled
    result = db.record_learning_event(
        **event_kwargs,
    )
    return ProgressAward(
        event_type=event_type,
        grade=normalized,
        xp=int(result["awarded_xp"]),
        inserted=bool(result["inserted"]),
        repaired=repaired and bool(result["inserted"]),
        progress=dict(result["progress"]),
    )


def record_lesson_completed(
    db,
    *,
    project_id: int,
    lesson_id: str,
    occurred_at: str | None = None,
) -> ProgressAward:
    lesson = (lesson_id or "").strip()
    if not lesson:
        raise ValueError("lesson_id is required")
    result = db.record_learning_event(
        event_type="lesson_completed",
        evidence_key=f"project:{int(project_id)}:lesson:{lesson}:completed",
        project_id=project_id,
        lesson_id=lesson,
        grade="completed",
        xp=LESSON_COMPLETED_XP,
        meaningful=True,
        occurred_at=occurred_at,
    )
    return ProgressAward(
        event_type="lesson_completed",
        grade="completed",
        xp=int(result["awarded_xp"]),
        inserted=bool(result["inserted"]),
        repaired=False,
        progress=dict(result["progress"]),
    )

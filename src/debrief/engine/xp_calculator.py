"""XP rules for the first gamification pass."""
from __future__ import annotations


GRADE_XP = {
    "correct": 10,
    "partial": 3,
    "wrong": 0,
}

LESSON_COMPLETED_XP = 50
FIRST_TRY_BONUS_XP = 20
DUE_REVIEW_XP = 15


def xp_for_grade(grade: str | None) -> int:
    """Return base XP for a single exercise grade."""
    return GRADE_XP.get((grade or "").strip().lower(), 0)


def xp_for_lesson_completed(*, first_try: bool = False, difficulty: float = 1.0) -> int:
    """Return XP for completing a lesson."""
    base = LESSON_COMPLETED_XP + (FIRST_TRY_BONUS_XP if first_try else 0)
    return max(0, round(base * max(0.0, difficulty)))

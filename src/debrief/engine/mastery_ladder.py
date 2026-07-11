"""Mastery ladder helpers for the v3 knowledge tree.

The database still keeps the old textual ``mastery`` field, so this module is
the single place that maps the newer 0-3 ladder back to that legacy status.
"""
from __future__ import annotations


MIN_LEVEL = 0
MAX_LEVEL = 3

LEVEL_LABEL = {
    0: "Encountered",
    1: "Practicing",
    2: "Proficient",
    3: "Mastered",
}

# Legacy user_knowledge.mastery values.
LEVEL_TO_STATUS = {
    0: "pending",
    1: "learning",
    2: "learning",
    3: "mastered",
}

STATUS_TO_LEVEL = {
    "pending": 0,
    "learning": 1,
    "mastered": 3,
}


def clamp_level(level: int | str | None) -> int:
    """Normalize an arbitrary level into the supported 0-3 range."""
    try:
        value = int(level or 0)
    except (TypeError, ValueError):
        value = 0
    return max(MIN_LEVEL, min(MAX_LEVEL, value))


def apply_grade(current_level: int | str | None, grade: str) -> int:
    """Apply one exercise grade to a concept mastery level.

    The current product is deliberately conservative: a correct answer advances
    one step, while partial/wrong keep the level steady. That matches the
    controller comments and avoids punishing beginners for a single missed item.
    """
    current = clamp_level(current_level)
    if grade == "correct":
        return min(2, current + 1)
    return current


def apply_lesson_completed(current_level: int | str | None) -> int:
    """Course completion can prove proficiency, not delayed mastery."""
    return min(2, clamp_level(current_level) + 1)


def apply_review_pass(current_level: int | str | None) -> int:
    """A delayed transfer review is the only path into Mastered."""
    current = clamp_level(current_level)
    return min(MAX_LEVEL, current + 1) if current >= 2 else min(2, current + 1)


def status_for_level(level: int | str | None) -> str:
    """Return the legacy textual status for a v3 level."""
    return LEVEL_TO_STATUS.get(clamp_level(level), "learning")

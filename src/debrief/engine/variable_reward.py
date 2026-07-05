"""Small variable-ratio reward helper.

The controller treats this as best-effort: returning ``None`` means no bonus,
returning a dict means the UI/log layer may surface it later.
"""
from __future__ import annotations

import random
from typing import Protocol


DEFAULT_PROBABILITY = 0.15

_REWARDS = [
    {
        "kind": "bonus_xp",
        "xp": 50,
        "title": "Bonus XP",
        "message": "这题解得很稳, 额外加 50 XP。",
    },
    {
        "kind": "insight",
        "xp": 0,
        "title": "Insight",
        "message": "你刚才走的是更接近真实开发者的理解路径。",
    },
    {
        "kind": "clean_solve",
        "xp": 20,
        "title": "Clean Solve",
        "message": "一次过, 思路很干净。",
    },
]


class _RandomLike(Protocol):
    def random(self) -> float: ...
    def choice(self, seq): ...


def roll(probability: float = DEFAULT_PROBABILITY, rng: _RandomLike | None = None) -> dict | None:
    """Maybe return a reward dict.

    ``rng`` is injectable so tests can make the probability deterministic.
    """
    probability = max(0.0, min(1.0, float(probability)))
    rng = rng or random
    if rng.random() >= probability:
        return None
    return dict(rng.choice(_REWARDS))

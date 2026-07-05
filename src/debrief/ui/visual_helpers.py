"""Small shared QSS helpers for UI sections."""
from __future__ import annotations

from . import theme


def section_title_qss(accent: str | None = None, *, font_size: int = 13) -> str:
    """Return the common left-accent section title style."""
    accent = accent or theme.ACCENT
    return (
        f"color: {theme.FG}; font-size: {font_size}px; font-weight: 600; "
        f"background: transparent; border-left: 2px solid {accent}; "
        "padding-left: 10px;"
    )

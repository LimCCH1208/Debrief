"""Small shared QSS helpers for UI sections."""
from __future__ import annotations

from . import theme


def section_title_qss(accent: str | None = None, *, font_size: int = 13) -> str:
    """Return the common source-line section title style."""
    accent = accent or theme.ACCENT
    return (
        f"color: {theme.FG}; font-size: {font_size}px; font-weight: 600; "
        f"background: transparent; border: none; border-top: 1px solid {accent}; "
        "border-bottom: 1px solid rgba(255,255,255,18); "
        "padding: 4px 10px 4px 0;"
    )

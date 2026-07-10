"""Shared title typography for pixel protocol labels and readable CJK headings."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QLabel

from . import theme


_FONT_FILENAME = "ark-pixel-16px-proportional-zh_cn.ttf"
_FONT_FAMILY: str | None = None
_CJK_PIXEL_MIN_SIZE = 18


def _contains_cjk(text: str) -> bool:
    return any("\u3400" <= char <= "\u9fff" for char in text)


def _uses_pixel_face(text: str, point_size: int) -> bool:
    # Compact CJK bitmap glyphs become visually noisy in dense teaching rows.
    # Keep the pixel face for hero titles while preserving legibility below 18pt.
    return not _contains_cjk(text) or point_size >= _CJK_PIXEL_MIN_SIZE


def _font_candidates() -> list[Path]:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(getattr(sys, "_MEIPASS")) / "assets" / "fonts" / _FONT_FILENAME)
    candidates.append(Path(__file__).resolve().parents[3] / "assets" / "fonts" / _FONT_FILENAME)
    return candidates


def pixel_font_family() -> str:
    """Register the bundled CJK pixel face once and return its Qt family."""
    global _FONT_FAMILY
    if _FONT_FAMILY is not None:
        return _FONT_FAMILY
    for path in _font_candidates():
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                _FONT_FAMILY = families[0]
                return _FONT_FAMILY
    _FONT_FAMILY = "PingFang SC"
    return _FONT_FAMILY


def pixel_title_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(pixel_font_family(), point_size)
    font.setWeight(weight)
    font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    font.setStyleStrategy(QFont.StyleStrategy.NoAntialias)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.0)
    return font


def interface_title_font(point_size: int) -> QFont:
    family = theme.FONT_UI.split(",")[0].strip(' "')
    font = QFont(family, point_size)
    font.setWeight(QFont.Weight.DemiBold)
    font.setHintingPreference(QFont.HintingPreference.PreferDefaultHinting)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.0)
    return font


def apply_pixel_title(
    label: QLabel,
    point_size: int,
    *,
    color: str = theme.FG,
    accent_light: bool = False,
) -> QLabel:
    """Use pixel type for machine labels and large CJK display headings."""
    uses_pixel = _uses_pixel_face(label.text(), point_size)
    label.setFont(pixel_title_font(point_size) if uses_pixel else interface_title_font(point_size))
    label.setProperty("debriefPixelTitle", uses_pixel)
    label.setProperty("debriefInterfaceTitle", not uses_pixel)
    label.setStyleSheet(f"color: {color}; background: transparent;")
    if accent_light:
        effect = QGraphicsDropShadowEffect(label)
        effect.setBlurRadius(7.0)
        effect.setOffset(0.0, 0.0)
        light = QColor(theme.ACCENT)
        light.setAlpha(44)
        effect.setColor(light)
        label.setGraphicsEffect(effect)
    return label


def draw_pixel_title(
    painter: QPainter,
    rect: QRectF,
    text: str,
    point_size: int,
    *,
    color: str = theme.FG,
    alignment: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    accent_light: bool = True,
) -> None:
    """Draw a restrained title with a legible compact-CJK fallback."""
    painter.save()
    uses_pixel = _uses_pixel_face(text, point_size)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, not uses_pixel)
    painter.setFont(pixel_title_font(point_size) if uses_pixel else interface_title_font(point_size))
    # A hard offset makes small CJK bitmap glyphs look duplicated. Keep the
    # secondary edge only for Latin machine labels; Chinese titles stay crisp.
    has_cjk = _contains_cjk(text)
    if accent_light and not has_cjk:
        light = QColor(theme.ACCENT)
        light.setAlpha(38)
        painter.setPen(light)
        painter.drawText(rect.translated(0.0, 1.0), alignment, text)
    painter.setPen(QColor(color))
    painter.drawText(rect, alignment, text)
    painter.restore()

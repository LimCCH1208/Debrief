"""Shared pixel-title typography for Chinese and Latin interface headings."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QLabel

from . import theme


_FONT_FILENAME = "ark-pixel-16px-proportional-zh_cn.ttf"
_FONT_FAMILY: str | None = None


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


def apply_pixel_title(
    label: QLabel,
    point_size: int,
    *,
    color: str = theme.FG,
    accent_light: bool = False,
) -> QLabel:
    """Apply the title face while keeping explanatory copy in the system font."""
    label.setFont(pixel_title_font(point_size))
    label.setProperty("debriefPixelTitle", True)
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
    """Draw a restrained two-pass pixel heading on custom-painted controls."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, False)
    painter.setFont(pixel_title_font(point_size))
    # A hard offset makes small CJK bitmap glyphs look duplicated. Keep the
    # secondary edge only for Latin machine labels; Chinese titles stay crisp.
    has_cjk = any("\u3400" <= char <= "\u9fff" for char in text)
    if accent_light and not has_cjk:
        light = QColor(theme.ACCENT)
        light.setAlpha(38)
        painter.setPen(light)
        painter.drawText(rect.translated(0.0, 1.0), alignment, text)
    painter.setPen(QColor(color))
    painter.drawText(rect, alignment, text)
    painter.restore()

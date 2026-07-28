"""日历热力图 (GitHub contribution style) + 点击某天弹总结。

自绘 QWidget, 不依赖任何第三方日历库:
- 12 列 × 7 行 = 一年的格子 (每列一周, 每行一天)
- 颜色深度按当天 messages_count 分级 (0 / 1-5 / 6-20 / 21+)
- 点格子 → 弹出 dialog 显示当天 summary (若没生成就调 LLM 生成)
"""
from __future__ import annotations

import math
from html import escape
from datetime import date, datetime, timedelta
from typing import Callable

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.model_catalog import model_display_name
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .icon_loader import load_icon
from .visual_helpers import paint_black_field_lumen, paint_rotating_wire_geometry, paint_twinkling_star_specks


# 5 级强度色 (透明度递增): monochrome pixel-lab density, not category color.
_HEAT_COLORS = [
    QColor(18, 20, 22, 196),
    QColor(39, 43, 47, 188),
    QColor(62, 68, 74, 198),
    QColor(92, 100, 108, 210),
    QColor(152, 162, 172, 228),
]


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = theme.FG,
    alpha: int = 78,
) -> None:
    field = QLinearGradient(port.topLeft(), port.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 3 if active else 1))
    field.setColorAt(0.48, _alpha(tone, 7 if active else 2))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(field))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, min(96, alpha + (16 if emphasis else 0))), 0.50 if emphasis else 0.38))
    corner = min(4.2, port.width() * 0.26, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

    lane = QLinearGradient(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.5, _alpha(tone, 13 if emphasis else 6))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.32))
    painter.drawLine(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.0 if emphasis else 1.4,
        _alpha(tone, 76 if emphasis else (48 if active else 24)),
    )


def _paint_replay_source_field(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 4,
    edge_alpha: int = 12,
    phase: float = 0.0,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(min(132, 54 + fill_alpha * 5 + (22 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field_wash.setColorAt(0.0, QColor(255, 255, 255, min(12, fill_alpha + (5 if active else 1))))
    field_wash.setColorAt(0.52, QColor(255, 255, 255, max(1, fill_alpha // 3)))
    field_wash.setColorAt(1.0, QColor(0, 0, 0, 18 if active else 12))
    painter.setBrush(QBrush(field_wash))
    painter.drawRect(rect.adjusted(0.4, 0.4, -0.4, -0.4))
    paint_black_field_lumen(
        painter,
        rect.adjusted(1.2, 1.2, -1.2, -1.2),
        phase,
        tone="#D6E8EE",
        intensity=0.24 if active else 0.16,
        upper_bias=0.25,
    )

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (5 if active else 0)), 0.52))
    painter.drawRect(rect)
    _paint_replay_scan_spine(painter, rect, signal_alpha=edge_alpha + (4 if active else 0))


def _paint_replay_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 12,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(1, signal_alpha // 4)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 5)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.38))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.42, QColor(238, 242, 244, max(3, signal_alpha // 2)))
    spine.setColorAt(0.70, QColor(186, 224, 244, max(1, signal_alpha // 3)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 0.56, max(1.0, rect.height() - 26))
    )


def _paint_calendar_black_field(painter: QPainter, rect: QRectF, phase: float) -> None:
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor(13, 14, 14, 255))
    base.setColorAt(0.44, QColor(7, 8, 8, 255))
    base.setColorAt(1.0, QColor(3, 4, 5, 255))
    painter.fillRect(rect, QBrush(base))

    upper = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.10, rect.top() + rect.height() * 0.06),
        QPointF(rect.left() + rect.width() * 0.82, rect.top() + rect.height() * 0.18),
    )
    upper.setColorAt(0.0, QColor(255, 255, 255, 0))
    upper.setColorAt(0.42, QColor(229, 240, 246, 4))
    upper.setColorAt(0.70, QColor(174, 231, 255, 2))
    upper.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(upper))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.08,
            rect.top() + rect.height() * 0.04,
            rect.width() * 0.80,
            rect.height() * 0.18,
        )
    )
    paint_black_field_lumen(
        painter,
        rect.adjusted(10.0, 8.0, -10.0, -10.0),
        phase + 0.12,
        tone="#D6E8EE",
        intensity=0.32,
        upper_bias=0.20,
    )

    lower = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.06, rect.bottom() - rect.height() * 0.08),
        QPointF(rect.right() - rect.width() * 0.18, rect.bottom() - rect.height() * 0.18),
    )
    lower.setColorAt(0.0, QColor(255, 255, 255, 0))
    lower.setColorAt(0.50, QColor(180, 212, 224, 1))
    lower.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(lower))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.06,
            rect.bottom() - rect.height() * 0.20,
            rect.width() * 0.66,
            rect.height() * 0.14,
        )
    )

    scan_y = rect.top() + rect.height() * (0.18 + math.sin(phase * math.tau) * 0.014)
    signal = QLinearGradient(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, 5))
    signal.setColorAt(0.66, QColor(174, 231, 255, 2))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.34))
    painter.drawLine(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))

    fade = QLinearGradient(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
    fade.setColorAt(0.0, QColor(0, 0, 0, 0))
    fade.setColorAt(0.58, QColor(0, 0, 0, 48))
    fade.setColorAt(1.0, QColor(0, 0, 0, 176))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fade))
    painter.drawRect(rect)


def _paint_calendar_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: float = 1.0,
) -> None:
    marks = (
        (0.08, 0.12, 0.13),
        (0.18, 0.42, 0.56),
        (0.30, 0.19, 0.75),
        (0.43, 0.09, 0.34),
        (0.60, 0.24, 0.87),
        (0.73, 0.17, 0.47),
        (0.88, 0.33, 0.66),
        (0.12, 0.82, 0.28),
        (0.36, 0.70, 0.82),
        (0.54, 0.88, 0.38),
        (0.72, 0.74, 0.61),
        (0.92, 0.86, 0.05),
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    threshold = 0.28 + (1.0 - max(0.0, min(1.0, density))) * 0.28
    for index, (rx, ry, seed) in enumerate(marks):
        pulse = (1 + math.sin((phase + seed) * math.tau + index * 0.39)) / 2
        if pulse < threshold:
            continue
        x = rect.left() + rect.width() * rx + math.sin((phase + seed * 0.37) * math.tau) * 0.9
        y = rect.top() + rect.height() * ry + math.cos((phase + seed * 0.43) * math.tau) * 0.7
        alpha = 2 + int(pulse * 9 * max(0.30, min(1.0, density)))
        tone = QColor(214, 232, 238, alpha)
        if index in {4, 9}:
            tone = QColor(174, 231, 255, alpha + 2)
        size = 0.9 + (0.45 if pulse > 0.82 else 0.0)
        painter.setBrush(tone)
        painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        if pulse > 0.88:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, min(20, tone.alpha() + 5)), 0.30))
            painter.drawLine(QPointF(x - 1.8, y), QPointF(x + 1.8, y))
            painter.drawLine(QPointF(x, y - 1.8), QPointF(x, y + 1.8))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def _paint_calendar_wire_volume(painter: QPainter, center: QPointF, scale: float, phase: float) -> None:
    ax = phase * math.tau
    ay = phase * math.tau * 0.54 + 0.55
    cax = math.cos(ax)
    sax = math.sin(ax)
    cay = math.cos(ay)
    say = math.sin(ay)
    raw_points = (
        (-0.86, -0.50, -0.66),
        (0.86, -0.50, -0.66),
        (-0.86, 0.50, -0.66),
        (0.86, 0.50, -0.66),
        (-0.58, -0.34, 0.66),
        (0.58, -0.34, 0.66),
        (-0.58, 0.34, 0.66),
        (0.58, 0.34, 0.66),
    )
    projected: list[tuple[QPointF, float]] = []
    for x, y, z in raw_points:
        yz = y * cax - z * sax
        zz = y * sax + z * cax
        xx = x * cay + zz * say
        depth = -x * say + zz * cay
        projected.append((
            QPointF(center.x() + xx * scale, center.y() + (yz * 0.84 - depth * 0.24) * scale),
            depth,
        ))
    edges = (
        (0, 1),
        (1, 3),
        (3, 2),
        (2, 0),
        (4, 5),
        (5, 7),
        (7, 6),
        (6, 4),
        (0, 4),
        (1, 5),
        (2, 6),
        (3, 7),
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for start, end in edges:
        point_a, depth_a = projected[start]
        point_b, depth_b = projected[end]
        depth = (depth_a + depth_b) / 2
        alpha = 3 + int((depth + 1.0) * 4)
        painter.setPen(QPen(QColor(214, 232, 238, max(3, min(alpha, 12))), 0.34))
        painter.drawLine(point_a, point_b)
    painter.setPen(Qt.PenStyle.NoPen)
    for point, depth in projected:
        alpha = 4 + int((depth + 1.0) * 4)
        painter.setBrush(QColor(246, 248, 250, max(4, min(alpha, 14))))
        painter.drawRect(QRectF(point.x() - 0.6, point.y() - 0.6, 1.2, 1.2))


class _DaySummaryCloseCommandButton(QPushButton):
    """Open completion command for the day-summary dialog."""

    def __init__(self, text: str = "关闭", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(86, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_day_summary_command_surface(
            painter, rect, engaged=engaged, pressed=pressed, enabled=enabled
        )

        node = QPointF(rect.left() + 17, rect.center().y())
        self._paint_done_glyph(painter, node, enabled)

        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 34,
            rect.top() + 8,
            max(34, rect.width() - 42),
            rect.height() - 14,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_open_command_surface(self) -> bool:
        return True

    def _paint_done_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 138 if enabled else 42), 1.15)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 0.4),
            QPointF(center.x() - 1.0, center.y() + 3.5),
        )
        painter.drawLine(
            QPointF(center.x() - 1.0, center.y() + 3.5),
            QPointF(center.x() + 4.7, center.y() - 4.2),
        )
        painter.restore()


class _DaySummaryRegenerateCommandButton(QPushButton):
    """Open replay command for regenerating a single-day summary."""

    def __init__(self, text: str = "重新生成", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(122, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_day_summary_command_surface(
            painter, rect, engaged=engaged, pressed=pressed, enabled=enabled
        )

        node = QPointF(rect.left() + 17, rect.center().y())
        self._paint_regen_glyph(painter, node, enabled)

        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 34,
            rect.top() + 8,
            max(34, rect.width() - 42),
            rect.height() - 14,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_open_command_surface(self) -> bool:
        return True

    def _paint_regen_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        tone = QColor(255, 255, 255, 128 if enabled else 40)
        dim = QColor(255, 255, 255, 54 if enabled else 22)
        pen = QPen(tone, 1.0)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 5.0, center.y() - 3.8), QPointF(center.x() + 2.2, center.y() - 3.8))
        painter.drawLine(QPointF(center.x() + 2.2, center.y() - 3.8), QPointF(center.x() + 5.0, center.y() - 1.0))
        painter.drawLine(QPointF(center.x() + 5.0, center.y() - 1.0), QPointF(center.x() + 2.2, center.y() + 1.8))
        painter.drawLine(QPointF(center.x() + 2.2, center.y() + 1.8), QPointF(center.x() - 3.2, center.y() + 1.8))
        painter.drawLine(QPointF(center.x() - 3.2, center.y() + 1.8), QPointF(center.x() - 5.0, center.y() + 3.6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone)
        painter.drawRect(QRectF(center.x() - 5.8, center.y() - 4.6, 1.6, 1.6))
        painter.setBrush(dim)
        painter.drawRect(QRectF(center.x() + 4.0, center.y() + 2.8, 1.4, 1.4))
        painter.restore()


def _bucket(mc: int) -> int:
    if mc <= 0:
        return 0
    if mc <= 5:
        return 1
    if mc <= 20:
        return 2
    if mc <= 50:
        return 3
    return 4


def _has_replay_activity(row: dict) -> bool:
    return (
        int(row.get("mc", 0) or 0) > 0
        or int(row.get("sc", 0) or 0) > 0
        or bool(row.get("has_summary"))
    )


def _calendar_metrics(rows: list[dict]) -> dict[str, int | str]:
    active_rows = [r for r in rows if _has_replay_activity(r)]
    total_messages = sum(int(r.get("mc", 0) or 0) for r in rows)
    total_sessions = sum(int(r.get("sc", 0) or 0) for r in rows)
    summary_days = sum(1 for r in rows if r.get("has_summary"))
    if active_rows:
        peak = max(
            active_rows,
            key=lambda r: (int(r.get("mc", 0) or 0), str(r.get("d") or "")),
        )
        peak_day = str(peak.get("d") or "")
        peak_messages = int(peak.get("mc", 0) or 0)
    else:
        peak_day = ""
        peak_messages = 0
    return {
        "active_days": len(active_rows),
        "messages": total_messages,
        "sessions": total_sessions,
        "summary_days": summary_days,
        "peak_day": peak_day,
        "peak_messages": peak_messages,
    }


def _summary_to_html(text: str) -> str:
    blocks: list[str] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            blocks.append("<div style='height:8px;'></div>")
            continue
        cleaned = line.replace("**", "")
        if cleaned.startswith("#"):
            title = escape(cleaned.lstrip("#").strip())
            if title:
                blocks.append(
                    f"<div style='color:{theme.FG}; font-size:14px; font-weight:750; margin-bottom:6px;'>{title}</div>"
                )
            continue
        if cleaned.startswith("- "):
            item = escape(cleaned[2:].strip())
            blocks.append(
                f"<div style='color:{theme.FG}; font-size:13px; line-height:1.42;'>"
                f"<span style='color:{theme.FG_DIM};'>&bull;</span>&nbsp;{item}</div>"
            )
            continue
        blocks.append(
            f"<div style='color:{theme.FG}; font-size:13px; line-height:1.42;'>{escape(cleaned)}</div>"
        )
    return "".join(blocks) or escape(text or "")


def _metric_source_code(label: str) -> str:
    mapping = {
        "活跃天数": "DAY",
        "复盘会话": "SES",
        "复盘段落": "SEG",
        "证据片段": "EVD",
        "已生成总结": "SUM",
        "会话": "SES",
        "段落": "SEG",
        "片段": "EVD",
        "总结": "SUM",
    }
    return mapping.get(label, "RPL")


def _paint_day_summary_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 5,
    edge_alpha: int = 14,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_ELEVATED if active else theme.BG_SURFACE)
    base.setAlpha(min(246, 202 + fill_alpha * 7 + (18 if active else 0)))
    painter.setBrush(base)
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.30, QColor(255, 255, 255, min(12, fill_alpha + (5 if active else 3))))
    wash.setColorAt(0.72, QColor(255, 255, 255, max(1, fill_alpha // 2)))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    field = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 0))
    field.setColorAt(0.40, QColor(230, 236, 240, 8 if active else 4))
    field.setColorAt(0.72, QColor(230, 236, 240, 2))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(field))
    painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, edge_alpha + (6 if active else 0)))
    rim.setColorAt(0.52, QColor(255, 255, 255, max(4, edge_alpha // 3)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(7, edge_alpha - 4)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(rim), 0.72))
    painter.drawRect(rect)
    _paint_replay_scan_spine(painter, rect, signal_alpha=edge_alpha + (8 if active else 0))


def _paint_day_summary_open_band(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    edge_alpha: int = 14,
) -> None:
    """Draw an unboxed day-summary band with only horizontal signal edges."""
    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 1))
    wash.setColorAt(0.56, QColor(188, 222, 238, 6 if active else 3))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect)

    edge = QLinearGradient(rect.topLeft(), rect.topRight())
    edge.setColorAt(0.0, QColor(255, 255, 255, 0))
    edge.setColorAt(0.12, QColor(255, 255, 255, edge_alpha + (5 if active else 0)))
    edge.setColorAt(0.78, QColor(188, 222, 238, max(4, edge_alpha // 2)))
    edge.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(edge), 0.62))
    painter.drawLine(rect.topLeft(), rect.topRight())
    painter.drawLine(rect.bottomLeft(), rect.bottomRight())


def _paint_day_summary_command_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    engaged: bool,
    pressed: bool,
    enabled: bool,
) -> None:
    if engaged or pressed:
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 2))
        wash.setColorAt(1.0, QColor(188, 222, 238, 10 if pressed else 6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)

    divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    divider.setColorAt(0.0, QColor(255, 255, 255, 0))
    divider.setColorAt(0.30, QColor(255, 255, 255, 30 if engaged else 16 if enabled else 7))
    divider.setColorAt(0.70, QColor(188, 222, 238, 22 if engaged else 9 if enabled else 4))
    divider.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(divider), 0.65))
    painter.drawLine(QPointF(rect.left(), rect.top() + 6), QPointF(rect.left(), rect.bottom() - 6))


class _CalendarMetric(QFrame):
    def __init__(self, label: str, value: str = "0", parent=None):
        super().__init__(parent)
        self._label_text = label
        self._active = False
        self.setObjectName("CalendarMetric")
        self.setAccessibleName(f"复盘指标 {label}")
        self.setMinimumHeight(44)
        self.setStyleSheet("QFrame#CalendarMetric { background: transparent; border: none; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(41, 8, 12, 8)
        layout.setSpacing(2)
        self._value = QLabel(value)
        self._value.setAccessibleName(f"{label}数值")
        self._value.setStyleSheet(
            f"background: transparent; color: {theme.FG}; "
            f"font-size: 16px; font-weight: 760; font-family: {theme.FONT_MONO};"
        )
        self._label = QLabel(label)
        self._label.setAccessibleName(f"复盘指标 {label}")
        self._label.setStyleSheet(
            f"background: transparent; color: {theme.FG_FAINT}; font-size: 10px; "
            f"font-weight: 650; font-family: {theme.FONT_UI};"
        )
        layout.addWidget(self._value)
        layout.addWidget(self._label)
        self.set_value(value)

    def set_value(self, value: str) -> None:
        self._value.setText(value)
        raw = str(value).strip()
        self._active = raw not in {"", "0", "待生成", "失败"}
        self.setAccessibleDescription(f"{self._label_text}: {raw or '0'}")
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_replay_coordinate(self) -> bool:
        return True

    def uses_pixel_metric_marker(self) -> bool:
        return True

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True

    def use_rail_style(self) -> None:
        self.setStyleSheet("QFrame#CalendarMetric { background: transparent; border: none; }")
        self._value.setStyleSheet(
            f"background: transparent; color: {theme.FG}; font-size: 15px; font-weight: 760; "
            f"font-family: {theme.FONT_MONO};"
        )
        self._label.setStyleSheet(
            f"background: transparent; color: {theme.FG_FAINT}; font-size: 10px; font-weight: 650;"
        )
        self.update()

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4.0, 5.0, -4.0, -5.0)
        tone = theme.FG if self._active else theme.FG_DIM
        active = self._active or self.underMouse()

        top = QLinearGradient(QPointF(rect.left() + 8, rect.top()), QPointF(rect.right() - 8, rect.top()))
        top.setColorAt(0.0, QColor(255, 255, 255, 0))
        top.setColorAt(0.34, _alpha(tone, 11 if active else 4))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top), 0.38))
        painter.drawLine(QPointF(rect.left() + 8, rect.top() + 0.7), QPointF(rect.right() - 8, rect.top() + 0.7))

        bottom = QLinearGradient(QPointF(rect.left() + 8, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))
        bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom.setColorAt(0.42, QColor(255, 255, 255, 7 if active else 3))
        bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom), 0.34))
        painter.drawLine(QPointF(rect.left() + 8, rect.bottom() - 0.8), QPointF(rect.right() - 8, rect.bottom() - 0.8))

        marker_tone = QColor(theme.ACCENT if self._active else theme.FG_FAINT)
        marker_tone.setAlpha(178 if self._active else 70)
        _paint_signal_pixel(painter, QPointF(rect.left() + 7.0, rect.center().y()), 3.0, marker_tone)
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 13.0, rect.center().y() - 3.0),
            _metric_source_code(self._label_text),
            scale=1,
            color=marker_tone,
        )

        rail_y = rect.bottom() - 5.2
        painter.setPen(QPen(_alpha(tone, 13 if active else 5), 0.32))
        painter.drawLine(QPointF(rect.left() + 38.0, rail_y), QPointF(rect.right() - 9.0, rail_y))
        for index in range(3):
            x = rect.left() + 38.0 + (rect.width() - 48.0) * index / 2
            _paint_signal_pixel(
                painter,
                QPointF(x, rail_y),
                1.8 if self._active and index == 2 else 1.2,
                _alpha(tone, 42 if self._active and index == 2 else 12),
            )
        painter.end()


class _CalendarMetricRail(QFrame):
    """A calm replay-summary rail that replaces detached KPI blocks."""

    def __init__(self, *, segments: int = 4, accessible_name: str = "复盘摘要索引带", parent=None):
        super().__init__(parent)
        self._segments = max(1, int(segments or 1))
        self._open_surface = False
        self.setObjectName("CalendarMetricRail")
        self.setMinimumHeight(56)
        self.setMaximumHeight(64)
        self.setAccessibleName(accessible_name)
        self.setStyleSheet("QFrame#CalendarMetricRail { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True

    def use_open_surface(self) -> None:
        self._open_surface = True
        self.update()

    def uses_open_surface(self) -> bool:
        return self._open_surface

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        if self._open_surface:
            _paint_day_summary_open_band(painter, rect, edge_alpha=9)
        else:
            _paint_replay_source_field(painter, rect, fill_alpha=2, edge_alpha=7, phase=0.09)

        top_light = QLinearGradient(QPointF(rect.left() + 14, rect.top()), QPointF(rect.right() - 14, rect.top()))
        top_light.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_light.setColorAt(0.50, QColor(255, 255, 255, 8))
        top_light.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_light), 0.38))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.2), QPointF(rect.right() - 14, rect.top() + 1.2))

        for idx in range(1, self._segments):
            x = rect.left() + rect.width() * idx / self._segments
            divider = QLinearGradient(QPointF(x, rect.top() + 10), QPointF(x, rect.bottom() - 10))
            divider.setColorAt(0.0, QColor(255, 255, 255, 0))
            divider.setColorAt(0.52, QColor(255, 255, 255, 6))
            divider.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(divider), 0.36))
            painter.drawLine(QPointF(x, rect.top() + 10), QPointF(x, rect.bottom() - 10))

        painter.end()


class HeatmapView(QWidget):
    day_clicked = Signal(str)  # YYYY-MM-DD

    CELL = 16
    GAP = 3
    HEADER_H = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self._activity: dict[str, dict] = {}  # date_str → {sc, mc, has_summary}
        self._today = date.today()
        self._days_back = 365
        self.setMinimumHeight(7 * (self.CELL + self.GAP) + self.HEADER_H + 8)
        self.setMaximumHeight(184)
        self.setMouseTracking(True)
        self._hover: tuple[int, int] | None = None
        self._selected_day = ""
        self._phase = 0.0
        self._quiet_segment_mode = True
        self.setAccessibleName("复盘轨迹材料账本")
        self.setAccessibleDescription("等待复盘轨迹写入")
        self.setStyleSheet("background: transparent;")

    def set_activity(self, activity_rows: list[dict]) -> None:
        self._activity = {r["d"]: r for r in activity_rows}
        if self._selected_day not in self._activity:
            self._selected_day = ""
        self._rebuild_day_buttons(activity_rows)
        active = sum(1 for row in activity_rows if _has_replay_activity(row))
        summaries = sum(1 for row in activity_rows if row.get("has_summary"))
        self.setAccessibleDescription(f"{active} 个活跃复盘日, {summaries} 个已生成总结")
        self.update()

    def set_selected_day(self, day: str) -> None:
        self._selected_day = day if day in self._activity else ""
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def sizeHint(self) -> QSize:
        weeks = self._days_back // 7 + 1
        cell, gap, _left = self._grid_metrics()
        return QSize(weeks * (cell + gap), self.HEADER_H + 7 * (cell + gap) + 8)

    def _grid_metrics(self) -> tuple[int, int, int]:
        weeks = self._days_back // 7 + 1
        width = max(1, self.width())
        gap = 3 if width >= 840 else 2
        cell = min(self.CELL, max(8, int((width - (weeks - 1) * gap) / weeks)))
        grid_w = weeks * cell + (weeks - 1) * gap
        left = max(0, int((width - grid_w) / 2))
        return cell, gap, left

    def _day_at(self, col: int, row: int) -> date | None:
        # 列 0 是最早的一周（today - 51 周对应的周一往后），列 51 是本周
        # 我们用「从最后一天反推」更直观: 最右下角是 today, 往左/上推 365 天
        weeks = self._days_back // 7 + 1
        start_day = self._today - timedelta(days=self._days_back)
        # 让 start_day 落到周一
        offset_to_mon = start_day.weekday()
        first_col_mon = start_day - timedelta(days=offset_to_mon)
        d = first_col_mon + timedelta(days=col * 7 + row)
        if d > self._today or d < start_day:
            return None
        return d

    def _cell_for_day(self, day: str) -> tuple[int, int] | None:
        try:
            target = date.fromisoformat(day)
        except ValueError:
            return None
        start_day = self._today - timedelta(days=self._days_back)
        first_col_mon = start_day - timedelta(days=start_day.weekday())
        offset = (target - first_col_mon).days
        if offset < 0 or target > self._today or target < start_day:
            return None
        return offset // 7, offset % 7

    def _rebuild_day_buttons(self, activity_rows: list[dict]) -> None:
        for button in self._access_day_buttons():
            button.hide()
            button.setParent(None)
            button.deleteLater()

        active_rows = sorted(
            (
                dict(row)
                for row in activity_rows
                if _has_replay_activity(row)
            ),
            key=lambda row: str(row.get("d") or ""),
        )
        previous: QPushButton | None = None
        for row in active_rows:
            day = str(row.get("d") or "")
            if not day or self._cell_for_day(day) is None:
                continue
            evidence_count = int(row.get("mc", 0) or 0)
            segment_count = int(row.get("sc", 0) or 0)
            summary_state = "已生成当日总结" if row.get("has_summary") else "尚未生成当日总结"
            button = QPushButton("", self)
            button.setObjectName("replayDayAccessButton")
            button.setProperty("replayDay", day)
            button.setAccessibleName(f"{day} 复盘日")
            button.setAccessibleDescription(
                f"{evidence_count} 条证据片段，{segment_count} 个复盘段落，{summary_state}。"
                "按下查看当天复盘。"
            )
            button.setToolTip(
                f"{day} · {evidence_count} 条证据片段 · {segment_count} 个复盘段落"
            )
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                "QPushButton#replayDayAccessButton { background: transparent; "
                "border: 1px solid transparent; padding: 0; } "
                f"QPushButton#replayDayAccessButton:hover {{ border-color: {theme.FG_FAINT}; }} "
                f"QPushButton#replayDayAccessButton:focus {{ border-color: {theme.ACCENT}; }}"
            )
            button.clicked.connect(self._emit_access_day)
            button.show()
            if previous is not None:
                QWidget.setTabOrder(previous, button)
            previous = button
        self._layout_day_buttons()

    def _layout_day_buttons(self) -> None:
        cell, gap, left = self._grid_metrics()
        for button in self._access_day_buttons():
            day = str(button.property("replayDay") or "")
            position = self._cell_for_day(day)
            if position is None:
                button.hide()
                continue
            col, row = position
            button.setGeometry(
                QRect(
                    left + col * (cell + gap),
                    self.HEADER_H + row * (cell + gap),
                    cell,
                    cell,
                )
            )
            button.show()
            button.raise_()

    def _access_day_buttons(self) -> list[QPushButton]:
        return self.findChildren(
            QPushButton,
            "replayDayAccessButton",
            Qt.FindChildOption.FindDirectChildrenOnly,
        )

    def day_button(self, day: str) -> QPushButton | None:
        return next(
            (
                button
                for button in self._access_day_buttons()
                if str(button.property("replayDay") or "") == day
            ),
            None,
        )

    def _emit_access_day(self) -> None:
        button = self.sender()
        day = str(button.property("replayDay") or "") if button is not None else ""
        if day:
            self.day_clicked.emit(day)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._layout_day_buttons()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        shell = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        self._paint_replay_shell(p, shell, phase)

        weeks = self._days_back // 7 + 1
        cell, gap, left = self._grid_metrics()
        grid_top = self.HEADER_H
        grid_bottom = self.HEADER_H + 7 * (cell + gap) - gap
        grid_rect = QRectF(left, grid_top, weeks * cell + (weeks - 1) * gap, 7 * cell + 6 * gap)
        if not self._quiet_segment_mode:
            self._paint_replay_floor(p, grid_rect, weeks, cell, gap)
            paint_twinkling_star_specks(
                p,
                shell.adjusted(18.0, 12.0, -18.0, -12.0),
                phase + 0.23,
                density=7,
                tone="#D6E8EE",
                signal_alpha=2,
            )
        if not self._quiet_segment_mode and shell.width() > 620 and shell.height() > 132:
            paint_rotating_wire_geometry(
                p,
                QRectF(shell.right() - 86.0, shell.top() + 26.0, 42.0, 34.0),
                phase + 0.61,
                tone="#D6E8EE",
                alpha=2,
            )

        # 头部 月份标签
        p.setPen(QColor(142, 150, 160, 170))
        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(10)
        p.setFont(font)
        last_month = -1
        month_columns: list[int] = []
        for c in range(weeks):
            d = self._day_at(c, 0)
            if d and d.month != last_month:
                month_columns.append(c)
                p.drawText(QRect(left + c * (cell + gap), 0, 50, self.HEADER_H),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           f"{d.month}月")
                last_month = d.month
        self._paint_month_separators(p, month_columns, left, cell, gap, grid_top, grid_bottom)

        # 格子
        active_points: list[QPointF] = []
        summary_points: list[QPointF] = []
        cells: list[tuple[QRectF, int, bool, bool, bool]] = []
        for c in range(weeks):
            for r in range(7):
                d = self._day_at(c, r)
                x = left + c * (cell + gap)
                y = self.HEADER_H + r * (cell + gap)
                if not d:
                    continue
                ds = d.isoformat()
                row = self._activity.get(ds, {})
                level = _bucket(int(row.get("mc", 0)))
                rect = QRectF(x, y, cell, cell)
                has_summary = bool(row.get("has_summary"))
                is_hover = self._hover == (c, r)
                cells.append((rect, level, has_summary, is_hover, ds == self._selected_day))
                if level > 0:
                    active_points.append(rect.center())
                if has_summary:
                    summary_points.append(rect.center())

        if not self._quiet_segment_mode:
            self._paint_activity_trace(p, active_points)
        for rect, level, has_summary, is_hover, is_selected in cells:
            self._paint_day_cell(p, rect, level, has_summary, is_hover, is_selected)

        p.end()

    def _paint_replay_shell(self, painter: QPainter, rect: QRectF, phase: float) -> None:
        _paint_replay_source_field(painter, rect, fill_alpha=1, edge_alpha=6, phase=phase + 0.21)

        top_light = QLinearGradient(QPointF(rect.left() + 16, rect.top()), QPointF(rect.right() - 16, rect.top()))
        top_light.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_light.setColorAt(0.50, QColor(255, 255, 255, 7))
        top_light.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_light), 0.34))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.2), QPointF(rect.right() - 14, rect.top() + 1.2))

    def _paint_replay_floor(self, painter: QPainter, grid: QRectF, weeks: int, cell: int, gap: int) -> None:
        floor = QRectF(grid.left() - 6, grid.top() + grid.height() * 0.58, grid.width() + 12, grid.height() * 0.46)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.34))
        painter.drawLine(QPointF(floor.left(), floor.center().y()), QPointF(floor.right(), floor.center().y()))

        vanishing = QPointF(grid.center().x(), grid.top() - 18)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 3 + row * 2), 0.38))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(0, weeks, 6):
            x = grid.left() + index * (cell + gap)
            painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

    def _paint_month_separators(
        self,
        painter: QPainter,
        columns: list[int],
        left: int,
        cell: int,
        gap: int,
        top: int,
        bottom: int,
    ) -> None:
        for col in columns[1:]:
            x = left + col * (cell + gap) - gap / 2
            separator = QLinearGradient(QPointF(x, top), QPointF(x, bottom))
            separator.setColorAt(0.0, QColor(255, 255, 255, 0))
            separator.setColorAt(0.45, QColor(255, 255, 255, 8))
            separator.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(separator), 0.40))
            painter.drawLine(QPointF(x, top + 2), QPointF(x, bottom - 2))

    def _paint_activity_trace(self, painter: QPainter, points: list[QPointF]) -> None:
        if len(points) < 2:
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for start, end in zip(points, points[1:]):
            distance = math.hypot(end.x() - start.x(), end.y() - start.y())
            if distance > 135:
                continue
            painter.setPen(QPen(QColor(0, 0, 0, 18), 1.2))
            painter.drawLine(start, end)
            grad = QLinearGradient(start, end)
            grad.setColorAt(0.0, QColor(255, 255, 255, 5))
            grad.setColorAt(0.55, QColor(255, 255, 255, 18))
            grad.setColorAt(1.0, QColor(255, 255, 255, 6))
            painter.setPen(QPen(QBrush(grad), 0.50))
            painter.drawLine(start, end)

    def _paint_day_cell(
        self,
        painter: QPainter,
        rect: QRectF,
        level: int,
        has_summary: bool,
        hover: bool,
        selected: bool = False,
    ) -> None:
        if level <= 0:
            border = QColor(255, 255, 255, 8 if not hover else 48)
            painter.setBrush(QColor(16, 18, 20, 190))
            painter.setPen(QPen(border, 0.66 if not hover else 0.9))
            painter.drawRect(rect)
            return

        tone = QColor(_HEAT_COLORS[level])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 7 + level * 4))
        painter.drawRect(rect.adjusted(1.0, 1.5, -0.3, -0.2))

        painter.setBrush(tone)
        border = QColor(255, 255, 255, 84) if hover else QColor(255, 255, 255, 12 + level * 5)
        painter.setPen(QPen(border, 0.92 if hover else 0.58))
        painter.drawRect(rect)

        if has_summary:
            _paint_signal_pixel(
                painter,
                rect.center(),
                max(2.0, rect.width() * 0.34),
                QColor(255, 255, 255, 48),
            )
        if selected:
            selected_tone = QColor(theme.ACCENT)
            selected_tone.setAlpha(184)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(selected_tone, 1.0))
            painter.drawRect(rect.adjusted(-1.0, -1.0, 1.0, 1.0))

    def mouseMoveEvent(self, ev: QMouseEvent):
        c, r = self._coord_to_cell(ev.position().x(), ev.position().y())
        new_hover = (c, r) if c is not None and r is not None else None
        if new_hover != self._hover:
            self._hover = new_hover
            self.update()
            if new_hover:
                d = self._day_at(c, r)
                if d:
                    row = self._activity.get(d.isoformat(), {})
                    self.setToolTip(f"{d.isoformat()} · {row.get('mc', 0)} 条证据片段 · {row.get('sc', 0)} 个复盘段落")
                    return
        self.setToolTip("")

    def mousePressEvent(self, ev: QMouseEvent):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        c, r = self._coord_to_cell(ev.position().x(), ev.position().y())
        if c is None or r is None:
            return
        d = self._day_at(c, r)
        if d:
            day = d.isoformat()
            row_data = self._activity.get(day, {})
            if int(row_data.get("mc", 0) or 0) > 0 or row_data.get("has_summary"):
                self.day_clicked.emit(day)

    def _coord_to_cell(self, x: float, y: float) -> tuple[int | None, int | None]:
        cell, gap, left = self._grid_metrics()
        if y < self.HEADER_H:
            return None, None
        x = x - left
        if x < 0:
            return None, None
        col = int(x // (cell + gap))
        row = int((y - self.HEADER_H) // (cell + gap))
        if 0 <= row < 7 and col >= 0:
            return col, row
        return None, None


class _DaySummaryRecoveryField(QFrame):
    """Text-backed source field for failed day-summary generation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DaySummaryRecoveryField")
        self.setAccessibleName("单日复盘恢复场")
        self.setVisible(False)
        self.setStyleSheet(
            "QFrame#DaySummaryRecoveryField { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        status_label = QLabel("复盘生成中断")
        status_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none; "
            f"font-size: 10px; font-weight: 750; font-family: {theme.FONT_MONO};"
        )
        top.addWidget(status_label, 0)
        self._continuity = QLabel("当天复盘证据已保留")
        self._continuity.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        top.addWidget(self._continuity, 0)
        top.addStretch(1)
        root.addLayout(top)

        title = QLabel("这一天的总结还没有完成")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 760;")
        root.addWidget(title)

        self._message = QLabel("未知错误")
        self._message.setTextFormat(Qt.TextFormat.PlainText)
        self._message.setWordWrap(True)
        self._message.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,13); "
            "border-bottom: 1px solid rgba(255,255,255,5); "
            "padding: 10px 0; font-size: 12px;"
        )
        root.addWidget(self._message)

        guidance = QLabel("检查模型连接后重新生成，历史复盘和当天证据不会丢失。")
        guidance.setWordWrap(True)
        guidance.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px;")
        root.addWidget(guidance)
        root.addStretch(1)

    def set_message(self, message: str) -> None:
        detail = (message or "未知错误").strip()
        if len(detail) > 220:
            detail = detail[:219] + "..."
        self._message.setText(detail)
        self.setAccessibleDescription(f"单日复盘生成中断: {detail}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_day_summary_open_band(painter, rect, active=True, edge_alpha=11)
        painter.end()

    def uses_text_backed_recovery(self) -> bool:
        return True


class _DaySummaryHeroFrame(QFrame):
    """Open top band for one day of replay evidence."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DaySummaryHero")
        self.setStyleSheet("QFrame#DaySummaryHero { background: transparent; border: none; } QLabel { background: transparent; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_day_summary_open_band(painter, rect, active=True, edge_alpha=11)
        painter.end()

    def uses_open_summary_band(self) -> bool:
        return True


class _DaySummaryTextSurface(QFrame):
    """Open reading surface for generated day replay text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DaySummaryTextSurface")
        self.setAccessibleName("单日复盘正文场")
        self.setStyleSheet("QFrame#DaySummaryTextSurface { background: transparent; border: none; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(0)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802 - Qt helper
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            layout.addWidget(widget)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_day_summary_open_band(painter, rect, edge_alpha=9)
        painter.end()

    def uses_open_summary_band(self) -> bool:
        return True


class DaySummaryDialog(QDialog):
    """单日 summary 弹窗。"""
    def __init__(self, date_str: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"复盘 — {date_str}")
        self.setAccessibleName("单日复盘详情")
        self.setMinimumSize(660, 440)
        self.setStyleSheet(
            f"QDialog {{ background: {theme.BG}; color: {theme.FG}; }}"
            "QLabel { background: transparent; }"
        )
        self._generation_progress: dict = {}
        self._summary_status = "待生成"
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 24, 30, 20)
        v.setSpacing(10)

        self._hero = _DaySummaryHeroFrame()
        hero_lay = QVBoxLayout(self._hero)
        hero_lay.setContentsMargins(12, 11, 12, 10)
        hero_lay.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(3)
        self._eyebrow = _PixelLabel("DAY REPLAY", scale=1, color=theme.FG_FAINT)
        self._header = _PixelLabel(date_str, scale=3, color=theme.FG)
        self._header.set_lit(True)
        self._header.setAccessibleName(f"复盘日期 {date_str}")
        self._meta = QLabel("等待复盘证据")
        self._meta.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        title_box.addWidget(self._eyebrow)
        title_box.addWidget(self._header)
        title_box.addWidget(self._meta)
        top.addLayout(title_box, 1)

        self._summary_state = QLabel("等待总结")
        self._summary_state.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,18); "
            "border-bottom: 1px solid rgba(255,255,255,6); "
            f"padding: 6px 10px; font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
        )
        top.addWidget(self._summary_state, 0, Qt.AlignmentFlag.AlignTop)
        hero_lay.addLayout(top)

        self._day_strip = _DaySummarySignalStrip()
        hero_lay.addWidget(self._day_strip)
        v.addWidget(self._hero)

        self._summary_surface = _DaySummaryTextSurface()
        self._summary = QTextBrowser()
        self._summary.setStyleSheet(
            f"QTextBrowser {{ background: transparent; color: {theme.FG}; "
            f"border: none; padding: 13px; }}"
            f"QTextBrowser QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px 4px 2px; }}"
            f"QTextBrowser QScrollBar::handle:vertical {{ background: rgba(255,255,255,34); "
            f"min-height: 34px; }}"
            f"QTextBrowser QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,54); }}"
            f"QTextBrowser QScrollBar::add-line:vertical, QTextBrowser QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QTextBrowser QScrollBar::add-page:vertical, QTextBrowser QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        self._summary_surface.addWidget(self._summary)
        v.addWidget(self._summary_surface, 1)
        self._summary_error_field = _DaySummaryRecoveryField()
        v.addWidget(self._summary_error_field, 1)
        btns = QHBoxLayout()
        btns.setContentsMargins(0, 0, 0, 0)
        btns.setSpacing(0)
        action_line = QFrame()
        action_line.setFixedHeight(1)
        action_line.setStyleSheet("background: rgba(255,255,255,10); border: none;")
        btns.addWidget(action_line, 1, Qt.AlignmentFlag.AlignVCenter)
        self._regen = _DaySummaryRegenerateCommandButton("重新生成")
        self._regen.setObjectName("daySummaryRegenerateButton")
        self._regen.setAccessibleName("重新生成单日复盘")
        self._close_btn = _DaySummaryCloseCommandButton("关闭")
        self._close_btn.setObjectName("daySummaryCloseButton")
        self._close_btn.clicked.connect(self.accept)
        btns.addWidget(self._regen)
        btns.addWidget(self._close_btn)
        v.addLayout(btns)

    def uses_pixel_day_title(self) -> bool:
        return (
            isinstance(self._header, _PixelLabel)
            and self._header.uses_ide_lit_pixel_title()
            and self._header.uses_luminous_pixel_title()
        )

    def set_meta(self, sessions: int, messages: int) -> None:
        self._meta.setText(f"{sessions} 个复盘段落 · {messages} 条证据片段")
        self._day_strip.set_meta(sessions, messages)
        self._refresh_header_context()

    def summary_status(self) -> str:
        return self._summary_status

    def uses_single_replay_signal_path(self) -> bool:
        return True

    def _refresh_header_context(self) -> None:
        self._hero.repaint()
        for widget in (
            self._eyebrow,
            self._header,
            self._meta,
            self._summary_state,
            self._day_strip,
        ):
            widget.repaint()

    def set_summary(self, text: str) -> None:
        if not text:
            self.set_empty()
        else:
            self._summary_error_field.hide()
            self._summary_surface.show()
            self._summary.show()
            self._summary_state.setText("已生成总结")
            self._summary_status = "已生成"
            self._day_strip.set_mode("ready")
            self._summary.setHtml(_summary_to_html(text))
            self._regen.setEnabled(True)
            self._refresh_header_context()

    def set_empty(self) -> None:
        self._summary_error_field.hide()
        self._summary_surface.show()
        self._summary.show()
        self._summary_state.setText("无当天复盘")
        self._summary_status = "无数据"
        self._day_strip.set_mode("empty")
        self._summary.setPlainText("今天没有可复盘的证据片段。")
        self._regen.setEnabled(False)
        self._refresh_header_context()

    def set_generating(self) -> None:
        self._summary_error_field.hide()
        self._summary_surface.show()
        self._summary.show()
        self._summary_state.setText("正在生成复盘")
        self._summary_status = "生成中"
        self._day_strip.set_mode("generating")
        self._summary.setPlainText("正在把当天的复盘证据整理成总结。")
        self._regen.setEnabled(False)
        self._refresh_header_context()

    def apply_generation_progress(self, event: dict) -> None:
        if not isinstance(event, dict):
            return
        self._generation_progress = dict(event)
        title = str(event.get("title") or "正在生成当日复盘")
        message = str(event.get("message") or title)
        chars = max(0, int(event.get("chars") or 0))
        model = str(event.get("model") or "")
        self._summary_state.setText(f"{model_display_name(model)} / 生成中")
        self._summary_status = f"{chars} 字符" if chars else "生成中"
        self._summary_error_field.hide()
        self._summary_surface.show()
        self._summary.show()
        self._summary.setPlainText(message)
        self._regen.setEnabled(False)
        self._day_strip.apply_generation_progress(event)
        self._refresh_header_context()

    def current_generation_progress(self) -> dict:
        return dict(self._generation_progress)

    def set_config_missing(self) -> None:
        self._summary_error_field.hide()
        self._summary_surface.show()
        self._summary.show()
        self._summary_state.setText("需要模型链路")
        self._summary_status = "待配置"
        self._day_strip.set_mode("config")
        self._summary.setPlainText("选择并连接复盘模型后，debrief 才能生成当天的复盘总结。")
        self._regen.setEnabled(False)
        self._refresh_header_context()

    def set_evidence_preview(
        self,
        evidence: list[dict],
        *,
        can_generate: bool = False,
    ) -> None:
        labels = {
            "dialogue": "代码对话",
            "exercise": "运行验证",
            "learning": "学习进度",
        }
        lines = []
        for item in evidence[:16]:
            kind = str(
                item.get("evidence_type") or item.get("role") or "evidence"
            )
            label = labels.get(kind, "复盘证据")
            location = str(item.get("file_path") or "").strip()
            if location:
                line = item.get("line")
                location = (
                    f"{location}:{line}" if line not in (None, "") else location
                )
                label = f"{label} · {location}"
            content = str(item.get("content") or "").strip()
            if content:
                lines.append(f"{label}\n{content}")
        self._summary_error_field.hide()
        self._summary_surface.show()
        self._summary.show()
        self._summary_state.setText("本地证据已保存")
        self._summary_status = "本地证据"
        self._day_strip.set_mode("local")
        self._summary.setPlainText(
            "\n\n".join(lines) if lines else "今天没有可复盘的证据片段。"
        )
        self._regen.setEnabled(bool(can_generate))
        self._refresh_header_context()

    def set_error(self, message: str) -> None:
        self._summary_state.setText("生成中断")
        self._summary_status = "失败"
        self._day_strip.set_mode("error")
        self._summary.hide()
        self._summary_surface.hide()
        self._summary_error_field.set_message(message)
        self._summary_error_field.show()
        self._regen.setEnabled(True)
        self._refresh_header_context()


class _DaySummarySignalStrip(QFrame):
    """Small evidence rail for one replay day."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sessions = 0
        self._messages = 0
        self._summary_ready = False
        self._mode = "empty"
        self._generation_event: dict = {}
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(58)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(54)
        self.setMaximumHeight(62)
        self.setAccessibleName("单日复盘证据源线")
        self.setStyleSheet("background: transparent;")

    def set_meta(self, sessions: int, messages: int) -> None:
        self._sessions = max(0, int(sessions or 0))
        self._messages = max(0, int(messages or 0))
        self._sync_accessibility()
        self.update()

    def set_summary_ready(self, ready: bool) -> None:
        self.set_mode("ready" if ready else "empty")

    def set_mode(self, mode: str) -> None:
        self._mode = mode or "empty"
        self._summary_ready = self._mode == "ready"
        self._sync_timer()
        self._sync_accessibility()
        self.update()

    def apply_generation_progress(self, event: dict) -> None:
        if not isinstance(event, dict):
            return
        self._generation_event = dict(event)
        self._mode = "generating"
        self._summary_ready = False
        self._sync_accessibility()
        self._sync_timer()
        self.update()

    def generation_progress_snapshot(self) -> dict:
        return dict(self._generation_event)

    def signal_snapshot(self) -> list[dict[str, object]]:
        return [
            {"label": label, "value": value, "ready": ready}
            for label, ready, value in self._labels()
        ]

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audits."""
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        live = self._mode == "generating" and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.020) % 1.0
        self.update()

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)
        _paint_day_summary_open_band(
            painter,
            rect,
            active=self._mode in {"generating", "ready", "error"},
            edge_alpha=9,
        )

        labels = self._labels()
        left = rect.left() + 22
        right = rect.right() - 22
        y = rect.center().y() - 4
        points = [
            QPointF(left + (right - left) * index / max(1, len(labels) - 1), y)
            for index in range(len(labels))
        ]
        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.72))
        painter.drawLine(points[0], points[-1])
        active_index = self._active_index()
        if active_index > 0:
            painter.setPen(QPen(QColor(169, 221, 243, 92), 0.9))
            painter.drawLine(points[0], points[active_index])
        if self._mode == "generating":
            segment_start = points[max(0, active_index - 1)].x()
            segment_end = points[active_index].x()
            pulse_x = segment_start + (segment_end - segment_start) * self._phase
            painter.setPen(QPen(QColor(169, 221, 243, 148), 1.0))
            painter.drawLine(QPointF(max(segment_start, pulse_x - (segment_end - segment_start) * 0.28), y), QPointF(pulse_x, y))
            _paint_signal_pixel(painter, QPointF(pulse_x, y), 3.0, QColor(169, 221, 243, 210))

        for index, (label, ready, value) in enumerate(labels):
            point = points[index]
            active = self._active_index() == index
            tone = self._tone() if (ready or active) else QColor(theme.FG_FAINT)
            _paint_signal_pixel(
                painter,
                point,
                5.0 if active else 3.0,
                _alpha(tone, 210 if active else 120 if ready else 48),
            )

            font = QFont()
            font.setPointSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if ready else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.top() + 6, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
            font.setBold(False)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG_FAINT))
            value = painter.fontMetrics().elidedText(
                value,
                Qt.TextElideMode.ElideRight,
                112,
            )
            painter.drawText(
                QRectF(point.x() - 58, rect.bottom() - 15, 116, 12),
                Qt.AlignmentFlag.AlignCenter,
                value,
            )
        painter.end()

    def _labels(self) -> list[tuple[str, bool, str]]:
        if self._mode == "generating" and self._generation_event:
            backend_index = max(0, int(self._generation_event.get("active_index") or 0))
            chars = max(0, int(self._generation_event.get("chars") or 0))
            model = model_display_name(str(self._generation_event.get("model") or ""))
            return [
                ("证据", True, f"{self._messages} 条"),
                ("模型", backend_index >= 1, model),
                ("总结", backend_index >= 2, f"{chars} 字" if chars else "等待"),
            ]
        if self._mode == "ready":
            return [
                ("证据", True, f"{self._messages} 条"),
                ("复盘段落", True, f"{self._sessions} 段"),
                ("总结", True, "已生成"),
            ]
        if self._mode == "error":
            return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "连接中断"), ("总结", False, "待生成")]
        if self._mode == "config":
            return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "待配置"), ("总结", False, "等待")]
        if self._mode == "local":
            return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "未连接"), ("总结", True, "本地记录")]
        return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "未调用"), ("总结", False, "无数据")]

    def _sync_accessibility(self) -> None:
        values = "，".join(f"{label} {value}" for label, _ready, value in self._labels())
        self.setAccessibleDescription(f"{self._sessions} 个复盘段落，{values}")

    def _active_index(self) -> int:
        if self._mode == "generating" and self._generation_event:
            return min(2, max(0, int(self._generation_event.get("active_index") or 0)))
        return {
            "empty": 0,
            "config": 1,
            "generating": 1,
            "error": 1,
            "ready": 2,
        }.get(self._mode, 0)

    def _tone(self) -> QColor:
        if self._mode == "error":
            return QColor(238, 241, 244, 210)
        if self._mode == "config":
            return QColor(198, 204, 212, 190)
        if self._mode == "generating":
            return QColor(255, 255, 255, 220)
        if self._mode == "ready":
            return QColor(226, 232, 238, 220)
        return QColor(theme.FG_FAINT)


class _CalendarEmptyTrailSignal(QFrame):
    """Static replay-intake path for an empty history page."""

    _NODES = ("代码证据", "留下复盘", "沉淀轨迹")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self.setMinimumHeight(132)
        self.setMaximumHeight(220)
        self.setAccessibleName("复盘轨迹接入信号")
        self.setAccessibleDescription("代码证据、留下复盘、沉淀轨迹三步起始路径")
        self.setStyleSheet("background: transparent;")

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        self._sync_timer()

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _draw_pixel_text(
            painter,
            QPointF(rect.left(), rect.top() + 4),
            "TRAIL INTAKE",
            scale=1,
            color=QColor(142, 150, 160, 168),
        )
        y = rect.center().y() + 2
        left = rect.left() + 42
        right = rect.right() - 42
        node_positions = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        for index in range(13):
            x = left + (right - left) * index / 12
            strength = 8 if index in {0, 6, 12} else 3
            painter.setPen(QPen(QColor(255, 255, 255, strength), 0.42))
            painter.drawLine(QPointF(x, y - 17), QPointF(x, y + 17))

        lane = QLinearGradient(QPointF(left, y), QPointF(right, y))
        lane.setColorAt(0.0, QColor(183, 170, 132, 146))
        lane.setColorAt(0.48, QColor(166, 170, 163, 74))
        lane.setColorAt(1.0, QColor(243, 241, 234, 38))
        painter.setPen(QPen(QBrush(lane), 0.82))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        for index, (label, point) in enumerate(zip(self._NODES, node_positions)):
            active = index == 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(
                QColor(183, 170, 132, 224)
                if active
                else QColor(226, 228, 220, 158)
            )
            size = 5.0 if active else 3.2
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(10)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(
                QColor(235, 226, 204, 218)
                if active
                else QColor(151, 156, 149, 184)
            )
            painter.drawText(
                QRectF(point.x() - 48, rect.bottom() - 22, 96, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _CalendarEmptyTrailState(QFrame):
    """Text-backed empty state for the first replay trail."""

    start_replay_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CalendarEmptyTrailState")
        self.setAccessibleName("复盘轨迹空状态")
        self.setAccessibleDescription(
            "尚无复盘轨迹。完成一次代码复盘后，日期、证据线索、概念数量和总结状态会出现在这里。"
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(
            "QFrame#CalendarEmptyTrailState { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        self.setMinimumHeight(360)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 24)
        root.setSpacing(16)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        status_label = _PixelLabel("FIRST REPLAY", scale=1, color=theme.FG_FAINT)
        top.addWidget(status_label, 0)
        self._detail = QLabel("代码证据 -> 复盘路线 -> 学习轨迹")
        self._detail.setAccessibleName("复盘轨迹生成路径")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px; font-family: {theme.FONT_MONO};")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        hero = QHBoxLayout()
        hero.setContentsMargins(0, 0, 0, 0)
        hero.setSpacing(30)
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        self._title = QLabel("等待第一次复盘轨迹")
        self._title.setAccessibleName("等待第一次复盘轨迹")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 24px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        copy.addWidget(self._title)

        self._body = QLabel("完成一次代码复盘后，日期、证据线索、概念数量和总结状态会沉淀到这里。")
        self._body.setAccessibleName("复盘轨迹说明")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 14px;")
        copy.addWidget(self._body)
        hero.addLayout(copy, 1)

        self._start_replay = QPushButton("开始第一次代码复盘")
        self._start_replay.setAccessibleName("开始第一次代码复盘")
        self._start_replay.setAccessibleDescription(
            "打开当前项目的代码证据，选择一行并开始第一次复盘"
        )
        self._start_replay.setIcon(load_icon("play", 14, theme.FG))
        self._start_replay.setMinimumSize(220, 48)
        self._start_replay.setStyleSheet(theme.PRIMARY_BTN_QSS)
        self._start_replay.clicked.connect(self.start_replay_requested.emit)
        hero.addWidget(self._start_replay, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(hero)

        self._signal = _CalendarEmptyTrailSignal()
        root.addWidget(self._signal, 1)

        path = QHBoxLayout()
        path.setContentsMargins(0, 0, 0, 0)
        path.setSpacing(28)
        for label, value in (
            ("01 选择证据", "从当前项目选择一行代码"),
            ("02 留下复盘", "解释它为什么这样运行"),
            ("03 沉淀轨迹", "保存日期、证据与相关概念"),
        ):
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(4)
            label_widget = QLabel(label)
            label_widget.setAccessibleName(f"复盘轨迹{label}")
            label_widget.setStyleSheet(
                f"color: {theme.ACCENT_AMBER}; font-size: 11px; "
                f"font-weight: 720; font-family: {theme.FONT_MONO};"
            )
            value_widget = QLabel(value)
            value_widget.setAccessibleName(f"{label}: {value}")
            value_widget.setWordWrap(True)
            value_widget.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px;")
            item.addWidget(label_widget)
            item.addWidget(value_widget)
            path.addLayout(item, 1)
        root.addLayout(path)

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        super().paintEvent(ev)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_replay_source_field(painter, rect, fill_alpha=2, edge_alpha=8, phase=0.18)
        painter.end()

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True


class _RecentReplayLedger(QFrame):
    """Latest active replay days rendered as one quiet, clickable evidence ledger."""

    day_clicked = Signal(str)
    _MAX_ROWS = 4
    _HEADER_H = 34.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list[dict] = []
        self._hover_index = -1
        self._focus_index = 0
        self._selected_day = ""
        self.setAccessibleName("近期复盘记录带")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(148)
        self.setMaximumHeight(172)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent;")

    def set_activity(self, rows: list[dict]) -> None:
        active_rows = [
            dict(row)
            for row in rows
            if int(row.get("mc", 0) or 0) > 0
            or int(row.get("sc", 0) or 0) > 0
            or bool(row.get("has_summary"))
        ]
        self._rows = sorted(active_rows, key=lambda row: str(row.get("d") or ""), reverse=True)[: self._MAX_ROWS]
        self._hover_index = -1
        self._focus_index = min(self._focus_index, max(0, len(self._rows) - 1))
        if self._rows:
            dates = ", ".join(str(row.get("d") or "") for row in self._rows)
            self.setAccessibleDescription(f"最近 {len(self._rows)} 个复盘日: {dates}")
        else:
            self.setAccessibleDescription("暂无近期复盘记录")
        self.update()

    def set_selected_day(self, day: str) -> None:
        self._selected_day = day if day in self.row_dates() else ""
        self.update()

    def row_dates(self) -> list[str]:
        return [str(row.get("d") or "") for row in self._rows]

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_pixel_dates(self) -> bool:
        return True

    def _row_rect(self, index: int) -> QRectF:
        available = max(1.0, self.height() - self._HEADER_H - 8.0)
        row_h = available / max(1, self._MAX_ROWS)
        return QRectF(0.0, self._HEADER_H + index * row_h, float(self.width()), row_h)

    def _row_at(self, point: QPointF) -> int:
        for index in range(len(self._rows)):
            if self._row_rect(index).contains(point):
                return index
        return -1

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        index = self._row_at(event.position())
        if index != self._hover_index:
            self._hover_index = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._hover_index != -1:
            self._hover_index = -1
            self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._rows:
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Right):
            self._focus_index = min(len(self._rows) - 1, self._focus_index + 1)
        elif event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Left):
            self._focus_index = max(0, self._focus_index - 1)
        elif event.key() == Qt.Key.Key_Home:
            self._focus_index = 0
        elif event.key() == Qt.Key.Key_End:
            self._focus_index = len(self._rows) - 1
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.day_clicked.emit(str(self._rows[self._focus_index].get("d") or ""))
            event.accept()
            return
        else:
            super().keyPressEvent(event)
            return
        self.update()
        event.accept()

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._row_at(event.position())
            if 0 <= index < len(self._rows):
                self.day_clicked.emit(str(self._rows[index].get("d") or ""))
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12.0, rect.top() + 10.0),
            "RECENT REPLAY",
            scale=1,
            color=QColor(168, 176, 186, 172),
        )
        header_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 10)
        painter.setFont(header_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 132.0, rect.top() + 4.0, rect.width() - 144.0, 18.0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            "最近完成或仍待整理的复盘日",
        )
        painter.setPen(QPen(QColor(255, 255, 255, 15), 0.6))
        painter.drawLine(
            QPointF(rect.left() + 12.0, self._HEADER_H - 2.0),
            QPointF(rect.right() - 12.0, self._HEADER_H - 2.0),
        )

        max_messages = max((int(row.get("mc", 0) or 0) for row in self._rows), default=1)
        label_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 10)
        for index, row in enumerate(self._rows):
            row_rect = self._row_rect(index).adjusted(12.0, 0.0, -12.0, 0.0)
            hovered = index == self._hover_index
            keyboard_focused = self.hasFocus() and index == self._focus_index
            if hovered or keyboard_focused:
                painter.fillRect(row_rect, QColor(255, 255, 255, 4))

            line_y = row_rect.bottom() - 0.7
            painter.setPen(QPen(QColor(255, 255, 255, 18 if keyboard_focused else 13 if hovered else 7), 0.5))
            painter.drawLine(QPointF(row_rect.left(), line_y), QPointF(row_rect.right(), line_y))

            day = str(row.get("d") or "")
            selected = day == self._selected_day
            if selected:
                painter.fillRect(row_rect, _alpha(theme.ACCENT, 7))
            messages = int(row.get("mc", 0) or 0)
            sessions = int(row.get("sc", 0) or 0)
            has_summary = bool(row.get("has_summary"))

            date_color = QColor(theme.FG if selected or index == 0 else theme.FG_DIM)
            date_color.setAlpha(218 if selected else 194 if index == 0 else 112)
            date_size = _pixel_text_size(day, scale=2)
            _draw_pixel_text(
                painter,
                QPointF(
                    row_rect.left(),
                    row_rect.center().y() - date_size.height() / 2,
                ),
                day,
                scale=2,
                color=date_color,
            )

            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(row_rect.left() + row_rect.width() * 0.21, row_rect.top(), row_rect.width() * 0.12, row_rect.height()),
                Qt.AlignmentFlag.AlignCenter,
                f"{messages} 条证据",
            )

            lane_left = row_rect.left() + row_rect.width() * 0.36
            lane_right = row_rect.left() + row_rect.width() * 0.68
            lane_y = row_rect.center().y()
            painter.setPen(QPen(QColor(255, 255, 255, 15), 0.65))
            painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
            ratio = min(1.0, messages / max(1, max_messages))
            active_right = lane_left + (lane_right - lane_left) * ratio
            painter.setPen(QPen(QColor(theme.ACCENT if selected or index == 0 else theme.FG_DIM), 0.9))
            painter.drawLine(QPointF(lane_left, lane_y), QPointF(active_right, lane_y))
            _paint_signal_pixel(
                painter,
                QPointF(active_right, lane_y),
                3.2 if selected or index == 0 else 2.4,
                _alpha(
                    theme.ACCENT if selected or index == 0 else theme.FG_DIM,
                    196 if selected else 176 if index == 0 else 92,
                ),
            )

            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(row_rect.left() + row_rect.width() * 0.71, row_rect.top(), row_rect.width() * 0.12, row_rect.height()),
                Qt.AlignmentFlag.AlignCenter,
                f"{sessions} 个段落",
            )
            state_tone = QColor(theme.FG if has_summary else theme.FG_FAINT)
            painter.setPen(state_tone)
            painter.drawText(
                QRectF(row_rect.left() + row_rect.width() * 0.84, row_rect.top(), row_rect.width() * 0.15, row_rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                "已生成总结" if has_summary else "待生成总结",
            )

        painter.end()


class _ReplayDayFocusRail(QFrame):
    """One selected replay day, backed by the same evidence used by the dialog."""

    day_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._day_value = ""
        self.setAccessibleName("当前复盘日摘要带")
        self.setMinimumHeight(66)
        self.setMaximumHeight(72)
        self.setStyleSheet(
            f"_ReplayDayFocusRail {{ background: {theme.BG_PANEL}; "
            f"border-top: 1px solid {theme.BORDER}; border-bottom: 1px solid {theme.BORDER}; }}"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 10, 9)
        layout.setSpacing(14)

        date_box = QVBoxLayout()
        date_box.setContentsMargins(0, 0, 0, 0)
        date_box.setSpacing(3)
        eyebrow = QLabel("CURRENT REPLAY")
        eyebrow.setStyleSheet(
            f"background: transparent; color: {theme.FG_FAINT}; font-size: 8px; "
            f"font-family: {theme.FONT_MONO};"
        )
        self._date = _PixelLabel("---- -- --", scale=2, color=theme.FG)
        date_box.addWidget(eyebrow)
        date_box.addWidget(self._date)
        layout.addLayout(date_box)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setStyleSheet(f"color: {theme.BORDER}; background: transparent;")
        layout.addWidget(divider)

        detail_box = QVBoxLayout()
        detail_box.setContentsMargins(0, 0, 0, 0)
        detail_box.setSpacing(4)
        self._project = QLabel("本地项目")
        self._project.setStyleSheet(
            f"background: transparent; color: {theme.FG}; font-size: 12px; font-weight: 600;"
        )
        self._detail = QLabel("")
        self._detail.setStyleSheet(
            f"background: transparent; color: {theme.FG_DIM}; font-size: 11px;"
        )
        detail_box.addWidget(self._project)
        detail_box.addWidget(self._detail)
        layout.addLayout(detail_box, 1)

        self._open = QPushButton("查看复盘")
        self._open.setObjectName("calendarOpenSelectedReplay")
        self._open.setAccessibleName("查看当前复盘日")
        self._open.setIcon(load_icon("route", 14, theme.FG))
        self._open.setFixedSize(112, 32)
        self._open.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open.setStyleSheet(
            f"QPushButton {{ background: {theme.BG_ELEVATED}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER}; font-size: 12px; "
            "padding: 0 10px; } "
            f"QPushButton:hover {{ background: {theme.BG_HOVER}; border-color: {theme.FG_FAINT}; }}"
        )
        self._open.clicked.connect(self._emit_day)
        layout.addWidget(self._open, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_day(
        self,
        day: str,
        *,
        project_name: str,
        evidence_count: int,
        segment_count: int,
        concept_count: int,
        has_summary: bool,
    ) -> None:
        self._day_value = day
        self._date.set_text(day)
        self._project.setText(project_name or "本地项目")
        concept_text = f"{concept_count} 个相关概念" if concept_count else "概念待提取"
        summary_text = "总结已生成" if has_summary else "总结待生成"
        self._detail.setText(
            f"{evidence_count} 条证据  ·  {segment_count} 个复盘段落  ·  "
            f"{concept_text}  ·  {summary_text}"
        )
        self.setAccessibleDescription(
            f"{day}, {self._project.text()}, {evidence_count} 条证据, "
            f"{segment_count} 个复盘段落, {concept_text}, {summary_text}"
        )
        self._open.setEnabled(True)

    def clear_day(self) -> None:
        self._day_value = ""
        self._date.set_text("---- -- --")
        self._project.setText("暂无复盘")
        self._detail.clear()
        self._open.setEnabled(False)

    def uses_evidence_backed_summary(self) -> bool:
        return True

    def _emit_day(self) -> None:
        if self._day_value:
            self.day_clicked.emit(self._day_value)


class CalendarPanel(QWidget):
    """日历视图 = 标题 + 热力图 + 提示行"""
    day_clicked = Signal(str)
    start_replay_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("复盘轨迹页面")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(f"CalendarPanel {{ background: {theme.BG}; }}")
        self._ambient_phase = 0.0
        self._quiet_segment_mode = True
        self._rows_by_day: dict[str, dict] = {}
        self._concepts: list[dict] = []
        self._evidence_by_day: dict[str, list[dict]] = {}
        self._project_name = ""
        self._activity_snapshot: tuple[list[dict], list[dict], dict[str, list[dict]], str] | None = None
        self._selected_day = ""
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(118)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        head = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(4)
        self._pixel_eyebrow = _PixelLabel("REPLAY CALENDAR", scale=1, color=theme.FG_FAINT)
        title_box.addWidget(self._pixel_eyebrow, 0, Qt.AlignmentFlag.AlignLeft)
        self._title = QLabel("复盘轨迹")
        self._title.setAccessibleName("复盘轨迹")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        subtitle = QLabel("把每次复盘沉淀为日期、代码证据与学习节奏")
        subtitle.setAccessibleName("复盘轨迹页面说明")
        subtitle.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 13px;")
        title_box.addWidget(self._title)
        title_box.addWidget(subtitle)
        head.addLayout(title_box, 1)
        self._streak_label = QLabel("")
        self._streak_label.setStyleSheet(
            f"background: transparent; color: {theme.FG_DIM}; font-size: 12px; font-family: {theme.FONT_MONO};"
        )
        head.addWidget(self._streak_label)
        layout.addLayout(head)

        self._metric_rail = _CalendarMetricRail()
        metrics = QHBoxLayout(self._metric_rail)
        metrics.setContentsMargins(10, 8, 10, 8)
        metrics.setSpacing(0)
        self._active_metric = _CalendarMetric("活跃天数")
        self._session_metric = _CalendarMetric("复盘段落")
        self._message_metric = _CalendarMetric("证据片段")
        self._summary_metric = _CalendarMetric("已生成总结")
        for metric in (self._active_metric, self._session_metric, self._message_metric, self._summary_metric):
            metric.use_rail_style()
            metrics.addWidget(metric, 1)
        layout.addWidget(self._metric_rail)

        self._empty_trail = _CalendarEmptyTrailState()
        self._empty_trail.start_replay_requested.connect(
            self.start_replay_requested.emit
        )
        self._empty_trail.hide()
        layout.addWidget(self._empty_trail, 1)

        self._trail_field = QWidget()
        self._trail_field.setAccessibleName("年度复盘轨迹场")
        self._trail_field.setStyleSheet("background: transparent;")
        trail_layout = QVBoxLayout(self._trail_field)
        trail_layout.setContentsMargins(0, 0, 0, 0)
        trail_layout.setSpacing(10)

        self._heatmap = HeatmapView()
        self._heatmap.day_clicked.connect(self._open_day)
        trail_layout.addWidget(self._heatmap)

        self._day_focus = _ReplayDayFocusRail()
        self._day_focus.day_clicked.connect(self._open_day)
        self._day_focus.hide()
        trail_layout.addWidget(self._day_focus)

        self._insight = QLabel("点一个日期查看当天复盘。圆点表示已生成当日总结。")
        self._insight.setWordWrap(True)
        self._insight.setContentsMargins(2, 0, 0, 0)
        self._insight.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 12px;")
        trail_layout.addWidget(self._insight)

        self._recent_ledger = _RecentReplayLedger()
        self._recent_ledger.day_clicked.connect(self._open_day)
        trail_layout.addWidget(self._recent_ledger)
        trail_layout.addStretch(1)
        layout.addWidget(self._trail_field, 1)

        self._empty_tail = QWidget()
        self._empty_tail.setStyleSheet("background: transparent;")
        self._empty_tail.hide()
        layout.addWidget(self._empty_tail, 1)

    def uses_calendar_black_field(self) -> bool:
        return True

    def uses_calendar_motion_accents(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_pixel_title_language(self) -> bool:
        return self._pixel_eyebrow.text() == "REPLAY CALENDAR"

    def uses_quiet_replay_history_workspace(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = float(phase or 0.0) % 1.0
        self._empty_trail._signal.set_animation_phase(self._ambient_phase)
        self._heatmap.set_animation_phase(self._ambient_phase)
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self.set_animation_phase(self._ambient_phase + 0.0035)

    def _sync_ambient_timer(self) -> None:
        active = False
        if active and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not active and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, ev):  # noqa: N802 - Qt override
        painter = QPainter(self)
        rect = QRectF(self.rect())
        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_BG))
            painter.setPen(QPen(QColor(255, 255, 255, 12), 0.6))
            painter.drawLine(QPointF(rect.left() + 22, rect.top() + 1), QPointF(rect.right() - 22, rect.top() + 1))
            painter.end()
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        _paint_calendar_black_field(painter, rect, phase)
        content = rect.adjusted(18, 18, -18, -18)
        _paint_calendar_signal_specks(painter, content, phase, density=0.36)
        paint_twinkling_star_specks(
            painter,
            content.adjusted(28.0, 24.0, -28.0, -24.0),
            phase + 0.04,
            density=9,
            tone="#D6E8EE",
            signal_alpha=3,
        )
        if content.width() > 560 and content.height() > 420:
            _paint_calendar_wire_volume(
                painter,
                QPointF(content.right() - 46, content.bottom() - 52),
                12,
                (phase + 0.58) % 1.0,
            )
            _paint_calendar_wire_volume(
                painter,
                QPointF(content.left() + 68, content.top() + 118),
                10,
                (phase + 0.18) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(
                    content.left() + content.width() * 0.58,
                    content.top() + content.height() * 0.58,
                    42.0,
                    34.0,
                ),
                phase + 0.31,
                tone="#D6E8EE",
                alpha=3,
            )

        drift = int(phase * 72)
        for x in range(int(content.left()) - 72 + drift, int(content.right()), 72):
            for y in range(int(content.top()) + 3, int(content.bottom()), 72):
                pulse = (1 + math.sin(phase * math.tau + x * 0.017 + y * 0.021)) / 2
                if (x * 7 + y * 3) % 23 == 0:
                    painter.setPen(QPen(QColor(255, 255, 255, 2 + int(pulse * 2)), 0.72))
                    painter.drawPoint(QPointF(x, y))

        route = QPainterPath(QPointF(content.left() + 10, content.top() + content.height() * 0.43))
        route.cubicTo(
            content.left() + content.width() * 0.26,
            content.top() + content.height() * 0.31,
            content.left() + content.width() * 0.52,
            content.top() + content.height() * 0.58,
            content.right() - 16,
            content.top() + content.height() * 0.47,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.38))
        painter.drawPath(route)

        top_signal = QLinearGradient(QPointF(content.left(), content.top()), QPointF(content.right(), content.top()))
        top_signal.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_signal.setColorAt(0.44, QColor(255, 255, 255, 5))
        top_signal.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_signal), 0.34))
        painter.drawLine(QPointF(content.left() + 4, content.top() + 1), QPointF(content.right() - 4, content.top() + 1))
        painter.end()

    def _select_day(self, day: str) -> bool:
        row = self._rows_by_day.get(day)
        if row is None or not _has_replay_activity(row):
            return False
        self._selected_day = day
        self._heatmap.set_selected_day(day)
        self._recent_ledger.set_selected_day(day)
        evidence = list(self._evidence_by_day.get(day, []))
        evidence_paths = {
            str(item.get("file_path") or "").strip()
            for item in evidence
            if str(item.get("file_path") or "").strip()
        }
        evidence_names = {path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] for path in evidence_paths}
        related_concepts = {
            str(concept.get("id") or concept.get("name") or index)
            for index, concept in enumerate(self._concepts)
            if (
                str(concept.get("file_path") or "").strip() in evidence_paths
                or str(concept.get("file_path") or "").strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
                in evidence_names
            )
            and str(concept.get("file_path") or "").strip()
        }
        self._day_focus.set_day(
            day,
            project_name=self._project_name,
            evidence_count=max(len(evidence), int(row.get("mc", 0) or 0)),
            segment_count=int(row.get("sc", 0) or 0),
            concept_count=len(related_concepts),
            has_summary=bool(row.get("has_summary")),
        )
        self._day_focus.show()
        return True

    def _open_day(self, day: str) -> None:
        if self._select_day(day):
            self.day_clicked.emit(day)

    def set_activity(
        self,
        rows: list[dict],
        *,
        concepts: list[dict] | None = None,
        evidence_by_day: dict[str, list[dict]] | None = None,
        project_name: str = "",
    ) -> None:
        snapshot = (
            [dict(row) for row in rows],
            [dict(concept) for concept in (concepts or [])],
            {day: [dict(item) for item in items] for day, items in (evidence_by_day or {}).items()},
            project_name.strip(),
        )
        if snapshot == self._activity_snapshot:
            return
        self._rows_by_day = {str(row.get("d") or ""): row for row in rows if row.get("d")}
        self._concepts = list(concepts or [])
        self._evidence_by_day = dict(evidence_by_day or {})
        self._project_name = project_name.strip()
        self._heatmap.set_activity(rows)
        self._recent_ledger.set_activity(rows)
        metrics = _calendar_metrics(rows)
        self._active_metric.set_value(str(metrics["active_days"]))
        self._session_metric.set_value(str(metrics["sessions"]))
        self._message_metric.set_value(str(metrics["messages"]))
        self._summary_metric.set_value(str(metrics["summary_days"]))
        self._metric_rail.setAccessibleDescription(
            f"{metrics['active_days']} 个活跃复盘日, "
            f"{metrics['sessions']} 个复盘段落, "
            f"{metrics['messages']} 条证据片段, "
            f"{metrics['summary_days']} 个已生成总结"
        )
        # 计算 streak
        days_with_activity = sorted(
            [str(r.get("d") or "") for r in rows if r.get("d") and _has_replay_activity(r)],
            reverse=True,
        )
        streak = 0
        if days_with_activity:
            today = date.today()
            cur = today
            for ds in days_with_activity:
                if ds == cur.isoformat():
                    streak += 1
                    cur = cur - timedelta(days=1)
                elif ds < cur.isoformat():
                    break
        total_days = len(days_with_activity)
        if metrics["peak_day"]:
            latest_day = days_with_activity[0]
            if streak:
                self._streak_label.setText(f"连续 {streak} 天 · 累计 {total_days} 天")
            else:
                self._streak_label.setText(f"累计 {total_days} 天 · 最近 {latest_day[5:]}")
            self._metric_rail.show()
            self._empty_trail.hide()
            self._trail_field.show()
            self._empty_tail.hide()
            selected = self._selected_day if self._selected_day in days_with_activity else latest_day
            self._select_day(selected)
            if metrics["peak_messages"]:
                lead = f"峰值复盘日 {metrics['peak_day']} · {metrics['peak_messages']} 条证据片段。"
            else:
                lead = f"最近复盘日 {latest_day} · 当日总结已保留。"
            self._insight.setText(
                f"{lead} 点日期查看当日总结，圆点表示已生成。当前摘要来自真实项目证据。"
            )
            self.setAccessibleDescription(
                f"{self._project_name or '本地项目'}, {total_days} 个活跃复盘日, "
                f"当前选择 {selected}"
            )
        else:
            self._streak_label.clear()
            self._metric_rail.hide()
            self._empty_trail.show()
            self._trail_field.hide()
            self._empty_tail.hide()
            self._selected_day = ""
            self._heatmap.set_selected_day("")
            self._recent_ledger.set_selected_day("")
            self._day_focus.clear_day()
            self._day_focus.hide()
            self._insight.setText("第一次复盘完成后，debrief 会把日期、证据片段和总结状态写入轨迹。")
            self.setAccessibleDescription("暂无复盘轨迹")
        self._activity_snapshot = snapshot

"""Interactive replay knowledge tree plus date-ledger summaries.

The primary surface is a low-power QGraphicsScene: draggable date/evidence
endpoints redraw only while manipulated. The compact calendar model remains as
the date-index compatibility layer for existing summaries and tests.
"""
from __future__ import annotations

import math
from html import escape
from datetime import date, datetime, timedelta
from typing import Callable

from PySide6.QtCore import (
    QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QMouseEvent, QPainter,
    QPainterPath, QPen, QRadialGradient,
)
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsItem, QGraphicsObject, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QLabel, QPushButton, QStyle, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from ..core.model_catalog import model_display_name
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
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


def _calendar_metrics(rows: list[dict]) -> dict[str, int | str]:
    active_rows = [r for r in rows if int(r.get("mc", 0) or 0) > 0]
    total_messages = sum(int(r.get("mc", 0) or 0) for r in rows)
    total_sessions = sum(int(r.get("sc", 0) or 0) for r in rows)
    summary_days = sum(1 for r in rows if r.get("has_summary"))
    if active_rows:
        peak = max(active_rows, key=lambda r: int(r.get("mc", 0) or 0))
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
        self._value.setStyleSheet(
            f"background: transparent; color: {theme.FG}; "
            f"font-size: 16px; font-weight: 760; font-family: {theme.FONT_MONO};"
        )
        self._label = QLabel(label)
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
        self._phase = 0.0
        self._quiet_segment_mode = True
        self.setAccessibleName("复盘轨迹材料账本")
        self.setAccessibleDescription("等待复盘轨迹写入")
        self.setStyleSheet("background: transparent;")

    def set_activity(self, activity_rows: list[dict]) -> None:
        self._activity = {r["d"]: r for r in activity_rows}
        active = sum(1 for row in activity_rows if int(row.get("mc", 0) or 0) > 0)
        summaries = sum(1 for row in activity_rows if row.get("has_summary"))
        self.setAccessibleDescription(f"{active} 个活跃复盘日, {summaries} 个已生成总结")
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
        font.setPointSize(9)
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
        cells: list[tuple[QRectF, int, bool, bool]] = []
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
                cells.append((rect, level, has_summary, is_hover))
                if level > 0:
                    active_points.append(rect.center())
                if has_summary:
                    summary_points.append(rect.center())

        if not self._quiet_segment_mode:
            self._paint_activity_trace(p, active_points)
        for rect, level, has_summary, is_hover in cells:
            self._paint_day_cell(p, rect, level, has_summary, is_hover)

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

    def _paint_day_cell(self, painter: QPainter, rect: QRectF, level: int, has_summary: bool, hover: bool) -> None:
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
            self.day_clicked.emit(d.isoformat())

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
        self._summary.setPlainText("保存 API Key 后，debrief 才能生成当天的 LLM 复盘总结。")
        self._regen.setEnabled(False)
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
            font.setPointSize(7)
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
            return [("证据", True, f"{self._messages} 条"), ("模型", True, f"{self._sessions} 段"), ("总结", True, "已生成")]
        if self._mode == "error":
            return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "连接中断"), ("总结", False, "待生成")]
        if self._mode == "config":
            return [("证据", self._messages > 0, f"{self._messages} 条"), ("模型", False, "待配置"), ("总结", False, "等待")]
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

    _NODES = ("代码", "复盘", "轨迹")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self.setMinimumHeight(88)
        self.setMaximumHeight(104)
        self.setAccessibleName("复盘轨迹接入信号")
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
        y = rect.center().y() - 2
        left = rect.left() + 30
        right = rect.right() - 30
        node_positions = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.62))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        for index, (label, point) in enumerate(zip(self._NODES, node_positions)):
            active = index == 1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(140, 190, 220, 210) if active else QColor(238, 242, 246, 164))
            size = 4.0 if active else 3.0
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(8)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(216, 222, 228, 206) if active else QColor(132, 140, 150, 174))
            painter.drawText(
                QRectF(point.x() - 28, rect.bottom() - 18, 56, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _CalendarEmptyTrailState(QFrame):
    """Text-backed empty state for the first replay trail."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CalendarEmptyTrailState")
        self.setAccessibleName("复盘轨迹空状态")
        self.setStyleSheet(
            "QFrame#CalendarEmptyTrailState { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        status_label = _PixelLabel("FIRST REPLAY", scale=1, color=theme.FG_FAINT)
        top.addWidget(status_label, 0)
        self._detail = QLabel("代码证据 -> 复盘路线 -> 学习轨迹")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO};")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel("等待第一次复盘轨迹")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        root.addWidget(self._title)

        body = QLabel("完成一次代码复盘后，日期、证据线索、概念数量和总结状态会沉淀到这里。")
        body.setWordWrap(True)
        body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        root.addWidget(body)

        self._signal = _CalendarEmptyTrailSignal()
        root.addWidget(self._signal)

        path = QHBoxLayout()
        path.setContentsMargins(0, 0, 0, 0)
        path.setSpacing(12)
        for label, value in (
            ("来源", "等待代码复盘"),
            ("记录", "日期 · 片段 · 概念"),
            ("下一步", "打开项目并完成一次代码复盘"),
        ):
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(2)
            label_widget = QLabel(label)
            label_widget.setStyleSheet(
                f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 720; font-family: {theme.FONT_MONO};"
            )
            value_widget = QLabel(value)
            value_widget.setWordWrap(True)
            value_widget.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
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
        self.setAccessibleName("近期复盘记录带")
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
        if self._rows:
            dates = ", ".join(str(row.get("d") or "") for row in self._rows)
            self.setAccessibleDescription(f"最近 {len(self._rows)} 个复盘日: {dates}")
        else:
            self.setAccessibleDescription("暂无近期复盘记录")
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
        header_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 8)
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
        label_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 8)
        for index, row in enumerate(self._rows):
            row_rect = self._row_rect(index).adjusted(12.0, 0.0, -12.0, 0.0)
            hovered = index == self._hover_index
            if hovered:
                painter.fillRect(row_rect, QColor(255, 255, 255, 4))

            line_y = row_rect.bottom() - 0.7
            painter.setPen(QPen(QColor(255, 255, 255, 13 if hovered else 7), 0.5))
            painter.drawLine(QPointF(row_rect.left(), line_y), QPointF(row_rect.right(), line_y))

            day = str(row.get("d") or "")
            messages = int(row.get("mc", 0) or 0)
            sessions = int(row.get("sc", 0) or 0)
            has_summary = bool(row.get("has_summary"))

            date_color = QColor(theme.FG if index == 0 else theme.FG_DIM)
            date_color.setAlpha(194 if index == 0 else 112)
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
            painter.setPen(QPen(QColor(theme.ACCENT if index == 0 else theme.FG_DIM), 0.9))
            painter.drawLine(QPointF(lane_left, lane_y), QPointF(active_right, lane_y))
            _paint_signal_pixel(
                painter,
                QPointF(active_right, lane_y),
                3.2 if index == 0 else 2.4,
                _alpha(theme.ACCENT if index == 0 else theme.FG_DIM, 176 if index == 0 else 92),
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


_TREE_GOLD = QColor("#D8BC63")
_TREE_GOLD_LIGHT = QColor("#F1E5A5")
_TREE_GOLD_DIM = QColor("#776635")


class _ReplayTreeNode(QGraphicsObject):
    """One draggable replay-memory endpoint."""

    def __init__(
        self,
        graph: "ReplayKnowledgeTree",
        key: str,
        label: str,
        kind: str,
        day: str = "",
    ):
        super().__init__()
        self._graph = graph
        self.key = key
        self.label = label
        self.kind = kind
        self.day = day
        self._press_scene_pos = QPointF()
        self._hovered = False
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(label)

    def boundingRect(self) -> QRectF:  # noqa: N802 - Qt override
        width = 184.0 if self.kind == "root" else 150.0 if self.kind in {"day", "domain"} else 126.0
        return QRectF(-width / 2, -24, width, 54)

    def shape(self) -> QPainterPath:  # noqa: N802 - Qt override
        radius = self._radius() + 5.0
        path = QPainterPath()
        path.addEllipse(QPointF(0, 0), radius, radius)
        return path

    def _radius(self) -> float:
        degree = self._graph.node_degree(self.key)
        base = {
            "root": 11.0,
            "domain": 7.5,
            "day": 6.8,
            "file": 5.8,
        }.get(self.kind, 3.7)
        return base + min(3.8, degree * 0.34)

    def itemChange(self, change, value):  # noqa: N802 - Qt override
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene():
            point = value
            bounds = self.scene().sceneRect().adjusted(26, 24, -26, -24)
            return QPointF(
                max(bounds.left(), min(bounds.right(), point.x())),
                max(bounds.top(), min(bounds.bottom(), point.y())),
            )
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self._graph._node_moved()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        self._press_scene_pos = event.scenePos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._graph.focus_node(self.key)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt override
        moved = (event.scenePos() - self._press_scene_pos).manhattanLength()
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)
        if moved < 5:
            if self.day:
                self._graph.day_clicked.emit(self.day)
            else:
                self._graph.zoom_to_node(self.key)

    def hoverEnterEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = True
        self._graph.focus_node(self.key)
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def paint(self, painter, option, widget=None):  # noqa: N802 - Qt override
        has_focus = self._graph.has_focus()
        emphasized = self._graph.is_emphasized(self.key)
        focused = has_focus and emphasized
        muted = has_focus and not emphasized
        cinematic = self._graph.is_cinematic_overview()
        if cinematic and self.kind == "evidence":
            return
        radius = self._radius()
        center = QPointF(0, 0)

        if cinematic and self.kind == "root" and self._graph.is_immersive():
            base_light = QRadialGradient(center, 11.0)
            base_light.setColorAt(0.0, QColor(255, 248, 209, 156))
            base_light.setColorAt(0.34, QColor(231, 194, 101, 42))
            base_light.setColorAt(1.0, QColor(202, 150, 52, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(base_light))
            painter.drawEllipse(center, 11.0, 11.0)
            return

        if cinematic and self.kind in {"concept", "day"}:
            glint_radius = 7.0 if self.kind == "day" else 5.5
            glint = QRadialGradient(center, glint_radius)
            state = self._graph.knowledge_state(self.key)
            if state == "pending":
                center_tone = QColor(194, 216, 211, 118)
                middle_tone = QColor(145, 176, 171, 32)
            elif state == "mastered":
                center_tone = QColor(255, 253, 232, 174)
                middle_tone = QColor(246, 224, 159, 54)
            else:
                center_tone = QColor(255, 250, 220, 142)
                middle_tone = QColor(236, 211, 143, 44)
            glint.setColorAt(0.0, center_tone)
            glint.setColorAt(0.24, middle_tone)
            glint.setColorAt(1.0, QColor(220, 185, 96, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glint))
            painter.drawEllipse(center, glint_radius, glint_radius)
            painter.setBrush(QColor(255, 252, 231, 174))
            core = 1.35 if self.kind == "day" else 0.9
            painter.drawEllipse(center, core, core)
            return

        halo = QRadialGradient(center, radius * (4.0 if focused else 2.8))
        halo.setColorAt(0.0, QColor(255, 243, 188, 96 if focused else 34 if not muted else 5))
        halo.setColorAt(0.30, QColor(232, 194, 101, 34 if focused else 12 if not muted else 1))
        halo.setColorAt(1.0, QColor(191, 145, 53, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(center, radius * (4.0 if focused else 2.8), radius * (4.0 if focused else 2.8))

        fill = QColor("#FFF7D3" if focused else "#E5C66F")
        fill.setAlpha(8 if muted else 74 if focused else 24)
        painter.setBrush(fill)
        edge = QColor("#FFF8DB")
        edge.setAlpha(12 if muted else 228 if focused else 116)
        painter.setPen(QPen(edge, 0.85 if focused else 0.5))
        painter.drawEllipse(center, radius, radius)
        painter.setBrush(QColor(255, 253, 231, 236 if focused else 148 if not muted else 18))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, 1.8 if focused else 1.2, 1.8 if focused else 1.2)

        if focused and self._graph.focus_progress() < 1.0:
            progress = self._graph.focus_progress()
            ring = QColor(255, 238, 167, int(150 * (1.0 - progress)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, 0.8))
            ripple = radius + 4.0 + progress * 10.0
            painter.drawEllipse(center, ripple, ripple)

        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(12 if self.kind == "root" else 10 if self.kind in {"day", "domain"} else 9)
        font.setWeight(QFont.Weight.DemiBold if self.kind in {"root", "day", "domain"} else QFont.Weight.Normal)
        painter.setFont(font)
        text_color = QColor("#FFF7DB" if focused else "#D8CEB1")
        major = self.kind in {"root", "day", "domain"}
        zoom_level = self._graph.semantic_zoom_level()
        text_color.setAlpha(20 if muted else 244 if focused else 178 if major else 112)
        painter.setPen(text_color)
        text_rect = self.boundingRect().adjusted(4, radius + 5, -4, 0)
        show_label = (
            major
            or focused
            or self._hovered
            or (zoom_level >= 1 and self.kind == "file" and self._graph.is_emphasized(self.key))
            or (zoom_level >= 2 and self._graph.is_emphasized(self.key))
        )
        if show_label:
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.label)


class ReplayKnowledgeTree(QGraphicsView):
    """Low-power draggable knowledge tree for replay history."""

    day_clicked = Signal(str)
    immersive_requested = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._nodes: dict[str, _ReplayTreeNode] = {}
        self._links: list[tuple[str, str]] = []
        self._link_set: set[tuple[str, str]] = set()
        self._cross_links: list[tuple[str, str]] = []
        self._cross_link_set: set[tuple[str, str]] = set()
        self._parent_by_key: dict[str, str] = {}
        self._children_by_key: dict[str, list[str]] = {}
        self._knowledge_state_by_key: dict[str, str] = {}
        self._uses_data_tree = False
        self._focused_key = ""
        self._focus_mix = 1.0
        self._detail_zoom_active = False
        self._detail_node_key = ""
        self._overview_scale = 1.0
        self._growth_progress = 0.12
        self._display_growth_progress = 0.12
        self._light_focus = QPointF(520, 178)
        self._immersive = False
        self._growth_animation = QVariantAnimation(self)
        self._growth_animation.setDuration(460)
        self._growth_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._growth_animation.valueChanged.connect(self._on_growth_frame)
        self._focus_animation = QVariantAnimation(self)
        self._focus_animation.setDuration(220)
        self._focus_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._focus_animation.valueChanged.connect(self._on_focus_frame)
        self.setAccessibleName("可拖拽复盘知识树")
        self.setAccessibleDescription("拖动端点拉开两跳关联网络；点击日期端点打开当日复盘")
        self.setMinimumHeight(410)
        self.setMaximumHeight(520)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setMouseTracking(True)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setBackgroundBrush(QColor(theme.WORKSPACE_BG))
        self.setStyleSheet("QGraphicsView { background: transparent; border: none; }")
        self._scene.setSceneRect(0, 0, 1200, 510)
        self._overview_button = QToolButton(self)
        self._overview_button.setText("-")
        self._overview_button.setToolTip("缩小到整棵黄金树")
        self._overview_button.setAccessibleName("缩小到黄金树总览")
        self._overview_button.setFixedSize(28, 28)
        self._overview_button.setStyleSheet(
            "QToolButton { background: rgba(12, 14, 13, 176); color: rgba(244, 236, 207, 210); "
            "border: 1px solid rgba(226, 207, 145, 72); font-size: 18px; } "
            "QToolButton:hover { background: rgba(28, 29, 25, 220); border-color: rgba(244, 229, 175, 130); }"
        )
        self._overview_button.clicked.connect(self.show_overview)
        self._overview_button.hide()
        self._expand_button = QToolButton(self)
        self._expand_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_TitleBarMaxButton))
        self._expand_button.setToolTip("展开知识树")
        self._expand_button.setAccessibleName("展开知识树")
        self._expand_button.setFixedSize(28, 28)
        self._expand_button.setStyleSheet(self._overview_button.styleSheet())
        self._expand_button.clicked.connect(self._toggle_immersive)

    def set_activity(
        self,
        rows: list[dict],
        *,
        concepts: list[dict] | None = None,
        evidence_by_day: dict[str, list[dict]] | None = None,
        project_name: str = "",
    ) -> None:
        self._scene.clear()
        self._nodes.clear()
        self._links.clear()
        self._link_set.clear()
        self._cross_links.clear()
        self._cross_link_set.clear()
        self._parent_by_key.clear()
        self._children_by_key.clear()
        self._knowledge_state_by_key.clear()
        self._uses_data_tree = False
        self._focused_key = ""
        self._detail_zoom_active = False
        self._detail_node_key = ""
        self._overview_button.hide()
        active = sorted(
            (row for row in rows if int(row.get("mc", 0) or 0) > 0),
            key=lambda row: str(row.get("d") or ""),
            reverse=True,
        )[:8]
        root_label = project_name.strip() or "复盘记忆"
        root_point = QPointF(520, 482) if concepts else QPointF(520, 270)
        self._add_node("root", root_label, "root", root_point)
        if not active:
            self.viewport().update()
            return

        all_concepts = list(concepts or [])
        next_growth = min(1.0, 0.12 + (len(all_concepts) / 48.0) + (len(active) / 180.0))
        previous_growth = self._growth_progress
        self._growth_progress = next_growth
        if previous_growth > 0.12 and next_growth > previous_growth and not theme.reduce_motion_enabled():
            self._growth_animation.stop()
            self._growth_animation.setStartValue(previous_growth)
            self._growth_animation.setEndValue(next_growth)
            self._growth_animation.start()
        else:
            self._display_growth_progress = next_growth
        graph_concepts = all_concepts
        if graph_concepts:
            self._build_semantic_canopy(active, graph_concepts, evidence_by_day or {})
        else:
            self._build_activity_canopy(active)
        self.viewport().update()

    def _build_activity_canopy(self, active: list[dict]) -> None:
        ordered = list(reversed(active))
        satellites = (
            QPointF(180, 125), QPointF(155, 340), QPointF(870, 105),
            QPointF(1010, 280), QPointF(790, 430), QPointF(330, 440),
        )
        previous: dict[str, str] | None = None
        for index, row in enumerate(ordered):
            day = str(row.get("d") or "")
            point = satellites[index % len(satellites)]
            day_key = f"day:{day}"
            self._add_node(day_key, day[5:] if len(day) >= 10 else day, "day", point, day)
            self._add_link("root", day_key)
            leaves = (
                (f"evidence:{day}", f"{int(row.get('mc', 0) or 0)} 条证据"),
                (f"session:{day}", f"{int(row.get('sc', 0) or 0)} 个段落"),
                (f"summary:{day}", "总结已生成" if row.get("has_summary") else "总结待生成"),
            )
            for leaf_index, (key, label) in enumerate(leaves):
                angle = (leaf_index / 3.0) * math.tau + index * 0.71
                leaf_x = point.x() + math.cos(angle) * (58 + leaf_index * 8)
                leaf_y = point.y() + math.sin(angle) * (46 + leaf_index * 7)
                self._add_node(key, label, "evidence", QPointF(leaf_x, leaf_y), day)
                self._add_link(day_key, key)
                if previous:
                    self._add_link(previous[("evidence", "session", "summary")[leaf_index]], key)
            previous = {
                "evidence": f"evidence:{day}",
                "session": f"session:{day}",
                "summary": f"summary:{day}",
            }

    def _build_semantic_canopy(
        self,
        active: list[dict],
        concepts: list[dict],
        evidence_by_day: dict[str, list[dict]],
    ) -> None:
        self._uses_data_tree = True
        ordered = list(reversed(active))
        days = [str(row.get("d") or "") for row in ordered]
        rows_by_day = {str(row.get("d") or ""): row for row in ordered}

        trunk_bottom = 420.0
        trunk_top = 88.0 if len(days) >= 5 else 170.0
        day_ordinals: list[int] = []
        try:
            day_ordinals = [date.fromisoformat(day).toordinal() for day in days]
        except ValueError:
            day_ordinals = []
        ordinal_span = (day_ordinals[-1] - day_ordinals[0]) if len(day_ordinals) > 1 else 0
        day_points: dict[str, QPointF] = {}
        previous_key = "root"
        for index, day in enumerate(days):
            if ordinal_span > 0:
                progress = (day_ordinals[index] - day_ordinals[0]) / ordinal_span
            else:
                progress = index / max(1, len(days) - 1)
            y = trunk_bottom - progress * (trunk_bottom - trunk_top) if len(days) > 1 else 358.0
            sway = (sum(ord(char) for char in day) % 25) - 12
            x = 520.0 + sway
            point = QPointF(x, y)
            key = f"day:{day}"
            day_points[day] = point
            self._add_node(key, day[5:] if len(day) >= 10 else day, "day", point, day)
            self._add_tree_link(previous_key, key)
            previous_key = key

        evidence_files_by_day = {
            day: {
                str(message.get("file_path") or "").strip()
                for message in evidence_by_day.get(day, [])
                if str(message.get("file_path") or "").strip()
            }
            for day in days
        }
        file_day_cursor: dict[str, int] = {}
        concepts_by_day: dict[str, list[tuple[int, dict]]] = {day: [] for day in days}
        for index, concept in enumerate(concepts):
            file_path = str(concept.get("file_path") or "").strip()
            candidates = [day for day in days if file_path and file_path in evidence_files_by_day[day]]
            if candidates:
                cursor = file_day_cursor.get(file_path, 0)
                day = candidates[cursor % len(candidates)]
                file_day_cursor[file_path] = cursor + 1
            else:
                day = days[index % len(days)]
            concepts_by_day[day].append((index, concept))

        concept_day: dict[str, str] = {}
        concept_file: dict[str, str] = {}
        concepts_by_file: dict[str, list[str]] = {}
        concepts_by_domain: dict[str, list[str]] = {}
        branch_span = 180.0 + 330.0 * self._growth_progress

        for day_index, day in enumerate(days):
            grouped: dict[str, list[tuple[int, dict]]] = {}
            for index, concept in concepts_by_day[day]:
                domain = self._domain_label(str(concept.get("kind") or "概念"))
                grouped.setdefault(domain, []).append((index, concept))

            for branch_index, (domain, branch_concepts) in enumerate(grouped.items()):
                side = -1 if (branch_index + day_index) % 2 == 0 else 1
                lane = branch_index // 2
                branch_seed = sum(ord(char) for char in f"{day}:{domain}")
                branch_keys: list[str] = []
                for branch_offset, (source_index, concept) in enumerate(branch_concepts):
                    key = f"concept:{concept.get('id', source_index)}"
                    file_path = str(concept.get("file_path") or "").strip()
                    label = str(concept.get("name") or "未命名概念")
                    jitter = (sum(ord(char) for char in key) % 17) - 8
                    if branch_offset == 0:
                        parent_key = f"day:{day}"
                        root_reach = (
                            92.0
                            + lane * 31.0
                            + (branch_seed % 23)
                            + self._growth_progress * 16.0
                        )
                        x = day_points[day].x() + side * root_reach
                        y = (
                            day_points[day].y()
                            - 17.0
                            - (branch_seed % 5) * 12.0
                            - lane * 9.0
                            + jitter * 0.45
                        )
                    else:
                        parent_index = (branch_offset - 1) // 2
                        parent_key = branch_keys[parent_index]
                        parent_point = self._nodes[parent_key].pos()
                        depth = int(math.log2(branch_offset + 1))
                        upper_child = branch_offset % 2 == 1
                        reach_variation = ((branch_seed + branch_offset * 13) % 25) - 12
                        reach = min(
                            146.0,
                            72.0 + depth * 14.0 + branch_span * 0.075 + reach_variation,
                        )
                        x = parent_point.x() + side * reach
                        fork_span = 24.0 + ((branch_seed + branch_offset * 17) % 31)
                        y = parent_point.y() + (
                            -fork_span if upper_child else fork_span * 0.62
                        ) + jitter * 0.32
                    point = QPointF(max(42.0, min(1158.0, x)), max(28.0, min(462.0, y)))
                    self._add_node(key, label, "concept", point)
                    status = str(concept.get("status") or "learning").strip().lower()
                    self._knowledge_state_by_key[key] = (
                        status if status in {"pending", "learning", "mastered"} else "learning"
                    )
                    self._add_tree_link(parent_key, key)
                    branch_keys.append(key)
                    concept_day[key] = day
                    concept_file[key] = file_path
                    concepts_by_file.setdefault(file_path, []).append(key)
                    concepts_by_domain.setdefault(domain, []).append(key)

        for groups in (concepts_by_file.values(), concepts_by_domain.values()):
            for keys in groups:
                for index in range(len(keys) - 1):
                    self._add_cross_link(keys[index], keys[index + 1])

        for day_index, day in enumerate(days):
            day_key = f"day:{day}"
            messages = list(evidence_by_day.get(day, []))
            for evidence_index, message in enumerate(messages[:24]):
                file_path = str(message.get("file_path") or "").strip()
                matching = [
                    key for key, concept_path in concept_file.items()
                    if concept_path == file_path and concept_day.get(key) == day
                ] or [key for key, concept_path in concept_file.items() if concept_path == file_path]
                parent_key = matching[evidence_index % len(matching)] if matching else day_key
                parent_point = self._nodes[parent_key].pos()
                side = -1 if parent_point.x() < day_points[day].x() else 1
                if abs(parent_point.x() - day_points[day].x()) < 8:
                    side = -1 if (evidence_index + day_index) % 2 == 0 else 1
                x = parent_point.x() + side * (38.0 + (evidence_index % 3) * 13.0)
                y = parent_point.y() - 19.0 + (evidence_index % 2) * 15.0
                key = f"evidence:{day}:{evidence_index}"
                label = file_path.rsplit("/", 1)[-1] if file_path else f"证据 {evidence_index + 1}"
                self._add_node(
                    key,
                    label,
                    "evidence",
                    QPointF(max(30.0, min(1170.0, x)), max(24.0, min(486.0, y))),
                    day,
                )
                self._add_tree_link(parent_key, key)

            row = rows_by_day[day]
            summary_key = f"summary:{day}"
            summary_side = -1 if day_index % 2 == 0 else 1
            summary_point = QPointF(
                day_points[day].x() + summary_side * 48.0,
                min(486.0, day_points[day].y() + 24.0),
            )
            self._add_node(
                summary_key,
                "总结已生成" if row.get("has_summary") else "总结待生成",
                "evidence",
                summary_point,
                day,
            )
            self._add_tree_link(day_key, summary_key)

    @staticmethod
    def _domain_label(kind: str) -> str:
        lowered = kind.lower()
        if "async" in lowered or "await" in lowered:
            return "异步"
        if "class" in lowered:
            return "结构"
        if "function" in lowered or "def" in lowered:
            return "函数"
        if "import" in lowered or "module" in lowered:
            return "依赖"
        if "call" in lowered:
            return "调用"
        return kind[:8] or "概念"

    def _add_link(self, left: str, right: str) -> None:
        if left == right or left not in self._nodes or right not in self._nodes:
            return
        normalized = tuple(sorted((left, right)))
        if normalized in self._link_set:
            return
        self._link_set.add(normalized)
        self._links.append((left, right))

    def _add_tree_link(self, parent: str, child: str) -> None:
        if child in self._parent_by_key:
            self._add_cross_link(parent, child)
            return
        before = len(self._links)
        self._add_link(parent, child)
        if len(self._links) == before:
            return
        self._parent_by_key[child] = parent
        self._children_by_key.setdefault(parent, []).append(child)

    def _add_cross_link(self, left: str, right: str) -> None:
        if left == right or left not in self._nodes or right not in self._nodes:
            return
        normalized = tuple(sorted((left, right)))
        if normalized in self._link_set or normalized in self._cross_link_set:
            return
        self._cross_link_set.add(normalized)
        self._cross_links.append((left, right))

    def _add_node(self, key: str, label: str, kind: str, point: QPointF, day: str = "") -> None:
        node = _ReplayTreeNode(self, key, label, kind, day)
        self._scene.addItem(node)
        node.setPos(point)
        self._nodes[key] = node

    def _node_moved(self) -> None:
        self.viewport().update()

    def focus_node(self, key: str) -> None:
        next_key = key if key in self._nodes else ""
        if next_key == self._focused_key:
            return
        self._focused_key = next_key
        self._focus_animation.stop()
        self._focus_mix = 1.0 if theme.reduce_motion_enabled() else 0.0
        if not theme.reduce_motion_enabled():
            self._focus_animation.setStartValue(0.0)
            self._focus_animation.setEndValue(1.0)
            self._focus_animation.start()
        for node in self._nodes.values():
            node.update()
        self.viewport().update()

    def _on_focus_frame(self, value) -> None:
        self._focus_mix = float(value)
        for node in self._nodes.values():
            node.update()
        self.viewport().update()

    def _on_growth_frame(self, value) -> None:
        self._display_growth_progress = float(value)
        self.viewport().update()

    def focus_progress(self) -> float:
        return self._focus_mix

    def clear_focus(self) -> None:
        self.focus_node("")

    def has_focus(self) -> bool:
        return bool(self._focused_key)

    def connected_keys(self, key: str, depth: int = 2) -> set[str]:
        connected = {key}
        frontier = {key}
        for _ in range(max(0, depth)):
            next_frontier: set[str] = set()
            for left, right in self._links:
                if left in frontier and right not in connected:
                    next_frontier.add(right)
                elif right in frontier and left not in connected:
                    next_frontier.add(left)
            connected.update(next_frontier)
            frontier = next_frontier
            if not frontier:
                break
        return connected

    def path_to_root(self, key: str) -> list[str]:
        if not self._uses_data_tree or key not in self._nodes:
            return [key] if key in self._nodes else []
        path = [key]
        seen = {key}
        while key in self._parent_by_key:
            key = self._parent_by_key[key]
            if key in seen:
                break
            path.append(key)
            seen.add(key)
        return path

    def _focus_keys(self) -> set[str]:
        if not self._focused_key:
            return set()
        local_depth = 2 if self._detail_zoom_active else 1
        return set(self.path_to_root(self._focused_key)) | self.connected_keys(
            self._focused_key, depth=local_depth,
        )

    def is_emphasized(self, key: str) -> bool:
        return not self._focused_key or key in self._focus_keys()

    def node_degree(self, key: str) -> int:
        return sum(1 for left, right in self._links if key in {left, right})

    def uses_drag_focus_interaction(self) -> bool:
        return True

    def uses_continuous_animation(self) -> bool:
        return False

    def uses_reference_graph_topology(self) -> bool:
        return not self._uses_data_tree

    def uses_vertical_data_tree(self) -> bool:
        return self._uses_data_tree

    def uses_sacred_gold_light_field(self) -> bool:
        return True

    def uses_subtle_erdtree_contour(self) -> bool:
        return True

    def uses_semantic_zoom_navigation(self) -> bool:
        return True

    def uses_three_depth_layers(self) -> bool:
        return True

    def uses_pointer_directed_light(self) -> bool:
        return True

    def uses_immersive_overview(self) -> bool:
        return True

    def uses_knowledge_lifecycle_light(self) -> bool:
        return True

    def is_immersive(self) -> bool:
        return self._immersive

    def knowledge_state(self, key: str) -> str:
        return self._knowledge_state_by_key.get(key, "learning")

    def set_immersive(self, enabled: bool) -> None:
        self._immersive = bool(enabled)
        icon = (
            QStyle.StandardPixmap.SP_TitleBarNormalButton
            if self._immersive
            else QStyle.StandardPixmap.SP_TitleBarMaxButton
        )
        label = "退出知识树总览" if self._immersive else "展开知识树"
        self._expand_button.setIcon(self.style().standardIcon(icon))
        self._expand_button.setToolTip(label)
        self._expand_button.setAccessibleName(label)
        self.setMaximumHeight(16777215 if self._immersive else 520)
        self.show_overview()

    def _toggle_immersive(self) -> None:
        self.immersive_requested.emit(not self._immersive)

    def is_cinematic_overview(self) -> bool:
        return (
            self._uses_data_tree
            and self.growth_stage() == "erdtree"
            and self.semantic_zoom_level() == 0
            and not self._focused_key
        )

    def growth_progress(self) -> float:
        return self._growth_progress

    def growth_stage(self) -> str:
        if self._growth_progress < 0.32:
            return "seedling"
        if self._growth_progress < 0.70:
            return "growing"
        return "erdtree"

    def semantic_zoom_level(self) -> int:
        if self._overview_scale <= 0:
            return 0
        ratio = self.transform().m11() / self._overview_scale
        if ratio >= 2.25:
            return 2
        if ratio >= 1.22 or self._detail_zoom_active:
            return 1
        return 0

    def _detail_rect(self, key: str) -> QRectF:
        keys = set(self.path_to_root(key)) | self.connected_keys(key, depth=1)
        bounds = QRectF()
        for connected_key in keys:
            node = self._nodes.get(connected_key)
            if node is None:
                continue
            node_rect = node.sceneBoundingRect()
            bounds = node_rect if bounds.isNull() else bounds.united(node_rect)
        if bounds.isNull():
            node = self._nodes.get(key)
            bounds = node.sceneBoundingRect() if node else self._scene.sceneRect()
        return bounds.adjusted(-92, -58, 92, 58).intersected(self._scene.sceneRect())

    def zoom_to_node(self, key: str) -> None:
        if key not in self._nodes:
            return
        if key == "root":
            self.show_overview()
            return
        self._detail_zoom_active = True
        self._detail_node_key = key
        self.focus_node(key)
        self.fitInView(self._detail_rect(key), Qt.AspectRatioMode.KeepAspectRatio)
        self._overview_button.show()
        self._overview_button.raise_()
        for node in self._nodes.values():
            node.update()
        self.viewport().update()

    def show_overview(self) -> None:
        self._detail_zoom_active = False
        self._detail_node_key = ""
        self.clear_focus()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._overview_scale = self.transform().m11()
        self._overview_button.hide()
        for node in self._nodes.values():
            node.update()
        self.viewport().update()

    def wheelEvent(self, event):  # noqa: N802 - Qt override
        direction = event.angleDelta().y()
        if direction == 0:
            return super().wheelEvent(event)
        current_ratio = self.transform().m11() / max(0.001, self._overview_scale)
        target_ratio = max(1.0, min(4.0, current_ratio * (1.18 if direction > 0 else 1 / 1.18)))
        if target_ratio <= 1.01:
            self.show_overview()
            event.accept()
            return
        factor = target_ratio / current_ratio
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.scale(factor, factor)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self._detail_zoom_active = True
        self._overview_button.show()
        self._overview_button.raise_()
        for node in self._nodes.values():
            node.update()
        self.viewport().update()
        event.accept()

    @staticmethod
    def _paint_erdtree_contour(painter: QPainter, progress: float) -> None:
        progress = max(0.12, min(1.0, progress))
        painter.save()
        base = QPointF(520, 510)
        painter.translate(base)
        painter.scale(0.28 + progress * 0.72, 0.18 + progress * 0.82)
        painter.translate(-base)
        paths: list[QPainterPath] = []

        left_trunk = QPainterPath(QPointF(496, 510))
        left_trunk.cubicTo(501, 430, 512, 355, 507, 286)
        left_trunk.cubicTo(503, 220, 514, 148, 521, 62)
        paths.append(left_trunk)

        right_trunk = QPainterPath(QPointF(550, 510))
        right_trunk.cubicTo(541, 430, 526, 355, 532, 286)
        right_trunk.cubicTo(538, 211, 527, 139, 525, 62)
        paths.append(right_trunk)

        branch_specs = (
            (QPointF(512, 324), QPointF(455, 286), QPointF(342, 244), QPointF(174, 230)),
            (QPointF(529, 319), QPointF(596, 274), QPointF(730, 236), QPointF(1022, 216)),
            (QPointF(509, 274), QPointF(448, 232), QPointF(322, 171), QPointF(132, 132)),
            (QPointF(532, 270), QPointF(616, 219), QPointF(760, 154), QPointF(1060, 118)),
            (QPointF(511, 226), QPointF(452, 178), QPointF(373, 107), QPointF(276, 72)),
            (QPointF(532, 218), QPointF(594, 162), QPointF(688, 90), QPointF(806, 54)),
            (QPointF(516, 178), QPointF(480, 135), QPointF(451, 91), QPointF(430, 46)),
            (QPointF(529, 168), QPointF(558, 124), QPointF(589, 82), QPointF(612, 39)),
            (QPointF(505, 351), QPointF(420, 334), QPointF(296, 344), QPointF(145, 391)),
            (QPointF(537, 350), QPointF(632, 326), QPointF(795, 340), QPointF(1052, 390)),
        )
        visible_branches = max(2, math.ceil(len(branch_specs) * progress))
        for start, control_a, control_b, end in branch_specs[:visible_branches]:
            branch = QPainterPath(start)
            branch.cubicTo(control_a, control_b, end)
            paths.append(branch)

        root_specs = (
            (QPointF(520, 472), QPointF(420, 458), QPointF(294, 482), QPointF(116, 500)),
            (QPointF(526, 474), QPointF(642, 450), QPointF(812, 474), QPointF(1084, 494)),
            (QPointF(514, 478), QPointF(461, 465), QPointF(417, 482), QPointF(352, 506)),
            (QPointF(532, 478), QPointF(584, 463), QPointF(644, 482), QPointF(708, 506)),
        )
        visible_roots = max(1, math.ceil(len(root_specs) * progress))
        for start, control_a, control_b, end in root_specs[:visible_roots]:
            root = QPainterPath(start)
            root.cubicTo(control_a, control_b, end)
            paths.append(root)

        glow = QLinearGradient(QPointF(520, 510), QPointF(520, 30))
        glow.setColorAt(0.0, QColor(181, 128, 42, 4))
        glow.setColorAt(0.42, QColor(230, 194, 99, 7))
        glow.setColorAt(1.0, QColor(255, 244, 190, 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(glow), 2.2))
        for path in paths:
            painter.drawPath(path)

        contour = QLinearGradient(QPointF(520, 510), QPointF(520, 30))
        contour.setColorAt(0.0, QColor(202, 151, 57, 25))
        contour.setColorAt(0.48, QColor(239, 213, 139, 36))
        contour.setColorAt(1.0, QColor(255, 249, 215, 18))
        painter.setPen(QPen(QBrush(contour), 0.48))
        for path in paths:
            painter.drawPath(path)
        painter.restore()

    @staticmethod
    def _tree_link_path(left: str, right: str, start: QPointF, end: QPointF) -> QPainterPath:
        path = QPainterPath(start)
        seed = (sum(ord(char) for char in f"{left}:{right}") % 9) - 4
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        if (left == "root" or left.startswith("day:")) and right.startswith("day:"):
            path.cubicTo(
                QPointF(start.x() + seed * 0.9, start.y() + dy * 0.34),
                QPointF(end.x() - seed * 0.7, start.y() + dy * 0.72),
                end,
            )
        elif right.startswith("concept:"):
            path.cubicTo(
                QPointF(start.x() + dx * 0.20, start.y() - 22.0 + seed * 1.4),
                QPointF(start.x() + dx * 0.72, end.y() + 18.0 - seed * 1.2),
                end,
            )
        else:
            path.cubicTo(
                QPointF(start.x() + dx * 0.28, start.y() + dy * 0.18 + seed),
                QPointF(start.x() + dx * 0.76, start.y() + dy * 0.82 - seed),
                end,
            )
        return path

    def _edge_rank(self, left: str, right: str) -> str:
        source = self._nodes.get(left)
        target = self._nodes.get(right)
        if source is None or target is None:
            return "twig"
        if target.kind == "day" and source.kind in {"root", "day"}:
            return "trunk"
        if target.kind == "concept":
            return "bough"
        return "twig"

    def _edge_plane(self, left: str, right: str) -> int:
        rank = self._edge_rank(left, right)
        if rank == "trunk":
            return 1
        seed = sum(ord(char) for char in f"{left}:{right}") % 9
        if seed <= 2:
            return 0
        if seed >= 7:
            return 2
        return 1

    def _paint_canopy_luminance(self, painter: QPainter) -> None:
        if not self.is_cinematic_overview():
            return
        painter.save()
        for left, right in self._links:
            if self._edge_rank(left, right) != "bough":
                continue
            source = self._nodes.get(left)
            target = self._nodes.get(right)
            if source is None or target is None:
                continue
            path = self._tree_link_path(left, right, source.pos(), target.pos())
            plane = self._edge_plane(left, right)
            state = self.knowledge_state(right)
            intensity = 0.55 if state == "pending" else 1.25 if state == "mastered" else 1.0
            outer = QColor(222, 188, 98, max(1, int((2, 4, 7)[plane] * intensity)))
            outer_pen = QPen(outer, (18.0, 24.0, 32.0)[plane])
            outer_pen.setCosmetic(True)
            painter.setPen(outer_pen)
            painter.drawPath(path)

            inner = QColor(255, 246, 207, max(1, int((4, 8, 12)[plane] * intensity)))
            inner_pen = QPen(inner, (6.0, 9.0, 12.0)[plane])
            inner_pen.setCosmetic(True)
            painter.setPen(inner_pen)
            painter.drawPath(path)
        painter.restore()

    def _paint_memory_ground(self, painter: QPainter) -> None:
        if not self.is_cinematic_overview():
            return
        painter.save()
        for index, y in enumerate((458.0, 478.0, 498.0)):
            path = QPainterPath(QPointF(72, y + 18))
            path.cubicTo(
                QPointF(280, y - 8 - index * 3),
                QPointF(420, y - 2),
                QPointF(520, y),
            )
            path.cubicTo(
                QPointF(672, y - 3),
                QPointF(914, y + 3 + index * 4),
                QPointF(1130, y + 20),
            )
            field = QLinearGradient(QPointF(72, y), QPointF(1130, y))
            field.setColorAt(0.0, QColor(144, 171, 165, 0))
            field.setColorAt(0.46, QColor(218, 191, 116, 6 + index * 2))
            field.setColorAt(0.54, QColor(242, 218, 151, 7 + index * 2))
            field.setColorAt(1.0, QColor(144, 171, 165, 0))
            pen = QPen(QBrush(field), 0.45 + index * 0.12)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawPath(path)
        painter.restore()

    def _paint_immersive_observer(self, painter: QPainter) -> None:
        if not (self.is_cinematic_overview() and self._immersive):
            return
        painter.save()
        shadow = QLinearGradient(QPointF(430, 489), QPointF(336, 501))
        shadow.setColorAt(0.0, QColor(215, 187, 106, 30))
        shadow.setColorAt(1.0, QColor(215, 187, 106, 0))
        shadow_pen = QPen(QBrush(shadow), 1.1)
        shadow_pen.setCosmetic(True)
        painter.setPen(shadow_pen)
        painter.drawLine(QPointF(430, 488), QPointF(336, 501))

        figure = QColor(205, 218, 212, 112)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(figure)
        painter.drawRect(QRectF(428.6, 477.0, 2.8, 2.8))
        body = QPainterPath(QPointF(430, 480))
        body.lineTo(QPointF(425.5, 482.5))
        body.moveTo(QPointF(430, 480))
        body.lineTo(QPointF(434.5, 482.5))
        body.moveTo(QPointF(430, 480))
        body.lineTo(QPointF(430, 486.5))
        body.lineTo(QPointF(427.0, 490.0))
        body.moveTo(QPointF(430, 486.5))
        body.lineTo(QPointF(433.0, 490.0))
        painter.setPen(QPen(figure, 0.9))
        painter.drawPath(body)
        painter.setPen(QPen(QColor(250, 224, 155, 96), 0.45))
        painter.drawLine(QPointF(431.2, 480.5), QPointF(431.2, 486.0))
        painter.restore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        point = self.mapToScene(event.position().toPoint())
        next_focus = QPointF(
            max(80.0, min(1120.0, point.x())),
            max(42.0, min(468.0, point.y())),
        )
        if (next_focus - self._light_focus).manhattanLength() >= 3.0:
            self._light_focus = next_focus
            self.viewport().update()
        super().mouseMoveEvent(event)

    def drawBackground(self, painter, rect):  # noqa: N802 - Qt override
        scene_rect = self._scene.sceneRect()
        painter.fillRect(rect, QColor("#070908"))

        sanctum = QRadialGradient(QPointF(520, 270), 390)
        sanctum.setColorAt(0.0, QColor(255, 253, 235, 48))
        sanctum.setColorAt(0.22, QColor(240, 214, 145, 24))
        sanctum.setColorAt(0.58, QColor(174, 127, 47, 7))
        sanctum.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(scene_rect, QBrush(sanctum))

        crown = QRadialGradient(QPointF(520, 150), 520)
        crown.setColorAt(0.0, QColor(255, 250, 218, 22))
        crown.setColorAt(0.34, QColor(233, 204, 123, 10))
        crown.setColorAt(0.72, QColor(128, 110, 64, 3))
        crown.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(scene_rect, QBrush(crown))

        pointer_light = QRadialGradient(self._light_focus, 220)
        pointer_light.setColorAt(0.0, QColor(255, 248, 214, 16))
        pointer_light.setColorAt(0.28, QColor(224, 194, 112, 7))
        pointer_light.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(scene_rect, QBrush(pointer_light))

        cool_shadow = QRadialGradient(QPointF(840, 290), 340)
        cool_shadow.setColorAt(0.0, QColor(137, 175, 170, 9))
        cool_shadow.setColorAt(1.0, QColor(36, 64, 64, 0))
        painter.fillRect(scene_rect, QBrush(cool_shadow))

        if not self._focused_key:
            self._paint_erdtree_contour(painter, self._display_growth_progress)

        self._paint_canopy_luminance(painter)
        self._paint_memory_ground(painter)
        self._paint_immersive_observer(painter)

        for index in range(76):
            x = 28 + ((index * 197) % 1144)
            y = 18 + ((index * 83) % 466)
            radius = 0.45 + (index % 4) * 0.22
            alpha = 6 + (index % 6) * 3
            if 250 < x < 790 and 70 < y < 445:
                alpha += 5
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(244, 218, 137, alpha))
            painter.drawEllipse(QPointF(x, y), radius, radius)

        zoom_level = self.semantic_zoom_level()
        if self.is_cinematic_overview():
            cross_alpha = 0
        elif self._focused_key:
            cross_alpha = 1
        else:
            cross_alpha = 4 if zoom_level == 0 else 8 if zoom_level == 1 else 14
        for left, right in self._cross_links:
            source = self._nodes.get(left)
            target = self._nodes.get(right)
            if source is None or target is None:
                continue
            cross = QColor(159, 184, 180, cross_alpha)
            cross_pen = QPen(cross, 0.45)
            cross_pen.setCosmetic(True)
            painter.setPen(cross_pen)
            painter.drawPath(self._tree_link_path(left, right, source.pos(), target.pos()))

        focus_keys = self._focus_keys()
        route = self.path_to_root(self._focused_key) if self._focused_key else []
        route_edges = {
            tuple(sorted((route[index], route[index + 1])))
            for index in range(len(route) - 1)
        }
        ordered_links = sorted(self._links, key=lambda edge: self._edge_plane(*edge))
        for left, right in ordered_links:
            source = self._nodes.get(left)
            target = self._nodes.get(right)
            if source is None or target is None:
                continue
            start = source.pos()
            end = target.pos()
            edge_key = tuple(sorted((left, right)))
            focused = bool(self._focused_key) and (
                edge_key in route_edges or self._focused_key in {left, right}
            )
            related = not self._focused_key or (left in focus_keys and right in focus_keys)
            mix = self._focus_mix if self._focused_key else 1.0
            rank = self._edge_rank(left, right)
            plane = 2 if focused else self._edge_plane(left, right)
            branch = self._tree_link_path(left, right, start, end) if self._uses_data_tree else None

            first_bough = (
                rank == "bough"
                and source.kind == "day"
                and target.kind == "concept"
            )
            base_width = {"trunk": 5.2, "bough": 2.0 if first_bough else 1.12, "twig": 0.48}[rank]
            glow_width = {"trunk": 18.0, "bough": 7.0 if first_bough else 3.8, "twig": 1.6}[rank]
            plane_width = (0.72, 1.0, 1.12)[plane]
            plane_alpha = (0.48, 0.82, 1.0)[plane]
            base_alpha = {
                0: {"trunk": 214, "bough": 104, "twig": 48},
                1: {"trunk": 228, "bough": 148, "twig": 78},
                2: {"trunk": 238, "bough": 184, "twig": 112},
            }[zoom_level][rank]

            glow = QColor(234, 190, 86)
            glow.setAlpha(int((74 if focused else 18 if related and rank == "trunk" else 8 if related else 1) * mix * plane_alpha))
            glow_pen = QPen(glow, glow_width * plane_width * (1.28 if focused else 1.0))
            glow_pen.setCosmetic(True)
            painter.setPen(glow_pen)
            painter.drawPath(branch) if branch is not None else painter.drawLine(start, end)

            line = QLinearGradient(start, end)
            if self._focused_key:
                alpha = int((252 if focused else min(base_alpha, 54) if related else 2) * mix)
                width = base_width * (1.22 if focused else 0.48)
            else:
                alpha = int(base_alpha * plane_alpha)
                width = base_width * plane_width
            knowledge_state = self.knowledge_state(right)
            if knowledge_state == "pending":
                alpha = max(1, int(alpha * 0.72))
                line.setColorAt(0.0, QColor(190, 211, 205, alpha))
                line.setColorAt(0.58, QColor(151, 178, 173, max(1, int(alpha * 0.74))))
                line.setColorAt(1.0, QColor(108, 142, 139, max(1, int(alpha * 0.44))))
            elif knowledge_state == "mastered":
                line.setColorAt(0.0, QColor(255, 254, 238, alpha))
                line.setColorAt(0.58, QColor(251, 231, 170, max(1, int(alpha * 0.94))))
                line.setColorAt(1.0, QColor(211, 231, 217, max(1, int(alpha * 0.72))))
            elif plane == 0:
                line.setColorAt(0.0, QColor(174, 190, 181, alpha))
                line.setColorAt(0.58, QColor(166, 173, 149, max(1, int(alpha * 0.78))))
                line.setColorAt(1.0, QColor(129, 155, 151, max(1, int(alpha * 0.48))))
            elif plane == 2:
                line.setColorAt(0.0, QColor(255, 252, 226, alpha))
                line.setColorAt(0.58, QColor(244, 219, 147, max(1, int(alpha * 0.90))))
                line.setColorAt(1.0, QColor(196, 219, 205, max(1, int(alpha * 0.66))))
            else:
                line.setColorAt(0.0, QColor(255, 247, 207, alpha))
                line.setColorAt(0.58, QColor(232, 199, 113, max(1, int(alpha * 0.86))))
                line.setColorAt(1.0, QColor(180, 205, 191, max(1, int(alpha * 0.58))))
            line_pen = QPen(QBrush(line), width)
            line_pen.setCosmetic(True)
            painter.setPen(line_pen)
            painter.drawPath(branch) if branch is not None else painter.drawLine(start, end)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._expand_button.move(max(8, self.width() - 42), 14)
        self._overview_button.move(max(8, self.width() - 78), 14)
        if self._detail_zoom_active and self._detail_node_key in self._nodes:
            self.fitInView(self._detail_rect(self._detail_node_key), Qt.AspectRatioMode.KeepAspectRatio)
        else:
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self._overview_scale = self.transform().m11()


class CalendarPanel(QWidget):
    """日历视图 = 标题 + 热力图 + 提示行"""
    day_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("复盘轨迹页面")
        self.setStyleSheet(f"CalendarPanel {{ background: {theme.BG}; }}")
        self._ambient_phase = 0.0
        self._quiet_segment_mode = True
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(118)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        layout = QVBoxLayout(self)
        self._layout = layout
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        self._head_widget = QWidget()
        self._head_widget.setStyleSheet("background: transparent;")
        head = QHBoxLayout(self._head_widget)
        head.setContentsMargins(0, 0, 0, 0)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(4)
        self._pixel_eyebrow = _PixelLabel("REPLAY TREE", scale=1, color=theme.FG_FAINT)
        title_box.addWidget(self._pixel_eyebrow, 0, Qt.AlignmentFlag.AlignLeft)
        self._title = QLabel("复盘轨迹")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        subtitle = QLabel("让代码证据、概念和复盘日期在同一棵知识树里显出关联")
        subtitle.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
        title_box.addWidget(self._title)
        title_box.addWidget(subtitle)
        head.addLayout(title_box, 1)
        self._streak_label = QLabel("")
        self._streak_label.setStyleSheet(
            f"background: transparent; color: {theme.FG_DIM}; font-size: 11px; font-family: {theme.FONT_MONO};"
        )
        head.addWidget(self._streak_label)
        layout.addWidget(self._head_widget)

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
        self._empty_trail.setMaximumHeight(320)
        self._empty_trail.hide()
        layout.addWidget(self._empty_trail)

        self._trail_field = QWidget()
        self._trail_field.setAccessibleName("年度复盘轨迹场")
        self._trail_field.setStyleSheet("background: transparent;")
        trail_layout = QVBoxLayout(self._trail_field)
        trail_layout.setContentsMargins(0, 0, 0, 0)
        trail_layout.setSpacing(10)

        self._knowledge_tree = ReplayKnowledgeTree()
        self._knowledge_tree.day_clicked.connect(self.day_clicked.emit)
        self._knowledge_tree.immersive_requested.connect(self._set_tree_immersive)
        trail_layout.addWidget(self._knowledge_tree, 1)

        # Keep the calendar ledger model for compatibility and date hit-testing,
        # while the draggable tree is now the primary replay-history surface.
        self._heatmap = HeatmapView()
        self._heatmap.day_clicked.connect(self.day_clicked.emit)
        self._heatmap.hide()

        self._insight = QLabel("拖动任一端点拉开两跳关联网络；点击日期端点打开当天复盘。")
        self._insight.setWordWrap(True)
        self._insight.setContentsMargins(2, 0, 0, 0)
        self._insight.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        trail_layout.addWidget(self._insight)

        self._recent_ledger = _RecentReplayLedger()
        self._recent_ledger.day_clicked.connect(self.day_clicked.emit)
        trail_layout.addWidget(self._recent_ledger)
        layout.addWidget(self._trail_field, 1)

        self._empty_tail = QWidget()
        self._empty_tail.setStyleSheet("background: transparent;")
        self._empty_tail.hide()
        layout.addWidget(self._empty_tail, 1)

    def _set_tree_immersive(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self._head_widget.setVisible(not enabled)
        self._metric_rail.setVisible(not enabled)
        self._insight.setVisible(not enabled)
        self._recent_ledger.setVisible(not enabled)
        if enabled:
            self._layout.setContentsMargins(0, 0, 0, 0)
            self._layout.setSpacing(0)
        else:
            self._layout.setContentsMargins(22, 20, 22, 18)
            self._layout.setSpacing(12)
        self._knowledge_tree.set_immersive(enabled)
        self._knowledge_tree.setMinimumHeight(560 if enabled else 410)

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
        return self._pixel_eyebrow.text() == "REPLAY TREE"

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

    def set_activity(
        self,
        rows: list[dict],
        *,
        concepts: list[dict] | None = None,
        evidence_by_day: dict[str, list[dict]] | None = None,
        project_name: str = "",
    ) -> None:
        self._heatmap.set_activity(rows)
        self._knowledge_tree.set_activity(
            rows,
            concepts=concepts,
            evidence_by_day=evidence_by_day,
            project_name=project_name,
        )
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
        days_with_activity = sorted([r["d"] for r in rows if r.get("mc", 0) > 0], reverse=True)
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
        total_days = sum(1 for r in rows if r.get("mc", 0) > 0)
        if metrics["peak_day"]:
            self._streak_label.setText(f"连续 {streak} 天 · 累计 {total_days} 天")
            self._metric_rail.show()
            self._empty_trail.hide()
            self._trail_field.show()
            self._empty_tail.hide()
            self._insight.setText(
                f"峰值复盘日 {metrics['peak_day']} · {metrics['peak_messages']} 条证据片段。"
                " 拖动端点聚焦关联路径，点击日期打开当日总结。"
            )
        else:
            self._streak_label.clear()
            self._metric_rail.hide()
            self._empty_trail.show()
            self._trail_field.hide()
            self._empty_tail.show()
            self._insight.setText("第一次复盘完成后，debrief 会把日期、证据片段和总结状态写入轨迹。")

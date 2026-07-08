"""Project-to-curriculum transition overlay."""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QPropertyAnimation, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


_SIGNAL_DIM = "#747C86"
_SIGNAL_MID = "#B9C1CA"
_SIGNAL_HOT = "#F2F5F8"


def _between(start: QPointF, end: QPointF, value: float) -> QPointF:
    return QPointF(
        start.x() + (end.x() - start.x()) * value,
        start.y() + (end.y() - start.y()) * value,
    )


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 76))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_alpha(_SIGNAL_HOT, min(128, color.alpha() + 26)), 0.55))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = _SIGNAL_MID,
    alpha: int = 76,
    span: float = 18.0,
    inset: float = 7.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_alpha(color, alpha), 0.68)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    painter.setPen(pen)
    left = rect.left() + inset
    right = rect.right() - inset
    top = rect.top() + inset
    bottom = rect.bottom() - inset
    for sx, ex, y in (
        (left, left + span, top),
        (right, right - span, top),
        (left, left + span, bottom),
        (right, right - span, bottom),
    ):
        painter.drawLine(QPointF(sx, y), QPointF(ex, y))
    for x, sy, ey in (
        (left, top, top + span),
        (right, top, top + span),
        (left, bottom, bottom - span),
        (right, bottom, bottom - span),
    ):
        painter.drawLine(QPointF(x, sy), QPointF(x, ey))
    painter.restore()


def _paint_source_scan_spine(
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
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(2, signal_alpha // 3)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 4)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.56))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(5, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 2)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 1.0, max(1.0, rect.height() - 26))
    )


def _paint_source_port(
    painter: QPainter,
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
    done: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    shadow = rect.translated(1.2, 1.6).adjusted(-2.0, -2.0, 2.0, 2.0)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 22 if active else 10 if done else 6))
    body.setColorAt(0.48, _alpha(qtone, 36 if active else 22 if done else 12))
    body.setColorAt(1.0, QColor(0, 0, 0, 142 if active else 118))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 72))
    painter.drawRect(shadow)
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_alpha(qtone, 138 if active else 86 if done else 42), 0.9))
    painter.drawRect(rect)

    corner = min(4.8, size * 0.32)
    bracket_pen = QPen(_alpha(_SIGNAL_HOT if active else qtone, 170 if active else 92 if done else 54), 0.75)
    painter.setPen(bracket_pen)
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.20), _alpha(_SIGNAL_HOT, 188))


class _TransitionPanel(QFrame):
    """Source-route handoff frame for project-to-curriculum transition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TransitionPanel")
        self.setStyleSheet("QFrame#TransitionPanel { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        source_layer = QLinearGradient(rect.topLeft(), rect.bottomRight())
        source_layer.setColorAt(0.0, QColor(255, 255, 255, 7))
        source_layer.setColorAt(0.34, _alpha(_SIGNAL_MID, 9))
        source_layer.setColorAt(0.68, QColor(3, 4, 6, 160))
        source_layer.setColorAt(1.0, QColor(0, 0, 0, 48))
        painter.setBrush(QBrush(source_layer))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.9))
        painter.drawRect(rect)
        _paint_corner_brackets(painter, rect, color=_SIGNAL_HOT, alpha=66, span=24, inset=8)
        _paint_source_scan_spine(painter, rect, signal_alpha=18)

        inset = rect.adjusted(7, 7, -7, -7)
        route_layer = QLinearGradient(inset.topLeft(), inset.bottomRight())
        route_layer.setColorAt(0.0, QColor(255, 255, 255, 4))
        route_layer.setColorAt(0.48, _alpha(_SIGNAL_MID, 6))
        route_layer.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.7))
        painter.setBrush(QBrush(route_layer))
        painter.drawRect(inset)

        top_light = QLinearGradient(QPointF(rect.left() + 18, rect.top()), QPointF(rect.right() - 18, rect.top()))
        top_light.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        top_light.setColorAt(0.24, _alpha(_SIGNAL_HOT, 48))
        top_light.setColorAt(0.58, QColor(255, 255, 255, 42))
        top_light.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 1.2), QPointF(rect.right() - 16, rect.top() + 1.2))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        floor = QRectF(rect.left() + rect.width() * 0.35, rect.bottom() - 70, rect.width() * 0.56, 50)
        vanishing = QPointF(rect.left() + rect.width() * 0.62, rect.top() + 22)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 4), 0.8))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 7), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        beam = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.40, rect.center().y()),
            QPointF(rect.right() - 26, rect.center().y()),
        )
        beam.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        beam.setColorAt(0.48, _alpha(_SIGNAL_HOT, 26))
        beam.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(beam), 1.0))
        painter.drawLine(
            QPointF(rect.left() + rect.width() * 0.42, rect.center().y() + 6),
            QPointF(rect.right() - 32, rect.center().y() - 26),
        )
        painter.end()


class _HandoffStage(QFrame):
    """Restrained signal stage for the project source-field handoff."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(42)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumHeight(220)
        self.setAccessibleName("项目源线接入舱")
        self.setAccessibleDescription("项目源线在转场中接入课程 cockpit")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % math.tau
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.045) % math.tau
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        chamber = rect.adjusted(4, 8, -4, -8)

        pane = QLinearGradient(chamber.topLeft(), chamber.bottomRight())
        pane.setColorAt(0.0, QColor(255, 255, 255, 7))
        pane.setColorAt(0.28, _alpha(_SIGNAL_MID, 12))
        pane.setColorAt(0.74, QColor(255, 255, 255, 4))
        pane.setColorAt(1.0, QColor(0, 0, 0, 34))
        painter.setBrush(QBrush(pane))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.9))
        painter.drawRect(chamber)
        _paint_corner_brackets(painter, chamber, color=_SIGNAL_MID, alpha=58, span=22, inset=7)
        _paint_source_scan_spine(painter, chamber, signal_alpha=16)

        inner = chamber.adjusted(10, 10, -10, -10)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for layer, lift in enumerate((0, 14, 28)):
            alpha = 24 - layer * 6
            layer_rect = inner.adjusted(layer * 10, lift, -layer * 10, -lift * 0.24)
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawRect(layer_rect)

        floor = QRectF(inner.left() + inner.width() * 0.05, inner.bottom() - 52, inner.width() * 0.90, 44)
        vanish = QPointF(inner.center().x(), inner.top() + 18)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 3), 0.75))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 7), 0.75))
            painter.drawLine(QPointF(x, floor.bottom()), vanish)

        pulse = (1 + math.sin(self._phase * 1.4)) / 2
        scan_y = inner.top() + inner.height() * (0.24 + 0.46 * ((self._phase / math.tau) % 1.0))
        scan = QLinearGradient(QPointF(inner.left() + 20, scan_y), QPointF(inner.right() - 20, scan_y))
        scan.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        scan.setColorAt(0.35, _alpha(_SIGNAL_HOT, 14 + int(pulse * 22)))
        scan.setColorAt(0.62, QColor(255, 255, 255, 18 + int(pulse * 18)))
        scan.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(scan), 1.2))
        painter.drawLine(QPointF(inner.left() + 20, scan_y), QPointF(inner.right() - 20, scan_y - 12))

        stitch_path = QPainterPath()
        start = QPointF(inner.left() + 22, inner.top() + inner.height() * 0.62)
        stitch_path.moveTo(start)
        for index in range(1, 6):
            x = inner.left() + inner.width() * index / 5
            y = inner.top() + inner.height() * (0.50 + math.sin(index * 0.9 + self._phase) * 0.055)
            stitch_path.lineTo(QPointF(x, y))
        stitch_grad = QLinearGradient(inner.topLeft(), inner.topRight())
        stitch_grad.setColorAt(0.0, _alpha(_SIGNAL_MID, 0))
        stitch_grad.setColorAt(0.52, _alpha(_SIGNAL_HOT, 34))
        stitch_grad.setColorAt(1.0, _alpha(_SIGNAL_MID, 8))
        painter.setPen(QPen(QBrush(stitch_grad), 1.0))
        painter.drawPath(stitch_path)

        painter.setPen(QPen(QColor(255, 255, 255, 11), 0.8))
        painter.drawLine(chamber.topLeft() + QPointF(18, 4), chamber.topRight() + QPointF(-18, 4))
        painter.end()


class _SourceFieldDiagram(QWidget):
    """Project memory route field rendered with source ports."""

    _PORTS = [
        ("路径", "5/5", 0.28, 0.31),
        ("概念", "5/5", 0.62, 0.31),
        ("架构", "4/5", 0.28, 0.70),
        ("测试", "2/5", 0.62, 0.70),
        ("依赖", "3/5", 0.50, 0.82),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(66)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumSize(320, 190)
        self.setAccessibleName("项目源线转场图谱")
        self.setAccessibleDescription("项目记忆、知识负债和课程路径以 source ports 接入")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def uses_source_ports(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % math.tau
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.05) % math.tau
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        field = rect.adjusted(8, 8, -8, -8)
        source_layer = QLinearGradient(field.topLeft(), field.bottomRight())
        source_layer.setColorAt(0.0, QColor(255, 255, 255, 7))
        source_layer.setColorAt(0.52, QColor(0, 0, 0, 20))
        source_layer.setColorAt(1.0, _alpha(_SIGNAL_MID, 7))
        painter.setBrush(QBrush(source_layer))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.8))
        painter.drawRect(field)
        _paint_corner_brackets(painter, field, color=_SIGNAL_MID, alpha=62, span=18, inset=7)
        _paint_source_scan_spine(painter, field, signal_alpha=14)

        plane = field.adjusted(16, 18, -16, -15)
        vanish = QPointF(plane.center().x(), plane.top() - plane.height() * 0.24)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(5):
            y = plane.top() + plane.height() * row / 4
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 2), 0.65))
            painter.drawLine(QPointF(plane.left(), y), QPointF(plane.right(), y))
        for index in range(7):
            x = plane.left() + plane.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 6), 0.6))
            painter.drawLine(QPointF(x, plane.bottom()), vanish)

        core = QRectF(plane.center().x() - 48, plane.center().y() - 28, 96, 56)
        core_brush = QLinearGradient(core.topLeft(), core.bottomRight())
        core_brush.setColorAt(0.0, QColor(255, 255, 255, 34))
        core_brush.setColorAt(0.42, QColor(26, 28, 32, 198))
        core_brush.setColorAt(1.0, QColor(0, 0, 0, 176))
        painter.setBrush(QBrush(core_brush))
        painter.setPen(QPen(QColor(255, 255, 255, 72), 0.9))
        painter.drawRect(core)
        _paint_corner_brackets(painter, core, color=_SIGNAL_HOT, alpha=72, span=10, inset=5)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.7))
        painter.drawLine(core.topLeft() + QPointF(8, 6), core.topRight() + QPointF(-8, 6))
        painter.drawLine(core.bottomLeft() + QPointF(8, -6), core.bottomRight() + QPointF(-8, -6))
        painter.setPen(QColor(theme.FG))
        painter.drawText(core.adjusted(8, 8, -8, -26), Qt.AlignmentFlag.AlignCenter, "DEBRIEF")
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(core.adjusted(8, 28, -8, -8), Qt.AlignmentFlag.AlignCenter, "ROUTE FIELD")

        center = core.center()
        caption = QRectF(plane.left() + 8, plane.top() + 5, plane.width() - 16, 14)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(caption, Qt.AlignmentFlag.AlignRight, "LOCAL CODE -> AI TRACE -> REVIEW ROUTE")

        ports: list[tuple[str, str, QPointF, float]] = []
        for label, value, x_ratio, y_ratio in self._PORTS:
            point = QPointF(plane.left() + plane.width() * x_ratio, plane.top() + plane.height() * y_ratio)
            ports.append((label, value, point, y_ratio))

            mid = _between(center, point, 0.54)
            route = QLinearGradient(center, point)
            route.setColorAt(0.0, _alpha(_SIGNAL_HOT, 46))
            route.setColorAt(0.72, _alpha(_SIGNAL_MID, 22))
            route.setColorAt(1.0, _alpha(_SIGNAL_DIM, 4))
            painter.setPen(QPen(QBrush(route), 0.85))
            painter.drawLine(center, QPointF(mid.x(), center.y()))
            painter.drawLine(QPointF(mid.x(), center.y()), QPointF(mid.x(), point.y()))
            painter.drawLine(QPointF(mid.x(), point.y()), point)

        for index, (label, value, point, y_ratio) in enumerate(ports):
            active = index in (0, 1)
            tone = _SIGNAL_HOT if active else _SIGNAL_MID
            _paint_source_port(painter, point, 16.0 if active else 13.5, tone, active=active, done=True)

            if not self._reduced_motion:
                travel = ((self._phase / math.tau) + index * 0.17) % 1.0
                pulse_point = _between(center, point, 0.20 + travel * 0.70)
                _paint_signal_pixel(painter, pulse_point, 2.2 if active else 1.8, _alpha(_SIGNAL_HOT, 92))

            text_rect = (
                QRectF(point.x() - 30, point.y() - 35, 60, 26)
                if y_ratio < 0.5
                else QRectF(point.x() - 30, point.y() + 12, 60, 28)
            )
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, f"{label}\n{value}")

        painter.end()


class _TransitionStepRail(QFrame):
    """Static four-step handoff rail with text-backed state."""

    def __init__(self, steps: list[str], parent=None):
        super().__init__(parent)
        self._steps = list(steps)
        self._index = 0
        self.setMinimumHeight(54)
        self.setAccessibleName("项目转场步骤源线")
        self.setStyleSheet("background: transparent; border: none;")
        self._sync_accessibility()

    def uses_source_ports(self) -> bool:
        return True

    def set_index(self, index: int) -> None:
        self._index = max(0, min(len(self._steps) - 1, int(index or 0)))
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        if not self._steps:
            self.setAccessibleDescription("等待项目转场")
            return
        self.setAccessibleDescription(f"{self._index + 1}/{len(self._steps)} · {self._steps[self._index]}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 6))
        field_wash.setColorAt(0.52, _alpha(_SIGNAL_MID, 7))
        field_wash.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setBrush(QBrush(field_wash))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=13)

        inner = rect.adjusted(8, 8, -8, -8)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(inner)

        if not self._steps:
            painter.end()
            return

        plot = rect.adjusted(16, 12, -16, -13)
        y = plot.center().y() - 2
        points = [
            QPointF(plot.left() + plot.width() * index / max(1, len(self._steps) - 1), y)
            for index in range(len(self._steps))
        ]
        painter.setPen(QPen(QColor(0, 0, 0, 62), 3.2))
        painter.drawLine(points[0], points[-1])
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        painter.drawLine(points[0], points[-1])
        if self._index > 0:
            progress = QLinearGradient(points[0], points[self._index])
            progress.setColorAt(0.0, _alpha(_SIGNAL_DIM, 66))
            progress.setColorAt(1.0, _alpha(_SIGNAL_HOT, 118))
            painter.setPen(QPen(QBrush(progress), 1.8))
            painter.drawLine(points[0], points[self._index])

        for index, point in enumerate(points):
            done = index < self._index
            active = index == self._index
            tone = _SIGNAL_HOT if active else (_SIGNAL_MID if done else theme.FG_FAINT)
            port_size = 14.5 if active else 11.5
            if active:
                active_field = QRectF(point.x() - 20, point.y() - 15, 40, 30)
                active_brush = QLinearGradient(active_field.topLeft(), active_field.topRight())
                active_brush.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
                active_brush.setColorAt(0.48, _alpha(_SIGNAL_HOT, 28))
                active_brush.setColorAt(1.0, _alpha(_SIGNAL_HOT, 0))
                painter.setPen(QPen(QColor(255, 255, 255, 22), 0.65))
                painter.setBrush(QBrush(active_brush))
                painter.drawRect(active_field)
            _paint_source_port(painter, point, port_size, tone, active=active, done=done)

        painter.setPen(QColor(theme.FG if self._steps else theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 12, rect.bottom() - 18, rect.width() - 24, 13),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._index + 1}/{len(self._steps)} · {self._steps[self._index]}",
        )
        painter.end()


class ProjectTransitionOverlay(QWidget):
    """A short app-shell transition from project diagnosis into lesson cockpit."""

    _STEPS = [
        "读取项目记忆",
        "定位知识负债",
        "生成修复路径",
        "进入课程 cockpit",
    ]

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("ProjectTransitionOverlay")
        self.setAccessibleName("项目复盘转场")
        self.setStyleSheet("QWidget#ProjectTransitionOverlay { background: transparent; }")
        self._step_index = 0
        self._fade_anim: QPropertyAnimation | None = None
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(520)
        self._step_timer.timeout.connect(self._advance_step)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        self._panel = _TransitionPanel()
        self._panel.setMaximumWidth(820)
        panel_layout = QHBoxLayout(self._panel)
        panel_layout.setContentsMargins(24, 21, 22, 21)
        panel_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(9)
        eyebrow = QLabel("项目复盘转场")
        eyebrow.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; font-weight: 750; "
            "background: transparent;"
        )
        copy.addWidget(eyebrow)

        self._title = QLabel("正在接入项目")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 760; "
            "background: transparent;"
        )
        copy.addWidget(self._title)

        self._subtitle = QLabel("")
        self._subtitle.setWordWrap(True)
        self._subtitle.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%; "
            "background: transparent;"
        )
        copy.addWidget(self._subtitle)

        self._handoff = QLabel("")
        self._handoff.setTextFormat(Qt.TextFormat.RichText)
        self._handoff.setWordWrap(True)
        self._handoff.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 11px; "
            f"background: rgba(255,255,255,7); "
            f"border: 1px solid rgba(255,255,255,24); "
            "padding: 7px 10px;"
        )
        copy.addWidget(self._handoff)

        self._step = QLabel("")
        self._step.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 650; background: transparent;"
        )
        copy.addWidget(self._step)
        self._step_rail = _TransitionStepRail(self._STEPS)
        copy.addWidget(self._step_rail)
        copy.addStretch(1)
        panel_layout.addLayout(copy, 3)

        self._field = _SourceFieldDiagram()
        self._stage = _HandoffStage()
        stage_layout = QVBoxLayout(self._stage)
        stage_layout.setContentsMargins(5, 5, 5, 5)
        stage_layout.addWidget(self._field)
        panel_layout.addWidget(self._stage, 4)

        row = QHBoxLayout()
        row.setContentsMargins(20, 0, 20, 0)
        row.addStretch(1)
        row.addWidget(self._panel)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(1)
        self.hide()

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        backdrop = QLinearGradient(rect.topLeft(), rect.bottomRight())
        top = QColor(theme.BG_SURFACE)
        top.setAlpha(248)
        mid = QColor(theme.BG_PANEL)
        mid.setAlpha(240)
        backdrop.setColorAt(0.0, top)
        backdrop.setColorAt(0.44, mid)
        backdrop.setColorAt(1.0, QColor(0, 0, 0, 248))
        painter.fillRect(rect, QBrush(backdrop))

        horizon = rect.center().y() + rect.height() * 0.17
        band = QPainterPath()
        band.moveTo(rect.left() + rect.width() * 0.06, horizon + 12)
        band.lineTo(rect.right() - rect.width() * 0.05, horizon - 24)
        band.lineTo(rect.right() - rect.width() * 0.08, horizon + 4)
        band.lineTo(rect.left() + rect.width() * 0.08, horizon + 42)
        band.closeSubpath()
        band_brush = QLinearGradient(QPointF(rect.left(), horizon), QPointF(rect.right(), horizon))
        band_brush.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        band_brush.setColorAt(0.42, _alpha(_SIGNAL_MID, 9))
        band_brush.setColorAt(0.78, QColor(255, 255, 255, 9))
        band_brush.setColorAt(1.0, _alpha(_SIGNAL_HOT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(band_brush))
        painter.drawPath(band)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        horizon_grad = QLinearGradient(QPointF(rect.left(), horizon), QPointF(rect.right(), horizon))
        horizon_grad.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        horizon_grad.setColorAt(0.52, _alpha(_SIGNAL_HOT, 26))
        horizon_grad.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(horizon_grad), 0.9))
        painter.drawLine(QPointF(rect.left() + rect.width() * 0.08, horizon), QPointF(rect.right() - rect.width() * 0.08, horizon - 28))

        floor = QRectF(rect.left() + rect.width() * 0.06, rect.bottom() - 160, rect.width() * 0.88, 92)
        vanishing = QPointF(rect.center().x() + rect.width() * 0.02, rect.center().y() - 112)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(6):
            y = floor.top() + floor.height() * row / 5
            painter.setPen(QPen(QColor(255, 255, 255, 4 + row * 2), 0.75))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(11):
            x = floor.left() + floor.width() * index / 10
            painter.setPen(QPen(QColor(255, 255, 255, 5), 0.75))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)
        painter.end()

    def begin(self, path: Path | str, previous_path: Path | str | None = None) -> None:
        project_path = Path(path)
        previous = Path(previous_path) if previous_path else None
        self.setGeometry(self.parentWidget().rect())
        self._step_index = 0
        self._title.setText(project_path.name or "当前项目")
        if previous and previous != project_path:
            self.setAccessibleName("项目切换复盘转场")
            self.setAccessibleDescription(f"从 {previous.name or previous} 切换到 {project_path.name or project_path}")
            self._subtitle.setText(
                "debrief 正在收束上一条学习路径, 并把新项目接到课程 cockpit。"
            )
            prev_name = escape(str(previous.name or previous))
            current_name = escape(str(project_path.name or project_path))
            self._stage.setAccessibleDescription(
                f"从 {previous.name or previous} 到 {project_path.name or project_path} 的项目源线正在接入课程 cockpit"
            )
            self._handoff.setText(
                f"<span style='color:{theme.FG_FAINT}'>上一项目</span> "
                f"<b>{prev_name}</b>"
                f"<span style='color:{theme.FG_FAINT}'> &nbsp;→&nbsp; 新学习路径 </span>"
                f"<b>{current_name}</b>"
            )
            self._handoff.show()
        else:
            self.setAccessibleName("项目复盘转场")
            self.setAccessibleDescription(f"正在接入项目 {project_path.name or project_path}")
            self._stage.setAccessibleDescription(
                f"{project_path.name or project_path} 的项目源线正在接入课程 cockpit"
            )
            self._subtitle.setText(
                "debrief 正在把 agent 记忆、代码入口和概念依赖接到同一条学习路径。"
            )
            self._handoff.hide()
        self._apply_step()
        self.show()
        self.raise_()
        if not theme.reduce_motion_enabled():
            self._fade(0.0, 1.0, 190)
            self._step_timer.start()

    def finish(self, message: str = "课程 cockpit 准备就绪") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        self._step_index = len(self._STEPS) - 1
        self._step.setText(message)
        if theme.reduce_motion_enabled():
            self.hide()
            return
        QTimer.singleShot(420, lambda: self._fade(1.0, 0.0, 180, hide_on_done=True))

    def abort(self, message: str = "项目接入中止") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        self._step.setText(message)
        self.hide()

    def _advance_step(self) -> None:
        self._step_index = min(self._step_index + 1, len(self._STEPS) - 1)
        self._apply_step()

    def _apply_step(self) -> None:
        step = self._STEPS[self._step_index]
        self._step.setText(f"当前阶段 · {step}")
        self._step_rail.set_index(self._step_index)

    def _fade(self, start: float, end: float, duration: int, *, hide_on_done: bool = False) -> None:
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(start)
        self.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(duration)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            self.setGraphicsEffect(None)
            if hide_on_done:
                self.hide()

        anim.finished.connect(_cleanup)
        self._fade_anim = anim
        anim.start()

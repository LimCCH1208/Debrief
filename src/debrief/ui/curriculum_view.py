"""Step 2f: 课程大纲 view — 左 sidebar (lesson list) + 主区 (LessonPage)."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)

from ..engine.curriculum_planner import Curriculum, LessonSpec
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .lesson_page import LessonPage
from .visual_helpers import (
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


def _path_name(path: Path | None) -> str:
    if path is None:
        return "等待项目"
    return path.name or str(path)


def _elide_middle(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    keep = max(4, (limit - 1) // 2)
    return f"{text[:keep]}…{text[-keep:]}"


class _ProjectHandoffRail(QFrame):
    """Persistent project-switching path in the curriculum cockpit."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_path: Path | None = None
        self._previous_path: Path | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(42)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(320, 54)
        self.setMaximumHeight(58)
        self.setAccessibleName("项目修复路径交接源线")
        self.setToolTip("上一项目、当前修复路径和课程 cockpit 的空间交接")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(520, 56)

    def set_paths(self, current_path: Path | str | None, previous_path: Path | str | None = None) -> None:
        current = Path(current_path) if current_path else None
        previous = Path(previous_path) if previous_path else None
        if previous is None and self._current_path and current and self._current_path != current:
            previous = self._current_path
        elif previous is None and self._current_path == current:
            previous = self._previous_path
        self._current_path = current
        self._previous_path = previous
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        _paint_source_route_surface(painter, rect, fill_alpha=3, edge_alpha=10)

        left = QPointF(rect.left() + rect.width() * 0.18, rect.center().y() + 2)
        mid = QPointF(rect.center().x(), rect.center().y() + 2)
        right = QPointF(rect.right() - rect.width() * 0.18, rect.center().y() + 2)
        nodes = [
            ("MEM", _path_name(self._previous_path) if self._previous_path else "项目记忆", left),
            ("FIX", _path_name(self._current_path), mid),
            ("LESSON", "下一节课", right),
        ]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        painter.drawLine(left, right)
        painter.setPen(QPen(QColor(255, 255, 255, 74), 1.2))
        painter.drawLine(left, mid)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(mid.x() + 1.5, mid.y()), right)

        pulse_x = left.x() + (right.x() - left.x()) * self._phase
        pulse_y = left.y()
        trail = QPointF(max(left.x(), pulse_x - rect.width() * 0.09), pulse_y)
        pulse = QPointF(pulse_x, pulse_y)
        pulse_alpha = 58 + int((1 + math.sin(self._phase * math.tau)) * 26)
        painter.setPen(QPen(QColor(255, 255, 255, pulse_alpha), 1.8))
        painter.drawLine(trail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 118))
        painter.drawRect(QRectF(pulse.x() - 2.0, pulse.y() - 2.0, 4.0, 4.0))

        for idx, (code, value, point) in enumerate(nodes):
            active = idx == 1
            size = 12.5 if active else 9.5
            node_rect = QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 28))
            painter.drawRect(node_rect.translated(0.8, 1.1))
            painter.setBrush(QColor(232, 236, 239, 30 if active else 12))
            painter.setPen(QPen(QColor(255, 255, 255, 90 if active else 38), 0.9))
            painter.drawRect(node_rect)
            painter.setPen(QPen(QColor(255, 255, 255, 40 if active else 18), 0.8))
            painter.drawLine(QPointF(node_rect.left() + 2, point.y()), QPointF(node_rect.right() - 2, point.y()))
            painter.drawLine(QPointF(point.x(), node_rect.top() + 2), QPointF(point.x(), node_rect.bottom() - 2))

            code_size = _pixel_text_size(code, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(point.x() - code_size.width() / 2, rect.top() + 5),
                code,
                scale=1,
                color=QColor(255, 255, 255, 128 if active else 72),
            )
            painter.setFont(_mono_font(8, QFont.Weight.DemiBold if active else QFont.Weight.Normal))
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(point.x() - 58, point.y() + 8, 116, 14),
                Qt.AlignmentFlag.AlignCenter,
                _elide_middle(value, 18 if active else 16),
            )
        painter.end()


def _color(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _mono_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
    if families and families[0]:
        font.setFamily(families[0])
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPointSize(point_size)
    font.setWeight(weight)
    return font


def _paint_source_route_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 7,
    edge_alpha: int = 15,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(108 if active else 58)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    source_layer = QLinearGradient(rect.topLeft(), rect.bottomRight())
    source_layer.setColorAt(0.0, QColor(255, 255, 255, min(7, fill_alpha + (2 if active else 1))))
    source_layer.setColorAt(0.48, QColor(255, 255, 255, max(1, fill_alpha // 4)))
    source_layer.setColorAt(1.0, QColor(0, 0, 0, 18 if active else 10))
    painter.setBrush(QBrush(source_layer))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (3 if active else 0)), 0.46))
    painter.drawRect(rect)
    _paint_source_scan_spine(painter, rect, signal_alpha=max(2, edge_alpha - 4 + (3 if active else 0)))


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
    spine.setColorAt(0.40, QColor(238, 242, 244, max(2, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 3)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 0.56, max(1.0, rect.height() - 26))
    )


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 44))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_color(theme.FG, min(86, color.alpha() + 14)), 0.38))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = theme.FG_DIM,
    alpha: int = 74,
    span: float = 16.0,
    inset: float = 6.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_color(color, alpha), 0.66)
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


def _paint_source_port(
    painter: QPainter,
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 20 if active else 8))
    body.setColorAt(0.50, _color(qtone, 38 if active else 18))
    body.setColorAt(1.0, QColor(0, 0, 0, 132))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 74))
    painter.drawRect(rect.translated(1.0, 1.5).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_color(qtone, 136 if active else 72), 0.86))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.8)
    painter.setPen(QPen(_color(theme.FG if active else qtone, 164 if active else 76), 0.72))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.2, size * 0.20), _color(theme.FG, 176))


def _paint_lesson_waypoint_lane(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    active: bool,
    concept_count: int,
    evidence_count: int,
) -> None:
    if rect.width() < 210 or rect.height() < 40:
        return
    lane_left = rect.left() + 82.0
    lane_right = rect.right() - 82.0
    if lane_right - lane_left < 94:
        return
    lane_y = rect.bottom() - 27.0

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    line = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    line.setColorAt(0.0, QColor(255, 255, 255, 0))
    line.setColorAt(0.24, QColor(246, 248, 250, 14 if active else 4))
    line.setColorAt(0.66, QColor(186, 224, 244, 14 if active else 3))
    line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(line), 0.46))
    painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    if not active:
        painter.restore()
        return

    labels = ("证据", "概念", "验证")
    weights = (max(1, evidence_count), max(1, concept_count), 1)
    font = _mono_font(7, QFont.Weight.DemiBold)
    painter.setFont(font)
    for index, label in enumerate(labels):
        x = lane_left + (lane_right - lane_left) * (index + 1) / (len(labels) + 1)
        pulse = (1 + math.sin(phase * math.tau + index * 0.82)) / 2
        hot = active or weights[index] > 1
        alpha = int((42 if hot else 24) + pulse * (28 if active else 10))
        painter.setPen(QPen(QColor(246, 248, 250, 28 if active else 14), 0.36))
        painter.drawLine(QPointF(x, lane_y - 4.5), QPointF(x, lane_y + 4.5))
        _paint_signal_pixel(painter, QPointF(x, lane_y), 1.9 if hot else 1.5, QColor(246, 248, 250, alpha))
        painter.setPen(QColor(246, 248, 250, 60 if active else 34))
        painter.drawText(
            QRectF(x - 18.0, lane_y + 3.2, 36.0, 11.0),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )

    packet_x = lane_left + (lane_right - lane_left) * ((phase * 0.72 + 0.18) % 1.0)
    packet = QLinearGradient(QPointF(packet_x - 24.0, lane_y), QPointF(packet_x + 9.0, lane_y))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(0.72, QColor(214, 232, 238, 34 if active else 16))
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.50))
    painter.drawLine(QPointF(max(lane_left, packet_x - 24.0), lane_y), QPointF(min(lane_right, packet_x + 9.0), lane_y))
    painter.restore()


def _paint_progress_waypoint_lattice(
    painter: QPainter,
    rect: QRectF,
    ratio: float,
    phase: float,
) -> None:
    lane = QRectF(rect.left() + 16.0, rect.bottom() - 18.0, rect.width() - 32.0, 9.0)
    if lane.width() < 80:
        return
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    base = QLinearGradient(QPointF(lane.left(), lane.center().y()), QPointF(lane.right(), lane.center().y()))
    base.setColorAt(0.0, QColor(255, 255, 255, 0))
    base.setColorAt(0.28, QColor(246, 248, 250, 12))
    base.setColorAt(0.70, QColor(186, 224, 244, 10))
    base.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(base), 0.42))
    painter.drawLine(QPointF(lane.left(), lane.center().y()), QPointF(lane.right(), lane.center().y()))

    for index in range(5):
        t = index / 4
        x = lane.left() + lane.width() * t
        completed = t <= ratio + 0.001
        pulse = (1 + math.sin(phase * math.tau + index * 0.58)) / 2
        size = 2.8 if completed else 1.8
        alpha = int((82 if completed else 28) + pulse * (22 if completed else 8))
        _paint_signal_pixel(painter, QPointF(x, lane.center().y()), size, QColor(246, 248, 250, alpha))
    painter.restore()


def _status_code(status: str) -> str:
    return {
        "completed": "READ",
        "current": "LIVE",
        "pending": "TODO",
    }.get(status, "NODE")


class _LessonProgressRail(QFrame):
    """Source-route progress rail for the always-visible curriculum top bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._minimum = 0
        self._maximum = 100
        self._value = 0
        self._format = "0/0"
        self._phase = 0.0
        self.setMinimumSize(176, 40)
        self.setMaximumWidth(218)
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        return QSize(204, 42)

    def minimum(self) -> int:
        return self._minimum

    def maximum(self) -> int:
        return self._maximum

    def value(self) -> int:
        return self._value

    def format(self) -> str:
        return self._format

    def setMaximum(self, value: int) -> None:  # noqa: N802 - Qt-compatible local API
        self._maximum = max(self._minimum + 1, int(value or 1))
        self._value = max(self._minimum, min(self._maximum, self._value))
        self.update()

    def setValue(self, value: int) -> None:  # noqa: N802 - Qt-compatible local API
        self._value = max(self._minimum, min(self._maximum, int(value or 0)))
        self.update()

    def setFormat(self, text: str) -> None:  # noqa: N802 - Qt-compatible local API
        self._format = str(text or "")
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_graphite_progress_bow(self) -> bool:
        return True

    def uses_breathing_progress_signal(self) -> bool:
        return True

    def uses_progress_waypoint_lattice(self) -> bool:
        return True

    def uses_curriculum_progress_aperture(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        _paint_source_route_surface(painter, rect, fill_alpha=1, edge_alpha=5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(12.0, 7.0, -12.0, -13.0),
            phase + 0.17,
            density=5,
            tone="#D6E8EE",
            signal_alpha=4,
        )

        minimum = self.minimum()
        maximum = self.maximum()
        span = max(1, maximum - minimum)
        ratio = max(0.0, min(1.0, (self.value() - minimum) / span))

        bow_left = rect.left() + 13
        bow_right = rect.right() - 13
        bow_top = rect.top() + 13
        bow_span = max(1.0, bow_right - bow_left)
        samples = 18
        track_path = QPainterPath()
        fill_path = QPainterPath()
        fill_limit = max(1, int(samples * ratio))
        for idx in range(samples + 1):
            t = idx / samples
            x = bow_left + bow_span * t
            y = bow_top + 9.0 + math.sin(t * math.pi) * -7.0
            point = QPointF(x, y)
            if idx == 0:
                track_path.moveTo(point)
                fill_path.moveTo(point)
            else:
                track_path.lineTo(point)
                if idx <= fill_limit:
                    fill_path.lineTo(point)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        track_pen = QLinearGradient(QPointF(bow_left, bow_top), QPointF(bow_right, bow_top))
        track_pen.setColorAt(0.0, QColor(255, 255, 255, 0))
        track_pen.setColorAt(0.28, QColor(255, 255, 255, 14))
        track_pen.setColorAt(0.72, QColor(174, 231, 255, 13))
        track_pen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(track_pen), 1.0))
        painter.drawPath(track_path)
        if ratio > 0:
            fill_pen = QLinearGradient(QPointF(bow_left, bow_top), QPointF(bow_right, bow_top))
            fill_pen.setColorAt(0.0, QColor(255, 255, 255, 24))
            fill_pen.setColorAt(0.48, QColor(243, 241, 234, 96))
            fill_pen.setColorAt(1.0, QColor(140, 183, 210, 54))
            painter.setPen(QPen(QBrush(fill_pen), 1.04))
            painter.drawPath(fill_path)

        progress_x = bow_left + bow_span * ratio
        progress_y = bow_top + 9.0 + math.sin(ratio * math.pi) * -7.0
        if ratio > 0:
            sweep_t = ratio * self._phase
            sweep_x = bow_left + bow_span * sweep_t
            sweep_y = bow_top + 9.0 + math.sin(sweep_t * math.pi) * -7.0
            sweep = QLinearGradient(QPointF(max(bow_left, sweep_x - 34.0), sweep_y), QPointF(sweep_x + 8.0, sweep_y))
            sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep.setColorAt(0.72, QColor(214, 232, 238, 22))
            sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(sweep), 0.48))
            painter.drawLine(QPointF(max(bow_left, sweep_x - 34.0), sweep_y), QPointF(min(progress_x, sweep_x + 8.0), sweep_y))
            _paint_signal_pixel(painter, QPointF(min(progress_x, sweep_x), sweep_y), 1.2, QColor(214, 232, 238, 58))

        breath = 0.68 + 0.32 * math.sin(self._phase * math.tau) ** 2
        _paint_signal_pixel(painter, QPointF(progress_x, progress_y), 2.3 + breath * 0.4, QColor(243, 241, 234, 82 + int(22 * breath)))
        self._paint_progress_aperture_signal(painter, rect, ratio, phase)
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 31.0, rect.top() + 14.0, 13.0, 11.0),
            phase + ratio * 0.31,
            tone="#D6E8EE",
            alpha=5 + int(4 * ratio),
        )
        speck_rect = QRectF(rect.left() + rect.width() * 0.46, rect.top() + 7.0, rect.width() * 0.42, rect.height() - 18.0)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(8):
            pulse = (1 + math.sin(self._phase * math.tau + index * 0.73)) / 2
            x = speck_rect.left() + ((index * 31 + 7) % max(1, int(speck_rect.width())))
            y = speck_rect.top() + ((index * 17 + 5) % max(1, int(speck_rect.height())))
            painter.setBrush(QColor(214, 232, 238, int(5 + pulse * 18)))
            painter.drawRect(QRectF(x, y, 1.0, 1.0))

        track = QRectF(rect.left() + 13, rect.bottom() - 10.0, rect.width() - 26, 1.4)
        line = QLinearGradient(QPointF(track.left(), track.center().y()), QPointF(track.right(), track.center().y()))
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.30, QColor(255, 255, 255, 20))
        line.setColorAt(0.72, QColor(174, 231, 255, 16))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.72))
        painter.drawLine(QPointF(track.left(), track.center().y()), QPointF(track.right(), track.center().y()))

        for idx in range(maximum if maximum <= 8 else 4):
            count = maximum if maximum <= 8 else 4
            x = track.left() + track.width() * idx / max(1, count - 1)
            completed = (idx + 1) / max(1, count) <= ratio + 0.001
            painter.setPen(QPen(QColor(255, 255, 255, 72 if completed else 28), 0.74))
            painter.setBrush(QColor(255, 255, 255, 140 if completed else 28))
            size = 4.2 if completed else 2.9
            painter.drawRect(QRectF(x - size / 2, track.center().y() - size / 2, size, size))

        _paint_progress_waypoint_lattice(painter, rect, ratio, self._phase)

        text = self.format() or f"{self.value()}/{maximum}"
        pixel = f"PATH {self.value():02d}/{maximum:02d}"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 10, rect.top() + 4),
            pixel,
            scale=1,
            color=QColor(255, 255, 255, 106),
        )
        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 76, rect.top() + 2, rect.width() - 126, 14),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )
        painter.end()

    def _paint_progress_aperture_signal(
        self,
        painter: QPainter,
        rect: QRectF,
        ratio: float,
        phase: float,
    ) -> None:
        aperture = QRectF(rect.right() - 57.0, rect.top() + 14.0, 42.0, 17.0)
        if aperture.width() < 30.0 or aperture.height() < 12.0:
            return

        painter.save()
        breath = 0.58 + 0.42 * math.sin(phase * math.tau + ratio * 0.7) ** 2
        field = QLinearGradient(aperture.topLeft(), aperture.bottomRight())
        field.setColorAt(0.0, QColor(246, 248, 250, 2 + int(breath * 2)))
        field.setColorAt(0.50, QColor(214, 232, 238, 4 + int(breath * 2)))
        field.setColorAt(1.0, QColor(0, 0, 0, 32))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(aperture)

        frame = aperture.adjusted(4.0, 3.0, -4.0, -3.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 26 + int(breath * 14)), 0.44))
        corner = 4.0
        painter.drawLine(frame.topLeft(), QPointF(frame.left() + corner, frame.top()))
        painter.drawLine(frame.topLeft(), QPointF(frame.left(), frame.top() + corner))
        painter.drawLine(QPointF(frame.right() - corner, frame.top()), frame.topRight())
        painter.drawLine(frame.topRight(), QPointF(frame.right(), frame.top() + corner))
        painter.drawLine(QPointF(frame.left(), frame.bottom() - corner), frame.bottomLeft())
        painter.drawLine(frame.bottomLeft(), QPointF(frame.left() + corner, frame.bottom()))
        painter.drawLine(QPointF(frame.right() - corner, frame.bottom()), frame.bottomRight())
        painter.drawLine(frame.bottomRight(), QPointF(frame.right(), frame.bottom() - corner))

        painter.setPen(QPen(QColor(246, 248, 250, 13), 0.36))
        painter.drawLine(QPointF(frame.left(), frame.center().y()), QPointF(frame.right(), frame.center().y()))
        painter.drawLine(QPointF(frame.center().x(), frame.top()), QPointF(frame.center().x(), frame.bottom()))

        active = QColor(246, 248, 250, 58 + int(42 * breath))
        painter.setPen(QPen(active, 0.82))
        top_ratio = min(1.0, ratio / 0.36)
        if top_ratio > 0:
            painter.drawLine(frame.topLeft(), QPointF(frame.left() + frame.width() * top_ratio, frame.top()))
        right_ratio = min(1.0, max(0.0, (ratio - 0.36) / 0.22))
        if right_ratio > 0:
            painter.drawLine(frame.topRight(), QPointF(frame.right(), frame.top() + frame.height() * right_ratio))
        bottom_ratio = min(1.0, max(0.0, (ratio - 0.58) / 0.32))
        if bottom_ratio > 0:
            painter.drawLine(frame.bottomRight(), QPointF(frame.right() - frame.width() * bottom_ratio, frame.bottom()))
        left_ratio = min(1.0, max(0.0, (ratio - 0.90) / 0.10))
        if left_ratio > 0:
            painter.drawLine(frame.bottomLeft(), QPointF(frame.left(), frame.bottom() - frame.height() * left_ratio))

        if ratio > 0:
            scan_t = min(ratio, max(0.0, ratio * ((phase * 1.7) % 1.0)))
            if scan_t <= 0.36:
                point = QPointF(frame.left() + frame.width() * (scan_t / 0.36), frame.top())
            elif scan_t <= 0.58:
                point = QPointF(frame.right(), frame.top() + frame.height() * ((scan_t - 0.36) / 0.22))
            elif scan_t <= 0.90:
                point = QPointF(frame.right() - frame.width() * ((scan_t - 0.58) / 0.32), frame.bottom())
            else:
                point = QPointF(frame.left(), frame.bottom() - frame.height() * ((scan_t - 0.90) / 0.10))
            _paint_signal_pixel(painter, point, 1.45 + breath * 0.28, QColor(214, 232, 238, 76 + int(breath * 28)))

        percent = f"{int(round(ratio * 100)):02d}"
        size = _pixel_text_size(percent, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(aperture.center().x() - size.width() / 2, aperture.center().y() - size.height() / 2),
            percent,
            scale=1,
            color=QColor(246, 248, 250, 86),
        )
        painter.restore()


_STATUS_ROW_SPEC = {
    "completed": ("已读", "#C7CDD2"),
    "current": ("当前", theme.FG),
    "pending": ("待修", theme.FG_DIM),
}


def _lesson_meta(spec: LessonSpec) -> str:
    concepts = len(getattr(spec, "concept_refs", []) or [])
    refs = len(getattr(spec, "user_code_refs", []) or [])
    minutes = max(1, int(getattr(spec, "estimated_minutes", 5) or 5))
    bits = [f"P{getattr(spec, 'part', 1)}", f"{minutes}分"]
    if concepts:
        bits.append(f"概念{concepts}")
    if refs:
        bits.append(f"证据{refs}")
    return " · ".join(bits)


def _lesson_signature(spec: LessonSpec) -> tuple[str, str]:
    refs = " ".join(str(item) for item in (getattr(spec, "concept_refs", []) or []))
    text = f"{getattr(spec, 'title', '')} {refs}".lower()
    if any(token in text for token in ("class", "类", "object", "对象")):
        return ("CLS", "类结构")
    if any(token in text for token in ("loop", "for", "while", "循环", "迭代")):
        return ("LOP", "循环")
    if any(token in text for token in ("def", "function", "函数", "方法")):
        return ("FN", "函数")
    if any(token in text for token in ("route", "path", "call", "入口", "路径", "调用")):
        return ("RTE", "路径")
    if any(token in text for token in ("import", "module", "依赖", "导入")):
        return ("IMP", "导入")
    if any(token in text for token in ("test", "assert", "验证", "测试")):
        return ("TST", "测试")
    if any(token in text for token in ("review", "复盘", "archive", "归档")):
        return ("REV", "复盘")
    if any(token in text for token in ("variable", "assignment", "变量", "赋值")):
        return ("VAR", "变量")
    return ("SRC", "源码")


class _LessonNodeGlyph(QFrame):
    """Compact source-port node for one lesson in the repair path list."""

    def __init__(self, spec: LessonSpec, index: int, parent=None):
        super().__init__(parent)
        self.spec = spec
        self._index = index
        self._active = False
        self._hover = False
        self._phase = 0.0
        self._signature_code, self._signature_label = _lesson_signature(spec)
        self.setFixedSize(54, 60)
        self.setAccessibleName(f"课程 source-port {index + 1:02d}")
        self.setAccessibleDescription(
            f"课程 source-port 节点: {_status_code(spec.status)}; "
            f"概念签名 {self._signature_label}; 路线扫描; {_lesson_meta(spec)}"
        )
        self.setStyleSheet("background: transparent;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_hover(self, hover: bool) -> None:
        if self._hover != hover:
            self._hover = hover
            self.update()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def uses_source_port(self) -> bool:
        return True

    def uses_lesson_signature_glyph(self) -> bool:
        return True

    def uses_lesson_route_scanner(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        status_label, tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        _ = status_label
        tone_color = QColor(tone)

        engaged = self._active or self._hover
        port = QRectF(rect.left() + 4.0, rect.top() + 4.0, rect.width() - 8.0, 40.0)
        if engaged:
            wash = QLinearGradient(port.topLeft(), port.bottomRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 14 if self._active else 7))
            wash.setColorAt(0.42, QColor(174, 231, 255, 8 if self._active else 3))
            wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        if engaged:
            paint_twinkling_star_specks(
                painter,
                port.adjusted(7.0, 6.0, -7.0, -7.0),
                phase + self._index * 0.07,
                density=4,
                tone=tone_color,
                signal_alpha=7 if self._active else 5,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(port.right() - 19.0, port.bottom() - 19.0, 13.0, 13.0),
                phase + self._index * 0.13,
                tone=tone_color,
                alpha=6 if self._active else 4,
            )

        corner = 5.2
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 82 if self._active else 44 if self._hover else 20), 0.66))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        bus_alpha = 40 if self._active else 22 if self._hover else 11
        painter.setPen(QPen(QColor(255, 255, 255, bus_alpha), 0.54))
        painter.drawLine(QPointF(port.left() + 6.0, port.top() + 5.0), QPointF(port.right() - 6.0, port.top() + 5.0))
        painter.drawLine(QPointF(port.left() + 5.0, port.bottom() - 5.0), QPointF(port.right() - 5.0, port.bottom() - 5.0))
        if engaged:
            self._paint_route_scanner(painter, port, True, tone_color)

        concepts = min(4, len(getattr(self.spec, "concept_refs", []) or []))
        refs = min(3, len(getattr(self.spec, "user_code_refs", []) or []))
        ladder_count = max(2, min(5, concepts + refs))
        left = port.left() + 6.0
        right = port.right() - 6.0
        top = port.top() + 8.0
        bottom = port.bottom() - 8.0
        center = port.center()
        if engaged:
            painter.setPen(QPen(QColor(255, 255, 255, 18), 0.5))
            painter.drawLine(QPointF(center.x(), top - 2.0), QPointF(center.x(), bottom + 2.0))
            painter.drawLine(QPointF(left, center.y()), QPointF(right, center.y()))
            for i in range(ladder_count):
                t = i / max(1, ladder_count - 1)
                x = left + (right - left) * t
                y = top + (bottom - top) * (0.18 + 0.64 * ((i + self._index) % 2))
                painter.setPen(QPen(QColor(255, 255, 255, 22), 0.46))
                painter.drawLine(QPointF(x, top), QPointF(x, bottom))
                hot = i < max(1, concepts)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(246, 248, 250, 92 if hot and self._active else 44 if hot else 22))
                size = 2.2 if hot else 1.6
                painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        else:
            faint = QLinearGradient(QPointF(left, top), QPointF(right, bottom))
            faint.setColorAt(0.0, QColor(255, 255, 255, 0))
            faint.setColorAt(0.50, QColor(246, 248, 250, 13))
            faint.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(faint), 0.42))
            painter.drawLine(QPointF(left, bottom - 1.0), QPointF(center.x(), top + 1.5))
            painter.drawLine(QPointF(center.x(), top + 1.5), QPointF(right, bottom - 1.0))

        node_text = f"{self._index + 1:02d}"
        node_size = _pixel_text_size(node_text, scale=2)
        node_color = QColor(theme.FG if self._active else theme.FG_DIM)
        node_color.setAlpha(188 if self._active else 116 if self._hover else 82)
        _draw_pixel_text(
            painter,
            QPointF(center.x() - node_size.width() / 2, center.y() - node_size.height() / 2),
            node_text,
            scale=2,
            color=node_color,
        )
        self._paint_signature_glyph(painter, port, engaged)

        dock = QRectF(rect.center().x() - 13, rect.bottom() - 6.2, 26, 3.8)
        painter.setPen(Qt.PenStyle.NoPen)
        dock_alpha = 70 if self._active else 26 if self._hover else 10
        painter.setBrush(QColor(255, 255, 255, dock_alpha))
        painter.drawRect(dock)
        if engaged:
            painter.setPen(QPen(_color(tone_color, 24 if self._active else 12), 0.58))
            painter.drawLine(QPointF(dock.left() + 3, dock.center().y()), QPointF(dock.right() - 3, dock.center().y()))
        painter.end()

    def _paint_route_scanner(self, painter: QPainter, port: QRectF, engaged: bool, tone: QColor) -> None:
        frame = port.adjusted(6.0, 6.0, -6.0, -6.0)
        if frame.width() <= 0 or frame.height() <= 0:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        scan_x = frame.left() + frame.width() * ((self._phase + self._index * 0.11) % 1.0)
        scan = QLinearGradient(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, _color(tone, 20 if engaged else 9))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.42))
        painter.drawLine(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))

        painter.setPen(QPen(QColor(246, 248, 250, 26 if engaged else 10), 0.38))
        for ratio in (0.24, 0.50, 0.76):
            y = frame.top() + frame.height() * ratio
            painter.drawLine(QPointF(frame.left() + 2.0, y), QPointF(frame.left() + 6.2, y))
            painter.drawLine(QPointF(frame.right() - 6.2, y), QPointF(frame.right() - 2.0, y))

        pulse = (1 + math.sin(self._phase * math.tau + self._index * 0.7)) / 2
        point = QPointF(scan_x, frame.bottom() - 2.0)
        _paint_signal_pixel(
            painter,
            point,
            1.25 + pulse * 0.55,
            _color(tone, int(26 + pulse * 34) if engaged else int(11 + pulse * 18)),
        )
        painter.restore()

    def _paint_signature_glyph(self, painter: QPainter, port: QRectF, engaged: bool) -> None:
        code = self._signature_code
        alpha = 112 if self._active else 74 if engaged else 30
        hot = QColor(246, 248, 250, alpha)
        dim = QColor(186, 224, 244, 44 if self._active else 24)
        mark = QRectF(port.right() - 16.0, port.top() + 7.0, 9.5, 9.5)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 0.58))
        if code == "VAR":
            painter.drawLine(QPointF(mark.left(), mark.top() + 2.0), QPointF(mark.right(), mark.top() + 2.0))
            painter.drawLine(QPointF(mark.left(), mark.bottom() - 2.0), QPointF(mark.right(), mark.bottom() - 2.0))
            painter.setPen(QPen(dim, 0.48))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.center().y()), QPointF(mark.right() - 2.0, mark.center().y()))
        elif code == "FN":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top()), QPointF(mark.left() + 4.0, mark.center().y()))
            painter.drawLine(QPointF(mark.left() + 4.0, mark.center().y()), QPointF(mark.left() + 1.0, mark.bottom()))
            painter.drawLine(QPointF(mark.right() - 1.0, mark.top()), QPointF(mark.right() - 4.0, mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 4.0, mark.center().y()), QPointF(mark.right() - 1.0, mark.bottom()))
        elif code == "LOP":
            painter.drawLine(QPointF(mark.left(), mark.top() + 1.0), QPointF(mark.right(), mark.top() + 1.0))
            painter.drawLine(QPointF(mark.right(), mark.top() + 1.0), QPointF(mark.right(), mark.bottom() - 2.0))
            painter.drawLine(QPointF(mark.right(), mark.bottom() - 2.0), QPointF(mark.left() + 2.0, mark.bottom() - 2.0))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.bottom() - 2.0), QPointF(mark.left() + 5.0, mark.bottom() - 4.8))
        elif code == "CLS":
            painter.drawRect(mark.adjusted(1.0, 1.0, -1.0, -1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 3.0, mark.top() + 1.0), QPointF(mark.left() + 3.0, mark.bottom() - 1.0))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 4.5), QPointF(mark.right() - 1.0, mark.top() + 4.5))
        elif code == "IMP":
            painter.drawLine(QPointF(mark.left(), mark.center().y()), QPointF(mark.right(), mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 3.0, mark.center().y() - 3.0), QPointF(mark.right(), mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 3.0, mark.center().y() + 3.0), QPointF(mark.right(), mark.center().y()))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 1.0), QPointF(mark.left() + 1.0, mark.bottom() - 1.0))
        elif code == "TST":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.center().y()), QPointF(mark.left() + 3.6, mark.bottom() - 1.0))
            painter.drawLine(QPointF(mark.left() + 3.6, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.top() + 1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
        elif code == "REV":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 1.0), QPointF(mark.right() - 1.0, mark.top() + 1.0))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.center().y()), QPointF(mark.right() - 3.0, mark.center().y()))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
            _paint_signal_pixel(painter, QPointF(mark.right() - 1.2, mark.center().y()), 1.6, dim)
        else:
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.center().x(), mark.top() + 1.0))
            painter.drawLine(QPointF(mark.center().x(), mark.top() + 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.center().y()), QPointF(mark.right() - 2.0, mark.center().y()))

        label_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(port.left() + 5.0, port.top() + 7.0),
            code,
            scale=1,
            color=QColor(246, 248, 250, 68 if engaged else 42),
        )
        _ = label_size
        painter.restore()


class _LessonRouteRow(QFrame):
    """Source-route row used inside the curriculum sidebar."""

    clicked = Signal(str)

    def __init__(self, spec: LessonSpec, index: int, parent=None):
        super().__init__(parent)
        self.spec = spec
        self._index = index
        self._active = False
        self._hover = False
        self._phase = 0.0
        self.setObjectName("LessonRouteRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"课程修复节点: {index + 1}. {spec.title}")
        self.setAccessibleDescription(self._accessibility_text())
        self.setToolTip(self._tooltip_text())

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 18, 16, 20)
        root.setSpacing(0)

        body_wrap = QHBoxLayout()
        body_wrap.setContentsMargins(0, 0, 0, 0)
        body_wrap.setSpacing(16)

        self._node = _LessonNodeGlyph(spec, index)
        body_wrap.addWidget(self._node, 0, Qt.AlignmentFlag.AlignTop)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(6)
        self._title = QLabel(spec.title)
        self._title.setWordWrap(True)
        self._title.setMaximumHeight(52)
        self._title.setStyleSheet("background: transparent;")
        text_box.addWidget(self._title)

        self._meta_label = QLabel(_lesson_meta(spec))
        self._meta_label.setWordWrap(False)
        self._meta_label.setStyleSheet("background: transparent;")
        text_box.addWidget(self._meta_label)

        self._progress_label = QLabel("")
        self._progress_label.setWordWrap(False)
        self._progress_label.setVisible(False)
        self._progress_label.setStyleSheet("background: transparent;")
        text_box.addWidget(self._progress_label)
        body_wrap.addLayout(text_box, 1)

        label, _tone = _STATUS_ROW_SPEC.get(spec.status, _STATUS_ROW_SPEC["pending"])
        status_box = QVBoxLayout()
        status_box.setContentsMargins(0, 1, 0, 0)
        status_box.setSpacing(7)
        self._status_label = QLabel(label)
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setFixedWidth(52)
        self._status_code = _PixelLabel(_status_code(spec.status), scale=1, color=theme.FG_FAINT)
        status_box.addWidget(self._status_label, 0, Qt.AlignmentFlag.AlignHCenter)
        status_box.addWidget(self._status_code, 0, Qt.AlignmentFlag.AlignHCenter)
        status_box.addStretch(1)
        body_wrap.addLayout(status_box, 0)
        root.addLayout(body_wrap, 1)

        self._refresh_style()

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._node.set_active(active)
            self._refresh_style()
            self.update()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self._node.set_visual_phase(self._phase)
        self.update()

    def uses_route_command_scan(self) -> bool:
        return True

    def uses_lesson_waypoint_lane(self) -> bool:
        return True

    def uses_expanded_lesson_route_surface(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_backend_progress_binding(self) -> bool:
        return True

    def uses_quiet_lesson_command_rows(self) -> bool:
        return True

    def set_progress(self, title: str, body: str, status: str = "DeepSeek") -> None:
        clean_title = (title or "后台生成中").strip()
        clean_body = (body or "").strip()
        clean_status = (status or "DeepSeek").strip()
        progress_text = clean_title
        if clean_body:
            progress_text = f"{progress_text} · {_elide_middle(clean_body, 34)}"
        self._progress_label.setText(progress_text)
        self._progress_label.setToolTip(clean_body or clean_title)
        self._progress_label.setVisible(True)
        self._status_label.setText("生成中")
        self._status_code.set_text((clean_status[:2] or "DS").upper())
        self.setAccessibleDescription(f"后台生成中; {clean_title}; {clean_body}")
        self.update()

    def _tooltip_text(self) -> str:
        concepts = ", ".join((getattr(self.spec, "concept_refs", []) or [])[:4])
        meta = _lesson_meta(self.spec)
        if concepts:
            return f"{self.spec.title}\n{meta}\n概念: {concepts}"
        return f"{self.spec.title}\n{meta}"

    def _accessibility_text(self) -> str:
        status_label, _tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        return f"{status_label}; {_lesson_meta(self.spec)}"

    def _refresh_style(self) -> None:
        status_label, tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        title_color = theme.FG if self._active else "#E2E6E4"
        meta_color = theme.FG_DIM if self._active else "#757B76"
        self.setStyleSheet(
            "QFrame#LessonRouteRow { background: transparent; border: none; }"
        )
        self._title.setStyleSheet(
            f"color: {title_color}; background: transparent; "
            "font-size: 14px; font-weight: 650;"
        )
        self._meta_label.setStyleSheet(
            f"color: {meta_color}; background: transparent; "
            f"font-size: 10px; font-family: {theme.FONT_MONO}; letter-spacing: 0px;"
        )
        self._progress_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            f"font-size: 10px; font-family: {theme.FONT_MONO};"
        )
        self._status_label.setText(status_label)
        status_alpha = "58" if self._active else "30"
        self._status_label.setStyleSheet(
            f"color: {tone}; background: transparent; "
            f"border: none; border-top: 1px solid rgba(255,255,255,{status_alpha}); "
            "border-bottom: 1px solid rgba(255,255,255,10); "
            f"font-family: {theme.FONT_UI}; "
            "padding: 5px 4px; font-size: 10px; font-weight: 700;"
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        status_label, tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        _ = status_label
        _ = tone

        engaged = self._active or self._hover or self.hasFocus()
        if engaged:
            field = QLinearGradient(rect.topLeft(), rect.bottomRight())
            field.setColorAt(0.0, QColor(255, 255, 255, 8 if self._active else 4))
            field.setColorAt(0.42, QColor(214, 232, 238, 5 if self._active else 2))
            field.setColorAt(1.0, QColor(0, 0, 0, 36 if self._active else 22))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(field))
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
            edge = QLinearGradient(QPointF(rect.left() + 10.0, rect.top()), QPointF(rect.right() - 10.0, rect.top()))
            edge.setColorAt(0.0, QColor(255, 255, 255, 0))
            edge.setColorAt(0.32, QColor(255, 255, 255, 20 if self._active else 10))
            edge.setColorAt(0.72, QColor(214, 232, 238, 16 if self._active else 7))
            edge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(edge), 0.56))
            painter.drawLine(QPointF(rect.left() + 10, rect.top() + 0.7), QPointF(rect.right() - 10, rect.top() + 0.7))
            lower = QLinearGradient(QPointF(rect.left() + 10.0, rect.bottom()), QPointF(rect.right() - 10.0, rect.bottom()))
            lower.setColorAt(0.0, QColor(255, 255, 255, 0))
            lower.setColorAt(0.38, QColor(255, 255, 255, 7 if self._active else 4))
            lower.setColorAt(0.76, QColor(214, 232, 238, 9 if self._active else 3))
            lower.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lower), 0.48))
            painter.drawLine(QPointF(rect.left() + 10, rect.bottom() - 0.7), QPointF(rect.right() - 10, rect.bottom() - 0.7))
        else:
            top_line = QLinearGradient(QPointF(rect.left() + 8, rect.top()), QPointF(rect.right() - 8, rect.top()))
            top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            top_line.setColorAt(0.32, QColor(255, 255, 255, 2))
            top_line.setColorAt(0.84, QColor(255, 255, 255, 4))
            top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(top_line), 0.48))
            painter.drawLine(QPointF(rect.left() + 8, rect.top() + 0.6), QPointF(rect.right() - 8, rect.top() + 0.6))
            painter.drawLine(QPointF(rect.left() + 8, rect.bottom() - 0.6), QPointF(rect.right() - 8, rect.bottom() - 0.6))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        detail_field = QRectF(
            rect.left() + 74.0,
            rect.top() + 11.0,
            max(40.0, rect.width() - 142.0),
            rect.height() - 47.0,
        )
        if engaged:
            paint_twinkling_star_specks(
                painter,
                detail_field,
                phase + self._index * 0.09,
                density=6 if self._active else 4,
                tone=QColor(tone),
                signal_alpha=8 if self._active else 5,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 69.0, rect.top() + 50.0, 23.0, 19.0),
                phase + self._index * 0.12,
                tone=QColor(tone),
                alpha=8 if self._active else 5,
            )

        _paint_lesson_waypoint_lane(
            painter,
            rect,
            self._phase,
            active=self._active or self._hover,
            concept_count=len(getattr(self.spec, "concept_refs", []) or []),
            evidence_count=len(getattr(self.spec, "user_code_refs", []) or []),
        )

        path_x = rect.left() + 31.0
        path = QLinearGradient(
            QPointF(path_x, rect.top() + 3),
            QPointF(path_x, rect.bottom() - 3),
        )
        path.setColorAt(0.0, QColor(255, 255, 255, 0))
        path.setColorAt(0.45, QColor(255, 255, 255, 18 if self._active else 7 if self._hover else 3))
        path.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(path), 0.58))
        painter.drawLine(QPointF(path_x, rect.top() + 3), QPointF(path_x, rect.bottom() - 3))
        for node_y in (rect.top() + 10, rect.bottom() - 10):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 36 if self._active else 16 if self._hover else 6))
            painter.drawRect(QRectF(path_x - 0.9, node_y - 0.9, 1.8, 1.8))

        spine_x = rect.left() + 14
        painter.setPen(QPen(QColor(255, 255, 255, 6 if self._active else 2), 0.46))
        painter.drawLine(QPointF(spine_x, rect.top() + 16), QPointF(spine_x, rect.bottom() - 16))
        rail_left = rect.left() + 56
        rail_right = rect.right() - 24
        rail_y = rect.bottom() - 8
        painter.setBrush(Qt.BrushStyle.NoBrush)
        rail = QLinearGradient(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        rail.setColorAt(0.0, QColor(255, 255, 255, 0))
        rail.setColorAt(0.22, QColor(255, 255, 255, 8 if self._active else 3))
        rail.setColorAt(0.78, QColor(174, 231, 255, 9 if self._active else 2))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.50))
        painter.drawLine(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        if self._active or self._hover:
            sweep_x = rail_left + max(1.0, rail_right - rail_left) * self._phase
            sweep = QLinearGradient(QPointF(max(rail_left, sweep_x - 32.0), rail_y), QPointF(sweep_x + 10.0, rail_y))
            sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep.setColorAt(0.72, QColor(214, 232, 238, 38 if self._active else 22))
            sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(sweep), 0.68))
            painter.drawLine(QPointF(max(rail_left, sweep_x - 32.0), rail_y), QPointF(sweep_x + 10.0, rail_y))
            _paint_signal_pixel(painter, QPointF(sweep_x, rail_y), 1.45, QColor(214, 232, 238, 78 if self._active else 46))
        refs = min(4, len(getattr(self.spec, "user_code_refs", []) or []))
        concepts = min(4, len(getattr(self.spec, "concept_refs", []) or []))
        total_marks = max(2, concepts + refs)
        if engaged:
            for i in range(total_marks):
                x = rail_left + (rail_right - rail_left) * i / max(1, total_marks - 1)
                active_mark = i < concepts
                mark_color = QColor(255, 255, 255) if active_mark else QColor(theme.FG_DIM)
                painter.setPen(QPen(_color(mark_color, 62 if self._active else 30), 0.58))
                painter.setBrush(_color(mark_color, 34 if self._active else 13))
                size = 3.3 if active_mark else 2.3
                painter.drawRect(QRectF(x - size / 2, rail_y - size / 2, size, size))

        painter.end()

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hover = True
        self._node.set_hover(True)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hover = False
        self._node.set_hover(False)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.spec.id)
            ev.accept()
            return
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.spec.id)
            ev.accept()
            return
        super().keyPressEvent(ev)


class _LessonPartHeader(QFrame):
    """Source-line section chip between lesson-path groups."""

    def __init__(self, part: int, title: str, parent=None):
        super().__init__(parent)
        self._part = int(part)
        self._title = title
        self.setFixedHeight(28)
        self.setAccessibleName(f"课程路径分段: PATH {self._part:02d}")
        self.setAccessibleDescription(title)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)

        _paint_source_route_surface(painter, rect, fill_alpha=2, edge_alpha=7)
        rail = QLinearGradient(
            QPointF(rect.left() + 8, rect.center().y()),
            QPointF(rect.right() - 8, rect.center().y()),
        )
        rail.setColorAt(0.0, QColor(255, 255, 255, 24))
        rail.setColorAt(0.42, QColor(255, 255, 255, 8))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.62))
        painter.drawLine(
            QPointF(rect.left() + 8, rect.center().y()),
            QPointF(rect.right() - 8, rect.center().y()),
        )

        code = f"PATH {self._part:02d}"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 8, rect.top() + 6),
            code,
            scale=1,
            color=QColor(247, 249, 251, 126),
        )
        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 72, rect.top() + 2, rect.width() - 92, rect.height() - 2),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            _elide_middle(self._title, 20),
        )
        for index in range(3):
            x = rect.right() - 26 + index * 7
            active = index == 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 64 if active else 28))
            size = 2.6 if active else 1.9
            painter.drawRect(QRectF(x - size / 2, rect.center().y() - size / 2, size, size))
        painter.end()


class _LessonListItem(QListWidgetItem):
    def __init__(self, spec: LessonSpec, index: int):
        super().__init__()
        self.spec = spec
        self.setText("")
        self.setToolTip(f"{index + 1}. {spec.title}")
        self.setSizeHint(QSize(0, 142))


class _SidebarSignalStrip(QFrame):
    """Subtle signal strip for non-list curriculum states."""

    def __init__(self, *, tone: str = "neutral", active: bool = False, parent=None):
        super().__init__(parent)
        self._tone = tone
        self._active = active
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(54)
        self._timer.timeout.connect(self._advance)
        self.setFixedHeight(34)
        self.setAccessibleName("课程状态信号源线")
        self.setStyleSheet("background: transparent;")

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._active and not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.035) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def uses_shared_micro_scene_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        _paint_source_route_surface(
            painter,
            rect,
            active=self._active,
            fill_alpha=3,
            edge_alpha=10 if self._active else 7,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_micro_scene_accents(
            painter,
            rect.adjusted(8.0, 2.0, -8.0, -2.0),
            phase + 0.31,
            tone="#D6E8EE" if self._active else "#B7BFC8",
            density=8 if self._active else 6,
            signal_alpha=7 if self._active else 4,
            wire_volume=rect.width() > 150,
            scan=self._active,
        )

        y = rect.center().y()
        xs = [
            rect.left() + rect.width() * 0.16,
            rect.left() + rect.width() * 0.50,
            rect.left() + rect.width() * 0.84,
        ]
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1))
        painter.drawLine(QPointF(xs[0], y), QPointF(xs[-1], y))
        for i, x in enumerate(xs):
            alpha = 96 if i == 1 else 64
            node = QColor(255, 255, 255, alpha)
            painter.setPen(QPen(node, 1.2))
            painter.setBrush(QColor(255, 255, 255, 12))
            size = 8.2 if i == 1 else 6.4
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))

        pulse_x = xs[0] + (xs[-1] - xs[0]) * self._phase
        pulse = QColor(255, 255, 255, 88 if self._active else 42)
        painter.setPen(QPen(pulse, 1.8 if self._active else 1.0))
        painter.drawLine(QPointF(max(xs[0], pulse_x - rect.width() * 0.12), y), QPointF(pulse_x, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pulse)
        painter.drawRect(QRectF(pulse_x - 1.5, y - 1.5, 3.0, 3.0))
        painter.end()


class _DeepSeekLiveQueueRail(QFrame):
    """Live DeepSeek generation queue sourced from backend progress events."""

    _WAITING_ROWS = (
        {"code": "01", "label": "扫描证据", "state": "active"},
        {"code": "02", "label": "连接模型", "state": "pending"},
        {"code": "03", "label": "接收内容", "state": "pending"},
        {"code": "04", "label": "解析缓存", "state": "pending"},
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[dict[str, str]] = [row.copy() for row in self._WAITING_ROWS]
        self._headline = "等待 DeepSeek 生成事件"
        self._detail = "后台进度会实时同步到这里"
        self._model = "DeepSeek"
        self._chars: int | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(138)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(252, 108)
        self.setMaximumHeight(118)
        self.setAccessibleName("DeepSeek 实时生成队列")
        self.setAccessibleDescription("等待后台生成事件")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(292, 112)

    def uses_live_deepseek_queue(self) -> bool:
        return True

    def uses_backend_progress_binding(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.0058) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def set_waiting(self, title: str, body: str, status: str = "DeepSeek") -> None:
        self._entries = [row.copy() for row in self._WAITING_ROWS]
        self._headline = (title or "等待 DeepSeek 生成事件").strip()
        self._detail = (body or "后台进度会实时同步到这里").strip()
        self._model = (status or "DeepSeek").strip()
        self._chars = None
        self._sync_accessibility()
        self.update()

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        rows: list[dict[str, str]] = []
        raw_rows = event.get("queue") or []
        if isinstance(raw_rows, list):
            for raw in raw_rows[:5]:
                if not isinstance(raw, dict):
                    continue
                code = str(raw.get("code") or f"{len(rows) + 1:02d}").strip()
                label = str(raw.get("label") or "生成").strip()
                state = str(raw.get("state") or "pending").strip()
                rows.append({"code": code, "label": label, "state": state})
        if not rows:
            rows.append({"code": "01", "label": str(event.get("title") or "生成"), "state": "active"})
        self._entries = rows
        self._headline = str(
            event.get("title") or event.get("stage_label") or "DeepSeek 正在生成"
        ).strip()
        self._detail = str(event.get("message") or "").strip()
        self._model = str(event.get("model") or "DeepSeek").strip()
        try:
            self._chars = int(event["chars"]) if "chars" in event else None
        except (TypeError, ValueError):
            self._chars = None
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        row_text = " / ".join(
            f"{row.get('code', '')} {row.get('label', '')} {row.get('state', '')}".strip()
            for row in self._entries
        )
        chars = f"; {self._chars} 字符" if self._chars is not None else ""
        self.setAccessibleDescription(
            f"{self._model}; {self._headline}; {self._detail}{chars}; {row_text}"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_route_surface(painter, rect, active=True, fill_alpha=3, edge_alpha=7)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(8.0, 6.0, -8.0, -28.0),
            phase + 0.17,
            density=2,
            tone=QColor(214, 232, 238),
            signal_alpha=2,
        )
        if rect.width() > 220:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 38.0, rect.top() + 8.0, 22.0, 18.0),
                phase + 0.41,
                tone=QColor(214, 232, 238),
                alpha=2,
            )

        painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
        painter.setPen(QPen(QColor(246, 248, 250, 70)))
        painter.drawText(QRectF(rect.left() + 10, rect.top() + 8, rect.width() - 20, 13), "LIVE / DEEPSEEK")
        if self._chars is not None:
            painter.setPen(QPen(QColor(246, 248, 250, 42)))
            painter.drawText(
                QRectF(rect.left() + 10, rect.top() + 8, rect.width() - 20, 13),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{self._chars} CHARS",
            )

        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(QPen(QColor(229, 233, 236, 206)))
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 23, rect.width() - 20, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _elide_middle(self._headline, 28),
        )

        lane_left = rect.left() + 14.0
        lane_right = rect.right() - 14.0
        lane_y = rect.top() + 68.0
        if lane_right <= lane_left:
            painter.end()
            return

        base_line = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
        base_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        base_line.setColorAt(0.26, QColor(246, 248, 250, 7))
        base_line.setColorAt(0.72, QColor(186, 224, 244, 5))
        base_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(base_line), 0.42))
        painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))

        sweep_x = lane_left + (lane_right - lane_left) * phase
        sweep = QLinearGradient(QPointF(max(lane_left, sweep_x - 36.0), lane_y), QPointF(sweep_x + 12.0, lane_y))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.72, QColor(214, 232, 238, 12))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 0.48))
        painter.drawLine(QPointF(max(lane_left, sweep_x - 36.0), lane_y), QPointF(min(lane_right, sweep_x + 12.0), lane_y))

        painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
        count = max(1, len(self._entries))
        for index, row in enumerate(self._entries):
            x = lane_left + (lane_right - lane_left) * (index / max(1, count - 1))
            state = row.get("state", "pending")
            active = state == "active"
            done = state == "done"
            alpha = 78 if active else 48 if done else 20
            size = 5.6 if active else 4.6 if done else 3.5
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(QRectF(x - size / 2 + 0.8, lane_y - size / 2 + 1.0, size, size))
            painter.setBrush(QColor(246, 248, 250, 20 if active else 10 if done else 4))
            painter.setPen(QPen(QColor(246, 248, 250, alpha), 0.52))
            painter.drawRect(QRectF(x - size / 2, lane_y - size / 2, size, size))
            painter.setPen(QPen(QColor(246, 248, 250, 64 if active else 34), 0.30))
            painter.drawText(
                QRectF(x - 19, lane_y - 20, 38, 12),
                Qt.AlignmentFlag.AlignCenter,
                row.get("code", ""),
            )
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(x - 30, lane_y + 8, 60, 13),
                Qt.AlignmentFlag.AlignCenter,
                _elide_middle(row.get("label", ""), 8),
            )

        painter.end()


class _SidebarStateField(QFrame):
    """Quiet source field for curriculum sidebar when no lesson list is available."""

    def __init__(self, title: str, body: str, *, status: str, tone: str = "neutral", parent=None):
        super().__init__(parent)
        self._tone = tone
        self.setMinimumHeight(230 if tone == "accent" else 178)
        self.setObjectName("SidebarStateField")
        color = theme.FG if tone == "accent" else theme.FG_DIM
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAccessibleName(title)
        self.setStyleSheet(
            "QFrame#SidebarStateField { background: transparent; border: none; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(15, 14, 15, 14)
        root.setSpacing(11)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(_PixelLabel("STATE", scale=1, color=theme.FG_FAINT), 0)
        self._status_label = QLabel(status)
        self._status_label.setStyleSheet(
            f"color: {color}; background: rgba(255,255,255,3); "
            "border: none; border-top: 1px solid rgba(255,255,255,9); "
            "border-bottom: 1px solid rgba(255,255,255,4); "
            f"font-family: {theme.FONT_UI}; "
            "padding: 3px 7px; font-size: 10px; font-weight: 700;"
        )
        top.addWidget(self._status_label, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._signal_strip = _SidebarSignalStrip(tone=tone, active=(tone == "accent"))
        root.addWidget(self._signal_strip)

        self._title_label = QLabel(title)
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "font-size: 13px; font-weight: 700;"
        )
        root.addWidget(self._title_label)

        self._body_label = QLabel(body)
        self._body_label.setWordWrap(True)
        self._body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "font-size: 11px; line-height: 145%;"
        )
        root.addWidget(self._body_label)

        self._live_queue = _DeepSeekLiveQueueRail()
        self._live_queue.setVisible(tone == "accent")
        if tone == "accent":
            self._live_queue.set_waiting(title, body, status)
        root.addWidget(self._live_queue)

    def set_progress(
        self,
        title: str,
        body: str,
        status: str = "DeepSeek",
        event: dict | object | None = None,
    ) -> None:
        clean_title = (title or "").strip()
        clean_body = (body or "").strip()
        if clean_title:
            self.setAccessibleName(clean_title)
            self._title_label.setText(clean_title)
        if clean_body:
            self._body_label.setText(clean_body)
        if status:
            self._status_label.setText(status)
        if event is not None:
            self._live_queue.setVisible(True)
            self._live_queue.apply_generation_progress(event)
        elif self._tone == "accent":
            self._live_queue.set_waiting(clean_title, clean_body, status)

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._tone == "accent"
        risk = self._tone == "risk"

        _paint_source_route_surface(
            painter,
            rect,
            active=active,
            fill_alpha=3 if active else 2 if risk else 1,
            edge_alpha=6 if active else 5 if risk else 3,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 11 if active else 8 if risk else 4))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 22, 0.58, rect.height() - 44))

        if active:
            console_line = QLinearGradient(
                QPointF(rect.left() + 14.0, rect.bottom() - 18.0),
                QPointF(rect.right() - 14.0, rect.bottom() - 18.0),
            )
            console_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            console_line.setColorAt(0.42, QColor(246, 248, 250, 5))
            console_line.setColorAt(0.72, QColor(214, 232, 238, 4))
            console_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(console_line), 0.30))
            painter.drawLine(
                QPointF(rect.left() + 14.0, rect.bottom() - 18.0),
                QPointF(rect.right() - 14.0, rect.bottom() - 18.0),
            )
        painter.end()


class _LessonRepairSignal(QFrame):
    """Contained source-line repair signal for a single failed lesson node."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(46)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(246, 166)
        self.setMaximumWidth(292)
        self.setAccessibleName("课程节点恢复源线")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(266, 172)

    def uses_source_ports(self) -> bool:
        return True

    def uses_shared_micro_scene_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.022) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic phase for UI audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _draw_node(
        self,
        painter: QPainter,
        point: QPointF,
        radius: float,
        tone: str,
        *,
        active: bool = False,
    ) -> None:
        _paint_source_port(painter, point, radius * 1.55, tone, active=active)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_route_surface(painter, rect, fill_alpha=4, edge_alpha=12)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_micro_scene_accents(
            painter,
            rect.adjusted(12.0, 10.0, -12.0, -16.0),
            phase + 0.19,
            tone="#D6E8EE",
            density=18,
            signal_alpha=10,
            wire_volume=True,
            scan=True,
        )

        floor = QRectF(rect.left() + 16, rect.bottom() - 50, rect.width() - 32, 36)
        vanishing = QPointF(rect.center().x(), floor.top() - 18)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for i, alpha in enumerate((46, 32, 20)):
            y = floor.top() + (i + 1) * 8
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawLine(QPointF(floor.left() + i * 8, y), QPointF(floor.right() - i * 8, y))
        for x in (floor.left(), floor.left() + floor.width() * 0.32, floor.center().x(),
                  floor.left() + floor.width() * 0.68, floor.right()):
            painter.setPen(QPen(QColor(255, 255, 255, 24), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        left = QPointF(rect.left() + rect.width() * 0.20, rect.top() + rect.height() * 0.56)
        mid = QPointF(rect.center().x(), rect.top() + rect.height() * 0.38)
        right = QPointF(rect.right() - rect.width() * 0.20, rect.top() + rect.height() * 0.56)
        route_points = (left, QPointF(mid.x(), left.y()), mid, QPointF(right.x(), mid.y()), right)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 60), 3.0))
        for start, end in zip(route_points, route_points[1:]):
            painter.drawLine(start, end)
        route_grad = QLinearGradient(left, right)
        route_grad.setColorAt(0.0, QColor(255, 255, 255, 34))
        route_grad.setColorAt(0.50, QColor(255, 255, 255, 96))
        route_grad.setColorAt(1.0, QColor(255, 255, 255, 32))
        painter.setPen(QPen(QBrush(route_grad), 1.0))
        for start, end in zip(route_points, route_points[1:]):
            painter.drawLine(start, end)

        for point in route_points[1:-1]:
            _paint_signal_pixel(painter, point, 2.4, QColor(255, 255, 255, 62))

        pulse_t = self._phase
        if pulse_t < 0.34:
            ratio = pulse_t / 0.34
            pulse = QPointF(left.x() + (mid.x() - left.x()) * ratio, left.y())
        elif pulse_t < 0.67:
            ratio = (pulse_t - 0.34) / 0.33
            pulse = QPointF(mid.x(), left.y() + (mid.y() - left.y()) * ratio)
        else:
            ratio = (pulse_t - 0.67) / 0.33
            pulse = QPointF(mid.x() + (right.x() - mid.x()) * ratio, mid.y() + (right.y() - mid.y()) * ratio)
        painter.setPen(QPen(QColor(255, 255, 255, 92), 1.4))
        painter.drawLine(QPointF(max(left.x(), pulse.x() - rect.width() * 0.12), pulse.y()), pulse)
        _paint_signal_pixel(painter, pulse, 4.2, QColor(255, 255, 255, 122))

        core_frame = QRectF(mid.x() - 38.0, mid.y() - 22.0, 76.0, 44.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 0.92))
        painter.drawRect(core_frame)
        _paint_corner_brackets(painter, core_frame, color=theme.FG, alpha=88, span=11, inset=5)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.82))
        painter.drawRect(core_frame.adjusted(8, 6, -8, -6))
        painter.setPen(QPen(QColor(255, 255, 255, 92), 1.3))
        painter.drawLine(QPointF(mid.x() - 9, mid.y() + 11), QPointF(mid.x() + 9, mid.y() - 11))

        self._draw_node(painter, left, 7.4, theme.DEBT_MUTED)
        self._draw_node(painter, mid, 12.4, theme.DEBT_PRIMARY, active=True)
        self._draw_node(painter, right, 8.0, theme.DEBT_RISK)

        label_font = QFont()
        label_font.setPointSize(7)
        label_font.setBold(True)
        painter.setFont(label_font)
        for label, point, color in (
            ("证据", left, theme.FG_FAINT),
            ("课程节点", mid, theme.FG),
            ("重试", right, theme.FG_DIM),
        ):
            painter.setPen(QPen(QColor(color)))
            painter.drawText(
                QRectF(point.x() - 34, point.y() + 16, 68, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _LessonRetryCommandButton(QPushButton):
    """Cold black retry command for a failed curriculum node."""

    def __init__(self, text: str = "重新生成当前课", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(158, 44)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_route_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=11 if enabled else 4,
            edge_alpha=22 if enabled else 10,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(painter, node, 13.6, theme.FG, active=engaged)
        self._paint_retry_glyph(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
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

    def _paint_retry_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 4.2, center.y() - 2.8), QPointF(center.x() + 3.8, center.y() - 2.8))
        painter.drawLine(QPointF(center.x() - 4.2, center.y() - 2.8), QPointF(center.x() - 4.2, center.y() + 2.8))
        painter.drawLine(QPointF(center.x() - 4.2, center.y() + 2.8), QPointF(center.x() + 2.2, center.y() + 2.8))
        painter.drawLine(QPointF(center.x() + 3.8, center.y() - 2.8), QPointF(center.x() + 1.8, center.y() - 4.8))
        painter.drawLine(QPointF(center.x() + 3.8, center.y() - 2.8), QPointF(center.x() + 1.8, center.y() - 0.8))
        painter.restore()


class _CurriculumRegenerateCommandButton(QPushButton):
    """Cold black command for regenerating the full lesson path."""

    def __init__(self, text: str = "重新生成课程", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(146, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_route_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=10 if enabled else 4,
            edge_alpha=21 if enabled else 10,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(painter, node, 13.2, theme.FG, active=engaged)
        self._paint_path_glyph(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 34,
            rect.top() + 8,
            max(34, rect.width() - 42),
            rect.height() - 13,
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

    def _paint_path_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() + 3.6, center.y() - 3.1),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() - 3.1),
            QPointF(center.x() + 3.6, center.y() + 2.7),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() + 2.7),
            QPointF(center.x() - 2.2, center.y() + 2.7),
        )
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() - 2.2, center.y() - 5.0),
        )
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() - 2.2, center.y() - 1.1),
        )
        painter.restore()


class _LessonRepairRoute(QFrame):
    """Source-line recovery route for lesson generation failures."""

    retry_requested = Signal()

    def __init__(self, lesson_title: str, reason: str, parent=None):
        super().__init__(parent)
        self.setObjectName("LessonRepairRoute")
        self.setAccessibleName("课程节点恢复源线")
        self.setMaximumWidth(780)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#LessonRepairRoute { "
            "background: transparent; border: none; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(16)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        top.addWidget(_PixelLabel("RECOVERY NODE", scale=1, color=theme.FG_FAINT), 0)
        self._status_node = QLabel("课程节点中断")
        self._status_node.setAccessibleName("课程节点恢复状态源节点")
        self._status_node.setStyleSheet(
            f"color: {theme.FG}; background: rgba(255,255,255,12); "
            "border: none; border-top: 1px solid rgba(255,255,255,30); "
            "border-bottom: 1px solid rgba(255,255,255,14); "
            "padding: 4px 8px; font-size: 10px; font-weight: 700;"
        )
        top.addWidget(self._status_node, 0)
        continuity = QLabel("左侧复盘路径已保留")
        continuity.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; font-size: 11px;"
        )
        top.addWidget(continuity, 0)
        top.addStretch(1)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(20)
        self._signal = _LessonRepairSignal()
        body.addWidget(self._signal, 0, Qt.AlignmentFlag.AlignTop)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 2, 0, 0)
        copy.setSpacing(10)

        self._title_label = QLabel("这一课生成中断")
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "font-size: 20px; font-weight: 760;"
        )
        copy.addWidget(self._title_label)

        self._lesson_label = QLabel(_elide_middle(lesson_title, 72))
        self._lesson_label.setWordWrap(True)
        self._lesson_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "font-size: 12px; font-weight: 650;"
        )
        copy.addWidget(self._lesson_label)

        self._reason_label = QLabel(f"原因: {reason}")
        self._reason_label.setTextFormat(Qt.TextFormat.PlainText)
        self._reason_label.setWordWrap(True)
        self._reason_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: rgba(0,0,0,76); "
            "border-top: 1px solid rgba(255,255,255,12); "
            "border-bottom: 1px solid rgba(174,231,255,8); "
            f"font-family: {theme.FONT_MONO}; padding: 9px 10px; font-size: 12px;"
        )
        copy.addWidget(self._reason_label)

        guidance = QLabel("这不是学习失败。通常是模型格式漂移或上下文过长，重新生成当前节点即可继续。")
        guidance.setWordWrap(True)
        guidance.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; "
            "font-size: 12px;"
        )
        copy.addWidget(guidance)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(10)
        self._retry_btn = _LessonRetryCommandButton("重新生成当前课")
        self._retry_btn.setAccessibleName("重新生成当前课")
        self._retry_btn.setToolTip("只重新生成当前课程节点，保留左侧课程路径")
        self._retry_btn.clicked.connect(self.retry_requested.emit)
        actions.addWidget(self._retry_btn, 0)
        hint = QLabel("保持当前位置")
        hint.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; font-size: 11px;"
        )
        actions.addWidget(hint, 0)
        actions.addStretch(1)
        copy.addLayout(actions)
        copy.addStretch(1)

        body.addLayout(copy, 1)
        root.addLayout(body)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_route_surface(painter, rect, fill_alpha=4, edge_alpha=13)
        painter.end()


class CurriculumView(QWidget):
    """Stack 第 3 页. 没课表显示生成中, 有课表显示 sidebar + lesson page."""

    code_ref_clicked = Signal(str, int)
    exercise_submitted = Signal(str, str)  # lesson_id, answer
    lesson_completed = Signal(str)
    ask_chat = Signal(str)
    regenerate_requested = Signal()
    # Step 2m: 段落 inline review — 传 (lesson_title, lesson_content_md, paragraph_text, question, widget)
    inline_review_submitted = Signal(str, str, str, str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._curriculum: Curriculum | None = None
        self._lesson_rows: dict[str, _LessonRouteRow] = {}
        self._lesson_cards = self._lesson_rows  # Backward-compatible route alias for older controller code.
        self._active_lesson_id: str | None = None
        self._lesson_error_route: _LessonRepairRoute | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(132)
        self._timer.timeout.connect(self._advance_background)
        self.setStyleSheet("background: transparent;")
        self._build()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_background(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self._phase = (self._phase + 0.0045) % 1.0
        self._progress.set_visual_phase(self._phase)
        for row in self._lesson_rows.values():
            row.set_visual_phase(self._phase)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        content = rect.adjusted(22, 16, -22, -20)
        self._paint_curriculum_black_field(painter, content)
        self._paint_curriculum_route_plane(painter, content)
        self._paint_curriculum_motion_accents(painter, content)

        spacing = 84
        phase_px = int(self._phase * spacing)
        for x in range(int(content.left()) - spacing + phase_px, int(content.right()) + spacing, spacing):
            for y in range(int(content.top()) + 4, int(content.bottom()), spacing):
                shimmer = (1 + math.sin(self._phase * math.tau + x * 0.017 + y * 0.023)) / 2
                if shimmer < 0.58 or (x * 5 + y * 7) % 7:
                    continue
                alpha = 1 + int(shimmer * 2)
                if (x * 5 + y * 7) % 17 == 0:
                    alpha += 1
                painter.setPen(QPen(QColor(255, 255, 255, min(alpha, 4)), 1))
                painter.drawPoint(QPointF(x, y))

        path = QPainterPath()
        y = content.top() + content.height() * 0.43
        path.moveTo(content.left() + 42, y)
        path.cubicTo(
            content.left() + content.width() * 0.28,
            y - 72 + math.sin(self._phase * math.tau) * 12,
            content.left() + content.width() * 0.62,
            y + 68,
            content.right() - 42,
            y - 18,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.46))
        painter.drawPath(path)
        painter.end()

    def uses_curriculum_route_plane(self) -> bool:
        return True

    def uses_curriculum_black_field(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_low_power_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_curriculum_command_rows(self) -> bool:
        return True

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def _paint_curriculum_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(14, 15, 14, 232))
        base.setColorAt(0.38, QColor(8, 9, 9, 246))
        base.setColorAt(1.0, QColor(3, 4, 5, 255))
        painter.fillRect(content, QBrush(base))

        sweep = QLinearGradient(
            QPointF(content.left() + content.width() * 0.10, content.top() + content.height() * 0.06),
            QPointF(content.left() + content.width() * 0.82, content.top() + content.height() * 0.24),
        )
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.38, QColor(246, 248, 250, 4))
        sweep.setColorAt(0.58, QColor(214, 232, 238, 2))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(sweep))
        painter.drawRect(
            QRectF(
                content.left() + content.width() * 0.08,
                content.top() + content.height() * 0.05,
                content.width() * 0.74,
                content.height() * 0.22,
            )
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            content.adjusted(8.0, 6.0, -8.0, -10.0),
            phase + 0.11,
            tone="#D6E8EE",
            intensity=0.22,
            upper_bias=0.18,
        )

        side = QLinearGradient(
            QPointF(content.right() - content.width() * 0.32, content.top() + content.height() * 0.18),
            QPointF(content.right() - content.width() * 0.08, content.top() + content.height() * 0.50),
        )
        side.setColorAt(0.0, QColor(255, 255, 255, 0))
        side.setColorAt(0.60, QColor(246, 248, 250, 2))
        side.setColorAt(1.0, QColor(255, 255, 255, 0))
        side_path = QPainterPath()
        side_path.moveTo(content.right() - content.width() * 0.32, content.top() + content.height() * 0.12)
        side_path.lineTo(content.right() - content.width() * 0.05, content.top() + content.height() * 0.04)
        side_path.lineTo(content.right() - content.width() * 0.04, content.top() + content.height() * 0.58)
        side_path.lineTo(content.right() - content.width() * 0.22, content.top() + content.height() * 0.46)
        side_path.closeSubpath()
        painter.setBrush(QBrush(side))
        painter.drawPath(side_path)

        fade = QLinearGradient(QPointF(content.center().x(), content.top()), QPointF(content.center().x(), content.bottom()))
        fade.setColorAt(0.0, QColor(0, 0, 0, 0))
        fade.setColorAt(0.46, QColor(0, 0, 0, 48))
        fade.setColorAt(1.0, QColor(0, 0, 0, 176))
        painter.setBrush(QBrush(fade))
        painter.drawRect(content)

        y = content.top() + content.height() * 0.28
        line = QLinearGradient(QPointF(content.left() + 38, y), QPointF(content.right() - 38, y))
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.40, QColor(255, 255, 255, 3))
        line.setColorAt(0.66, QColor(214, 232, 238, 4))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(line), 0.34))
        painter.drawLine(QPointF(content.left() + 38, y), QPointF(content.right() - 38, y))

    def _paint_curriculum_motion_accents(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            content.adjusted(28.0, 22.0, -28.0, -30.0),
            phase + 0.09,
            density=4,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        self._paint_micro_constellation(painter, content, phase)
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.left() + content.width() * 0.71,
                content.top() + content.height() * 0.38,
                44.0,
                38.0,
            ),
            phase + 0.21,
            tone="#D6E8EE",
            alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.left() + content.width() * 0.82 - 34.0,
                content.top() + content.height() * 0.19 - 30.0,
                68.0,
                60.0,
            ),
            phase + 0.18,
            tone="#D6E8EE",
            alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.left() + content.width() * 0.27 - 22.0,
                content.top() + content.height() * 0.73 - 20.0,
                44.0,
                40.0,
            ),
            phase + 0.61,
            tone="#F6F8FA",
            alpha=1,
        )

    def _paint_micro_constellation(self, painter: QPainter, content: QRectF, phase: float) -> None:
        marks = (
            (0.10, 0.14, 0.13),
            (0.18, 0.30, 0.57),
            (0.31, 0.11, 0.39),
            (0.44, 0.23, 0.76),
            (0.62, 0.10, 0.28),
            (0.74, 0.34, 0.92),
            (0.88, 0.13, 0.47),
            (0.16, 0.68, 0.83),
            (0.37, 0.83, 0.22),
            (0.55, 0.70, 0.67),
            (0.70, 0.82, 0.04),
            (0.91, 0.63, 0.51),
        )
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for index, (rx, ry, seed) in enumerate(marks):
            pulse = (1 + math.sin((phase + seed) * math.tau + index * 0.47)) / 2
            if pulse < 0.42:
                continue
            drift_x = math.sin((phase + seed * 0.37) * math.tau) * 1.4
            drift_y = math.cos((phase + seed * 0.53) * math.tau) * 1.0
            point = QPointF(content.left() + content.width() * rx + drift_x, content.top() + content.height() * ry + drift_y)
            alpha = 2 + int(pulse * 8)
            color = QColor(246, 248, 250, alpha)
            if index in {3, 8, 10}:
                color = QColor(214, 232, 238, alpha + 1)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            size = 1.0 + (1.0 if pulse > 0.74 else 0.0)
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
            if pulse > 0.82:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(246, 248, 250, min(alpha + 4, 18)), 0.30))
                painter.drawLine(QPointF(point.x() - 2.6, point.y()), QPointF(point.x() + 2.6, point.y()))
                painter.drawLine(QPointF(point.x(), point.y() - 2.6), QPointF(point.x(), point.y() + 2.6))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _paint_curriculum_route_plane(self, painter: QPainter, content: QRectF) -> None:
        plane = QRectF(
            content.left() + content.width() * 0.22,
            content.top() + content.height() * 0.16,
            content.width() * 0.70,
            content.height() * 0.74,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        field = QLinearGradient(plane.topLeft(), plane.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 2))
        field.setColorAt(0.32, QColor(214, 232, 238, 4))
        field.setColorAt(0.66, QColor(255, 255, 255, 1))
        field.setColorAt(1.0, QColor(0, 0, 0, 42))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(plane)

        top_edge = QLinearGradient(QPointF(plane.left(), plane.top()), QPointF(plane.right(), plane.top()))
        top_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_edge.setColorAt(0.24, QColor(255, 255, 255, 7))
        top_edge.setColorAt(0.62, QColor(214, 232, 238, 13))
        top_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_edge), 0.58))
        painter.drawLine(QPointF(plane.left() + 8, plane.top()), QPointF(plane.right() - 8, plane.top()))

        bottom_edge = QLinearGradient(QPointF(plane.left(), plane.bottom()), QPointF(plane.right(), plane.bottom()))
        bottom_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_edge.setColorAt(0.42, QColor(255, 255, 255, 4))
        bottom_edge.setColorAt(0.72, QColor(214, 232, 238, 7))
        bottom_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_edge), 0.46))
        painter.drawLine(QPointF(plane.left() + 20, plane.bottom()), QPointF(plane.right() - 20, plane.bottom()))

        focus = QPointF(plane.left() + plane.width() * 0.58, plane.top() - plane.height() * 0.30)
        for index, ratio in enumerate((0.0, 0.14, 0.30, 0.48, 0.68, 0.86, 1.0)):
            x = plane.left() + plane.width() * ratio
            trace = QLinearGradient(QPointF(x, plane.bottom()), focus)
            trace.setColorAt(0.0, QColor(255, 255, 255, 6 if index in {0, 6} else 3))
            trace.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(trace), 0.40))
            painter.drawLine(QPointF(x, plane.bottom()), focus)

        for row in range(7):
            t = (row + 1) / 8
            y = plane.top() + plane.height() * t
            route_line = QLinearGradient(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))
            route_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            route_line.setColorAt(0.34, QColor(255, 255, 255, 3))
            route_line.setColorAt(0.70, QColor(174, 231, 255, 2))
            route_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(route_line), 0.40))
            painter.drawLine(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))

        pulse_x = plane.left() + plane.width() * phase
        pulse = QLinearGradient(
            QPointF(pulse_x - 70, plane.top() + 18),
            QPointF(pulse_x + 70, plane.bottom() - 18),
        )
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.50, QColor(245, 248, 250, 9))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.64))
        painter.drawLine(QPointF(pulse_x - 70, plane.top() + 18), QPointF(pulse_x + 70, plane.bottom() - 18))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        drift = int(phase * 89)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(plane.top()) + 12, int(plane.bottom()) - 12, 25):
            for x in range(int(plane.left()) + 12, int(plane.right()) - 12, 37):
                checksum = (x * 13 + y * 17 + drift) % 101
                if checksum in {0, 23, 41}:
                    painter.setBrush(QColor(246, 248, 250, 3 + checksum % 5))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # 顶部条: 项目名 + 进度 + 重新生成
        top_wrap = QFrame()
        top_wrap.setObjectName("CurriculumTopBar")
        top_wrap.setStyleSheet(
            "QFrame#CurriculumTopBar { background: transparent; "
            "border: none; border-bottom: 1px solid rgba(255,255,255,5); }"
        )
        topbar = QHBoxLayout(top_wrap)
        topbar.setContentsMargins(18, 5, 16, 5)
        topbar.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title_box.addWidget(_PixelLabel("LESSON PATH", scale=1, color=theme.FG_FAINT))
        self._title_label = QLabel("课程大纲")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 15px; font-weight: 700; background: transparent;"
        )
        self._title_label.setMaximumWidth(190)
        title_box.addWidget(self._title_label)
        self._project_caption = QLabel("等待项目接入")
        self._project_caption.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;"
        )
        self._project_caption.setMaximumWidth(220)
        title_box.addWidget(self._project_caption)
        topbar.addLayout(title_box, 0)

        self._handoff_rail = _ProjectHandoffRail()
        topbar.addWidget(self._handoff_rail, 1)

        self._progress = _LessonProgressRail()
        self._progress.setAccessibleName("课程阅读进度")
        self._progress.setMaximum(100)
        self._progress.setValue(0)
        self._progress.setFormat("0/0")
        topbar.addWidget(self._progress)

        self._regen_btn = _CurriculumRegenerateCommandButton("重新生成课程")
        self._regen_btn.setAccessibleName("重新生成课程")
        self._regen_btn.clicked.connect(self.regenerate_requested)
        self._regen_btn.setEnabled(False)
        topbar.addWidget(self._regen_btn)

        outer.addWidget(top_wrap)

        # 主体: 左 sidebar + 右 lesson page
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setHandleWidth(1)
        self._splitter.setStyleSheet(
            "QSplitter { background: transparent; }"
            "QSplitter::handle { background: rgba(255,255,255,3); }"
        )

        self._sidebar = QListWidget()
        self._sidebar.setAccessibleName("课程大纲列表")
        self._sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._sidebar.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._sidebar.setStyleSheet(
            "QListWidget { background: rgba(8,9,8,202); border: none; "
            "border-right: 1px solid rgba(255,255,255,3); outline: 0; padding: 24px 20px 26px 20px; }"
            "QListWidget::item { background: transparent; border: none; padding: 0; }"
            "QListWidget::item:hover { background: transparent; }"
            "QListWidget::item:selected { background: transparent; }"
            "QListWidget QScrollBar:vertical { background: transparent; width: 4px; margin: 18px 1px 18px 1px; }"
            "QListWidget QScrollBar::handle:vertical { background: rgba(214,232,238,18); min-height: 30px; }"
            "QListWidget QScrollBar::handle:vertical:hover { background: rgba(245,248,250,34); }"
            "QListWidget QScrollBar::add-line:vertical, QListWidget QScrollBar::sub-line:vertical { height: 0px; }"
            "QListWidget QScrollBar::add-page:vertical, QListWidget QScrollBar::sub-page:vertical { background: transparent; }"
        )
        self._sidebar.setMinimumWidth(392)
        self._sidebar.itemClicked.connect(self._on_sidebar_clicked)
        self._sidebar.itemActivated.connect(self._on_sidebar_clicked)
        self._splitter.addWidget(self._sidebar)

        self._lesson_page = LessonPage()
        self._lesson_page.code_ref_clicked.connect(self.code_ref_clicked)
        self._lesson_page.exercise_submitted.connect(self.exercise_submitted)
        self._lesson_page.lesson_completed.connect(self._on_lesson_completed)
        self._lesson_page.ask_chat.connect(self.ask_chat)
        self._lesson_page.inline_review_submitted.connect(self.inline_review_submitted)
        self._splitter.addWidget(self._lesson_page)

        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 3)
        self._splitter.setSizes([440, 820])
        self._splitter.setChildrenCollapsible(False)
        outer.addWidget(self._splitter, 1)

        # 默认空状态
        self._set_sidebar_state(
            "等待项目接入",
            "导入项目后，这里会生成课程修复路径。",
            status="未接入",
        )
        self._lesson_page.show_loading("还没生成课程, 切到这个视图时 AI 会自动开始备课…")

    # ---------- 状态管理 ----------

    def set_project_context(
        self,
        current_path: Path | str | None,
        previous_path: Path | str | None = None,
    ) -> None:
        current = Path(current_path) if current_path else None
        previous = Path(previous_path) if previous_path else None
        if current is None:
            self._title_label.setText("课程大纲")
            self._project_caption.setText("等待项目接入")
            self._handoff_rail.set_paths(None)
            return

        self._title_label.setText(_path_name(current))
        self._project_caption.setText(_elide_middle(str(current), 54))
        self._project_caption.setToolTip(str(current))
        self._handoff_rail.set_paths(current, previous)

    def show_generating(self, msg: str | None = None) -> None:
        self._set_sidebar_state(
            "AI 正在设计课程路径",
            msg or "正在把项目证据、概念依赖和练习节点排成可学习的顺序。",
            status="生成中",
            tone="accent",
        )
        # 用动画 indicator (skeleton preset, 显示分钟级耗时 + 阶段性提示)
        # 若已经有 skeleton worker 在跑 (用户切走又切回), 拿它的 start_ts 显示真实 elapsed
        start_ts = self._skeleton_worker_start_ts()
        self._lesson_page.show_loading(text=None, preset="skeleton", start_ts=start_ts)
        self._regen_btn.setEnabled(False)

    def show_lesson_loading(self, lesson_id: str) -> None:
        spec = self._find_spec(lesson_id)
        if spec:
            # 若已有 lesson worker 在跑 (prefetch 提前起的, 或用户切回), 拿它的 start_ts
            start_ts = self._lesson_worker_start_ts(lesson_id)
            self._lesson_page.show_loading(
                text=None, preset="lesson_detail", start_ts=start_ts,
            )

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        task = str(event.get("task") or "")
        lesson_id = str(event.get("lesson_id") or "")
        if task == "lesson_detail" and lesson_id:
            row = self._lesson_rows.get(lesson_id)
            if row:
                row.set_progress(
                    str(event.get("title") or event.get("stage_label") or "后台生成中"),
                    str(event.get("message") or ""),
                    str(event.get("model") or "DeepSeek"),
                )
            if lesson_id != self._active_lesson_id:
                return
        if task == "skeleton":
            widget = self._sidebar.itemWidget(self._sidebar.item(0)) if self._sidebar.count() else None
            if isinstance(widget, _SidebarStateField):
                widget.set_progress(
                    str(event.get("title") or "AI 正在设计课程路径"),
                    str(event.get("message") or ""),
                    "DeepSeek",
                    event=event,
                )
        self._lesson_page.apply_generation_progress(event)

    def _skeleton_worker_start_ts(self) -> float | None:
        """拿当前 skeleton worker 的 start_ts; 没在跑就 None (从 0 起)."""
        mw = getattr(self, "_mw", None) or self.parent()
        # CurriculumView 没存 mw 引用 — 沿 parent 链找 main_window 上的 _curriculum_worker
        w = self._find_attr_on_mw("_curriculum_worker")
        if w is None:
            return None
        try:
            if w.isRunning():
                return getattr(w, "start_ts", None)
        except RuntimeError:
            # 底层 QThread 已删
            return None
        return None

    def _lesson_worker_start_ts(self, lesson_id: str) -> float | None:
        """拿 lesson_id 对应 worker 的 start_ts; 没在跑就 None."""
        workers = self._find_attr_on_mw("_lesson_workers")
        if not workers:
            return None
        w = workers.get(lesson_id)
        if w is None:
            return None
        try:
            if w.isRunning():
                return getattr(w, "start_ts", None)
        except RuntimeError:
            return None
        return None

    def _find_attr_on_mw(self, attr: str):
        """沿 parent 链向上找 MainWindow 上的属性 (CurriculumView 没存 mw 引用)."""
        node = self.parent()
        while node is not None:
            if hasattr(node, attr):
                return getattr(node, attr)
            node = node.parent() if hasattr(node, "parent") else None
        return None

    def show_no_project(self) -> None:
        self.set_project_context(None)
        self._set_sidebar_state(
            "还没有可上课的项目",
            "先从「我的 agent」选择项目，或直接拖入项目文件夹。",
            status="等待项目",
            tone="neutral",
        )
        self._lesson_page.show_loading("先从底部 Debrief Route 的「我的 agent」选个项目, 再回来上课")
        self._regen_btn.setEnabled(False)

    def show_error(self, msg: str) -> None:
        """整体出错 (例如骨架都生不出来) — 才动 sidebar."""
        self._set_sidebar_state(
            "课程路径生成中断",
            "右侧会显示具体原因。检查配置或稍后重试即可继续。",
            status="需处理",
            tone="risk",
        )
        self._lesson_page.show_error(msg)
        self._regen_btn.setEnabled(True)

    def show_lesson_error(self, lesson_id: str, msg: str) -> None:
        """单 lesson 失败 — 保留 sidebar, 只在主区显示恢复源线。"""
        self._lesson_page._clear()
        v = self._lesson_page._v
        spec = self._find_spec(lesson_id)
        title = spec.title if spec else f"课程节点 {lesson_id}"
        route = _LessonRepairRoute(title, msg)
        route.retry_requested.connect(lambda: self.lesson_open_requested.emit(lesson_id))
        self._lesson_error_route = route
        v.addWidget(route, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(1)

    def set_curriculum(self, curr: Curriculum) -> None:
        self._curriculum = curr
        self.set_project_context(curr.project_path)
        self._refresh_sidebar()
        # 默认打开第一个未完成的 lesson
        first_unfinished = next((s for s in curr.skeleton if s.status != "completed"), curr.skeleton[0] if curr.skeleton else None)
        if first_unfinished:
            self._open_lesson(first_unfinished.id)
        self._regen_btn.setEnabled(True)
        # Step 2h.A: 首次进课程页弹引导蒙层
        self._maybe_show_onboarding()

    def _maybe_show_onboarding(self) -> None:
        from .onboarding_overlay import has_seen, OnboardingOverlay
        if has_seen():
            return
        if not self._curriculum or not self._curriculum.skeleton:
            return
        overlay = OnboardingOverlay(self)
        overlay.set_steps([
            {
                "title": "沿着修复路径上课",
                "desc": (
                    "左侧按你的项目生成课程节点。每一课都显示状态、概念数量和代码证据，"
                    "从第一个待修节点开始即可。"
                ),
                "target_fn": lambda: self._sidebar,
            },
            {
                "title": "在同一页完成理解和验证",
                "desc": (
                    "右侧把课程复盘、项目证据、段落复盘线索和练习放在一条复盘流里。"
                    "遇到不懂的段落，可以直接在原处绑定复盘线索。"
                ),
                "target_fn": lambda: self._lesson_page,
            },
            {
                "title": "需要时重新排课",
                "desc": (
                    "项目变了，或课程顺序不合适，就让 AI 按当前代码和项目记忆重新生成。"
                    "读课时也能回到本页复盘流，带着当前证据继续复盘。"
                ),
                "target_fn": lambda: self._regen_btn,
            },
        ])
        overlay.show()
        overlay.raise_()

    def _refresh_sidebar(self) -> None:
        self._sidebar.clear()
        self._lesson_rows.clear()
        if not self._curriculum:
            return
        total = len(self._curriculum.skeleton)
        done = sum(1 for s in self._curriculum.skeleton if s.status == "completed")
        self._progress.setMaximum(max(total, 1))
        self._progress.setValue(done)
        self._progress.setFormat(f"{done}/{total} 已读")
        self._progress.setAccessibleDescription(f"课程阅读进度: {done} / {total} 已读")
        # Step 2g: 按 Part 分组, 每 Part 前面插一行不可选 header
        part_titles = {
            1: "Python 入门",
            2: "你项目里的 Python",
            3: "进阶概念",
            4: "综合复盘",
        }
        prev_part = None
        for i, spec in enumerate(self._curriculum.skeleton):
            if spec.part != prev_part:
                title_text = part_titles.get(spec.part, f"Part {spec.part}")
                header = QListWidgetItem("")
                header.setSizeHint(QSize(0, 28))
                header.setFlags(Qt.ItemFlag.NoItemFlags)  # 不可选
                self._sidebar.addItem(header)
                self._sidebar.setItemWidget(header, _LessonPartHeader(spec.part, title_text))
                prev_part = spec.part
            item = _LessonListItem(spec, i)
            self._sidebar.addItem(item)
            row = _LessonRouteRow(spec, i)
            row.clicked.connect(self._on_lesson_row_clicked)
            self._sidebar.setItemWidget(item, row)
            self._lesson_rows[spec.id] = row
        if self._active_lesson_id:
            self._set_active_lesson(self._active_lesson_id)

    def _set_sidebar_state(
        self,
        title: str,
        body: str,
        *,
        status: str,
        tone: str = "neutral",
    ) -> None:
        self._sidebar.clear()
        self._lesson_rows.clear()
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSizeHint(QSize(0, 246 if tone == "accent" else 168))
        self._sidebar.addItem(item)
        self._sidebar.setItemWidget(item, _SidebarStateField(title, body, status=status, tone=tone))

    def show_lesson(self, lesson_id: str) -> None:
        """详情已 ready, 真显示."""
        if not self._curriculum:
            return
        spec = self._find_spec(lesson_id)
        detail = self._curriculum.details.get(lesson_id)
        if not spec or not detail:
            return
        # 把当前 lesson 在 sidebar 上选中
        for i in range(self._sidebar.count()):
            item = self._sidebar.item(i)
            if isinstance(item, _LessonListItem) and item.spec.id == lesson_id:
                self._sidebar.setCurrentItem(item)
                self._set_active_lesson(lesson_id)
                break
        self._lesson_page.show_lesson(spec, detail)

    def refresh_lesson(self, lesson_id: str) -> None:
        """Task C: 答错重出新题后, 刷新当前 lesson 页 (重建 widget 列表, 把新题渲染出来).

        只在用户还在该 lesson 页时调; 否则静默返回 (用户下次切回会自然从 detail.exercises 重建).
        """
        if not self._curriculum:
            return
        # 当前不在该 lesson 就不刷 (LessonPage 自己用 _lesson_id 记着当前显示哪节)
        cur_id = getattr(self._lesson_page, "_lesson_id", "")
        if cur_id and cur_id != lesson_id:
            return
        spec = self._find_spec(lesson_id)
        detail = self._curriculum.details.get(lesson_id)
        if not spec or not detail:
            return
        # Risk mitigation: 保存滚动位置, 重建完恢复 (避免用户视觉跳)
        sb = self._lesson_page._scroll.verticalScrollBar()
        saved_scroll = sb.value()
        self._lesson_page.show_lesson(spec, detail)
        # show_lesson 末尾会 setValue(0), 这里恢复
        sb.setValue(saved_scroll)

    def show_retry_capped(self, lesson_id: str, message: str) -> None:
        """Task C: 重试达到上限 (或 LLM 出新题挂了) 时, 在 lesson 页底部插一行提示."""
        if not self._curriculum:
            return
        # 用户已经切走就别加了
        cur_id = getattr(self._lesson_page, "_lesson_id", "")
        if cur_id and cur_id != lesson_id:
            return
        try:
            self._lesson_page.show_retry_capped(message)
        except AttributeError:
            # 老版本 LessonPage 没这方法 — 不影响主流程
            pass

    def apply_grade(self, lesson_key: str, grade: str, feedback: str) -> None:
        """lesson_key 是 lesson_id 或 'lesson_id#idx' (Step 2g 多题)."""
        if not self._curriculum:
            return
        # 解析 key
        if "#" in lesson_key:
            lid, idx_str = lesson_key.split("#", 1)
            try:
                idx = int(idx_str)
            except ValueError:
                idx = 0
        else:
            lid, idx = lesson_key, 0
        detail = self._curriculum.details.get(lid)
        if not detail:
            return
        # 拿到对应 Exercise (优先 exercises 数组, 否则单条 exercise)
        ex_list = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if idx >= len(ex_list):
            return
        ex = ex_list[idx]
        ex.grade = grade
        ex.feedback = feedback
        # 通知 LessonPage 显示在哪个 widget
        self._lesson_page.apply_grade_indexed(
            idx, grade, feedback, ex.expected_output, ex.explanation,
        )

    def mark_completed(self, lesson_id: str) -> None:
        if not self._curriculum:
            return
        spec = self._find_spec(lesson_id)
        if spec:
            spec.status = "completed"
        self._refresh_sidebar()

    def _open_lesson(self, lesson_id: str) -> None:
        """sidebar 点击或外部调用 — 触发外层 listener 决定加载详情."""
        spec = self._find_spec(lesson_id)
        if not spec or not self._curriculum:
            return
        self._set_active_lesson(lesson_id)
        # 如果详情已缓存, 直接显示; 否则触发外层去生成
        if lesson_id in self._curriculum.details:
            self.show_lesson(lesson_id)
        else:
            self.show_lesson_loading(lesson_id)
            self.lesson_open_requested.emit(lesson_id)

    def _set_active_lesson(self, lesson_id: str | None) -> None:
        self._active_lesson_id = lesson_id
        for lid, row in self._lesson_rows.items():
            row.set_active(lid == lesson_id)

    def _on_sidebar_clicked(self, item: QListWidgetItem) -> None:
        if not isinstance(item, _LessonListItem):
            return
        self._open_lesson(item.spec.id)

    def _on_lesson_row_clicked(self, lesson_id: str) -> None:
        for i in range(self._sidebar.count()):
            item = self._sidebar.item(i)
            if isinstance(item, _LessonListItem) and item.spec.id == lesson_id:
                self._sidebar.setCurrentItem(item)
                break
        self._open_lesson(lesson_id)

    def _on_lesson_completed(self, lesson_id: str) -> None:
        """用户点了"下一课" — emit 给 main_window 决定下一步."""
        self._lesson_page.show_archive_transition()
        self.mark_completed(lesson_id)
        self.lesson_completed.emit(lesson_id)
        # 自动跳下一课 (如果有)
        next_spec = self._find_next_lesson(lesson_id)
        if next_spec:
            delay = 120 if theme.reduce_motion_enabled() else 720
            QTimer.singleShot(delay, lambda lesson_id=next_spec.id: self._open_lesson(lesson_id))

    def _find_spec(self, lesson_id: str) -> LessonSpec | None:
        if not self._curriculum:
            return None
        return next((s for s in self._curriculum.skeleton if s.id == lesson_id), None)

    def _find_next_lesson(self, current_id: str) -> LessonSpec | None:
        if not self._curriculum:
            return None
        skel = self._curriculum.skeleton
        for i, s in enumerate(skel):
            if s.id == current_id and i + 1 < len(skel):
                return skel[i + 1]
        return None

    # 外部触发"打开 lesson"用 — 主窗口需要异步生成详情
    lesson_open_requested = Signal(str)

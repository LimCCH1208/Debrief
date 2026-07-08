"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .project_intake_signal import ProjectIntakeSignal
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_source_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_route_port(painter: QPainter, point: QPointF, *, active: bool) -> None:
    width = 14.0 if active else 11.0
    height = 9.0 if active else 7.0
    port = QRectF(point.x() - width / 2, point.y() - height / 2, width, height)
    wash = QLinearGradient(port.topLeft(), port.bottomRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.42, _alpha(_NODE_HOT if active else _NODE_MID, 10 if active else 5))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(wash))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(_NODE_HOT if active else _NODE_MID, 116 if active else 58), 0.62))
    corner = 3.4
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    _paint_source_pixel(painter, point, 2.0 if active else 1.4, _alpha(_NODE_HOT if active else _NODE_MID, 112 if active else 58))


def _wire_point(center: QPointF, x: float, y: float, z: float, scale: float, phase: float) -> tuple[QPointF, float]:
    yaw = phase * math.tau
    pitch = phase * math.tau * 0.38
    yaw_cos = math.cos(yaw)
    yaw_sin = math.sin(yaw)
    pitch_cos = math.cos(pitch)
    pitch_sin = math.sin(pitch)

    x_yaw = x * yaw_cos + z * yaw_sin
    z_yaw = -x * yaw_sin + z * yaw_cos
    y_pitch = y * pitch_cos - z_yaw * pitch_sin
    z_pitch = y * pitch_sin + z_yaw * pitch_cos
    depth = 1.0 / (2.3 - z_pitch * 0.38)
    return QPointF(center.x() + x_yaw * scale * depth, center.y() + y_pitch * scale * depth), z_pitch


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(72)
        self._timer.timeout.connect(self._advance)
        self.setAutoFillBackground(False)
        self.setStyleSheet("DropZone { background: transparent; }")
        self.setAccessibleName("项目接入空状态")
        self.setAccessibleDescription("把项目文件夹拖入窗口后，本地代码和 AI 开发痕迹会进入证据索引、复盘路径和练习固化")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(58, 50, 58, 50)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(16)

        eyebrow = _PixelLabel("LOCAL PROJECT / INTAKE", scale=2, color=_NODE_DIM)

        title = QLabel("把项目拖进 debrief")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-size: 31px; color: {theme.FG}; font-family: {theme.FONT_UI}; "
            "font-weight: 750; background: transparent;"
        )

        hint = QLabel("debrief 会在本地读取代码证据和 AI 开发痕迹，生成知识负债复盘、下一节课和可练习的修复路径。")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMaximumWidth(660)
        hint.setStyleSheet(
            f"font-size: 14px; color: {theme.FG_DIM}; background: transparent; line-height: 150%;"
        )

        self._signal = ProjectIntakeSignal(compact=False, active=True)
        self._signal.setMaximumWidth(820)

        route = QLabel("本地项目  ->  AI 痕迹  ->  复盘路线  ->  练习固化")
        route.setAlignment(Qt.AlignmentFlag.AlignCenter)
        route.setStyleSheet(
            f"font-size: 11px; color: {_NODE_DIM}; font-family: {theme.FONT_MONO}; "
            "font-weight: 650; background: transparent;"
        )

        layout.addStretch(1)
        layout.addWidget(eyebrow, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self._signal)
        layout.addWidget(_PixelLabel("DRAG FOLDER TO START", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(route)
        layout.addStretch(2)

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_coordinates(self) -> bool:
        return True

    def uses_micro_spark_field(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_intake_prism_field(self) -> bool:
        return self._signal.uses_intake_prism_field()

    def uses_source_calibration_gate(self) -> bool:
        return self._signal.uses_source_calibration_gate()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for UI audit screenshots."""
        self._phase = phase % 1.0
        self._signal.set_animation_phase(self._phase)
        self.update()

    def _sync_timer(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.01) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        painter.fillRect(rect, QColor(theme.BG))

        width = rect.width()
        height = rect.height()
        center_y = height * 0.53
        drift = int(self._phase * 28)

        field = QRectF(width * 0.06, height * 0.16, width * 0.88, height * 0.62)
        field_wash = QLinearGradient(field.topLeft(), field.topRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        field_wash.setColorAt(0.34, _alpha(_NODE_MID, 5))
        field_wash.setColorAt(0.66, _alpha(_NODE_HOT, 3))
        field_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(field)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        top_scan = QLinearGradient(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))
        top_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_scan.setColorAt(0.50, _alpha(_NODE_HOT, 18))
        top_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_scan), 0.54))
        painter.drawLine(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))
        bottom_scan = QLinearGradient(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))
        bottom_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_scan.setColorAt(0.50, _alpha(_NODE_DIM, 13))
        bottom_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_scan), 0.48))
        painter.drawLine(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))

        painter.setPen(QPen(_alpha(_NODE_DIM, 9), 0.44))
        for row in range(4):
            y = field.top() + field.height() * (row + 1) / 5
            painter.drawLine(QPointF(field.left() + 22, y), QPointF(field.right() - 22, y))
        for col in range(7):
            x = field.left() + field.width() * (col + 1) / 8
            painter.drawLine(QPointF(x, field.top() + 16), QPointF(x + (col - 3) * 5.0, field.bottom() - 16))

        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(rect.top()) + 18, int(rect.bottom()) - 18, 22):
            for x in range(int(rect.left()) + 18, int(rect.right()) - 18, 26):
                checksum = (x * 3 + y * 5 + drift) % 41
                if checksum in {0, 3}:
                    painter.setBrush(_alpha(_NODE_MID, 10 + checksum * 2))
                    painter.drawRect(x + drift % 6, y, 1, 1)
        paint_twinkling_star_specks(
            painter,
            field.adjusted(18, 12, -18, -12),
            self._phase + 0.31,
            density=24,
            tone=_NODE_HOT,
            signal_alpha=7,
        )
        self._paint_micro_spark_field(painter, field)
        paint_rotating_wire_geometry(
            painter,
            QRectF(field.left() + field.width() * 0.24, field.top() + field.height() * 0.16, 36, 30),
            self._phase + 0.52,
            tone=_NODE_MID,
            alpha=5,
        )
        self._paint_rotating_wire_geometry(
            painter,
            QPointF(field.left() + field.width() * 0.12, field.bottom() - field.height() * 0.12),
            field.height() * 0.055,
            self._phase,
            alpha=40,
        )
        self._paint_rotating_wire_geometry(
            painter,
            QPointF(field.right() - field.width() * 0.08, field.top() + field.height() * 0.22),
            field.height() * 0.047,
            (self._phase + 0.34) % 1.0,
            alpha=34,
        )

        bus_y = center_y + 114
        bus_left = width * 0.18
        bus_right = width * 0.82
        bus = QLinearGradient(QPointF(bus_left, bus_y), QPointF(bus_right, bus_y))
        bus.setColorAt(0.0, QColor(255, 255, 255, 0))
        bus.setColorAt(0.46, _alpha(_NODE_HOT, 34))
        bus.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(bus), 0.74))
        painter.drawLine(QPointF(bus_left, bus_y), QPointF(bus_right, bus_y))
        painter.setPen(QPen(_alpha(_NODE_DIM, 22), 0.50))
        for index in range(4):
            t = index / 3
            x = bus_left + (bus_right - bus_left) * t
            port_y = bus_y + math.sin(self._phase * math.tau + index * 0.7) * 2.0
            _paint_route_port(painter, QPointF(x, port_y), active=index in {0, 2})

        pulse_x = bus_left + (bus_right - bus_left) * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 42, bus_y), QPointF(pulse_x + 42, bus_y))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.50, _alpha(_NODE_HOT, 46))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.66))
        painter.drawLine(QPointF(pulse_x - 42, bus_y), QPointF(pulse_x + 42, bus_y))

        label = "LOCAL SOURCE"
        size = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(width * 0.82 - size.width(), center_y - 156),
            label,
            scale=1,
            color=_alpha(_NODE_DIM, 120),
        )

        painter.end()
        super().paintEvent(event)

    def _paint_micro_spark_field(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        points = (
            (0.18, 0.24, 0.0),
            (0.27, 0.76, 0.3),
            (0.39, 0.19, 0.6),
            (0.52, 0.82, 0.9),
            (0.63, 0.28, 1.2),
            (0.72, 0.65, 1.5),
            (0.84, 0.34, 1.8),
        )
        for x_ratio, y_ratio, offset in points:
            pulse = (1 + math.sin(self._phase * math.tau * 0.82 + offset)) / 2
            if pulse < 0.14:
                continue
            size = 1.0 + pulse * 1.2
            color = _alpha(_NODE_HOT, int(15 + pulse * 38))
            _paint_source_pixel(
                painter,
                QPointF(rect.left() + rect.width() * x_ratio, rect.top() + rect.height() * y_ratio),
                size,
                color,
            )

    def _paint_rotating_wire_geometry(
        self,
        painter: QPainter,
        center: QPointF,
        scale: float,
        phase: float,
        *,
        alpha: int,
    ) -> None:
        vertices = [
            (-1.0, -0.7, -0.8),
            (1.0, -0.7, -0.8),
            (1.0, 0.7, -0.8),
            (-1.0, 0.7, -0.8),
            (-1.0, -0.7, 0.8),
            (1.0, -0.7, 0.8),
            (1.0, 0.7, 0.8),
            (-1.0, 0.7, 0.8),
        ]
        projected = [_wire_point(center, x, y, z, scale, phase) for x, y, z in vertices]
        edges = (
            (0, 1),
            (1, 2),
            (2, 3),
            (3, 0),
            (4, 5),
            (5, 6),
            (6, 7),
            (7, 4),
            (0, 4),
            (1, 5),
            (2, 6),
            (3, 7),
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for start, end in edges:
            point_a, depth_a = projected[start]
            point_b, depth_b = projected[end]
            depth_alpha = int(alpha + (depth_a + depth_b + 2.0) * 6)
            painter.setPen(QPen(_alpha(_NODE_MID, max(12, min(72, depth_alpha))), 0.50))
            painter.drawLine(point_a, point_b)
        painter.setPen(Qt.PenStyle.NoPen)
        for point, depth in projected:
            painter.setBrush(_alpha(_NODE_HOT, max(14, min(70, int(alpha + depth * 12)))))
            painter.drawRect(QRectF(point.x() - 0.9, point.y() - 0.9, 1.8, 1.8))

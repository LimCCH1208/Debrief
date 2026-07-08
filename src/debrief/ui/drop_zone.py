"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .project_intake_signal import ProjectIntakeSignal
from .visual_helpers import paint_black_field_lumen, paint_rotating_wire_geometry, paint_twinkling_star_specks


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
    wash.setColorAt(0.42, _alpha(_NODE_HOT if active else _NODE_MID, 5 if active else 2))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(wash))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(_NODE_HOT if active else _NODE_MID, 72 if active else 32), 0.42))
    corner = 3.4
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    _paint_source_pixel(painter, point, 1.5 if active else 1.0, _alpha(_NODE_HOT if active else _NODE_MID, 64 if active else 30))


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(56)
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

        title = QLabel("把 AI 开发记忆接成复盘路线")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-size: 31px; color: {theme.FG}; font-family: {theme.FONT_UI}; "
            "font-weight: 750; background: transparent;"
        )

        hint = QLabel("拖入本地项目后，debrief 会读取代码证据与 AI 开发痕迹，整理知识负债、下一节课和可练习路径。")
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

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_intake_spatial_field(self) -> bool:
        return self._signal.uses_intake_spatial_field()

    def uses_source_calibration_gate(self) -> bool:
        return self._signal.uses_source_calibration_gate()

    def uses_intake_signal_lumen(self) -> bool:
        return self._signal.uses_black_field_lumen()

    def uses_quiet_project_intake_runway(self) -> bool:
        return self._signal.uses_quiet_project_intake_runway()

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
        self._phase = (self._phase + 0.006) % 1.0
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
        field_wash.setColorAt(0.34, _alpha(_NODE_MID, 2))
        field_wash.setColorAt(0.66, _alpha(_NODE_HOT, 1))
        field_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(field)
        paint_black_field_lumen(
            painter,
            field.adjusted(4.0, 3.0, -4.0, -4.0),
            self._phase + 0.12,
            tone="#D6E8EE",
            intensity=0.22,
            upper_bias=0.22,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        top_scan = QLinearGradient(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))
        top_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_scan.setColorAt(0.50, _alpha(_NODE_HOT, 7))
        top_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_scan), 0.54))
        painter.drawLine(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))
        bottom_scan = QLinearGradient(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))
        bottom_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_scan.setColorAt(0.50, _alpha(_NODE_DIM, 5))
        bottom_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_scan), 0.48))
        painter.drawLine(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))

        painter.setPen(QPen(_alpha(_NODE_DIM, 3), 0.32))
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
                    painter.setBrush(_alpha(_NODE_MID, 4 + checksum))
                    painter.drawRect(x + drift % 6, y, 1, 1)
        paint_twinkling_star_specks(
            painter,
            field.adjusted(18, 12, -18, -12),
            self._phase + 0.31,
            density=10,
            tone=_NODE_HOT,
            signal_alpha=3,
        )
        self._paint_micro_spark_field(painter, field)
        paint_rotating_wire_geometry(
            painter,
            QRectF(field.left() + field.width() * 0.24, field.top() + field.height() * 0.16, 36, 30),
            self._phase + 0.52,
            tone=_NODE_MID,
            alpha=3,
        )
        lower_scale = field.height() * 0.055
        lower_center = QPointF(field.left() + field.width() * 0.12, field.bottom() - field.height() * 0.12)
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                lower_center.x() - lower_scale * 1.46,
                lower_center.y() - lower_scale * 1.02,
                lower_scale * 2.92,
                lower_scale * 2.04,
            ),
            self._phase,
            tone=_NODE_MID,
            alpha=4,
        )
        upper_scale = field.height() * 0.047
        upper_center = QPointF(field.right() - field.width() * 0.08, field.top() + field.height() * 0.22)
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                upper_center.x() - upper_scale * 1.42,
                upper_center.y() - upper_scale * 0.98,
                upper_scale * 2.84,
                upper_scale * 1.96,
            ),
            self._phase + 0.34,
            tone=_NODE_MID,
            alpha=3,
        )

        bus_y = center_y + 114
        bus_left = width * 0.18
        bus_right = width * 0.82
        bus = QLinearGradient(QPointF(bus_left, bus_y), QPointF(bus_right, bus_y))
        bus.setColorAt(0.0, QColor(255, 255, 255, 0))
        bus.setColorAt(0.46, _alpha(_NODE_HOT, 18))
        bus.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(bus), 0.54))
        painter.drawLine(QPointF(bus_left, bus_y), QPointF(bus_right, bus_y))
        painter.setPen(QPen(_alpha(_NODE_DIM, 12), 0.34))
        for index in range(4):
            t = index / 3
            x = bus_left + (bus_right - bus_left) * t
            port_y = bus_y + math.sin(self._phase * math.tau + index * 0.7) * 2.0
            _paint_route_port(painter, QPointF(x, port_y), active=index in {0, 2})

        pulse_x = bus_left + (bus_right - bus_left) * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 42, bus_y), QPointF(pulse_x + 42, bus_y))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.50, _alpha(_NODE_HOT, 22))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.42))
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
            if pulse < 0.24:
                continue
            size = 0.8 + pulse * 0.9
            color = _alpha(_NODE_HOT, int(7 + pulse * 22))
            _paint_source_pixel(
                painter,
                QPointF(rect.left() + rect.width() * x_ratio, rect.top() + rect.height() * y_ratio),
                size,
                color,
            )

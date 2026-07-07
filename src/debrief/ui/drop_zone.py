"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .project_intake_signal import ProjectIntakeSignal


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_BG_DEEP = "#030405"
_BG_LIFT = "#0A0C0F"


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
    painter.drawRoundedRect(port.adjusted(-2.0, -2.0, 2.0, 2.0), 4.0, 4.0)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(_NODE_HOT if active else _NODE_MID, 116 if active else 58), 0.62))
    corner = 3.4
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    _paint_source_pixel(painter, point, 2.0 if active else 1.4, _alpha(_NODE_HOT if active else _NODE_MID, 112 if active else 58))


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

        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor(_BG_DEEP))
        bg.setColorAt(0.46, QColor(_BG_LIFT))
        bg.setColorAt(1.0, QColor("#050607"))
        painter.fillRect(rect, QBrush(bg))

        width = rect.width()
        height = rect.height()
        center_y = height * 0.53
        drift = int(self._phase * 28)

        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(rect.top()) + 18, int(rect.bottom()) - 18, 22):
            for x in range(int(rect.left()) + 18, int(rect.right()) - 18, 26):
                checksum = (x * 3 + y * 5 + drift) % 41
                if checksum in {0, 3, 7}:
                    painter.setBrush(_alpha(_NODE_MID, 16 + checksum * 2))
                    painter.drawRect(x + drift % 6, y, 1, 1)

        rail = QRectF(width * 0.08, center_y - 132, width * 0.84, 264)
        wash = QLinearGradient(rail.topLeft(), rail.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.36, _alpha(_NODE_MID, 10))
        wash.setColorAt(0.64, QColor(255, 255, 255, 7))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRoundedRect(rail, 18, 18)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 1))
        for index in range(5):
            t = index / 4
            x = width * (0.16 + t * 0.68)
            painter.drawLine(QPointF(x, center_y - 146), QPointF(x + width * 0.045, center_y + 152))

        path = [
            QPointF(width * 0.18, center_y + math.sin(self._phase * math.tau) * 5),
            QPointF(width * 0.34, center_y - 64),
            QPointF(width * 0.50, center_y + 8),
            QPointF(width * 0.66, center_y - 54),
            QPointF(width * 0.82, center_y + math.cos(self._phase * math.tau) * 5),
        ]
        painter.setPen(QPen(_alpha(_NODE_DIM, 36), 1))
        for start, end in zip(path, path[1:]):
            painter.drawLine(start, end)
        painter.setPen(Qt.PenStyle.NoPen)
        for index, point in enumerate(path):
            active = index in {0, 2, 4}
            _paint_route_port(painter, point, active=active)

        horizon = QLinearGradient(QPointF(width * 0.19, center_y + 114), QPointF(width * 0.81, center_y + 114))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.5, _alpha(_NODE_HOT, 46))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizon), 1))
        painter.drawLine(QPointF(width * 0.18, center_y + 114), QPointF(width * 0.82, center_y + 114))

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

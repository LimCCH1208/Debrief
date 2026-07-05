"""Project intake signal shared by drag-and-drop entry surfaces."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import QFrame

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class ProjectIntakeSignal(QFrame):
    """Subtle drop-target signal for project intake."""

    def __init__(self, *, compact: bool = True, active: bool = True, parent=None):
        super().__init__(parent)
        self._compact = compact
        self._active = active
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(56)
        self._timer.timeout.connect(self._advance)
        self.setAccessibleName("项目拖入接入信号")
        self.setToolTip("拖入项目文件夹后，debrief 会索引代码证据并生成复盘路径")
        self.setStyleSheet("background: transparent;")
        if compact:
            self.setMinimumHeight(66)
            self.setMaximumHeight(76)
        else:
            self.setMinimumHeight(136)
            self.setMaximumHeight(166)

    def sizeHint(self) -> QSize:
        return QSize(620 if self._compact else 720, 70 if self._compact else 150)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self._sync_timer()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = self._active and self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.015) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.42, _alpha(theme.DEBT_PRIMARY, 17))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 23), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        if self._compact:
            self._paint_compact(painter, rect)
        else:
            self._paint_full(painter, rect)
        painter.end()

    def _paint_compact(self, painter: QPainter, rect: QRectF) -> None:
        copy_w = min(230.0, max(166.0, rect.width() * 0.38))
        copy = QRectF(rect.left() + 13, rect.top() + 10, copy_w, rect.height() - 20)
        self._paint_copy(painter, copy, title_size=9, value_size=12, compact=True)
        signal = QRectF(copy.right() + 12, rect.top() + 10, rect.right() - copy.right() - 25, rect.height() - 20)
        if signal.width() < 200:
            signal = rect.adjusted(13, 35, -13, -9)
        self._paint_path(painter, signal)

    def _paint_full(self, painter: QPainter, rect: QRectF) -> None:
        copy = QRectF(rect.left() + 22, rect.top() + 18, rect.width() * 0.34, rect.height() - 36)
        self._paint_copy(painter, copy, title_size=10, value_size=19, compact=False)
        signal = QRectF(copy.right() + 22, rect.top() + 21, rect.right() - copy.right() - 44, rect.height() - 42)
        self._paint_path(painter, signal)

    def _paint_copy(
        self,
        painter: QPainter,
        rect: QRectF,
        *,
        title_size: int,
        value_size: int,
        compact: bool,
    ) -> None:
        title_font = QFont()
        title_font.setPointSize(title_size)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(
            QRectF(rect.left(), rect.top(), rect.width(), 15),
            Qt.AlignmentFlag.AlignLeft,
            "项目接入",
        )

        value_font = QFont()
        value_font.setPointSize(value_size)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left(), rect.top() + (17 if compact else 25), rect.width(), 26),
            Qt.AlignmentFlag.AlignLeft,
            "拖入项目文件夹",
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        detail = (
            "本机索引 · 知识负债 · 课程复盘"
            if compact
            else "把任意项目目录拖到窗口，debrief 会接入代码证据、知识负债和下一节课。"
        )
        painter.drawText(
            QRectF(
                rect.left(),
                rect.top() + (42 if compact else 58),
                rect.width(),
                rect.height() - 54,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            detail,
        )

    def _paint_path(self, painter: QPainter, rect: QRectF) -> None:
        labels = ["拖入", "索引", "复盘"]
        left = rect.left() + 12
        right = rect.right() - 12
        span = max(1.0, right - left)
        mid_y = rect.center().y() - (4 if self._compact else 0)
        amp = min(17.0, max(8.0, rect.height() * 0.20))
        points = []
        for index in range(len(labels)):
            t = index / (len(labels) - 1)
            x = left + span * t
            y = mid_y + math.sin(index * math.pi * 0.82) * amp
            points.append(QPointF(x, y))

        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.2))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawPath(path)

        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 76), 1.6))
        painter.drawPath(path)

        pulse_t = self._phase
        pulse_x = left + span * pulse_t
        segment = 0 if pulse_t < 0.5 else 1
        start = points[segment]
        end = points[segment + 1]
        local = (pulse_t - segment * 0.5) / 0.5
        pulse_y = start.y() + (end.y() - start.y()) * max(0.0, min(1.0, local))
        painter.setPen(QPen(_alpha(theme.ACCENT, 80), 1.7))
        painter.drawLine(QPointF(max(left, pulse_x - span * 0.11), pulse_y), QPointF(pulse_x, pulse_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 88))
        painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.6, 2.6)

        for index, (label, point) in enumerate(zip(labels, points)):
            tone = (
                theme.STATUS_MASTERED
                if index == 0
                else (theme.DEBT_PRIMARY if index == 1 else theme.DEBT_RISK)
            )
            radius = 7.2 if index == 1 else 6.4
            material = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            material.setColorAt(0.0, QColor(255, 255, 255, 48))
            material.setColorAt(0.48, _alpha(tone, 116))
            material.setColorAt(1.0, QColor(0, 0, 0, 70))
            painter.setBrush(QColor(0, 0, 0, 48))
            painter.drawEllipse(
                QPointF(point.x() + 1.4, point.y() + 2.0),
                radius + 3.0,
                radius + 3.0,
            )
            painter.setBrush(QBrush(material))
            painter.setPen(QPen(_alpha(tone, 132), 1))
            painter.drawEllipse(point, radius, radius)

            label_font = QFont()
            label_font.setPointSize(8 if not self._compact else 7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 16, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

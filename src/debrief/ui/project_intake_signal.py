"""Project intake signal shared by drag-and-drop entry surfaces."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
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
        self.setAccessibleName("项目拖入接入坞")
        self.setAccessibleDescription("项目文件夹接入后会依次进入本地代码、证据索引和复盘路径")
        self.setToolTip("把项目目录拖进来后，debrief 会把本地代码接成证据索引和复盘路径")
        self.setStyleSheet("background: transparent;")
        if compact:
            self.setMinimumHeight(76)
            self.setMaximumHeight(92)
        else:
            self.setMinimumHeight(164)
            self.setMaximumHeight(192)

    def sizeHint(self) -> QSize:
        return QSize(680 if self._compact else 800, 86 if self._compact else 178)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.setAccessibleDescription(
            "项目接入坞运行中: 本地代码 -> 证据索引 -> 复盘路径"
            if self._active
            else "项目接入坞静止: 本地代码 -> 证据索引 -> 复盘路径"
        )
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
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)
        self._paint_shell(painter, rect)

        compact = self._compact or rect.width() < 660
        if compact:
            self._paint_compact(painter, rect)
        else:
            self._paint_full(painter, rect)
        painter.end()

    def _paint_shell(self, painter: QPainter, rect: QRectF) -> None:
        shadow = rect.adjusted(2.0, 5.0, -2.0, 1.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 72))
        painter.drawRoundedRect(shadow, theme.RADIUS_LG + 1, theme.RADIUS_LG + 1)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.setBrush(QColor(8, 9, 11, 232))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 5))
        painter.drawRoundedRect(
            QRectF(rect.left() + rect.width() * 0.18, rect.top() + 1, rect.width() * 0.58, rect.height() - 2),
            theme.RADIUS_LG,
            theme.RADIUS_LG,
        )

        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(rect.left() + 12, rect.top() + 1.2), QPointF(rect.right() - 12, rect.top() + 1.2))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 240, 242, 72))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 9, 2.0, rect.height() - 18), 1, 1)

    def _paint_compact(self, painter: QPainter, rect: QRectF) -> None:
        copy_w = min(236.0, max(176.0, rect.width() * 0.35))
        copy = QRectF(rect.left() + 13, rect.top() + 10, copy_w, rect.height() - 20)
        self._paint_copy(painter, copy, title_size=8, value_size=12, compact=True)
        signal = QRectF(copy.right() + 12, rect.top() + 10, rect.right() - copy.right() - 25, rect.height() - 20)
        if signal.width() < 200:
            signal = rect.adjusted(13, 35, -13, -9)
        self._paint_path(painter, signal)

    def _paint_full(self, painter: QPainter, rect: QRectF) -> None:
        copy = QRectF(rect.left() + 24, rect.top() + 20, rect.width() * 0.34, rect.height() - 40)
        self._paint_copy(painter, copy, title_size=9, value_size=18, compact=False)
        signal = QRectF(copy.right() + 20, rect.top() + 22, rect.right() - copy.right() - 46, rect.height() - 44)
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
        title_font.setFamily("Menlo")
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawText(
            QRectF(rect.left(), rect.top(), rect.width(), 15),
            Qt.AlignmentFlag.AlignLeft,
            "PROJECT INTAKE",
        )

        value_font = QFont()
        value_font.setPointSize(value_size)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left(), rect.top() + (16 if compact else 25), rect.width(), 24 if compact else 26),
            Qt.AlignmentFlag.AlignLeft,
            "拖入项目，生成复盘",
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        detail = (
            "本地代码 -> 证据索引 -> 下一节课"
            if compact
            else "把任意项目目录拖到窗口，debrief 会接入本地代码、证据索引和下一节课。"
        )
        painter.drawText(
            QRectF(
                rect.left(),
                rect.top() + (42 if compact else 58),
                rect.width(),
                16 if compact else rect.height() - 54,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            detail,
        )

        if not compact:
            command_y = rect.bottom() - 20
            painter.setPen(QPen(QColor(255, 255, 255, 72), 1))
            painter.drawLine(QPointF(rect.left(), command_y + 6), QPointF(rect.left() + 28, command_y + 6))
            command_font = QFont()
            command_font.setPointSize(8)
            command_font.setBold(True)
            command_font.setFamily("Menlo")
            painter.setFont(command_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(rect.left() + 36, command_y, rect.width() - 36, 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                "DRAG FOLDER TO START",
            )

    def _paint_path(self, painter: QPainter, rect: QRectF) -> None:
        labels = ["本地", "证据", "课程"]
        left = rect.left() + 18
        right = rect.right() - 18
        span = max(1.0, right - left)
        mid_y = rect.center().y() - (4 if self._compact else 1)
        amp = min(24.0, max(10.0, rect.height() * (0.24 if self._compact else 0.22)))
        phase = self._phase * math.tau

        header_font = QFont()
        header_font.setPointSize(7)
        header_font.setBold(True)
        painter.setFont(header_font)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left(), rect.top() - (1 if self._compact else 3), rect.width(), 11),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "LOCAL CODE -> EVIDENCE -> NEXT LESSON",
        )

        floor = QRectF(left - 8, rect.bottom() - (18 if self._compact else 24), span + 16, 11 if self._compact else 16)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 6))
        painter.drawRoundedRect(floor, 5, 5)
        for idx in range(4):
            t = (idx + 1) / 5
            x = left + span * t
            painter.setPen(QPen(QColor(255, 255, 255, 12), 0.7))
            painter.drawLine(QPointF(x, floor.top() + 1), QPointF(x + (t - 0.5) * 18, floor.bottom() - 1))

        upper = QPainterPath()
        lower = QPainterPath()
        center_path: list[QPointF] = []
        rungs: list[tuple[QPointF, QPointF, float, int]] = []
        samples = 64
        for sample in range(samples + 1):
            t = sample / samples
            x = left + span * t
            taper = math.sin(math.pi * t)
            wave = math.sin(t * math.tau * 1.45 + phase)
            depth = 0.62 + 0.38 * taper
            y_a = mid_y + wave * amp * depth
            y_b = mid_y - wave * amp * depth
            point_a = QPointF(x, y_a)
            point_b = QPointF(x, y_b)
            center_path.append(QPointF(x, mid_y + math.sin(t * math.pi) * rect.height() * 0.035))
            rungs.append((point_a, point_b, taper, sample))
            if sample == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 58), 3.4))
        painter.drawPath(upper)
        painter.drawPath(lower)

        painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        painter.drawPath(lower)

        for point_a, point_b, taper, sample in rungs[4:-4:6]:
            shimmer = 0.5 + 0.5 * math.sin(phase + sample * 0.22)
            painter.setPen(QPen(QColor(255, 255, 255, int(14 + taper * 24 + shimmer * 12)), 0.8))
            painter.drawLine(point_a, point_b)

        pulse_t = self._phase if self._active else 0.55
        pulse_sample = max(0, min(samples, int(round(pulse_t * samples))))
        pulse = center_path[pulse_sample]
        trail = QPointF(max(left, pulse.x() - span * 0.13), pulse.y())
        painter.setPen(QPen(QColor(255, 255, 255, 62 if self._active else 32), 1.2))
        painter.drawLine(trail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(242, 242, 247, 150 if self._active else 72))
        painter.drawEllipse(pulse, 3.0, 3.0)

        points = []
        for index in range(len(labels)):
            t = index / (len(labels) - 1)
            node_y = mid_y + math.sin(t * math.tau * 1.45 + phase) * amp * 0.38
            points.append(QPointF(left + span * t, node_y))

        for index, (label, point) in enumerate(zip(labels, points)):
            radius = 8.8 if index == 1 else 7.2
            painter.setBrush(QColor(0, 0, 0, 48))
            painter.drawEllipse(
                QPointF(point.x() + 1.4, point.y() + 2.0),
                radius + 3.0,
                radius + 3.0,
            )
            painter.setBrush(QColor(236, 240, 242, 116 if index == 1 else 70))
            painter.setPen(QPen(QColor(255, 255, 255, 138 if index == 1 else 86), 1))
            painter.drawEllipse(point, radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255, 62), 0.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(point.x() - radius * 0.20, point.y() - radius * 0.24), radius * 0.42, radius * 0.32)

            label_font = QFont()
            label_font.setPointSize(8 if not self._compact else 7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 16, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

"""Project intake signal shared by drag-and-drop entry surfaces."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class ProjectIntakeSignal(QFrame):
    """Subtle drop-target signal for project intake."""

    _ROUTE_STAGES = [
        ("代码", "本地项目代码"),
        ("AI痕迹", "Claude Code / AI 开发痕迹"),
        ("复盘", "可复盘证据路线"),
        ("课程", "下一节课与练习"),
    ]

    def __init__(self, *, compact: bool = True, active: bool = True, parent=None):
        super().__init__(parent)
        self._compact = compact
        self._active = active
        self._phase = 0.0
        self._hover_index: int | None = None
        self._node_hitboxes: dict[int, QRectF] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(56)
        self._timer.timeout.connect(self._advance)
        self.setAccessibleName("项目拖入接入坞")
        self.setAccessibleDescription("项目文件夹接入后会依次进入本地代码、AI 开发痕迹、证据索引和复盘路径")
        self.setToolTip("把项目目录拖进来后，debrief 会把本地代码、AI 痕迹和证据索引接成复盘路径")
        self.setMouseTracking(True)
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
            "项目接入坞运行中: 本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径"
            if self._active
            else "项目接入坞静止: 本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径"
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

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        pos = event.position() if hasattr(event, "position") else event.pos()
        next_index = None
        for index, hitbox in self._node_hitboxes.items():
            if hitbox.contains(pos):
                next_index = index
                break
        if next_index != self._hover_index:
            self._hover_index = next_index
            self._sync_hover_feedback()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        if self._hover_index is not None:
            self._hover_index = None
            self._sync_hover_feedback()
            self.update()
        super().leaveEvent(event)

    def _sync_hover_feedback(self) -> None:
        if self._hover_index is None:
            self.unsetCursor()
            self.setToolTip("把项目目录拖进来后，debrief 会把本地代码、AI 痕迹和证据索引接成复盘路径")
            return
        label, detail = self._ROUTE_STAGES[self._hover_index]
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{label}星体 · {detail}")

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
        base = QColor(3, 4, 6, 218 if self._compact else 230)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawRoundedRect(rect, 8, 8)

        material = QLinearGradient(rect.topLeft(), rect.topRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 0))
        material.setColorAt(0.32, QColor(218, 226, 235, 10 if self._active else 5))
        material.setColorAt(0.68, QColor(218, 226, 235, 5 if self._active else 2))
        material.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect.adjusted(0.6, 0.6, -0.6, -0.6), 8, 8)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 18 if self._active else 11), 0.72))
        painter.drawRoundedRect(rect, 8, 8)

        top_y = rect.top() + 1.2
        painter.setPen(QPen(QColor(255, 255, 255, 13 if self._active else 7), 0.62))
        painter.drawLine(QPointF(rect.left() + 14, top_y), QPointF(rect.left() + rect.width() * 0.25, top_y))
        painter.drawLine(QPointF(rect.right() - rect.width() * 0.20, top_y), QPointF(rect.right() - 14, top_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(242, 245, 248, 46 if self._active else 20))
        painter.drawEllipse(QPointF(rect.left() + rect.width() * (0.34 + 0.32 * self._phase), top_y), 1.1, 1.1)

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
        self._paint_copy(painter, copy, title_size=9, value_size=16, compact=False)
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
        chip_size = 35.0 if compact else 40.0
        chip = QRectF(rect.left(), rect.top() + (5 if compact else 7), chip_size, chip_size * 0.76)
        self._paint_intake_chip(painter, chip)
        text_left = chip.right() + (10 if compact else 11)
        text_width = max(80.0, rect.right() - text_left)

        title_font = QFont()
        title_font.setPointSize(title_size)
        title_font.setBold(True)
        title_font.setFamily("Menlo")
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawText(
            QRectF(text_left, rect.top(), text_width, 15),
            Qt.AlignmentFlag.AlignLeft,
            "PROJECT INTAKE",
        )

        value_font = QFont()
        value_font.setPointSize(value_size)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(text_left, rect.top() + (16 if compact else 25), text_width, 24 if compact else 26),
            Qt.AlignmentFlag.AlignLeft,
            "拖入项目，生成复盘",
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        detail = (
            "本地代码 -> AI 痕迹 -> 复盘路径"
            if compact
            else "把任意项目目录拖到窗口，debrief 会接入本地代码、AI 开发痕迹、证据索引和下一节课。"
        )
        painter.drawText(
            QRectF(
                text_left,
                rect.top() + (42 if compact else 58),
                text_width,
                16 if compact else rect.height() - 54,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            detail,
        )

        if not compact:
            command_y = rect.bottom() - 20
            line = QLinearGradient(QPointF(text_left, command_y + 6), QPointF(text_left + 82, command_y + 6))
            line.setColorAt(0.0, QColor(255, 255, 255, 72))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.82))
            painter.drawLine(QPointF(text_left, command_y + 6), QPointF(text_left + 82, command_y + 6))

    def _paint_intake_chip(self, painter: QPainter, rect: QRectF) -> None:
        cut = min(7.0, rect.width() * 0.18)
        chip = QPainterPath()
        chip.moveTo(rect.left() + cut, rect.top())
        chip.lineTo(rect.right() - cut * 0.55, rect.top())
        chip.lineTo(rect.right(), rect.top() + cut * 0.75)
        chip.lineTo(rect.right(), rect.bottom() - cut)
        chip.lineTo(rect.right() - cut, rect.bottom())
        chip.lineTo(rect.left() + cut * 0.5, rect.bottom())
        chip.lineTo(rect.left(), rect.bottom() - cut * 0.6)
        chip.lineTo(rect.left(), rect.top() + cut)
        chip.closeSubpath()

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.7))
        painter.drawPath(chip)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.54))
        painter.drawLine(QPointF(rect.left() + 5, rect.center().y()), QPointF(rect.right() - 5, rect.center().y()))
        painter.drawLine(QPointF(rect.center().x(), rect.top() + 4), QPointF(rect.center().x(), rect.bottom() - 4))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 248, 255, 80 if self._active else 38))
        painter.drawEllipse(rect.center(), 2.2, 2.2)
        painter.setBrush(QColor(255, 255, 255, 58 if self._active else 24))
        painter.drawEllipse(QPointF(rect.right() - 4.5, rect.top() + 4.2), 1.0, 1.0)

    def _paint_path(self, painter: QPainter, rect: QRectF) -> None:
        self._node_hitboxes = {}
        labels = [stage[0] for stage in self._ROUTE_STAGES]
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
            "LOCAL CODE -> AI TRACE -> REVIEW ROUTE",
        )

        field = QRadialGradient(QPointF(rect.left() + rect.width() * 0.54, mid_y), rect.width() * 0.42)
        field.setColorAt(0.0, QColor(210, 218, 226, 13 if self._active else 7))
        field.setColorAt(0.34, QColor(210, 218, 226, 4 if self._active else 2))
        field.setColorAt(1.0, QColor(210, 218, 226, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRoundedRect(rect.adjusted(4, 10, -4, -13), 8, 8)

        floor = QRectF(left - 8, rect.bottom() - (18 if self._compact else 24), span + 16, 11 if self._compact else 16)
        floor_line = QLinearGradient(QPointF(floor.left(), floor.center().y()), QPointF(floor.right(), floor.center().y()))
        floor_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor_line.setColorAt(0.48, QColor(255, 255, 255, 16 if self._active else 9))
        floor_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(floor_line), 0.64))
        painter.drawLine(QPointF(floor.left(), floor.center().y()), QPointF(floor.right(), floor.center().y()))
        for idx in range(4):
            t = (idx + 1) / 5
            x = left + span * t
            painter.setPen(QPen(QColor(255, 255, 255, 8), 0.55))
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
        painter.setPen(QPen(QColor(0, 0, 0, 42), 2.4))
        painter.drawPath(upper)
        painter.drawPath(lower)

        painter.setPen(QPen(QColor(255, 255, 255, 27 if self._active else 16), 0.86))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(255, 255, 255, 17 if self._active else 10), 0.86))
        painter.drawPath(lower)

        for point_a, point_b, taper, sample in rungs[4:-4:8]:
            shimmer = 0.5 + 0.5 * math.sin(phase + sample * 0.22)
            painter.setPen(QPen(QColor(255, 255, 255, int(8 + taper * 14 + shimmer * 8)), 0.62))
            painter.drawLine(point_a, point_b)

        pulse_t = self._phase if self._active else 0.55
        pulse_sample = max(0, min(samples, int(round(pulse_t * samples))))
        pulse = center_path[pulse_sample]
        trail = QPointF(max(left, pulse.x() - span * 0.13), pulse.y())
        painter.setPen(QPen(QColor(255, 255, 255, 52 if self._active else 24), 1.0))
        painter.drawLine(trail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(242, 242, 247, 130 if self._active else 62))
        painter.drawEllipse(pulse, 2.3, 2.3)

        points = []
        for index in range(len(labels)):
            t = index / (len(labels) - 1)
            orbit_angle = phase * (0.18 + index * 0.045) + index * math.tau / len(labels)
            node_y = mid_y + math.sin(t * math.tau * 1.45 + phase) * amp * 0.34
            drift = QPointF(
                math.cos(orbit_angle) * (2.8 if not self._compact else 1.8),
                math.sin(orbit_angle) * (3.4 if not self._compact else 2.2),
            )
            points.append(QPointF(left + span * t + drift.x(), node_y + drift.y()))

        for index, (label, point) in enumerate(zip(labels, points)):
            hovered = index == self._hover_index
            radius = (6.8 if index in {1, 2} else 5.8) + (2.0 if hovered else 0.0)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(
                QPointF(point.x() + 1.0, point.y() + 1.5),
                radius + 2.5,
                radius + 2.5,
            )
            node_glow = QRadialGradient(point, radius + 7.0)
            node_glow.setColorAt(0.0, QColor(236, 240, 242, 70 if hovered else (46 if index in {1, 2} else 24)))
            node_glow.setColorAt(1.0, QColor(236, 240, 242, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(node_glow))
            painter.drawEllipse(point, radius + 6.0, radius + 6.0)

            node_fill = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node_fill.setColorAt(0.0, QColor(255, 255, 255, 42 if hovered else 24))
            node_fill.setColorAt(0.48, QColor(185, 194, 202, 44 if index in {1, 2} else 26))
            node_fill.setColorAt(1.0, QColor(0, 0, 0, 66))
            painter.setBrush(QBrush(node_fill))
            painter.setPen(
                QPen(
                    QColor(255, 255, 255, 144 if hovered else (100 if index in {1, 2} else 62)),
                    1.0 if hovered else 0.78,
                )
            )
            painter.drawEllipse(point, radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255, 48 if hovered else 28), 0.62))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(point.x() - radius * 0.20, point.y() - radius * 0.24), radius * 0.42, radius * 0.32)
            if hovered:
                painter.setPen(QPen(QColor(255, 255, 255, 68), 0.76))
                painter.drawEllipse(point, radius + 4.6, radius * 0.58 + 1.8)
                painter.drawEllipse(point, radius * 0.62, radius + 4.0)
            self._node_hitboxes[index] = QRectF(
                point.x() - radius - 10,
                point.y() - radius - 10,
                radius * 2 + 20,
                radius * 2 + 34,
            )

            label_font = QFont()
            label_font.setPointSize(8 if not self._compact else 7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if hovered else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 16, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

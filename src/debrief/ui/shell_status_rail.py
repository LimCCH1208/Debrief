"""Spatial status rail for the macOS application shell."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QLabel

from . import theme


def _plain(text: str) -> str:
    return " ".join((text or "").replace("\n", " ").split())


class StatusTextMirror(QLabel):
    """QLabel-compatible text target that mirrors changes into custom chrome."""

    text_changed = Signal(str)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API compatibility
        value = "" if text is None else str(text)
        if value == self.text():
            return
        super().setText(value)
        self.text_changed.emit(value)


class ShellStatusRail(QFrame):
    """A compact command dock for the bottom app shell."""

    _STEPS = ("接入", "索引", "复盘", "固化")
    _NODE_DIM = QColor("#777F89")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._status = "准备就绪。选你的 agent，或直接拖项目文件夹。"
        self._debt = ""
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(48)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(38)
        self.setMaximumHeight(42)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAccessibleName("debrief 命令状态坞")
        self.setToolTip("项目接入、知识负债诊断、AI 复盘和练习固化的当前状态")
        self.setStyleSheet("background: transparent;")
        self._sync_accessibility()

    def sizeHint(self) -> QSize:
        return QSize(1180, 40)

    def set_status(self, text: str) -> None:
        self._status = _plain(text) or self._status
        self._sync_accessibility()
        self._sync_motion()
        self.update()

    def set_debt(self, text: str) -> None:
        self._debt = _plain(text)
        self._sync_accessibility()
        self._sync_motion()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled() or not self._motion_active():
            self._sync_motion()
            return
        self._phase = (self._phase + 0.011) % 1.0
        self.update()

    def _sync_motion(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled() and self._motion_active()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(1, 2, 4))
        rect = QRectF(self.rect()).adjusted(8.5, 3.5, -8.5, -4.5)

        self._paint_material(painter, rect)

        width = rect.width()
        rail_w = max(230.0, min(430.0, width * 0.34))
        left_w = max(270.0, min(520.0, width * 0.43))
        right_w = max(0.0, width - left_w - rail_w - 48.0)
        if width < 820:
            rail_w = max(220.0, min(330.0, width * 0.38))
            left_w = max(250.0, width - rail_w - 28.0)
            right_w = 0.0
        if width < 620:
            left_w = width - 24.0
            rail_w = 0.0
            right_w = 0.0

        status_rect = QRectF(rect.left() + 12, rect.top() + 4, left_w - 18, rect.height() - 8)
        rail_rect = QRectF(status_rect.right() + 16, rect.top() + 2, rail_w, rect.height() - 4)
        memory_rect = QRectF(rail_rect.right() + 16, rect.top() + 4, max(0.0, right_w), rect.height() - 8)

        self._paint_status_text(painter, status_rect)
        if rail_rect.width() > 120:
            self._paint_repair_rail(painter, rail_rect)
        if memory_rect.width() > 96:
            self._paint_memory_text(painter, memory_rect)
        painter.end()

    def _paint_material(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 44))
        painter.drawRoundedRect(rect.adjusted(0, 1.5, 0, 1.5), theme.RADIUS_LG, theme.RADIUS_LG)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.38, QColor(7, 8, 10, 212))
        material.setColorAt(1.0, QColor(0, 0, 0, 232))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(QPen(QColor(255, 255, 255, 27), 1))
        painter.drawLine(QPointF(rect.left() + 11, rect.top() + 1), QPointF(rect.right() - 11, rect.top() + 1))

        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.7))
        painter.drawLine(QPointF(rect.left() + 12, rect.center().y()), QPointF(rect.right() - 12, rect.center().y()))

        for x in range(int(rect.left()) + 30, int(rect.right()) - 24, 36):
            painter.setPen(QPen(QColor(255, 255, 255, 8), 1))
            painter.drawPoint(QPointF(x, rect.center().y() - 1))

    def _paint_status_text(self, painter: QPainter, rect: QRectF) -> None:
        active = self._motion_active()
        tone_alpha = 124 if active else 74
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 240, 242, 82 if active else 48))
        painter.drawRoundedRect(QRectF(rect.left(), rect.top() + 5, 2.2, rect.height() - 10), 1.1, 1.1)

        dot_center = QPointF(rect.left() + 12, rect.center().y() + 3)
        painter.setBrush(QColor(236, 240, 242, tone_alpha))
        painter.setPen(QPen(QColor(255, 255, 255, min(190, tone_alpha + 38)), 0.8))
        painter.drawEllipse(dot_center, 3.8, 3.8)

        eyebrow = QFont()
        eyebrow.setPointSize(7)
        eyebrow.setBold(True)
        eyebrow.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(eyebrow)
        painter.setPen(QPen(self._NODE_DIM))
        painter.drawText(
            QRectF(rect.left() + 27, rect.top() - 1, 140, 11),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "debrief / command",
        )

        body = QFont()
        body.setPointSize(9)
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        text = painter.fontMetrics().elidedText(self._status, Qt.TextElideMode.ElideRight, int(rect.width() - 34))
        painter.drawText(
            QRectF(rect.left() + 27, rect.top() + 10, rect.width() - 34, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_memory_text(self, painter: QPainter, rect: QRectF) -> None:
        label = QFont()
        label.setPointSize(7)
        label.setBold(True)
        label.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(label)
        painter.setPen(QPen(self._NODE_DIM))
        painter.drawText(
            QRectF(rect.left(), rect.top() - 1, rect.width(), 11),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "PROJECT MEMORY",
        )

        body = QFont()
        body.setPointSize(8)
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_DIM if self._debt else theme.FG_FAINT)))
        text = self._debt or "等待项目记忆接入"
        text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideLeft, int(rect.width()))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 10, rect.width(), 14),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_repair_rail(self, painter: QPainter, rect: QRectF) -> None:
        left = rect.left() + 18
        right = rect.right() - 18
        y = rect.center().y() + 4.0
        active = self._active_step()
        points = [QPointF(left + (right - left) * i / (len(self._STEPS) - 1), y) for i in range(len(self._STEPS))]

        label = QFont()
        label.setPointSize(7)
        label.setBold(True)
        label.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(label)
        painter.setPen(QPen(self._NODE_DIM))
        painter.drawText(
            QRectF(rect.left(), rect.top() - 1, rect.width(), 11),
            Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter,
            "EVIDENCE LINE",
        )

        top_path = QPainterPath(QPointF(left, y))
        bottom_path = QPainterPath(QPointF(left, y))
        samples = 36
        for index in range(1, samples + 1):
            t = index / samples
            x = left + (right - left) * t
            wave = math.sin(t * math.tau * 1.35 + self._phase * math.tau) * 4.1
            top_path.lineTo(QPointF(x, y + wave))
            bottom_path.lineTo(QPointF(x, y - wave))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.0))
        painter.drawLine(QPointF(left, y + 2.0), QPointF(right, y + 2.0))
        painter.setPen(QPen(QColor(255, 255, 255, 44), 1.0))
        painter.drawPath(top_path)
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        painter.drawPath(bottom_path)

        for index in range(7):
            t = index / 6
            x = left + (right - left) * t
            wave = math.sin(t * math.tau * 1.35 + self._phase * math.tau) * 4.1
            painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
            painter.drawLine(QPointF(x, y + wave), QPointF(x, y - wave))

        progress_end = left + (right - left) * max(active, 0) / (len(self._STEPS) - 1)
        painter.setPen(QPen(QColor(255, 255, 255, 66), 1.2))
        painter.drawLine(QPointF(left, y), QPointF(progress_end, y))

        if self._motion_active():
            pulse_span = right - left
            pulse_x = left + pulse_span * self._phase
            pulse = QPointF(pulse_x, y)
            trail = QPointF(max(left, pulse_x - pulse_span * 0.18), y)
            pulse_alpha = 38 + int((1 + math.sin(self._phase * math.tau)) * 18)
            painter.setPen(QPen(QColor(255, 255, 255, pulse_alpha), 1.4))
            painter.drawLine(trail, pulse)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(242, 242, 247, 122))
            painter.drawEllipse(pulse, 2.0, 2.0)

        for index, point in enumerate(points):
            is_active = index == active
            phase = math.sin((self._phase + index * 0.16) * math.tau)
            radius = (4.8 if is_active else 3.8) + (0.45 if is_active and self._motion_active() else 0.0) * max(0.0, phase)
            self._paint_node(painter, point, radius, is_active)

            if rect.width() >= 260:
                stage_font = QFont()
                stage_font.setPointSize(7)
                stage_font.setBold(is_active)
                painter.setFont(stage_font)
                painter.setPen(QPen(QColor(theme.FG if is_active else theme.FG_FAINT)))
                painter.drawText(
                    QRectF(point.x() - 25, point.y() + 7, 50, 11),
                    Qt.AlignmentFlag.AlignCenter,
                    self._STEPS[index],
                )

    def _paint_node(self, painter: QPainter, point: QPointF, radius: float, active: bool) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 50))
        painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.8), radius + 1.4, radius + 1.4)

        alpha = 136 if active else 72
        painter.setBrush(QColor(236, 240, 242, alpha))
        painter.setPen(QPen(QColor(255, 255, 255, min(190, alpha + 34)), 0.9))
        painter.drawEllipse(point, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 138 if active else 82), 1.0))
        painter.drawEllipse(point, radius, radius)

    def _sync_accessibility(self) -> None:
        status = self._status or "等待状态"
        memory = self._debt or "等待项目记忆接入"
        motion = "动态" if self._motion_active() and not theme.reduce_motion_enabled() else "静态"
        stage = self._STEPS[self._active_step()]
        self.setAccessibleDescription(
            f"{motion}命令状态: {status}; 证据阶段 {stage}; 项目记忆 {memory}"
        )

    def _active_step(self) -> int:
        text = f"{self._status} {self._debt}".lower()
        if any(key in text for key in ("练习", "掌握", "固化", "归档", "archive")):
            return 3
        if any(key in text for key in ("ai", "聊天", "问", "代码", "line", "复盘")):
            return 2
        if any(key in text for key in ("负债", "诊断", "课程", "生成", "概念", "debt")):
            return 1
        return 0

    def _motion_active(self) -> bool:
        text = f"{self._status} {self._debt}".lower()
        working_keywords = (
            "正在", "中:", "导入", "扫描", "生成", "诊断", "分析", "运行",
            "同步", "加载", "import", "scan", "running",
            "generating", "loading", "progress",
        )
        quiet_keywords = ("准备就绪", "等待", "完成", "失败", "已打开")
        if any(key in text for key in working_keywords):
            return not any(key in text for key in quiet_keywords)
        return False

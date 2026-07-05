"""Spatial status rail for the macOS application shell."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QLabel

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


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
    """A compact, animated repair path for the bottom app shell."""

    _STEPS = ("接入", "诊断", "复盘", "固化")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._status = "准备就绪。选你的 agent，或直接拖项目文件夹。"
        self._debt = ""
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(48)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(34)
        self.setMaximumHeight(38)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAccessibleName("debrief 修复状态轨道")
        self.setToolTip("项目接入、知识负债诊断、AI 复盘和练习固化的当前状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(1180, 36)

    def set_status(self, text: str) -> None:
        self._status = _plain(text) or self._status
        self._sync_motion()
        self.update()

    def set_debt(self, text: str) -> None:
        self._debt = _plain(text)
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
        painter.fillRect(self.rect(), QColor(theme.BG_DEEPEST))
        rect = QRectF(self.rect()).adjusted(7.5, 3.5, -7.5, -4.5)

        self._paint_material(painter, rect)

        width = rect.width()
        rail_w = max(210.0, min(356.0, width * 0.30))
        left_w = max(250.0, min(500.0, width * 0.44))
        right_w = max(0.0, width - left_w - rail_w - 42.0)
        if width < 760:
            left_w = max(230.0, width - rail_w - 20.0)
            right_w = 0.0

        status_rect = QRectF(rect.left() + 12, rect.top() + 4, left_w - 18, rect.height() - 8)
        rail_rect = QRectF(status_rect.right() + 14, rect.top() + 2, rail_w, rect.height() - 4)
        debt_rect = QRectF(rail_rect.right() + 14, rect.top() + 4, max(0.0, right_w), rect.height() - 8)

        self._paint_status_text(painter, status_rect)
        self._paint_repair_rail(painter, rail_rect)
        if debt_rect.width() > 80:
            self._paint_debt_text(painter, debt_rect)
        painter.end()

    def _paint_material(self, painter: QPainter, rect: QRectF) -> None:
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.46, _alpha(theme.DEBT_PRIMARY, 14))
        material.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 1), QPointF(rect.right() - 10, rect.top() + 1))
        painter.setPen(QPen(QColor(0, 0, 0, 44), 1))
        painter.drawLine(QPointF(rect.left() + 10, rect.bottom()), QPointF(rect.right() - 10, rect.bottom()))

    def _paint_status_text(self, painter: QPainter, rect: QRectF) -> None:
        dot_center = QPointF(rect.left() + 8, rect.center().y())
        glow = QRadialGradient(dot_center, 8.0)
        glow.setColorAt(0.0, _alpha(theme.DEBT_PRIMARY, 68))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(dot_center, 8.0, 8.0)

        dot = QLinearGradient(
            QPointF(dot_center.x() - 4, dot_center.y() - 4),
            QPointF(dot_center.x() + 4, dot_center.y() + 4),
        )
        dot.setColorAt(0.0, QColor(255, 255, 255, 70))
        dot.setColorAt(0.48, _alpha(theme.DEBT_PRIMARY, 120))
        dot.setColorAt(1.0, QColor(0, 0, 0, 58))
        painter.setBrush(QBrush(dot))
        painter.drawEllipse(dot_center, 3.8, 3.8)

        eyebrow = QFont()
        eyebrow.setPointSize(7)
        eyebrow.setBold(True)
        painter.setFont(eyebrow)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left() + 22, rect.top() - 1, 78, 11),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "debrief",
        )

        body = QFont()
        body.setPointSize(9)
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        text = painter.fontMetrics().elidedText(self._status, Qt.TextElideMode.ElideRight, int(rect.width() - 24))
        painter.drawText(
            QRectF(rect.left() + 22, rect.top() + 10, rect.width() - 24, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_debt_text(self, painter: QPainter, rect: QRectF) -> None:
        label = QFont()
        label.setPointSize(7)
        label.setBold(True)
        painter.setFont(label)
        painter.setPen(QPen(QColor(theme.DEBT_RISK)))
        painter.drawText(
            QRectF(rect.left(), rect.top() - 1, rect.width(), 11),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "知识负债",
        )

        body = QFont()
        body.setPointSize(8)
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        text = self._debt or "等待诊断结果"
        text = painter.fontMetrics().elidedText(text, Qt.TextElideMode.ElideLeft, int(rect.width()))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 10, rect.width(), 14),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_repair_rail(self, painter: QPainter, rect: QRectF) -> None:
        left = rect.left() + 16
        right = rect.right() - 16
        y = rect.center().y() + 1.5
        active = self._active_step()
        points = [QPointF(left + (right - left) * i / (len(self._STEPS) - 1), y) for i in range(len(self._STEPS))]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for offset, alpha, width in ((5.0, 18, 0.8), (2.8, 24, 0.9), (0.0, 34, 1.0)):
            painter.setPen(QPen(QColor(255, 255, 255, alpha), width))
            painter.drawLine(QPointF(left, y - offset), QPointF(right, y + offset * 0.34))

        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.2))
        painter.drawLine(QPointF(left, y + 2.0), QPointF(right, y + 2.0))
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 55), 1.4))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        progress_end = left + (right - left) * max(active, 0) / (len(self._STEPS) - 1)
        painter.setPen(QPen(_alpha(theme.DEBT_RISK, 58), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(progress_end, y))

        if self._motion_active():
            pulse_span = right - left
            pulse_x = left + pulse_span * self._phase
            pulse = QPointF(pulse_x, y)
            trail = QPointF(max(left, pulse_x - pulse_span * 0.18), y)
            pulse_alpha = 44 + int((1 + math.sin(self._phase * math.tau)) * 20)
            painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, pulse_alpha), 2.0))
            painter.drawLine(trail, pulse)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(theme.FG, 76))
            painter.drawEllipse(pulse, 2.2, 2.2)

        for index, point in enumerate(points):
            is_active = index == active
            phase = math.sin((self._phase + index * 0.16) * math.tau)
            radius = (5.4 if is_active else 4.4) + (0.7 if is_active else 0.2) * max(0.0, phase)
            tone = theme.DEBT_PRIMARY if index < 2 else (theme.ACCENT if index == 2 else theme.DEBT_RISK)
            self._paint_node(painter, point, radius, tone, is_active)

            label = QFont()
            label.setPointSize(7)
            label.setBold(is_active)
            painter.setFont(label)
            painter.setPen(QPen(QColor(theme.FG if is_active else theme.FG_FAINT)))
            painter.drawText(
                QRectF(point.x() - 25, point.y() + 7, 50, 11),
                Qt.AlignmentFlag.AlignCenter,
                self._STEPS[index],
            )

    def _paint_node(self, painter: QPainter, point: QPointF, radius: float, tone: str, active: bool) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 50))
        painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 2.0), radius + 2.0, radius + 2.0)

        glow = QRadialGradient(point, radius * 2.3)
        glow.setColorAt(0.0, _alpha(tone, 72 if active else 38))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(point, radius * 2.0, radius * 1.35)

        node = QLinearGradient(
            QPointF(point.x() - radius, point.y() - radius),
            QPointF(point.x() + radius, point.y() + radius),
        )
        node.setColorAt(0.0, QColor(255, 255, 255, 66 if active else 36))
        node.setColorAt(0.42, _alpha(tone, 118 if active else 78))
        node.setColorAt(1.0, QColor(0, 0, 0, 58))
        painter.setBrush(QBrush(node))
        painter.drawEllipse(point, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(tone, 128 if active else 78), 1.0))
        painter.drawEllipse(point, radius, radius)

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
            "复盘", "固化", "同步", "加载", "import", "scan", "running",
            "generating", "loading", "progress",
        )
        quiet_keywords = ("准备就绪", "等待", "完成", "失败")
        if any(key in text for key in working_keywords):
            return not any(key in text for key in quiet_keywords)
        return False

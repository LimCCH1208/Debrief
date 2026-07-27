"""Spatial status rail for the macOS application shell."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from . import theme
from .visual_helpers import (
    paint_rotating_wire_geometry as _paint_rotating_wire_geometry,
    paint_twinkling_star_specks as _paint_twinkling_star_specks,
)


def _plain(text: str) -> str:
    return " ".join((text or "").replace("\n", " ").split())


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 7,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(1, signal_alpha // 4)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 5)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.34))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(3, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 3)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 1.0, max(1.0, rect.height() - 26))
    )


class StatusTextMirror(QLabel):
    """QLabel-compatible text target that mirrors changes into custom chrome."""

    text_changed = Signal(str)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API compatibility
        value = "" if text is None else str(text)
        if value == self.text():
            return
        super().setText(value)
        self.text_changed.emit(value)


class ShellStatusFloor(QFrame):
    """Source-line footer surface that replaces native desktop status chrome."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ShellStatusFloor")
        self.setAccessibleName("debrief 底部源场")
        self.setMinimumHeight(24)
        self.setMaximumHeight(28)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet("QFrame#ShellStatusFloor { background: transparent; border: none; }")

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def mount_status(self, rail: QWidget) -> None:
        self._layout.addWidget(rail, 1)

    def mount_memory(self, widget: QWidget) -> None:
        self._layout.addWidget(widget, 0)

    def uses_quiet_system_chrome(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(theme.BG))

        top = QLinearGradient(
            QPointF(rect.left() + 18, rect.top() + 0.6),
            QPointF(rect.right() - 18, rect.top() + 0.6),
        )
        top.setColorAt(0.0, QColor(255, 255, 255, 0))
        top.setColorAt(0.28, QColor(255, 255, 255, 1))
        top.setColorAt(0.62, QColor(174, 231, 255, 1))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top), 0.28))
        painter.drawLine(
            QPointF(rect.left() + 18, rect.top() + 0.6),
            QPointF(rect.right() - 18, rect.top() + 0.6),
        )

        for x in range(int(rect.left()) + 28, int(rect.right()) - 24, 74):
            painter.setPen(QPen(QColor(255, 255, 255, 2), 1.0))
            painter.drawPoint(QPointF(x, rect.center().y()))
        painter.end()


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
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(22)
        self.setMaximumHeight(26)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAccessibleName("debrief 命令状态坞")
        self.setToolTip("项目接入、知识负债诊断、AI 复盘和练习固化的当前状态")
        self.setStyleSheet("background: transparent;")
        self._sync_accessibility()

    def sizeHint(self) -> QSize:
        return QSize(1180, 24)

    def uses_micro_scene_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_status_footer(self) -> bool:
        return True

    def uses_quiet_system_chrome(self) -> bool:
        return True

    def set_status(self, text: str) -> None:
        self._status = _plain(text) or self._status
        self.setToolTip(self._status)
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
        self._phase = (self._phase + 0.003) % 1.0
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
        painter.fillRect(self.rect(), QColor(theme.BG))
        rect = QRectF(self.rect()).adjusted(8.5, 2.0, -8.5, -2.0)

        self._paint_source_floor(painter, rect)

        width = rect.width()
        rail_w = max(160.0, min(300.0, width * 0.22))
        right_w = max(120.0, min(280.0, width * 0.20)) if width >= 820 else 0.0
        left_w = max(280.0, width - rail_w - right_w - 44.0)
        if width < 820:
            rail_w = max(150.0, min(240.0, width * 0.30))
            left_w = max(250.0, width - rail_w - 28.0)
            right_w = 0.0
        if width < 620:
            left_w = width - 24.0
            rail_w = 0.0
            right_w = 0.0

        status_rect = QRectF(rect.left() + 12, rect.top() + 1, left_w - 18, rect.height() - 2)
        rail_rect = QRectF(status_rect.right() + 14, rect.top() + 1, rail_w, rect.height() - 2)
        memory_rect = QRectF(rail_rect.right() + 14, rect.top() + 1, max(0.0, right_w), rect.height() - 2)

        self._paint_status_text(painter, status_rect)
        if rail_rect.width() > 120:
            self._paint_repair_rail(painter, rail_rect)
        if memory_rect.width() > 96:
            self._paint_memory_text(painter, memory_rect)
        painter.end()

    def _paint_source_floor(self, painter: QPainter, rect: QRectF) -> None:
        active = self._motion_active()
        phase = self._phase if active else 0.0
        _paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 4.0, -18.0, -4.0),
            phase + 0.21,
            density=2 if active else 1,
            tone="#8CB7D2",
            signal_alpha=2 if active else 1,
        )

        trace = QLinearGradient(QPointF(rect.left() + 12, rect.top() + 1), QPointF(rect.right() - 12, rect.top() + 1))
        trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        trace.setColorAt(0.24, QColor(255, 255, 255, 1))
        trace.setColorAt(0.74, QColor(174, 231, 255, 1))
        trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(trace), 0.26))
        painter.drawLine(QPointF(rect.left() + 12, rect.top() + 1), QPointF(rect.right() - 12, rect.top() + 1))

        floor = QLinearGradient(
            QPointF(rect.left() + 12, rect.bottom() - 1),
            QPointF(rect.right() - 12, rect.bottom() - 1),
        )
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.52, QColor(255, 255, 255, 1))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.24))
        painter.drawLine(QPointF(rect.left() + 12, rect.bottom() - 1), QPointF(rect.right() - 12, rect.bottom() - 1))
        _paint_source_scan_spine(painter, rect, signal_alpha=2 if active else 1)
        if active and rect.width() > 920:
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 58.0, rect.top() + 5.0, 24.0, 17.0),
                phase + 0.17,
                tone="#D6E8EE",
                alpha=1,
            )

    def _paint_status_text(self, painter: QPainter, rect: QRectF) -> None:
        active = self._motion_active()
        tone_alpha = 64 if active else 34
        port = QRectF(rect.left() + 7.5, rect.center().y() - 3.4, 7.0, 6.8)
        painter.setBrush(QColor(214, 232, 238, 6 if active else 2))
        painter.setPen(QPen(QColor(255, 255, 255, min(62, tone_alpha)), 0.30))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))
        painter.setPen(QPen(QColor(214, 232, 238, 18 if active else 6), 0.28))
        painter.drawLine(QPointF(port.left(), port.center().y()), QPointF(port.right(), port.center().y()))

        body = QFont()
        body.setPointSize(10)
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_DIM if active else theme.FG_FAINT)))
        text = painter.fontMetrics().elidedText(self._status, Qt.TextElideMode.ElideRight, int(rect.width() - 28))
        painter.drawText(
            QRectF(rect.left() + 24, rect.top(), rect.width() - 28, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_memory_text(self, painter: QPainter, rect: QRectF) -> None:
        body = QFont()
        body.setPointSize(9)
        body.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(body)
        painter.setPen(QPen(QColor(theme.FG_DIM if self._debt else theme.FG_FAINT)))
        text = self._debt or "等待项目记忆接入"
        text = painter.fontMetrics().elidedText(f"MEM {text}", Qt.TextElideMode.ElideLeft, int(rect.width()))
        painter.drawText(
            QRectF(rect.left(), rect.top(), rect.width(), rect.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )

    def _paint_repair_rail(self, painter: QPainter, rect: QRectF) -> None:
        left = rect.left() + 18
        right = rect.right() - 18
        y = rect.center().y()
        active = self._active_step()
        points = [QPointF(left + (right - left) * i / (len(self._STEPS) - 1), y) for i in range(len(self._STEPS))]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.30))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        for index in range(5):
            t = index / 4
            x = left + (right - left) * t
            painter.setPen(QPen(QColor(255, 255, 255, 1), 0.24))
            painter.drawLine(QPointF(x, y - 2.5), QPointF(x, y + 2.5))

        progress_end = left + (right - left) * max(active, 0) / (len(self._STEPS) - 1)
        painter.setPen(QPen(QColor(236, 240, 242, 10), 0.34))
        painter.drawLine(QPointF(left, y), QPointF(progress_end, y))

        if self._motion_active():
            pulse_span = right - left
            pulse_x = left + pulse_span * self._phase
            pulse = QPointF(pulse_x, y)
            trail = QPointF(max(left, pulse_x - pulse_span * 0.18), y)
            pulse_alpha = 5 + int((1 + math.sin(self._phase * math.tau)) * 3)
            painter.setPen(QPen(QColor(214, 232, 238, pulse_alpha), 0.30))
            painter.drawLine(trail, pulse)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(242, 242, 247, 26))
            painter.drawRect(QRectF(pulse.x() - 0.6, pulse.y() - 0.6, 1.2, 1.2))

        for index, point in enumerate(points):
            is_active = index == active
            phase = math.sin((self._phase + index * 0.16) * math.tau)
            node_half = (2.6 if is_active else 1.8) + (
                0.12 if is_active and self._motion_active() else 0.0
            ) * max(0.0, phase)
            self._paint_node(painter, point, node_half, is_active)

    def _paint_node(self, painter: QPainter, point: QPointF, node_half: float, active: bool) -> None:
        size = node_half * 1.58
        box = QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 10))
        painter.drawRect(box.adjusted(0.6, 0.6, 0.6, 0.6))

        alpha = 36 if active else 12
        painter.setBrush(QColor(236, 240, 242, 9 if active else 3))
        painter.setPen(QPen(QColor(255, 255, 255, min(68, alpha + 8)), 0.30))
        painter.drawRect(box)
        painter.setPen(QPen(QColor(214, 232, 238, 18 if active else 5), 0.24))
        painter.drawLine(QPointF(box.left() + 1.4, box.center().y()), QPointF(box.right() - 1.4, box.center().y()))
        if active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, 38))
            painter.drawRect(QRectF(point.x() - 0.5, point.y() - 0.5, 1.0, 1.0))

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
        if any(key in text for key in ("ai", "复盘线索", "代码", "line", "复盘", "evidence")):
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

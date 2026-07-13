"""Spatial repair context ribbon for the code review workbench."""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPushButton, QStyle

from . import theme
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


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
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(2, signal_alpha // 3)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 4)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.56))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(5, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 2)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 1.0, max(1.0, rect.height() - 26))
    )


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = theme.FG,
    alpha: int = 78,
) -> None:
    field = QLinearGradient(port.topLeft(), port.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    field.setColorAt(0.48, _alpha(tone, 11 if active else 4))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(field))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, min(150, alpha + (28 if emphasis else 0))), 0.66 if emphasis else 0.54))
    corner = min(4.2, port.width() * 0.26, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

    lane = QLinearGradient(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.5, _alpha(tone, 24 if emphasis else 12))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.6 if emphasis else 1.8,
        _alpha(tone, 134 if emphasis else (86 if active else 42)),
    )


def _shorten(value: str, limit: int) -> str:
    value = value.strip()
    if len(value) <= limit:
        return value
    keep = max(5, (limit - 1) // 2)
    return f"{value[:keep]}…{value[-keep:]}"


class RepairContextRibbon(QFrame):
    """A durable repair path for code evidence, replay cues, and practice."""

    return_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_path: Path | None = None
        self._concept_count = 0
        self._file_rel = ""
        self._line = 0
        self._line_text = ""
        self._debt_summary = ""
        self._status = "项目记忆待接入"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(44)
        self._timer.timeout.connect(self._advance)
        self._return_button = QPushButton("返回当前关卡", self)
        self._return_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowBack))
        self._return_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._return_button.setAccessibleName("返回当前课程关卡")
        self._return_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background: {theme.BG_PANEL}; "
            f"border: none; border-left: 1px solid {theme.BORDER}; "
            "padding: 0 12px; font-size: 12px; font-weight: 650; }"
            f"QPushButton:hover {{ color: {theme.ACCENT}; background: {theme.BG_SURFACE}; }}"
        )
        self._return_button.clicked.connect(self.return_requested.emit)
        self._return_button.hide()
        self.setMinimumHeight(70)
        self.setMaximumHeight(76)
        self.setAccessibleName("代码复盘上下文源线")
        self.setToolTip("项目记忆、代码证据、复盘线索和练习固化的当前复盘路线")
        self.setStyleSheet("background: transparent;")
        self._update_accessibility()

    def sizeHint(self) -> QSize:
        return QSize(1180, 72)

    def set_project(self, path: Path | str | None, concept_count: int = 0) -> None:
        self.clear_course_return()
        self._project_path = Path(path) if path else None
        self._concept_count = max(0, int(concept_count or 0))
        if self._project_path:
            self._status = f"{self._concept_count} 个概念已接入复盘路线"
            self.show()
        else:
            self._status = "项目记忆待接入"
            self.hide()
        self._sync_timer()
        self._update_accessibility()
        self.update()

    def set_course_return(self, lesson_title: str) -> None:
        title = (lesson_title or "当前关卡").strip()
        self._return_button.setToolTip(f"返回课程关卡：{title}")
        self._return_button.setAccessibleDescription(f"返回课程关卡：{title}")
        self._return_button.show()
        self._return_button.raise_()
        self.update()

    def clear_course_return(self) -> None:
        self._return_button.hide()
        self._return_button.setToolTip("")
        self._return_button.setAccessibleDescription("")
        self.update()

    def has_course_return(self) -> bool:
        return self._return_button.isVisible()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        width = min(178, max(148, self.width() // 7))
        self._return_button.setGeometry(self.width() - width - 24, 18, width, 36)

    def set_code_context(self, file_rel: str, line: int, line_text: str) -> None:
        self._file_rel = file_rel or ""
        self._line = max(0, int(line or 0))
        self._line_text = (line_text or "").strip()
        self._update_accessibility()
        self.update()

    def set_debt_status(self, text: str) -> None:
        self._status = text.strip() or self._status
        self._sync_timer()
        self._update_accessibility()
        self.update()

    def set_debt_summary(self, summary: str) -> None:
        self._debt_summary = summary.strip()
        first = self._debt_summary.splitlines()[0] if self._debt_summary else ""
        first = first.replace("**", "").replace("*", "").replace("`", "")
        self._status = first or self._status
        self.setToolTip(self._debt_summary or self.toolTip())
        self._sync_timer()
        self._update_accessibility()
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

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_replay_cue_route_copy(self) -> bool:
        return True

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.014) % 1.0
        self.update()

    def _motion_active(self) -> bool:
        status = self._status
        active_keywords = ("正在", "生成", "扫描", "导入", "分析", "运行中", "接入中", "复盘中")
        return any(keyword in status for keyword in active_keywords)

    def _sync_timer(self) -> None:
        live = self._motion_active() and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def _update_accessibility(self) -> None:
        project = self._project_path.name if self._project_path else "项目记忆待接入"
        code = self._code_label()
        self.setAccessibleDescription(f"{project} · {code} · {self._status}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.BG))
        rect = QRectF(self.rect()).adjusted(12.5, 8.5, -12.5, -7.5)

        field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 6))
        field_wash.setColorAt(0.44, _alpha(theme.DEBT_PRIMARY, 12))
        field_wash.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(rect)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(12, 9, -12, -9),
            phase,
            density=16,
            tone=theme.DEBT_PRIMARY,
            signal_alpha=18 if self._motion_active() else 9,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 80, rect.top() + 8, 44, 34),
            (phase + 0.19) % 1.0,
            tone=theme.FG_DIM,
            alpha=18 if self._motion_active() else 9,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.left() + 26, rect.bottom() - 35, 36, 27),
            (phase + 0.57) % 1.0,
            tone=theme.DEBT_MUTED,
            alpha=14 if self._motion_active() else 7,
        )
        _paint_source_scan_spine(painter, rect, signal_alpha=16 if self._motion_active() else 11)

        left_w = min(280.0, max(220.0, rect.width() * 0.24))
        right_w = min(300.0, max(220.0, rect.width() * 0.25))
        path_left = rect.left() + left_w + 18
        path_right = rect.right() - right_w - 18
        path_y = rect.center().y() + 1
        if path_right < path_left + 260:
            path_left = rect.left() + 176
            path_right = rect.right() - 176

        self._paint_project_copy(painter, QRectF(rect.left() + 16, rect.top() + 8, left_w, rect.height() - 16))
        if not self._return_button.isVisible():
            self._paint_debt_copy(painter, QRectF(rect.right() - right_w - 12, rect.top() + 8, right_w, rect.height() - 16))
        self._paint_repair_path(painter, path_left, path_right, path_y)
        painter.end()

    def _paint_project_copy(self, painter: QPainter, rect: QRectF) -> None:
        project = self._project_path.name if self._project_path else "项目记忆待接入"
        caption = str(self._project_path) if self._project_path else "拖入项目或从 agent 记忆选择"
        title_font = QFont()
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QPen(QColor(theme.FG)))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 17), Qt.AlignmentFlag.AlignLeft, _shorten(project, 26))

        small = QFont()
        small.setPointSize(8)
        painter.setFont(small)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(QRectF(rect.left(), rect.top() + 19, rect.width(), 13), Qt.AlignmentFlag.AlignLeft, _shorten(caption, 40))

    def _paint_debt_copy(self, painter: QPainter, rect: QRectF) -> None:
        label_font = QFont()
        label_font.setPointSize(8)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QPen(QColor(theme.DEBT_RISK)))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 14), Qt.AlignmentFlag.AlignRight, "知识负债状态")

        value_font = QFont()
        value_font.setPointSize(8)
        painter.setFont(value_font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 17, rect.width(), 32),
            Qt.AlignmentFlag.AlignRight | Qt.TextFlag.TextWordWrap,
            _shorten(self._status, 54),
        )

    def _paint_repair_path(self, painter: QPainter, left: float, right: float, y: float) -> None:
        labels = [
            ("项目记忆", self._project_path.name if self._project_path else "未接入", theme.DEBT_MUTED),
            ("代码证据", self._code_label(), theme.DEBT_PRIMARY),
            ("复盘线索", "当前行线索" if self._file_rel else "等待证据行", theme.ACCENT),
            ("练习固化", f"{self._concept_count or 0} 概念", theme.DEBT_RISK),
        ]
        span = max(1.0, right - left)
        points = [QPointF(left + span * (i / (len(labels) - 1)), y) for i in range(len(labels))]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.4))
        painter.drawLine(QPointF(left, y + 2.0), QPointF(right, y + 2.0))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1.1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        for start, end in zip(points, points[1:]):
            painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 55), 1.3))
            painter.drawLine(start, end)

        if self._motion_active():
            pulse_x = left + span * self._phase
            pulse = QPointF(pulse_x, y)
            tail = QPointF(max(left, pulse_x - span * 0.10), y)
            pulse_alpha = 64 + int((1 + math.sin(self._phase * math.tau)) * 24)
            painter.setPen(QPen(_alpha(theme.DEBT_RISK, pulse_alpha), 2.0))
            painter.drawLine(tail, pulse)
            _paint_signal_pixel(painter, pulse, 3.0, _alpha(theme.FG, 88))

        for index, (label, value, tone) in enumerate(labels):
            point = points[index]
            active = index == (1 if self._file_rel else 0)
            port_width = 15.6 if active else 13.0
            port_height = 10.8 if active else 9.0
            _paint_source_port(
                painter,
                QRectF(point.x() - port_width / 2, point.y() - port_height / 2, port_width, port_height),
                active=True,
                emphasis=active,
                tone=tone,
                alpha=112 if active else 64,
            )

            small = QFont()
            small.setPointSize(7)
            small.setBold(True)
            painter.setFont(small)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            painter.drawText(
                QRectF(point.x() - 54, point.y() - 24, 108, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
            value_font = QFont()
            value_font.setPointSize(8)
            value_font.setBold(active)
            painter.setFont(value_font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(point.x() - 58, point.y() + 10, 116, 14),
                Qt.AlignmentFlag.AlignCenter,
                _shorten(value, 18),
            )

    def _code_label(self) -> str:
        if not self._file_rel:
            return "代码证据待绑定"
        return f"{_shorten(self._file_rel, 13)}:{self._line or 1}"

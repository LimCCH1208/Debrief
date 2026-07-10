"""Project-to-curriculum transition overlay."""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QPropertyAnimation, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _draw_pixel_text, _pixel_text_size
from .pixel_title import apply_pixel_title


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


_SIGNAL_DIM = "#747C86"
_SIGNAL_MID = "#B9C1CA"
_SIGNAL_HOT = "#F2F5F8"


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 76))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_alpha(_SIGNAL_HOT, min(128, color.alpha() + 26)), 0.55))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = _SIGNAL_MID,
    alpha: int = 76,
    span: float = 18.0,
    inset: float = 7.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_alpha(color, alpha), 0.68)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    painter.setPen(pen)
    left = rect.left() + inset
    right = rect.right() - inset
    top = rect.top() + inset
    bottom = rect.bottom() - inset
    for sx, ex, y in (
        (left, left + span, top),
        (right, right - span, top),
        (left, left + span, bottom),
        (right, right - span, bottom),
    ):
        painter.drawLine(QPointF(sx, y), QPointF(ex, y))
    for x, sy, ey in (
        (left, top, top + span),
        (right, top, top + span),
        (left, bottom, bottom - span),
        (right, bottom, bottom - span),
    ):
        painter.drawLine(QPointF(x, sy), QPointF(x, ey))
    painter.restore()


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
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
    done: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    shadow = rect.translated(1.2, 1.6).adjusted(-2.0, -2.0, 2.0, 2.0)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 22 if active else 10 if done else 6))
    body.setColorAt(0.48, _alpha(qtone, 36 if active else 22 if done else 12))
    body.setColorAt(1.0, QColor(0, 0, 0, 142 if active else 118))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 72))
    painter.drawRect(shadow)
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_alpha(qtone, 138 if active else 86 if done else 42), 0.9))
    painter.drawRect(rect)

    corner = min(4.8, size * 0.32)
    bracket_pen = QPen(_alpha(_SIGNAL_HOT if active else qtone, 170 if active else 92 if done else 54), 0.75)
    painter.setPen(bracket_pen)
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.20), _alpha(_SIGNAL_HOT, 188))


class _TransitionPanel(QFrame):
    """Source-route handoff frame for project-to-curriculum transition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TransitionPanel")
        self.setStyleSheet("QFrame#TransitionPanel { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setBrush(QColor(theme.WORKSPACE_PANEL))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
        painter.drawRect(rect)
        _paint_corner_brackets(painter, rect, color=_SIGNAL_HOT, alpha=48, span=20, inset=8)

        top_light = QLinearGradient(QPointF(rect.left() + 18, rect.top()), QPointF(rect.right() - 18, rect.top()))
        top_light.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        top_light.setColorAt(0.24, _alpha(_SIGNAL_HOT, 48))
        top_light.setColorAt(0.58, QColor(255, 255, 255, 42))
        top_light.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 1.2), QPointF(rect.right() - 16, rect.top() + 1.2))

        painter.end()


class _HandoffStage(QFrame):
    """Quiet stage for the project handoff route."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self.setMinimumHeight(178)
        self.setAccessibleName("项目源线接入舱")
        self.setAccessibleDescription("项目源线在转场中接入复盘路线")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % math.tau
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        chamber = rect.adjusted(4, 8, -4, -8)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.7))
        painter.drawRect(chamber)
        sweep = (self._phase % math.tau) / math.tau
        beam_x = chamber.left() + chamber.width() * sweep
        beam = QLinearGradient(QPointF(beam_x - 68.0, chamber.top()), QPointF(beam_x + 68.0, chamber.top()))
        beam.setColorAt(0.0, QColor(255, 255, 255, 0))
        beam.setColorAt(0.48, _alpha(theme.ACCENT, 48))
        beam.setColorAt(0.52, QColor(246, 248, 250, 64))
        beam.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(beam), 0.9))
        painter.drawLine(QPointF(chamber.left(), chamber.top()), QPointF(chamber.right(), chamber.top()))
        painter.end()


class _SourceFieldDiagram(QWidget):
    """Project-to-project handoff rendered as one linear route."""

    _STAGES = ("MEM", "DEBT", "ROUTE", "OPEN")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._stage_index = 0
        self._previous = "PROJECT MEMORY"
        self._current = "REPLAY ROUTE"
        self.setMinimumSize(320, 160)
        self.setAccessibleName("项目源线转场图谱")
        self.setAccessibleDescription("项目记忆、知识负债和复盘路线以 source ports 接入")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def uses_source_ports(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % math.tau
        self.update()

    def set_handoff(self, previous: str, current: str) -> None:
        self._previous = previous or "PROJECT MEMORY"
        self._current = current or "REPLAY ROUTE"
        self.setAccessibleDescription(f"从 {self._previous} 接入 {self._current} 的复盘路线")
        self.update()

    def set_stage(self, index: int) -> None:
        self._stage_index = max(0, min(len(self._STAGES) - 1, int(index or 0)))
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        field = rect.adjusted(12, 18, -12, -18)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.7))
        painter.drawLine(QPointF(field.left(), field.center().y()), QPointF(field.right(), field.center().y()))

        if self._stage_index > 0:
            progress_x = field.left() + field.width() * self._stage_index / (len(self._STAGES) - 1)
            painter.setPen(QPen(QColor(theme.ACCENT), 1.1))
            painter.drawLine(QPointF(field.left(), field.center().y()), QPointF(progress_x, field.center().y()))

        for index, code in enumerate(self._STAGES):
            x = field.left() + field.width() * index / (len(self._STAGES) - 1)
            done = index < self._stage_index
            active = index == self._stage_index
            tone = QColor(theme.ACCENT if active else theme.FG if done else theme.FG_FAINT)
            tone.setAlpha(190 if active else 150 if done else 58)
            size = 5.0 if active else 3.6
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            painter.drawRect(QRectF(x - size / 2, field.center().y() - size / 2, size, size))
            code_size = _pixel_text_size(code, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(x - code_size.width() / 2, field.center().y() - 24),
                code,
                scale=1,
                color=tone,
            )

        current_x = field.left() + field.width() * self._stage_index / (len(self._STAGES) - 1)
        next_index = min(len(self._STAGES) - 1, self._stage_index + 1)
        next_x = field.left() + field.width() * next_index / (len(self._STAGES) - 1)
        pulse_t = (self._phase % math.tau) / math.tau
        pulse_x = current_x + (next_x - current_x) * pulse_t
        pulse_tone = _alpha(theme.ACCENT, 176)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pulse_tone)
        painter.drawRect(QRectF(pulse_x - 2.2, field.center().y() - 2.2, 4.4, 4.4))

        font = painter.font()
        font.setPointSize(10)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(field.left(), field.bottom() - 20, field.width() * 0.46, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._previous,
        )
        painter.drawText(
            QRectF(field.right() - field.width() * 0.46, field.bottom() - 20, field.width() * 0.46, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            self._current,
        )

        painter.end()


class _TransitionStepRail(QFrame):
    """Static four-step handoff rail with text-backed state."""

    def __init__(self, steps: list[str], parent=None):
        super().__init__(parent)
        self._steps = list(steps)
        self._index = 0
        self.setMinimumHeight(54)
        self.setAccessibleName("项目转场步骤源线")
        self.setStyleSheet("background: transparent; border: none;")
        self._sync_accessibility()

    def uses_source_ports(self) -> bool:
        return True

    def set_index(self, index: int) -> None:
        self._index = max(0, min(len(self._steps) - 1, int(index or 0)))
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        if not self._steps:
            self.setAccessibleDescription("等待项目转场")
            return
        self.setAccessibleDescription(f"{self._index + 1}/{len(self._steps)} · {self._steps[self._index]}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 6))
        field_wash.setColorAt(0.52, _alpha(_SIGNAL_MID, 7))
        field_wash.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setBrush(QBrush(field_wash))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=13)

        inner = rect.adjusted(8, 8, -8, -8)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(inner)

        if not self._steps:
            painter.end()
            return

        plot = rect.adjusted(16, 12, -16, -13)
        y = plot.center().y() - 2
        points = [
            QPointF(plot.left() + plot.width() * index / max(1, len(self._steps) - 1), y)
            for index in range(len(self._steps))
        ]
        painter.setPen(QPen(QColor(0, 0, 0, 62), 3.2))
        painter.drawLine(points[0], points[-1])
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        painter.drawLine(points[0], points[-1])
        if self._index > 0:
            progress = QLinearGradient(points[0], points[self._index])
            progress.setColorAt(0.0, _alpha(_SIGNAL_DIM, 66))
            progress.setColorAt(1.0, _alpha(_SIGNAL_HOT, 118))
            painter.setPen(QPen(QBrush(progress), 1.8))
            painter.drawLine(points[0], points[self._index])

        for index, point in enumerate(points):
            done = index < self._index
            active = index == self._index
            tone = _SIGNAL_HOT if active else (_SIGNAL_MID if done else theme.FG_FAINT)
            port_size = 14.5 if active else 11.5
            if active:
                active_field = QRectF(point.x() - 20, point.y() - 15, 40, 30)
                active_brush = QLinearGradient(active_field.topLeft(), active_field.topRight())
                active_brush.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
                active_brush.setColorAt(0.48, _alpha(_SIGNAL_HOT, 28))
                active_brush.setColorAt(1.0, _alpha(_SIGNAL_HOT, 0))
                painter.setPen(QPen(QColor(255, 255, 255, 22), 0.65))
                painter.setBrush(QBrush(active_brush))
                painter.drawRect(active_field)
            _paint_source_port(painter, point, port_size, tone, active=active, done=done)

        painter.setPen(QColor(theme.FG if self._steps else theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 12, rect.bottom() - 18, rect.width() - 24, 13),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._index + 1}/{len(self._steps)} · {self._steps[self._index]}",
        )
        painter.end()


class ProjectTransitionOverlay(QWidget):
    """A short app-shell transition from project diagnosis into the replay route."""

    _STEPS = [
        "读取项目记忆",
        "定位知识负债",
        "编排复盘路线",
        "打开复盘路线",
    ]

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("ProjectTransitionOverlay")
        self.setAccessibleName("项目复盘转场")
        self.setStyleSheet("QWidget#ProjectTransitionOverlay { background: transparent; }")
        self._step_index = 0
        self._fade_anim: QPropertyAnimation | None = None
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(520)
        self._step_timer.timeout.connect(self._advance_step)
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(80)
        self._ambient_timer.timeout.connect(self._advance_ambient)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        self._panel = _TransitionPanel()
        self._panel.setMinimumWidth(760)
        self._panel.setMaximumWidth(1120)
        self._panel.setMinimumHeight(340)
        panel_layout = QHBoxLayout(self._panel)
        panel_layout.setContentsMargins(24, 21, 22, 21)
        panel_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(9)
        eyebrow = QLabel("项目复盘转场")
        eyebrow.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; font-weight: 750; "
            "background: transparent;"
        )
        copy.addWidget(eyebrow)

        self._title = QLabel("正在接入项目")
        self._title.setWordWrap(True)
        apply_pixel_title(self._title, 18, accent_light=True)
        copy.addWidget(self._title)

        self._subtitle = QLabel("")
        self._subtitle.setWordWrap(True)
        self._subtitle.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%; "
            "background: transparent;"
        )
        copy.addWidget(self._subtitle)

        self._handoff = QLabel("")
        self._handoff.setTextFormat(Qt.TextFormat.RichText)
        self._handoff.setWordWrap(True)
        self._handoff.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 11px; "
            f"background: rgba(255,255,255,7); "
            f"border: 1px solid rgba(255,255,255,24); "
            "padding: 7px 10px;"
        )
        copy.addWidget(self._handoff)

        self._step = QLabel("")
        self._step.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 650; background: transparent;"
        )
        copy.addWidget(self._step)
        self._step_rail = _TransitionStepRail(self._STEPS)
        copy.addWidget(self._step_rail)
        copy.addStretch(1)
        panel_layout.addLayout(copy, 3)

        self._field = _SourceFieldDiagram()
        self._stage = _HandoffStage()
        stage_layout = QVBoxLayout(self._stage)
        stage_layout.setContentsMargins(5, 5, 5, 5)
        stage_layout.addWidget(self._field)
        panel_layout.addWidget(self._stage, 4)

        row = QHBoxLayout()
        row.setContentsMargins(20, 0, 20, 0)
        row.addStretch(1)
        row.addWidget(self._panel)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(1)
        self.hide()

    def uses_source_ports(self) -> bool:
        return True

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        backdrop = QLinearGradient(rect.topLeft(), rect.bottomRight())
        top = QColor(theme.BG_SURFACE)
        top.setAlpha(248)
        mid = QColor(theme.BG_PANEL)
        mid.setAlpha(240)
        backdrop.setColorAt(0.0, top)
        backdrop.setColorAt(0.44, mid)
        backdrop.setColorAt(1.0, QColor(0, 0, 0, 248))
        painter.fillRect(rect, QBrush(backdrop))
        painter.end()

    def begin(self, path: Path | str, previous_path: Path | str | None = None) -> None:
        project_path = Path(path)
        previous = Path(previous_path) if previous_path else None
        self.setGeometry(self.parentWidget().rect())
        self._step_index = 0
        self._title.setText(project_path.name or "当前项目")
        if previous and previous != project_path:
            self.setAccessibleName("项目切换复盘转场")
            self.setAccessibleDescription(f"从 {previous.name or previous} 切换到 {project_path.name or project_path}")
            self._subtitle.setText(
                "debrief 正在归档上一条复盘路线，并接入新项目。"
            )
            prev_name = escape(str(previous.name or previous))
            current_name = escape(str(project_path.name or project_path))
            self._stage.setAccessibleDescription(
                f"从 {previous.name or previous} 到 {project_path.name or project_path} 的项目源线正在接入复盘路线"
            )
            self._field.set_handoff(
                str(previous.name or previous),
                str(project_path.name or project_path),
            )
            self._handoff.setText(
                f"<span style='color:{theme.FG_FAINT}'>上一项目</span> "
                f"<b>{prev_name}</b>"
                f"<span style='color:{theme.FG_FAINT}'> &nbsp;→&nbsp; 新复盘路线 </span>"
                f"<b>{current_name}</b>"
            )
            self._handoff.show()
        else:
            self.setAccessibleName("项目复盘转场")
            self.setAccessibleDescription(f"正在接入项目 {project_path.name or project_path}")
            self._stage.setAccessibleDescription(
                f"{project_path.name or project_path} 的项目源线正在接入复盘路线"
            )
            self._field.set_handoff("项目记忆", str(project_path.name or project_path))
            self._subtitle.setText(
                "debrief 正在把 agent 记忆、代码证据和概念依赖接成一条复盘路线。"
            )
            self._handoff.hide()
        self._apply_step()
        self.show()
        self.raise_()
        if not theme.reduce_motion_enabled():
            self._fade(0.0, 1.0, 190)
            self._step_timer.start()
            self._ambient_timer.start()

    def finish(self, message: str = "复盘路线准备就绪") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        self._step_index = len(self._STEPS) - 1
        self._step.setText(message)
        if theme.reduce_motion_enabled():
            self.hide()
            return
        QTimer.singleShot(420, lambda: self._fade(1.0, 0.0, 180, hide_on_done=True))

    def abort(self, message: str = "项目接入中止") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        self._step.setText(message)
        self.hide()

    def _advance_step(self) -> None:
        self._step_index = min(self._step_index + 1, len(self._STEPS) - 1)
        self._apply_step()

    def _advance_ambient(self) -> None:
        self._ambient_phase = (self._ambient_phase + 0.035) % math.tau
        self._stage.set_animation_phase(self._ambient_phase)
        self._field.set_animation_phase(self._ambient_phase)

    def _apply_step(self) -> None:
        step = self._STEPS[self._step_index]
        self._step.setText(f"当前阶段 · {step}")
        self._step_rail.set_index(self._step_index)
        self._field.set_stage(self._step_index)

    def _fade(self, start: float, end: float, duration: int, *, hide_on_done: bool = False) -> None:
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(start)
        self.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(duration)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def _cleanup() -> None:
            self.setGraphicsEffect(None)
            if hide_on_done:
                self.hide()

        anim.finished.connect(_cleanup)
        self._fade_anim = anim
        anim.start()

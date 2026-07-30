"""Project-to-curriculum transition overlay."""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _draw_pixel_text, _pixel_text_size
from .pixel_title import apply_pixel_title


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


_SIGNAL_MID = "#B9C1CA"
_SIGNAL_HOT = "#F2F5F8"


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(pixel)


class _TransitionPanel(QFrame):
    """Open handoff band for project-to-curriculum transition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TransitionPanel")
        self.setStyleSheet("QFrame#TransitionPanel { background: transparent; border: none; }")

    def uses_open_transition_band(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        top_light = QLinearGradient(rect.topLeft(), rect.topRight())
        top_light.setColorAt(0.0, _alpha(_SIGNAL_HOT, 0))
        top_light.setColorAt(0.16, _alpha(_SIGNAL_HOT, 34))
        top_light.setColorAt(0.64, QColor(186, 224, 244, 17))
        top_light.setColorAt(1.0, _alpha(_SIGNAL_MID, 0))
        painter.setPen(QPen(QBrush(top_light), 0.72))
        painter.drawLine(rect.topLeft(), rect.topRight())

        bottom_light = QLinearGradient(rect.bottomLeft(), rect.bottomRight())
        bottom_light.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_light.setColorAt(0.32, QColor(255, 255, 255, 11))
        bottom_light.setColorAt(0.78, QColor(186, 224, 244, 7))
        bottom_light.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_light), 0.52))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        painter.end()


class _HandoffStage(QFrame):
    """Open stage carrying the project handoff route."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self.setMinimumHeight(96)
        self.setAccessibleName("项目源线接入舱")
        self.setAccessibleDescription("项目源线在转场中接入复盘路线")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_stage(self) -> bool:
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
        return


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
        self.setMinimumSize(320, 108)
        self.setAccessibleName("项目源线转场图谱")
        self.setAccessibleDescription("项目记忆、知识负债和复盘路线以线性节点接入")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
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
        parent.installEventFilter(self)
        self.setObjectName("ProjectTransitionOverlay")
        self.setAccessibleName("项目复盘转场")
        self.setStyleSheet("QWidget#ProjectTransitionOverlay { background: transparent; }")
        self._step_index = 0
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(520)
        self._step_timer.timeout.connect(self._advance_step)
        self._finish_timer = QTimer(self)
        self._finish_timer.setSingleShot(True)
        self._finish_timer.setInterval(600)
        self._finish_timer.timeout.connect(self.hide)
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(80)
        self._ambient_timer.timeout.connect(self._advance_ambient)

        root = QVBoxLayout(self)
        root.setContentsMargins(44, 0, 44, 0)
        root.addStretch(1)

        self._panel = _TransitionPanel()
        self._panel.setMinimumWidth(0)
        self._panel.setMaximumWidth(1280)
        self._panel.setMinimumHeight(320)
        self._panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        panel_layout = QVBoxLayout(self._panel)
        panel_layout.setContentsMargins(12, 24, 12, 20)
        panel_layout.setSpacing(12)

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
        apply_pixel_title(self._title, 22, accent_light=True)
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
            "background: transparent; border: none; "
            "border-top: 1px solid rgba(255,255,255,18); "
            "padding: 7px 0 0 0;"
        )
        copy.addWidget(self._handoff)

        self._step = QLabel("")
        self._step.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 650; background: transparent;"
        )
        copy.addWidget(self._step)
        panel_layout.addLayout(copy)

        self._field = _SourceFieldDiagram()
        self._stage = _HandoffStage()
        stage_layout = QVBoxLayout(self._stage)
        stage_layout.setContentsMargins(0, 2, 0, 2)
        stage_layout.addWidget(self._field)
        panel_layout.addWidget(self._stage, 1)

        root.addWidget(self._panel)
        root.addStretch(1)
        self.hide()

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_transition_canvas(self) -> bool:
        return True

    def uses_flat_black_field(self) -> bool:
        return True

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        if self._finish_timer.isActive():
            self._finish_timer.stop()
        super().hideEvent(event)

    def eventFilter(self, watched, event):  # noqa: N802 - Qt override
        if watched is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.parentWidget().rect())
        return super().eventFilter(watched, event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(3, 4, 5, 252))

        for ratio, alpha in ((0.24, 8), (0.74, 5)):
            y = rect.top() + rect.height() * ratio
            scan = QLinearGradient(QPointF(rect.left(), y), QPointF(rect.right(), y))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.22, QColor(235, 241, 244, alpha))
            scan.setColorAt(0.72, QColor(174, 231, 255, max(1, alpha // 2)))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.45))
            painter.drawLine(QPointF(rect.left() + 24, y), QPointF(rect.right() - 24, y))
        painter.end()

    def begin(self, path: Path | str, previous_path: Path | str | None = None) -> None:
        project_path = Path(path)
        previous = Path(previous_path) if previous_path else None
        self.setGeometry(self.parentWidget().rect())
        self._step_index = 0
        self._title.setText(project_path.name or "当前项目")
        apply_pixel_title(self._title, 22, accent_light=True)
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
        if self._finish_timer.isActive():
            self._finish_timer.stop()
        self.show()
        self.raise_()
        if not theme.reduce_motion_enabled():
            self._step_timer.start()
            self._ambient_timer.start()

    def finish(self, message: str = "复盘路线准备就绪") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        self._apply_ready(message)
        if theme.reduce_motion_enabled():
            self.hide()
            return
        self._finish_timer.start()

    def set_progress(self, message: str) -> None:
        """Show the import worker's real phase instead of a decorative timer."""
        text = str(message or "").strip()
        if not text or not self.isVisible():
            return
        if self._step_timer.isActive():
            self._step_timer.stop()
        if "扫描项目" in text:
            self._step_index = 0
        elif "学习概念" in text:
            self._step_index = 1
        elif "Agent" in text:
            self._step_index = 2
        elif "课程索引" in text:
            self._step_index = 3
        self._field.set_stage(self._step_index)
        self._step.setText(text)
        self.setAccessibleDescription(f"{text} · {self._field._current}")

    def _apply_ready(self, message: str = "复盘路线准备就绪") -> None:
        self._step_index = len(self._STEPS) - 1
        self._field.set_stage(self._step_index)
        self._subtitle.setText("项目证据、知识负债和复盘节点已经接入，可以开始复盘。")
        self._step.setText(message)
        self.setAccessibleDescription(f"{message} · {self._field._current}")

    def abort(self, message: str = "项目接入中止") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        if self._finish_timer.isActive():
            self._finish_timer.stop()
        self._step.setText(message)
        self.hide()

    def _advance_step(self) -> None:
        self._step_index = min(self._step_index + 1, len(self._STEPS) - 1)
        self._apply_step()

    def _advance_ambient(self) -> None:
        self._ambient_phase = (self._ambient_phase + 0.035) % math.tau
        self._field.set_animation_phase(self._ambient_phase)

    def _apply_step(self) -> None:
        step = self._STEPS[self._step_index]
        self._step.setText(f"当前阶段 · {step}")
        self._field.set_stage(self._step_index)

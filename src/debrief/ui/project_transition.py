"""Project-to-curriculum transition overlay."""
from __future__ import annotations

import math
from html import escape
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QPropertyAnimation, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme
from .debt_map import DebtMapWidget


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class _TransitionPanel(QFrame):
    """Material handoff slab for project-to-curriculum transition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TransitionPanel")
        self.setStyleSheet("QFrame#TransitionPanel { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 56))
        painter.drawRoundedRect(rect.adjusted(16, -7, -10, 11), theme.RADIUS_LG + 2, theme.RADIUS_LG + 2)
        painter.setBrush(QColor(0, 0, 0, 100))
        painter.drawRoundedRect(rect.adjusted(4, 8, -4, 5), theme.RADIUS_LG + 3, theme.RADIUS_LG + 3)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 14))
        material.setColorAt(0.24, _alpha(theme.ACCENT, 24))
        material.setColorAt(0.58, QColor(25, 29, 33, 238))
        material.setColorAt(1.0, QColor(0, 0, 0, 48))
        painter.setBrush(QBrush(material))
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        inset = rect.adjusted(7, 7, -7, -7)
        glass = QLinearGradient(inset.topLeft(), inset.bottomRight())
        glass.setColorAt(0.0, QColor(255, 255, 255, 7))
        glass.setColorAt(0.48, _alpha(theme.ACCENT_CYAN, 10))
        glass.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.8))
        painter.setBrush(QBrush(glass))
        painter.drawRoundedRect(inset, theme.RADIUS_LG - 1, theme.RADIUS_LG - 1)

        top_light = QLinearGradient(QPointF(rect.left() + 18, rect.top()), QPointF(rect.right() - 18, rect.top()))
        top_light.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        top_light.setColorAt(0.24, _alpha(theme.ACCENT, 72))
        top_light.setColorAt(0.58, QColor(255, 255, 255, 42))
        top_light.setColorAt(1.0, _alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 1.2), QPointF(rect.right() - 16, rect.top() + 1.2))

        side = QLinearGradient(QPointF(rect.left(), rect.top() + 22), QPointF(rect.left(), rect.bottom() - 22))
        side.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        side.setColorAt(0.5, _alpha(theme.ACCENT, 112))
        side.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(side))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 24, 2, rect.height() - 48), 1, 1)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        floor = QRectF(rect.left() + rect.width() * 0.35, rect.bottom() - 70, rect.width() * 0.56, 50)
        vanishing = QPointF(rect.left() + rect.width() * 0.62, rect.top() + 22)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 4), 0.8))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(126, 174, 211, 9), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        beam = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.40, rect.center().y()),
            QPointF(rect.right() - 26, rect.center().y()),
        )
        beam.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        beam.setColorAt(0.48, _alpha(theme.ACCENT, 32))
        beam.setColorAt(1.0, _alpha(theme.ACCENT_MINT, 0))
        painter.setPen(QPen(QBrush(beam), 1.0))
        painter.drawLine(
            QPointF(rect.left() + rect.width() * 0.42, rect.center().y() + 6),
            QPointF(rect.right() - 32, rect.center().y() - 26),
        )
        painter.end()


class _HandoffStage(QFrame):
    """Restrained holographic stage for the project repair graph."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(42)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumHeight(220)
        self.setAccessibleName("项目修复图谱投影舱")
        self.setAccessibleDescription("项目知识负债图谱在转场中接入课程 cockpit")
        self.setStyleSheet("background: transparent; border: none;")

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % math.tau
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.045) % math.tau
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        chamber = rect.adjusted(4, 8, -4, -8)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 44))
        painter.drawRoundedRect(chamber.adjusted(5, 8, -3, 7), theme.RADIUS_LG + 3, theme.RADIUS_LG + 3)

        pane = QLinearGradient(chamber.topLeft(), chamber.bottomRight())
        pane.setColorAt(0.0, QColor(255, 255, 255, 12))
        pane.setColorAt(0.28, _alpha(theme.ACCENT_CYAN, 22))
        pane.setColorAt(0.74, QColor(255, 255, 255, 4))
        pane.setColorAt(1.0, QColor(0, 0, 0, 34))
        painter.setBrush(QBrush(pane))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawRoundedRect(chamber, theme.RADIUS_LG, theme.RADIUS_LG)

        inner = chamber.adjusted(10, 10, -10, -10)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for layer, lift in enumerate((0, 14, 28)):
            alpha = 24 - layer * 6
            layer_rect = inner.adjusted(layer * 10, lift, -layer * 10, -lift * 0.24)
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawRoundedRect(layer_rect, theme.RADIUS_MD, theme.RADIUS_MD)

        floor = QRectF(inner.left() + inner.width() * 0.05, inner.bottom() - 52, inner.width() * 0.90, 44)
        vanish = QPointF(inner.center().x(), inner.top() + 18)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 3), 0.75))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(_alpha(theme.ACCENT_CYAN, 9), 0.75))
            painter.drawLine(QPointF(x, floor.bottom()), vanish)

        pulse = (1 + math.sin(self._phase * 1.4)) / 2
        scan_y = inner.top() + inner.height() * (0.24 + 0.46 * ((self._phase / math.tau) % 1.0))
        scan = QLinearGradient(QPointF(inner.left() + 20, scan_y), QPointF(inner.right() - 20, scan_y))
        scan.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        scan.setColorAt(0.35, _alpha(theme.ACCENT, 18 + int(pulse * 24)))
        scan.setColorAt(0.62, QColor(255, 255, 255, 18 + int(pulse * 18)))
        scan.setColorAt(1.0, _alpha(theme.ACCENT_MINT, 0))
        painter.setPen(QPen(QBrush(scan), 1.2))
        painter.drawLine(QPointF(inner.left() + 20, scan_y), QPointF(inner.right() - 20, scan_y - 12))

        stitch_path = QPainterPath()
        start = QPointF(inner.left() + 22, inner.top() + inner.height() * 0.62)
        stitch_path.moveTo(start)
        for index in range(1, 6):
            x = inner.left() + inner.width() * index / 5
            y = inner.top() + inner.height() * (0.50 + math.sin(index * 0.9 + self._phase) * 0.055)
            stitch_path.lineTo(QPointF(x, y))
        stitch_grad = QLinearGradient(inner.topLeft(), inner.topRight())
        stitch_grad.setColorAt(0.0, _alpha(theme.ACCENT_MINT, 0))
        stitch_grad.setColorAt(0.52, _alpha(theme.ACCENT, 38))
        stitch_grad.setColorAt(1.0, _alpha(theme.ACCENT_MINT, 8))
        painter.setPen(QPen(QBrush(stitch_grad), 1.0))
        painter.drawPath(stitch_path)

        painter.setPen(QPen(QColor(255, 255, 255, 11), 0.8))
        painter.drawLine(chamber.topLeft() + QPointF(18, 4), chamber.topRight() + QPointF(-18, 4))
        painter.end()


class _TransitionStepRail(QFrame):
    """Static four-step handoff rail with text-backed state."""

    def __init__(self, steps: list[str], parent=None):
        super().__init__(parent)
        self._steps = list(steps)
        self._index = 0
        self.setMinimumHeight(54)
        self.setAccessibleName("项目转场步骤轨道")
        self.setStyleSheet("background: transparent; border: none;")
        self._sync_accessibility()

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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.52, _alpha(theme.ACCENT, 14))
        material.setColorAt(1.0, QColor(0, 0, 0, 22))
        painter.setBrush(QBrush(material))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        inner = rect.adjusted(8, 8, -8, -8)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inner, theme.RADIUS_MD, theme.RADIUS_MD)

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
            progress.setColorAt(0.0, _alpha(theme.ACCENT_MINT, 70))
            progress.setColorAt(1.0, _alpha(theme.ACCENT, 118))
            painter.setPen(QPen(QBrush(progress), 1.8))
            painter.drawLine(points[0], points[self._index])

        for index, point in enumerate(points):
            done = index < self._index
            active = index == self._index
            tone = theme.ACCENT if active else (theme.STATUS_MASTERED if done else theme.FG_FAINT)
            radius = 6.2 if active else 4.8
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 54))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 1.8), radius + 3.0, radius + 2.8)
            if active:
                painter.setBrush(_alpha(theme.ACCENT, 20))
                painter.drawEllipse(point, radius + 8.4, radius + 8.4)
            node = QLinearGradient(QPointF(point.x() - radius, point.y() - radius), QPointF(point.x() + radius, point.y() + radius))
            node.setColorAt(0.0, QColor(255, 255, 255, 48 if active else 24))
            node.setColorAt(0.55, QColor(tone))
            node.setColorAt(1.0, QColor(0, 0, 0, 70))
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(QColor(tone), 1.0))
            painter.drawEllipse(point, radius, radius)

        painter.setPen(QColor(theme.FG if self._steps else theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 12, rect.bottom() - 18, rect.width() - 24, 13),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._index + 1}/{len(self._steps)} · {self._steps[self._index]}",
        )
        painter.end()


class ProjectTransitionOverlay(QWidget):
    """A short app-shell transition from project diagnosis into lesson cockpit."""

    _STEPS = [
        "读取项目记忆",
        "定位知识负债",
        "生成修复路径",
        "进入课程 cockpit",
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

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        self._panel = _TransitionPanel()
        self._panel.setMaximumWidth(820)
        panel_layout = QHBoxLayout(self._panel)
        panel_layout.setContentsMargins(24, 21, 22, 21)
        panel_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(9)
        eyebrow = QLabel("项目复盘转场")
        eyebrow.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 750; "
            "background: transparent;"
        )
        copy.addWidget(eyebrow)

        self._title = QLabel("正在接入项目")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 760; "
            "background: transparent;"
        )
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
            f"background: rgba(255,255,255,12); "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 7px 10px;"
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

        self._map = DebtMapWidget(
            {"path": 5, "concept": 4, "test": 3, "arch": 4, "dep": 3},
            compact=False,
            hero=True,
        )
        self._map.setAccessibleName("项目导入知识负债转场图谱")
        self._stage = _HandoffStage()
        stage_layout = QVBoxLayout(self._stage)
        stage_layout.setContentsMargins(5, 5, 5, 5)
        stage_layout.addWidget(self._map)
        panel_layout.addWidget(self._stage, 4)

        row = QHBoxLayout()
        row.setContentsMargins(20, 0, 20, 0)
        row.addStretch(1)
        row.addWidget(self._panel)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(1)
        self.hide()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        backdrop = QLinearGradient(rect.topLeft(), rect.bottomRight())
        backdrop.setColorAt(0.0, QColor(12, 13, 15, 242))
        backdrop.setColorAt(0.44, QColor(18, 21, 24, 236))
        backdrop.setColorAt(1.0, QColor(5, 6, 8, 244))
        painter.fillRect(rect, QBrush(backdrop))

        horizon = rect.center().y() + rect.height() * 0.17
        band = QPainterPath()
        band.moveTo(rect.left() + rect.width() * 0.06, horizon + 12)
        band.lineTo(rect.right() - rect.width() * 0.05, horizon - 24)
        band.lineTo(rect.right() - rect.width() * 0.08, horizon + 4)
        band.lineTo(rect.left() + rect.width() * 0.08, horizon + 42)
        band.closeSubpath()
        band_brush = QLinearGradient(QPointF(rect.left(), horizon), QPointF(rect.right(), horizon))
        band_brush.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        band_brush.setColorAt(0.42, _alpha(theme.ACCENT_CYAN, 13))
        band_brush.setColorAt(0.78, QColor(255, 255, 255, 9))
        band_brush.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(band_brush))
        painter.drawPath(band)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        horizon_grad = QLinearGradient(QPointF(rect.left(), horizon), QPointF(rect.right(), horizon))
        horizon_grad.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        horizon_grad.setColorAt(0.52, _alpha(theme.ACCENT, 30))
        horizon_grad.setColorAt(1.0, _alpha(theme.ACCENT_MINT, 0))
        painter.setPen(QPen(QBrush(horizon_grad), 0.9))
        painter.drawLine(QPointF(rect.left() + rect.width() * 0.08, horizon), QPointF(rect.right() - rect.width() * 0.08, horizon - 28))

        floor = QRectF(rect.left() + rect.width() * 0.06, rect.bottom() - 160, rect.width() * 0.88, 92)
        vanishing = QPointF(rect.center().x() + rect.width() * 0.02, rect.center().y() - 112)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(6):
            y = floor.top() + floor.height() * row / 5
            painter.setPen(QPen(QColor(255, 255, 255, 4 + row * 2), 0.75))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(11):
            x = floor.left() + floor.width() * index / 10
            painter.setPen(QPen(QColor(126, 174, 211, 6), 0.75))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)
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
                "debrief 正在收束上一条修复路径, 并把新项目接到课程 cockpit。"
            )
            prev_name = escape(str(previous.name or previous))
            current_name = escape(str(project_path.name or project_path))
            self._stage.setAccessibleDescription(
                f"从 {previous.name or previous} 到 {project_path.name or project_path} 的项目知识负债图谱正在接入课程 cockpit"
            )
            self._handoff.setText(
                f"<span style='color:{theme.FG_FAINT}'>上一项目</span> "
                f"<b>{prev_name}</b>"
                f"<span style='color:{theme.FG_FAINT}'> &nbsp;→&nbsp; 新修复路径 </span>"
                f"<b>{current_name}</b>"
            )
            self._handoff.show()
        else:
            self.setAccessibleName("项目复盘转场")
            self.setAccessibleDescription(f"正在接入项目 {project_path.name or project_path}")
            self._stage.setAccessibleDescription(
                f"{project_path.name or project_path} 的项目知识负债图谱正在接入课程 cockpit"
            )
            self._subtitle.setText(
                "debrief 正在把 agent 记忆、代码入口和概念依赖接到同一条学习路径。"
            )
            self._handoff.hide()
        self._apply_step()
        self.show()
        self.raise_()
        if not theme.reduce_motion_enabled():
            self._fade(0.0, 1.0, 190)
            self._step_timer.start()

    def finish(self, message: str = "课程 cockpit 准备就绪") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        self._step_index = len(self._STEPS) - 1
        self._step.setText(message)
        if theme.reduce_motion_enabled():
            self.hide()
            return
        QTimer.singleShot(420, lambda: self._fade(1.0, 0.0, 180, hide_on_done=True))

    def abort(self, message: str = "项目接入中止") -> None:
        if self._step_timer.isActive():
            self._step_timer.stop()
        self._step.setText(message)
        self.hide()

    def _advance_step(self) -> None:
        self._step_index = min(self._step_index + 1, len(self._STEPS) - 1)
        self._apply_step()

    def _apply_step(self) -> None:
        step = self._STEPS[self._step_index]
        self._step.setText(f"当前阶段 · {step}")
        self._step_rail.set_index(self._step_index)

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

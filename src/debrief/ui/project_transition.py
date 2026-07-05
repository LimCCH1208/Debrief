"""Project-to-curriculum transition overlay."""
from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import QEasingCurve, Qt, QPropertyAnimation, QTimer
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme
from .debt_map import DebtMapWidget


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
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName("项目复盘转场")
        self.setStyleSheet(
            f"QWidget#ProjectTransitionOverlay {{ background: rgba(16,17,19,226); }}"
        )
        self._step_index = 0
        self._fade_anim: QPropertyAnimation | None = None
        self._step_timer = QTimer(self)
        self._step_timer.setInterval(520)
        self._step_timer.timeout.connect(self._advance_step)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addStretch(1)

        self._panel = QFrame()
        self._panel.setObjectName("TransitionPanel")
        self._panel.setMaximumWidth(760)
        self._panel.setStyleSheet(
            f"QFrame#TransitionPanel {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_HOT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
        panel_layout = QHBoxLayout(self._panel)
        panel_layout.setContentsMargins(22, 20, 22, 20)
        panel_layout.setSpacing(22)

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
            f"background: {theme.BG_ELEVATED}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 7px 10px;"
        )
        copy.addWidget(self._handoff)

        self._step = QLabel("")
        self._step.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 650; "
            f"background: {theme.BG_ELEVATED}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-left: 3px solid {theme.ACCENT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 9px 11px;"
        )
        copy.addWidget(self._step)
        copy.addStretch(1)
        panel_layout.addLayout(copy, 3)

        self._map = DebtMapWidget(
            {"path": 5, "concept": 4, "test": 3, "arch": 4, "dep": 3},
            compact=False,
            hero=True,
        )
        self._map.setAccessibleName("项目导入知识负债转场星图")
        panel_layout.addWidget(self._map, 4)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self._panel)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(1)
        self.hide()

    def begin(self, path: Path | str, previous_path: Path | str | None = None) -> None:
        project_path = Path(path)
        previous = Path(previous_path) if previous_path else None
        self.setGeometry(self.parentWidget().rect())
        self._step_index = 0
        self._title.setText(project_path.name or "当前项目")
        if previous and previous != project_path:
            self.setAccessibleName("项目切换复盘转场")
            self._subtitle.setText(
                "debrief 正在收束上一条修复路径, 并把新项目接到课程 cockpit。"
            )
            prev_name = escape(str(previous.name or previous))
            current_name = escape(str(project_path.name or project_path))
            self._handoff.setText(
                f"<span style='color:{theme.FG_FAINT}'>上一项目</span> "
                f"<b>{prev_name}</b>"
                f"<span style='color:{theme.FG_FAINT}'> &nbsp;→&nbsp; 新修复路径 </span>"
                f"<b>{current_name}</b>"
            )
            self._handoff.show()
        else:
            self.setAccessibleName("项目复盘转场")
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
        self._step.setText(f"{self._step_index + 1}/{len(self._STEPS)} · {step}")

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

"""Step 2h: 首次进课程页的引导蒙层 — 3 步告诉用户怎么用.

效果:
- 黑色半透明遮罩盖在 CurriculumView 上
- 当前 step 高亮一个"目标区域"(挖洞 + 描边)
- 旁边浮一个 tooltip 框说明 + [下一步 → / 跳过] 按钮
- 关掉一次后写入 %APPDATA%/debrief/onboarding_seen.json, 后续不再弹
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)

from . import theme
from .icon_loader import load_icon


_FLAG_NAME = "curriculum_v1"


def _flag_path() -> Path:
    root = Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    root.mkdir(parents=True, exist_ok=True)
    return root / "onboarding_seen.json"


def has_seen() -> bool:
    p = _flag_path()
    if not p.exists():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return bool(data.get(_FLAG_NAME))
    except (OSError, json.JSONDecodeError):
        return False


def mark_seen() -> None:
    p = _flag_path()
    try:
        data = {}
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        data[_FLAG_NAME] = True
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class _TooltipBox(QFrame):
    """蒙层上浮起来的解说气泡."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("OnboardingTooltip")
        self.setAccessibleName("课程页新手引导")
        self.setFixedWidth(392)
        self.setStyleSheet(
            f"QFrame#OnboardingTooltip {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_HOT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(18, 16, 18, 14)
        self._v.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        icon = QLabel()
        icon.setFixedSize(28, 28)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        try:
            icon.setPixmap(load_icon("book", 16, theme.ACCENT).pixmap(16, 16))
        except Exception:
            icon.setText("")
        icon.setStyleSheet(
            f"background: {theme.ACCENT_SOFT}; border: 1px solid {theme.BORDER_SOFT}; "
            "border-radius: 14px;"
        )
        top.addWidget(icon)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        self._scope_label = QLabel("课程导览")
        self._scope_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 700; "
            "background: transparent;"
        )
        title_box.addWidget(self._scope_label)
        self._step_label = QLabel("")
        self._step_label.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 650; "
            "background: transparent;"
        )
        title_box.addWidget(self._step_label)
        top.addLayout(title_box, 1)
        self._v.addLayout(top)

        self._rail = QHBoxLayout()
        self._rail.setContentsMargins(0, 0, 0, 0)
        self._rail.setSpacing(6)
        self._segments: list[QFrame] = []
        for _ in range(3):
            segment = QFrame()
            segment.setFixedHeight(3)
            segment.setStyleSheet(
                f"background: {theme.BORDER_SOFT}; border: none; "
                f"border-radius: {theme.RADIUS_SM}px;"
            )
            self._rail.addWidget(segment, 1)
            self._segments.append(segment)
        self._v.addLayout(self._rail)

        self._title_label = QLabel("")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 16px; font-weight: 750; "
            "background: transparent;"
        )
        self._title_label.setWordWrap(True)
        self._v.addWidget(self._title_label)

        self._desc_label = QLabel("")
        self._desc_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 13px; line-height: 150%; "
            "background: transparent;"
        )
        self._desc_label.setWordWrap(True)
        self._v.addWidget(self._desc_label)

        btn_row = QHBoxLayout()
        self._skip_btn = QPushButton("跳过")
        self._skip_btn.setAccessibleName("跳过新手引导")
        self._skip_btn.setStyleSheet(theme.SECONDARY_BTN_QSS)
        btn_row.addWidget(self._skip_btn)
        btn_row.addStretch(1)
        self._next_btn = QPushButton("下一步")
        self._next_btn.setAccessibleName("下一步新手引导")
        try:
            self._next_btn.setIcon(load_icon("play-circle", 14, "white"))
        except Exception:
            pass
        self._next_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
        btn_row.addWidget(self._next_btn)
        self._v.addLayout(btn_row)

    def set_step(self, current: int, total: int, title: str, desc: str,
                 is_last: bool) -> None:
        total = max(1, int(total or 1))
        while len(self._segments) < total:
            segment = QFrame()
            segment.setFixedHeight(3)
            self._rail.addWidget(segment, 1)
            self._segments.append(segment)
        while len(self._segments) > total:
            segment = self._segments.pop()
            self._rail.removeWidget(segment)
            segment.setParent(None)
            segment.deleteLater()
        self._step_label.setText(f"{current}/{total} · 修复路径定位")
        self._title_label.setText(title)
        self._desc_label.setText(desc)
        self._next_btn.setText("开始复盘" if is_last else "继续")
        for index, segment in enumerate(self._segments):
            active = index < current
            color = theme.ACCENT if active else theme.BORDER_SOFT
            segment.setStyleSheet(
                f"background: {color}; border: none; "
                f"border-radius: {theme.RADIUS_SM}px;"
            )


class OnboardingOverlay(QWidget):
    """覆盖 parent 的 onboarding 蒙层. 用 set_steps([{title,desc,target_fn}]) 配步骤."""

    finished = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAutoFillBackground(False)
        self._steps: list[dict] = []
        self._current = 0
        self._target_rect: QRect | None = None

        self._tooltip = _TooltipBox(self)
        self._tooltip._skip_btn.clicked.connect(self._on_skip)
        self._tooltip._next_btn.clicked.connect(self._on_next)
        self._tooltip.adjustSize()
        self._step_anim: QPropertyAnimation | None = None

        self._reposition()

    def set_steps(self, steps: list[dict]) -> None:
        """steps = [{title, desc, target_fn: callable -> QWidget|None}, ...].
        target_fn 返回 None 时, 当前 step 不挖洞, tooltip 居中."""
        self._steps = steps
        self._current = 0
        self._show_current()

    def _show_current(self) -> None:
        if not self._steps or self._current >= len(self._steps):
            self._finish()
            return
        step = self._steps[self._current]
        self._tooltip.set_step(
            current=self._current + 1, total=len(self._steps),
            title=step.get("title", ""), desc=step.get("desc", ""),
            is_last=(self._current == len(self._steps) - 1),
        )
        self._tooltip.adjustSize()
        target_fn = step.get("target_fn")
        if target_fn:
            try:
                target = target_fn()
            except Exception:
                target = None
        else:
            target = None
        if target is not None and target.isVisible():
            # Overlay covers the parent, so parent coordinates and overlay
            # coordinates match even when the target is a sibling widget.
            parent_widget = self.parent() if isinstance(self.parent(), QWidget) else None
            top_left = target.mapTo(parent_widget, QPoint(0, 0)) if parent_widget else QPoint(0, 0)
            self._target_rect = QRect(top_left, target.size())
        else:
            self._target_rect = None
        self._reposition()
        self._animate_tooltip()
        self.update()

    def _reposition(self) -> None:
        parent = self.parent()
        if isinstance(parent, QWidget):
            self.setGeometry(parent.rect())
        # tooltip 位置: 紧贴 target 右侧, 没有 target 时居中
        margin = 24
        if self._target_rect is not None:
            tw = self._tooltip.width()
            th = self._tooltip.height()
            # 优先放在 target 右边
            x = self._target_rect.right() + margin
            y = self._target_rect.top()
            # 右边放不下 → 放下边
            if x + tw > self.width() - margin:
                x = max(margin, self._target_rect.left())
                y = self._target_rect.bottom() + margin
                if y + th > self.height() - margin:
                    y = max(margin, self._target_rect.top() - th - margin)
            x = max(margin, min(x, self.width() - tw - margin))
            y = max(margin, min(y, self.height() - th - margin))
            self._tooltip.move(x, y)
        else:
            x = (self.width() - self._tooltip.width()) // 2
            y = (self.height() - self._tooltip.height()) // 2
            self._tooltip.move(max(0, x), max(0, y))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        # 重新计算 target 在新尺寸下的位置 + 重新放 tooltip
        if self._steps and self._current < len(self._steps):
            self._show_current()

    def paintEvent(self, ev) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        full = self.rect()
        overlay = QLinearGradient(full.topLeft(), full.bottomRight())
        overlay.setColorAt(0.0, QColor(16, 17, 19, 224))
        overlay.setColorAt(0.55, QColor(16, 17, 19, 208))
        overlay.setColorAt(1.0, QColor(16, 17, 19, 226))
        if self._target_rect is None:
            painter.fillRect(full, QBrush(overlay))
            return
        path = QPainterPath()
        path.addRect(full)
        cutout = QPainterPath()
        pad = 8
        hole = self._target_rect.adjusted(-pad, -pad, pad, pad)
        cutout.addRoundedRect(hole, 8, 8)
        path = path.subtracted(cutout)
        painter.fillPath(path, QBrush(overlay))
        painter.setPen(QPen(QColor(theme.DEBT_PRIMARY), 2))
        painter.drawRoundedRect(hole, 8, 8)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1))
        painter.drawRoundedRect(hole.adjusted(-4, -4, 4, 4), 10, 10)
        painter.setPen(QPen(QColor(theme.ACCENT), 1))
        scan = hole.adjusted(8, 8, -8, -8)
        painter.drawLine(scan.topLeft(), scan.topRight())

    def _animate_tooltip(self) -> None:
        if theme.reduce_motion_enabled():
            self._tooltip.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(self._tooltip)
        effect.setOpacity(0.0)
        self._tooltip.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(180)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self._tooltip.setGraphicsEffect(None))
        self._step_anim = anim
        anim.start()

    def _on_next(self) -> None:
        self._current += 1
        if self._current >= len(self._steps):
            self._finish()
        else:
            self._show_current()

    def _on_skip(self) -> None:
        self._finish()

    def _finish(self) -> None:
        mark_seen()
        self.finished.emit()
        self.hide()
        self.deleteLater()

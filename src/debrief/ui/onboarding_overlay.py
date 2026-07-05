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

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme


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
        self.setStyleSheet(
            f"_TooltipBox {{ background: {theme.BG_PANEL}; "
            f"border: 2px solid {theme.ACCENT}; border-radius: 6px; padding: 14px; }}"
        )
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(16, 14, 16, 12)
        self._v.setSpacing(10)

        self._step_label = QLabel("")
        self._step_label.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 700; letter-spacing: 2px;"
        )
        self._v.addWidget(self._step_label)

        self._title_label = QLabel("")
        self._title_label.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 600;")
        self._title_label.setWordWrap(True)
        self._v.addWidget(self._title_label)

        self._desc_label = QLabel("")
        self._desc_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px;")
        self._desc_label.setWordWrap(True)
        self._v.addWidget(self._desc_label)

        btn_row = QHBoxLayout()
        self._skip_btn = QPushButton("跳过")
        self._skip_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {theme.FG_DIM}; "
            f"border: none; padding: 4px 10px; }}"
            f"QPushButton:hover {{ color: {theme.FG}; }}"
        )
        btn_row.addWidget(self._skip_btn)
        btn_row.addStretch(1)
        self._next_btn = QPushButton("下一步 →")
        self._next_btn.setStyleSheet(
            f"QPushButton {{ background: {theme.ACCENT_ACTION}; color: white; "
            f"border: 1px solid {theme.FOCUS_RING}; border-radius: 6px; "
            f"padding: 6px 16px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {theme.ACCENT_ACTION_HOVER}; }}"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        btn_row.addWidget(self._next_btn)
        self._v.addLayout(btn_row)

    def set_step(self, current: int, total: int, title: str, desc: str,
                 is_last: bool) -> None:
        self._step_label.setText(f"第 {current}/{total} 步")
        self._title_label.setText(title)
        self._desc_label.setText(desc)
        self._next_btn.setText("完成 ✓" if is_last else "下一步 →")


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
            # 计算 target 在 overlay 自己坐标系里的 rect
            top_left = target.mapTo(self, QPoint(0, 0))
            self._target_rect = QRect(top_left, target.size())
        else:
            self._target_rect = None
        self._reposition()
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
        # 半透明黑底
        full = self.rect()
        if self._target_rect is None:
            painter.fillRect(full, QColor(0, 0, 0, 200))
            return
        # 用 path 挖洞: 全屏 minus target_rect
        path = QPainterPath()
        path.addRect(full)
        # 圆角洞
        cutout = QPainterPath()
        pad = 6
        hole = self._target_rect.adjusted(-pad, -pad, pad, pad)
        cutout.addRoundedRect(hole, 8, 8)
        path = path.subtracted(cutout)
        painter.fillPath(path, QColor(0, 0, 0, 200))
        # target 描边 — 亮蓝色
        pen = painter.pen()
        pen.setColor(QColor(0, 122, 204, 255))
        pen.setWidth(3)
        painter.setPen(pen)
        painter.drawRoundedRect(hole, 8, 8)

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

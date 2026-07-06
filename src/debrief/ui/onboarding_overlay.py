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

import math

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size


_FLAG_NAME = "curriculum_v1"
_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_SEGMENT_ACTIVE = _NODE_HOT
_SEGMENT_IDLE = "rgba(255,255,255,18)"

def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 20,
    corner: float = 14.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.72))
    painter.drawLine(QPointF(rect.left(), rect.top() + corner), QPointF(rect.left(), rect.top()))
    painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), QPointF(rect.right(), rect.top()))
    painter.drawLine(QPointF(rect.right(), rect.top()), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), QPointF(rect.left(), rect.bottom()))
    painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), QPointF(rect.right(), rect.bottom()))
    painter.drawLine(QPointF(rect.right(), rect.bottom() - corner), QPointF(rect.right(), rect.bottom()))


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 34) -> None:
    signal = QLinearGradient(
        QPointF(rect.left() + 18, rect.top() + 1.2),
        QPointF(rect.right() - 18, rect.top() + 1.2),
    )
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))


class _GuideGlyph(QFrame):
    """Small vector beacon for the onboarding guide."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.setAccessibleName("导览信标")
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 18))
        material.setColorAt(0.58, QColor(0, 0, 0, 8))
        material.setColorAt(1.0, QColor(0, 0, 0, 50))
        painter.setPen(QPen(_alpha(_NODE_MID, 72), 1))
        painter.setBrush(QBrush(material))
        painter.drawEllipse(rect)

        center = rect.center()
        points = [
            QPointF(rect.left() + 8, rect.bottom() - 9),
            QPointF(center.x(), rect.top() + 8),
            QPointF(rect.right() - 8, rect.bottom() - 9),
        ]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_HOT, 118), 1.2))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])
        painter.drawLine(points[2], points[0])
        painter.setPen(Qt.PenStyle.NoPen)
        for index, point in enumerate(points):
            painter.setBrush(_alpha(_NODE_HOT if index == 1 else _NODE_MID, 170 if index == 1 else 112))
            painter.drawEllipse(point, 2.0, 2.0)
        painter.end()


class _GuidePrimaryButton(QPushButton):
    """Black path-advance button for the onboarding guide."""

    def __init__(self, text: str = "下一步", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("下一步新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(38)
        self.setMinimumWidth(116)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        painter.fillRect(
            rect.adjusted(1, 1, -1, -1),
            QColor(255, 255, 255, 18 if pressed else 12 if engaged else 7 if enabled else 3),
        )
        _paint_corner_frame(painter, rect, alpha=58 if engaged else 32 if enabled else 13, corner=11.0)
        _paint_top_signal(painter, rect, alpha=28 if engaged else 15 if enabled else 6)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 112 if engaged else 62 if enabled else 20))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 7, 1.6, rect.height() - 14))

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(QPointF(node.x() + 1.2, node.y() + 1.8), 8.6, 8.6)
        painter.setPen(QPen(_alpha(_NODE_HOT, 116 if enabled else 38), 1.0))
        painter.setBrush(_alpha(_NODE_HOT, 24 if enabled else 8))
        painter.drawEllipse(node, 7.0, 7.0)
        self._paint_arrow(painter, node, enabled)

        code = "START" if "开始" in self.text() else "NEXT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_HOT, 74 if enabled else 28),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 11, rect.width() - 44, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_arrow(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 138 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 3.5, center.y()), QPointF(center.x() + 3.5, center.y()))
        path = QPainterPath()
        path.moveTo(center.x() + 0.2, center.y() - 3.6)
        path.lineTo(center.x() + 4.3, center.y())
        path.lineTo(center.x() + 0.2, center.y() + 3.6)
        painter.drawPath(path)
        painter.restore()


class _GuideSkipCommandButton(QPushButton):
    """Quiet exit command for dismissing the onboarding guide."""

    def __init__(self, text: str = "跳过", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("跳过新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(38)
        self.setMinimumWidth(96)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        painter.fillRect(
            rect.adjusted(1, 1, -1, -1),
            QColor(255, 255, 255, 14 if pressed else 9 if engaged else 5 if enabled else 2),
        )
        _paint_corner_frame(painter, rect, alpha=48 if engaged else 26 if enabled else 10, corner=11.0)
        _paint_top_signal(painter, rect, alpha=22 if engaged else 11 if enabled else 5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_MID, 84 if engaged else 38 if enabled else 16))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 8, 1.6, rect.height() - 16))

        node = QPointF(rect.left() + 17, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 48))
        painter.drawEllipse(QPointF(node.x() + 1.0, node.y() + 1.6), 7.8, 7.8)
        painter.setPen(QPen(_alpha(_NODE_MID, 108 if enabled else 36), 1.0))
        painter.setBrush(_alpha(_NODE_MID, 18 if enabled else 7))
        painter.drawEllipse(node, 6.2, 6.2)
        self._paint_exit_glyph(painter, node, enabled)

        code = "SKIP"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 8, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_DIM, 150 if enabled else 72),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 33, rect.top() + 11, rect.width() - 42, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_exit_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_MID, 128 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 3.6, center.y() - 3.6),
            QPointF(center.x() + 3.6, center.y() + 3.6),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() - 3.6),
            QPointF(center.x() - 3.6, center.y() + 3.6),
        )
        painter.restore()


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
        self.setStyleSheet("QFrame#OnboardingTooltip { background: transparent; border: none; }")
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(18, 16, 18, 14)
        self._v.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        top.addWidget(_GuideGlyph())

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        self._scope_label = QLabel("课程导览")
        self._scope_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 700; "
            "background: transparent;"
        )
        title_box.addWidget(self._scope_label)
        self._step_label = _PixelLabel("", scale=1, color=_NODE_DIM)
        self._step_label.setStyleSheet(
            "background: transparent; border: none;"
        )
        title_box.addWidget(self._step_label)
        top.addLayout(title_box, 1)
        top.addWidget(_PixelLabel("GUIDE PATH", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignTop)
        self._v.addLayout(top)

        self._rail = QHBoxLayout()
        self._rail.setContentsMargins(0, 0, 0, 0)
        self._rail.setSpacing(6)
        self._segments: list[QFrame] = []
        for _ in range(3):
            segment = QFrame()
            segment.setFixedHeight(3)
            segment.setStyleSheet(
                f"background: {_SEGMENT_IDLE}; border: none;"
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
        self._skip_btn = _GuideSkipCommandButton("跳过")
        btn_row.addWidget(self._skip_btn)
        btn_row.addStretch(1)
        self._next_btn = _GuidePrimaryButton("下一步")
        self._next_btn.setAccessibleName("下一步新手引导")
        btn_row.addWidget(self._next_btn)
        self._v.addLayout(btn_row)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(255, 255, 255, 12))
        _paint_corner_frame(painter, rect, alpha=30, corner=16.0)
        _paint_top_signal(painter, rect, alpha=34)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_DIM, 35))
        y = int(rect.bottom() - 13)
        for x in range(int(rect.left() + 14), int(rect.right() - 14), 18):
            painter.drawRect(x, y, 1, 1)
        painter.end()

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
        self._step_label.set_text(f"STEP {current}/{total}")
        self._title_label.setText(title)
        self._desc_label.setText(desc)
        self._next_btn.setText("开始复盘" if is_last else "继续")
        for index, segment in enumerate(self._segments):
            active = index < current
            color = _SEGMENT_ACTIVE if active else _SEGMENT_IDLE
            segment.setStyleSheet(
                f"background: {color}; border: none;"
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
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(68)
        self._timer.timeout.connect(self._advance)

        self._tooltip = _TooltipBox(self)
        self._tooltip._skip_btn.clicked.connect(self._on_skip)
        self._tooltip._next_btn.clicked.connect(self._on_next)
        self._tooltip.adjustSize()
        self._step_anim: QPropertyAnimation | None = None

        self._reposition()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic phase for UI audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        if self.isVisible() and not theme.reduce_motion_enabled():
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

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
        overlay.setColorAt(0.0, QColor(0, 0, 0, 232))
        overlay.setColorAt(0.55, QColor(2, 3, 5, 220))
        overlay.setColorAt(1.0, QColor(0, 0, 0, 234))
        if self._target_rect is None:
            painter.fillRect(full, QBrush(overlay))
            self._paint_field(painter, QRectF(full))
            return
        path = QPainterPath()
        path.addRect(full)
        cutout = QPainterPath()
        pad = 8
        hole = self._target_rect.adjusted(-pad, -pad, pad, pad)
        cutout.addRect(hole)
        path = path.subtracted(cutout)
        painter.fillPath(path, QBrush(overlay))
        self._paint_field(painter, QRectF(full))
        self._paint_focus_frame(painter, QRectF(hole))

    def _paint_field(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        drift = int(self._phase * 20)
        for y in range(int(rect.top()) + 14, int(rect.bottom()) - 12, 20):
            for x in range(int(rect.left()) + 12, int(rect.right()) - 12, 24):
                if ((x + y + drift) // 12) % 5 == 0:
                    alpha = 18 + ((x + y + drift) % 20)
                    painter.setBrush(_alpha(_NODE_MID, alpha))
                    painter.drawRect(x + drift % 5, y, 1, 1)

        width = rect.width()
        for index, y_factor in enumerate((0.24, 0.62, 0.82)):
            y = rect.top() + rect.height() * y_factor + math.sin(self._phase * math.tau + index) * 3
            beam = QLinearGradient(QPointF(rect.left(), y), QPointF(rect.right(), y))
            beam.setColorAt(0.0, QColor(255, 255, 255, 0))
            beam.setColorAt((self._phase + index * 0.19) % 1.0, _alpha(_NODE_HOT, 22))
            beam.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(beam))
            painter.drawRect(QRectF(rect.left() + width * 0.06, y, width * 0.88, 1.0))
        painter.restore()

    def _paint_focus_frame(self, painter: QPainter, hole: QRectF) -> None:
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_corner_frame(painter, hole, alpha=118, corner=18.0)
        _paint_top_signal(painter, hole, alpha=44)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.72))
        painter.drawRect(hole.adjusted(2, 2, -2, -2))

        corner = 18
        painter.setPen(QPen(_alpha(_NODE_HOT, 170), 1.1))
        painter.drawLine(hole.topLeft(), hole.topLeft() + QPointF(corner, 0))
        painter.drawLine(hole.topLeft(), hole.topLeft() + QPointF(0, corner))
        painter.drawLine(hole.topRight(), hole.topRight() + QPointF(-corner, 0))
        painter.drawLine(hole.topRight(), hole.topRight() + QPointF(0, corner))
        painter.drawLine(hole.bottomLeft(), hole.bottomLeft() + QPointF(corner, 0))
        painter.drawLine(hole.bottomLeft(), hole.bottomLeft() + QPointF(0, -corner))
        painter.drawLine(hole.bottomRight(), hole.bottomRight() + QPointF(-corner, 0))
        painter.drawLine(hole.bottomRight(), hole.bottomRight() + QPointF(0, -corner))

        scan = hole.adjusted(10, 10, -10, -10)
        scan_y = scan.top() + scan.height() * self._phase
        painter.setPen(QPen(_alpha(_NODE_HOT, 76), 1))
        painter.drawLine(QPointF(scan.left(), scan_y), QPointF(scan.right(), scan_y))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 76))
        for index, point in enumerate((hole.topLeft(), hole.topRight(), hole.bottomLeft(), hole.bottomRight())):
            dx = 5 if index in (0, 2) else -5
            dy = 5 if index in (0, 1) else -5
            painter.drawRect(QRectF(point.x() + dx - 1, point.y() + dy - 1, 2, 2))

        label = "FOCUS"
        label_size = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(hole.right() - label_size.width() - 8, hole.top() + 8),
            label,
            scale=1,
            color=_alpha(_NODE_DIM, 170),
        )
        painter.restore()

    def _animate_tooltip(self) -> None:
        if theme.reduce_motion_enabled():
            self._tooltip.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(self._tooltip)
        effect.setOpacity(0.12)
        self._tooltip.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(180)
        anim.setStartValue(0.12)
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

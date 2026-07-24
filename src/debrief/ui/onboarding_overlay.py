"""First-run replay-route guide anchored to real curriculum controls."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..util.platform_paths import ensure_private_directory, user_data_dir

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size


_FLAG_NAME = "curriculum_v1"
_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(pixel)


def _paint_open_command_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    engaged: bool,
    pressed: bool,
    enabled: bool,
) -> None:
    if engaged or pressed:
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.30, QColor(255, 255, 255, 3 if pressed else 1))
        wash.setColorAt(1.0, QColor(186, 224, 244, 11 if pressed else 6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(0, 2, 0, -2))

    divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    divider.setColorAt(0.0, QColor(255, 255, 255, 0))
    divider.setColorAt(0.28, QColor(255, 255, 255, 34 if engaged else 18 if enabled else 7))
    divider.setColorAt(0.72, QColor(186, 224, 244, 25 if engaged else 10 if enabled else 4))
    divider.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(divider), 0.65))
    painter.drawLine(QPointF(rect.left(), rect.top() + 6), QPointF(rect.left(), rect.bottom() - 6))

    if engaged:
        underline = QLinearGradient(rect.bottomLeft(), rect.bottomRight())
        underline.setColorAt(0.0, QColor(255, 255, 255, 0))
        underline.setColorAt(0.62, _alpha(_NODE_HOT, 36))
        underline.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(underline), 0.65))
        painter.drawLine(QPointF(rect.left() + 8, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))


class _GuidePrimaryButton(QPushButton):
    """Open command that advances the first-run guide."""

    def __init__(self, text: str = "下一步", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("下一步新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(116, 38)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        _paint_open_command_surface(
            painter,
            rect,
            engaged=engaged,
            pressed=enabled and self.isDown(),
            enabled=enabled,
        )

        font = painter.font()
        font.setPointSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 13, rect.top(), rect.width() - 34, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )

        x = rect.right() - 13
        y = rect.center().y()
        painter.setPen(QPen(_alpha(_NODE_HOT if engaged else _NODE_MID, 148 if enabled else 42), 1.0))
        painter.drawLine(QPointF(x - 5, y), QPointF(x + 2, y))
        painter.drawLine(QPointF(x - 1, y - 3), QPointF(x + 2, y))
        painter.drawLine(QPointF(x - 1, y + 3), QPointF(x + 2, y))
        painter.end()


class _GuideSkipCommandButton(QPushButton):
    """Quiet exit command for dismissing the first-run guide."""

    def __init__(self, text: str = "跳过", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("跳过新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(92, 38)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        _paint_open_command_surface(
            painter,
            rect,
            engaged=engaged,
            pressed=enabled and self.isDown(),
            enabled=enabled,
        )

        font = painter.font()
        font.setPointSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 13, rect.top(), rect.width() - 30, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        x = rect.right() - 13
        y = rect.center().y()
        painter.setPen(QPen(_alpha(_NODE_MID, 124 if enabled else 42), 1.0))
        painter.drawLine(QPointF(x - 3, y - 3), QPointF(x + 3, y + 3))
        painter.drawLine(QPointF(x + 3, y - 3), QPointF(x - 3, y + 3))
        painter.end()


class _GuideProgressRail(QWidget):
    """Static step rail using the same linear signal language as replay routes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current = 1
        self._total = 1
        self.setFixedHeight(16)
        self.setAccessibleName("复盘导览进度")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(280, 16)

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def set_step(self, current: int, total: int) -> None:
        self._total = max(1, int(total or 1))
        self._current = max(1, min(int(current or 1), self._total))
        self.setAccessibleDescription(f"第 {self._current} 步，共 {self._total} 步")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 3.5, -1.5, -3.5)
        left = rect.left() + 3
        right = rect.right() - 3
        y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.68))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        for index in range(self._total):
            x = left + (right - left) * index / max(1, self._total - 1)
            step = index + 1
            current = step == self._current
            complete = step < self._current
            tone = theme.ACCENT if current else _NODE_MID if complete else _NODE_DIM
            alpha = 174 if current else 108 if complete else 54
            _paint_signal_pixel(
                painter,
                QPointF(x, y),
                3.4 if current else 2.2,
                _alpha(tone, alpha),
            )
        painter.end()


def _flag_path() -> Path:
    return ensure_private_directory(user_data_dir()) / "onboarding_seen.json"


def has_seen() -> bool:
    path = _flag_path()
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return bool(data.get(_FLAG_NAME))
    except (OSError, json.JSONDecodeError):
        return False


def mark_seen() -> None:
    path = _flag_path()
    try:
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        data[_FLAG_NAME] = True
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class _TooltipBox(QFrame):
    """Open guide band placed beside the live target."""

    def __init__(self, config=None, parent=None):
        super().__init__(parent)
        self.setObjectName("OnboardingTooltip")
        self.setAccessibleName("复盘路线新手引导")
        self.setFixedWidth(500)
        self.setStyleSheet("QFrame#OnboardingTooltip { background: transparent; border: none; }")
        self._current = 1
        self._total = 3

        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(24, 18, 12, 16)
        self._v.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self._scope_label = QLabel("复盘导览")
        self._scope_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        top.addWidget(self._scope_label)
        self._route_label = _PixelLabel("REPLAY ROUTE", scale=1, color=_NODE_DIM)
        top.addWidget(self._route_label)
        top.addStretch(1)
        self._step_label = _PixelLabel("", scale=1, color=_NODE_MID)
        top.addWidget(self._step_label)
        self._v.addLayout(top)

        self._progress = _GuideProgressRail()
        self._v.addWidget(self._progress)

        self._title_label = QLabel("")
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 20px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        self._v.addWidget(self._title_label)

        self._desc_label = QLabel("")
        self._desc_label.setWordWrap(True)
        self._desc_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 14px; line-height: 150%; background: transparent;"
        )
        self._v.addWidget(self._desc_label)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 2, 0, 0)
        self._skip_btn = _GuideSkipCommandButton("跳过")
        btn_row.addWidget(self._skip_btn)
        btn_row.addStretch(1)
        self._next_btn = _GuidePrimaryButton("下一步")
        self._next_btn.setAccessibleName("下一步新手引导")
        btn_row.addWidget(self._next_btn)
        self._v.addLayout(btn_row)

    def uses_source_ports(self) -> bool:
        return False

    def uses_route_aperture(self) -> bool:
        return False

    def uses_open_guide_band(self) -> bool:
        return True

    def uses_opaque_focus_surface(self) -> bool:
        return False

    def uses_motion_accents(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(5, 6, 7, 248))
        wash.setColorAt(0.72, QColor(5, 6, 7, 226))
        wash.setColorAt(1.0, QColor(5, 6, 7, 176))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)

        edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.28, _alpha(_NODE_HOT, 62))
        edge.setColorAt(0.70, QColor(186, 224, 244, 44))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(edge), 0.8))
        painter.drawLine(QPointF(rect.left(), rect.top() + 8), QPointF(rect.left(), rect.bottom() - 8))

        top = QLinearGradient(rect.topLeft(), rect.topRight())
        top.setColorAt(0.0, _alpha(_NODE_HOT, 32))
        top.setColorAt(0.70, QColor(186, 224, 244, 9))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top), 0.58))
        painter.drawLine(rect.topLeft(), rect.topRight())

        _paint_signal_pixel(
            painter,
            QPointF(rect.left(), rect.top() + rect.height() * self._current / max(1, self._total + 1)),
            3.2,
            _alpha(_NODE_HOT, 142),
        )
        painter.end()

    def set_step(
        self,
        current: int,
        total: int,
        title: str,
        desc: str,
        is_last: bool,
    ) -> None:
        total = max(1, int(total or 1))
        self._current = max(1, min(int(current or 1), total))
        self._total = total
        self._step_label.set_text(f"STEP {current}/{total}")
        self._title_label.setText(title)
        self._desc_label.setText(desc)
        self.setFixedWidth(500)
        self._skip_btn.show()
        self._scope_label.setText("复盘导览")
        self._route_label.set_text("REPLAY ROUTE")
        self._next_btn.setText("开始复盘" if is_last else "继续")
        self._next_btn.setAccessibleName("开始复盘" if is_last else "下一步新手引导")
        self._progress.set_step(self._current, self._total)
        self.update()


class OnboardingOverlay(QWidget):
    """Overlay that guides the user through live curriculum controls."""

    finished = Signal()

    def __init__(self, parent: QWidget, config=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("首次课程引导遮罩")
        self.setAccessibleDescription("使用 Tab 浏览操作，Enter 确认，Escape 跳过引导")
        self.setAutoFillBackground(False)
        self._steps: list[dict] = []
        self._current = 0
        self._target_rect: QRect | None = None
        self._config = config
        self._tooltip = _TooltipBox(config, self)
        self._tooltip._skip_btn.clicked.connect(self._on_skip)
        self._tooltip._next_btn.clicked.connect(self._on_next)
        self._tooltip.adjustSize()
        self._step_anim: QPropertyAnimation | None = None
        self._previous_focus: QWidget | None = None
        self._finishing = False
        self._finish_timer = QTimer(self)
        self._finish_timer.setSingleShot(True)
        self._finish_timer.timeout.connect(self._complete_finish)
        self._reposition()

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_focus_trace(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        focus = QApplication.focusWidget()
        if focus is not None and focus is not self and not self.isAncestorOf(focus):
            self._previous_focus = focus
        self.raise_()
        self._focus_primary_control()

    def set_steps(self, steps: list[dict]) -> None:
        self._steps = steps
        self._current = 0
        self._show_current()

    def _show_current(self) -> None:
        if not self._steps or self._current >= len(self._steps):
            self._finish()
            return
        step = self._steps[self._current]
        self._tooltip.set_step(
            current=self._current + 1,
            total=len(self._steps),
            title=step.get("title", ""),
            desc=step.get("desc", ""),
            is_last=self._current == len(self._steps) - 1,
        )
        self._tooltip.adjustSize()
        target_fn = step.get("target_fn")
        try:
            target = target_fn() if target_fn else None
        except Exception:
            target = None
        # During the short step transition Qt can report isVisible() as false
        # before the next frame, even though the target remains in the shown
        # curriculum tree. Explicit hidden state is the stable signal here.
        if target is not None and not target.isHidden():
            parent_widget = self.parent() if isinstance(self.parent(), QWidget) else None
            top_left = target.mapTo(parent_widget, QPoint(0, 0)) if parent_widget else QPoint(0, 0)
            self._target_rect = QRect(top_left, target.size())
        else:
            self._target_rect = None
        self._reposition()
        self._animate_tooltip()
        if self.isVisible():
            self._focus_primary_control()
        self.update()

    def _focus_primary_control(self) -> None:
        self._tooltip._next_btn.setFocus(Qt.FocusReason.OtherFocusReason)

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self._on_skip()
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self._tooltip._next_btn.click()
            event.accept()
            return
        super().keyPressEvent(event)

    def _reposition(self) -> None:
        parent = self.parent()
        if isinstance(parent, QWidget):
            self.setGeometry(parent.rect())
        margin = 26
        if self._target_rect is None:
            x = (self.width() - self._tooltip.width()) // 2
            y = (self.height() - self._tooltip.height()) // 2
            self._tooltip.move(max(0, x), max(0, y))
            return

        tw = self._tooltip.width()
        th = self._tooltip.height()
        x = self._target_rect.right() + margin
        y = self._target_rect.top() + max(0, (self._target_rect.height() - th) // 2)
        if x + tw > self.width() - margin:
            x = max(margin, self._target_rect.left())
            y = self._target_rect.bottom() + margin
            if y + th > self.height() - margin:
                y = max(margin, self._target_rect.top() - th - margin)
        x = max(margin, min(x, self.width() - tw - margin))
        y = max(margin, min(y, self.height() - th - margin))
        self._tooltip.move(x, y)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._steps and self._current < len(self._steps):
            self._show_current()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        full = QRectF(self.rect())
        overlay = QLinearGradient(full.topLeft(), full.topRight())
        overlay.setColorAt(0.0, QColor(0, 0, 0, 214))
        overlay.setColorAt(0.52, QColor(1, 2, 3, 226))
        overlay.setColorAt(1.0, QColor(0, 0, 0, 238))
        if self._target_rect is None:
            painter.fillRect(full, QBrush(overlay))
            return

        pad = 8
        hole = QRectF(self._target_rect.adjusted(-pad, -pad, pad, pad))
        path = QPainterPath()
        path.addRect(full)
        cutout = QPainterPath()
        cutout.addRect(hole)
        painter.fillPath(path.subtracted(cutout), QBrush(overlay))
        painter.fillRect(hole, QColor(0, 0, 0, 8))
        self._paint_guide_relation(painter, hole, QRectF(self._tooltip.geometry()))
        self._paint_focus_trace(painter, hole)

    def _paint_guide_relation(self, painter: QPainter, hole: QRectF, tooltip: QRectF) -> None:
        painter.save()
        if tooltip.left() > hole.right():
            start = QPointF(hole.right(), hole.center().y())
            end = QPointF(tooltip.left(), tooltip.center().y())
        elif tooltip.right() < hole.left():
            start = QPointF(hole.left(), hole.center().y())
            end = QPointF(tooltip.right(), tooltip.center().y())
        elif tooltip.top() > hole.bottom():
            start = QPointF(hole.center().x(), hole.bottom())
            end = QPointF(tooltip.center().x(), tooltip.top())
        else:
            start = QPointF(hole.center().x(), hole.top())
            end = QPointF(tooltip.center().x(), tooltip.bottom())

        mid_x = (start.x() + end.x()) / 2
        guide = QPainterPath(start)
        guide.lineTo(QPointF(mid_x, start.y()))
        guide.lineTo(QPointF(mid_x, end.y()))
        guide.lineTo(end)
        pen = QPen(_alpha(_NODE_HOT, 40), 0.68)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(guide)
        _paint_signal_pixel(painter, start, 3.2, _alpha(_NODE_HOT, 86))
        _paint_signal_pixel(painter, end, 3.2, _alpha(_NODE_HOT, 86))
        painter.restore()

    def _paint_focus_trace(self, painter: QPainter, hole: QRectF) -> None:
        painter.save()
        horizontal = QLinearGradient(hole.topLeft(), hole.topRight())
        horizontal.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizontal.setColorAt(0.16, _alpha(_NODE_HOT, 48))
        horizontal.setColorAt(0.76, QColor(186, 224, 244, 25))
        horizontal.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizontal), 0.72))
        painter.drawLine(hole.topLeft(), hole.topRight())
        painter.drawLine(hole.bottomLeft(), hole.bottomRight())

        vertical = QLinearGradient(hole.topLeft(), hole.bottomLeft())
        vertical.setColorAt(0.0, QColor(255, 255, 255, 0))
        vertical.setColorAt(0.24, QColor(186, 224, 244, 78))
        vertical.setColorAt(0.74, _alpha(_NODE_HOT, 54))
        vertical.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(vertical), 1.35))
        painter.drawLine(QPointF(hole.left(), hole.top() + 8), QPointF(hole.left(), hole.bottom() - 8))

        label = "FOCUS"
        label_size = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(hole.right() - label_size.width() - 8, hole.top() + 8),
            label,
            scale=1,
            color=_alpha(_NODE_DIM, 118),
        )
        _paint_signal_pixel(painter, hole.topLeft(), 2.8, _alpha(_NODE_HOT, 82))
        _paint_signal_pixel(painter, hole.bottomLeft(), 2.8, _alpha(_NODE_HOT, 82))
        painter.restore()

    def _animate_tooltip(self) -> None:
        if theme.reduce_motion_enabled():
            self._tooltip.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(self._tooltip)
        effect.setOpacity(0.42)
        self._tooltip.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(150)
        anim.setStartValue(0.42)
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
        if self._finishing:
            return
        self._finishing = True
        mark_seen()
        self.hide()
        self._finish_timer.start(16)

    def _complete_finish(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            parent.window().repaint()
        previous_focus = self._previous_focus
        if previous_focus is not None:
            try:
                if previous_focus.isVisible() and previous_focus.isEnabled():
                    previous_focus.setFocus(Qt.FocusReason.OtherFocusReason)
            except RuntimeError:
                pass
        self.finished.emit()
        self.deleteLater()

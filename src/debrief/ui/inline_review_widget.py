"""Inline lesson review widget."""
from __future__ import annotations

import html
import math
import re

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QKeyEvent, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_NODE_WARN = "#D3D8DE"


def _mini_md_to_html(md: str) -> str:
    """Tiny markdown renderer used by lesson paragraph labels."""
    out = html.escape(md or "")
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    lines = []
    for raw in out.split("\n"):
        s = raw.rstrip()
        if s.lstrip().startswith("- "):
            lines.append(f"&bull; {s.lstrip()[2:]}")
        else:
            lines.append(s)
    return "<br/>".join(lines)


class _QuestionInput(QLineEdit):
    submitted = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.submitted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class _InlineSubmitButton(QPushButton):
    """Cold black command node for paragraph-bound review cues."""

    def __init__(self, text: str = "复盘", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("提交段落复盘提问")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(104, 44)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field(
            painter,
            rect,
            fill_alpha=9 if pressed else 6 if engaged else 4 if enabled else 2,
            frame_alpha=52 if engaged else 26 if enabled else 9,
            signal_alpha=30 if engaged else 13 if enabled else 4,
            corner=10.0,
        )

        node = QPointF(rect.left() + 18, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 7.4, node.y() - 5.4, 14.8, 10.8),
            active=enabled,
            emphasis=engaged,
            tone=_NODE_HOT,
            alpha=112 if enabled else 40,
        )
        self._paint_message_node(painter, node, enabled)

        code = self._code_label()
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_tone(_NODE_HOT, 74 if enabled else 28),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_width = max(34, int(rect.width() - 44))
        label = painter.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, text_width)
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 13, text_width, rect.height() - 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _code_label(self) -> str:
        text = self.text()
        if not self.isEnabled():
            return "WAIT"
        if "重试" in text:
            return "RETRY"
        if "继续" in text:
            return "MORE"
        return "CUE"

    def _paint_message_node(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_tone(_NODE_HOT, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        body = QRectF(center.x() - 4.6, center.y() - 3.6, 9.2, 7.2)
        painter.drawRect(body)
        painter.drawLine(QPointF(body.left() + 1.6, center.y() - 0.8), QPointF(body.right() - 1.6, center.y() - 0.8))
        painter.drawLine(QPointF(body.left() + 1.6, center.y() + 1.2), QPointF(body.right() - 2.8, center.y() + 1.2))
        painter.drawLine(QPointF(body.right() - 1.6, body.bottom()), QPointF(body.right() + 1.8, body.bottom() + 2.2))
        painter.restore()

    def uses_source_port(self) -> bool:
        return True


class _InlineCollapseButton(QPushButton):
    """Quiet collapse command for paragraph review."""

    def __init__(self, text: str = "收起", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("收起段落复盘提问")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(92, 44)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field(
            painter,
            rect,
            fill_alpha=8 if pressed else 5 if engaged else 3 if enabled else 2,
            frame_alpha=42 if engaged else 20 if enabled else 8,
            signal_alpha=23 if engaged else 10 if enabled else 4,
            corner=10.0,
        )

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 6.8, node.y() - 5.0, 13.6, 10.0),
            active=enabled,
            emphasis=engaged,
            tone=_NODE_MID,
            alpha=96 if enabled else 38,
        )
        self._paint_collapse_node(painter, node, enabled)

        code = "HIDE" if enabled else "WAIT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 8, rect.top() + 7),
            code,
            scale=1,
            color=_tone(_NODE_DIM, 154 if enabled else 70),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        text_width = max(28, int(rect.width() - 42))
        label = painter.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, text_width)
        painter.drawText(
            QRectF(rect.left() + 32, rect.top() + 13, text_width, rect.height() - 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_collapse_node(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_tone(_NODE_MID, 128 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 3.8, center.y()),
            QPointF(center.x() + 3.8, center.y()),
        )
        painter.drawLine(
            QPointF(center.x() - 0.5, center.y() - 3.4),
            QPointF(center.x() - 3.8, center.y()),
        )
        painter.drawLine(
            QPointF(center.x() - 0.5, center.y() + 3.4),
            QPointF(center.x() - 3.8, center.y()),
        )
        painter.restore()

    def uses_source_port(self) -> bool:
        return True


def _tone(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = _NODE_HOT,
    alpha: int = 72,
) -> None:
    backing = port.adjusted(-2.0, -2.0, 2.0, 2.0)
    wash = QLinearGradient(port.topLeft(), port.bottomRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    wash.setColorAt(0.50, _tone(tone, 10 if active else 4))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(wash))
    painter.drawRect(backing)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_tone(tone, min(150, alpha + (28 if emphasis else 0))), 0.66 if emphasis else 0.54))
    corner = min(4.4, port.width() * 0.26, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_tone(tone, 18 if active else 8), 0.42))
    painter.drawLine(QPointF(port.center().x(), port.top() - 1.5), QPointF(port.center().x(), port.bottom() + 1.5))

    lane = QLinearGradient(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.50, _tone(tone, 25 if emphasis else 12))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.5 if emphasis else 1.7,
        _tone(tone, 132 if emphasis else (86 if active else 42)),
    )


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 18,
    corner: float = 12.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, max(5, alpha)))
    rim.setColorAt(0.48, QColor(255, 255, 255, max(2, alpha // 3)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(4, alpha - 4)))
    painter.setPen(QPen(QBrush(rim), 0.68))
    painter.drawRect(rect)
    mark = min(corner, rect.width() * 0.14, rect.height() * 0.34)
    painter.setPen(QPen(QColor(255, 255, 255, max(5, alpha + 8)), 0.54))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + mark, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + mark))
    painter.drawLine(QPointF(rect.right() - mark, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + mark))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - mark), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + mark, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - mark, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - mark))


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 24) -> None:
    signal = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.36, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))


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


def _paint_source_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 5,
    frame_alpha: int = 16,
    signal_alpha: int = 20,
    corner: float = 12.0,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_SURFACE)
    base.setAlpha(min(246, 198 + fill_alpha * 7))
    painter.setBrush(base)
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.32, QColor(255, 255, 255, min(12, fill_alpha + 5)))
    wash.setColorAt(0.76, QColor(255, 255, 255, max(1, fill_alpha // 2)))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    field = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 0))
    field.setColorAt(0.40, _tone(_NODE_HOT, max(2, signal_alpha // 5)))
    field.setColorAt(0.72, _tone(_NODE_MID, max(1, signal_alpha // 12)))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(field))
    painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

    _paint_corner_frame(painter, rect, alpha=frame_alpha, corner=corner)
    _paint_top_signal(painter, rect, alpha=signal_alpha)
    _paint_source_scan_spine(painter, rect, signal_alpha=signal_alpha)


def _shorten(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(4, limit - 1)] + "…"


class _InlineQuestionSourceSlot(QFrame):
    """Static source field around the paragraph review cue input."""

    _STATE_TONES = {
        "ready": _NODE_DIM,
        "generating": _NODE_HOT,
        "answering": _NODE_HOT,
        "answered": _NODE_MID,
        "error": _NODE_WARN,
    }

    def __init__(self, input_widget: _QuestionInput, parent=None):
        super().__init__(parent)
        self._input = input_widget
        self._state = "ready"
        self._phase = 0.0
        self.setAccessibleName("段落复盘提问源场")
        self.setMinimumHeight(44)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 3, 54, 3)
        layout.setSpacing(0)
        layout.addWidget(self._input, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(64)
        self._timer.timeout.connect(self._advance)
        self.set_state("ready")

    def set_state(self, state: str) -> None:
        self._state = state if state in self._STATE_TONES else "ready"
        descriptions = {
            "ready": "等待输入段落复盘提问",
            "generating": "段落复盘提问正在对齐证据",
            "answering": "段落复盘提问正在生成短复盘",
            "answered": "段落复盘提问已有答案",
            "error": "段落复盘提问需要重试",
        }
        self.setAccessibleDescription(descriptions.get(self._state, descriptions["ready"]))
        if self._state in {"generating", "answering"} and not theme.reduce_motion_enabled():
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self._phase = (self._phase + 0.035) % 1.0
        self.update()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._state in {"generating", "answering"} and not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = self._STATE_TONES.get(self._state, _NODE_MID)
        active = self._state in {"generating", "answering"}

        _paint_source_field(
            painter,
            rect,
            fill_alpha=7 if active else 4,
            frame_alpha=34 if active else 15,
            signal_alpha=27 if active else 10,
            corner=11.0,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(10, 5, -10, -5),
            self._phase + 0.17,
            density=8,
            tone=tone,
            signal_alpha=6 if active else 3,
        )

        if rect.width() >= 190:
            glyph = QRectF(rect.right() - 48, rect.top() + 8, 34, rect.height() - 16)
            self._paint_trace_glyph(painter, glyph, tone, active)
            paint_rotating_wire_geometry(
                painter,
                glyph.adjusted(7, 3, -7, -3),
                self._phase + 0.49,
                tone=tone,
                alpha=4 if active else 2,
            )
        painter.end()

    def _paint_trace_glyph(self, painter: QPainter, rect: QRectF, tone: str, active: bool) -> None:
        points_left: list[QPointF] = []
        points_right: list[QPointF] = []
        amp = min(8.5, rect.width() * 0.24)
        center = rect.center().x()
        count = 5
        phase = self._phase if active else 0.0
        for index in range(count):
            t = index / (count - 1)
            y = rect.top() + rect.height() * t
            x_shift = math.sin(t * math.tau + phase * math.tau + math.pi / 5) * amp
            points_left.append(QPointF(center - x_shift, y))
            points_right.append(QPointF(center + x_shift, y))

        painter.setPen(QPen(_tone(tone, 28 if active else 15), 1.0))
        for index in range(count - 1):
            painter.drawLine(points_left[index], points_left[index + 1])
            painter.drawLine(points_right[index], points_right[index + 1])
            painter.drawLine(points_left[index], points_right[index])

        hot_index = int((phase * count) % count)
        for index, (left, right) in enumerate(zip(points_left, points_right)):
            hot = active and index == hot_index
            _paint_signal_pixel(painter, left, 2.6 if hot else 1.8, _tone(tone, 96 if hot else 46))
            _paint_signal_pixel(painter, right, 2.6 if hot else 1.8, _tone(tone, 96 if hot else 46))


class _InlineReviewSignal(QFrame):
    """Selective motion for paragraph-bound review generation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "idle"
        self.setObjectName("InlineReviewSignal")
        self.setAccessibleName("段落证据信号")
        self.setVisible(False)
        self.setMinimumHeight(58)
        self.setMaximumHeight(68)
        self.setStyleSheet(
            "QFrame#InlineReviewSignal { background: transparent; border: none; } "
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(12)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        copy.addWidget(_PixelLabel("INLINE REVIEW", scale=1, color=_NODE_DIM))
        self._title = QLabel("段落证据接入中")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        self._detail = QLabel("正在把当前段落、复盘提问和短复盘对齐")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        copy.addWidget(self._title)
        copy.addWidget(self._detail)
        layout.addLayout(copy, 1)

        self._path = _InlineReviewSignalPath()
        layout.addWidget(self._path, 0, Qt.AlignmentFlag.AlignVCenter)

        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)

    def show_running(self) -> None:
        self._mode = "running"
        self._title.setText("段落证据接入中")
        self._detail.setText("正在把当前段落、复盘提问和短复盘对齐")
        self.setAccessibleDescription(self._detail.text())
        self._path.set_state(self._mode, self._phase)
        self.setVisible(True)
        if theme.reduce_motion_enabled():
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def show_answering(self) -> None:
        self._mode = "answering"
        self._title.setText("短复盘形成中")
        self._detail.setText("短复盘会保持在当前段落内，不切走学习现场")
        self.setAccessibleDescription(self._detail.text())
        self._path.set_state(self._mode, self._phase)
        if self.isVisible() and not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def show_error(self, message: str) -> None:
        self._mode = "error"
        self._timer.stop()
        self._title.setText("段落复盘中断")
        self._detail.setText(_shorten(message or "未知错误", 72))
        self.setAccessibleDescription(f"段落复盘中断: {self._detail.text()}")
        self._path.set_state(self._mode, 0.76)
        self.setVisible(True)

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
        self.setVisible(False)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._path.set_state(self._mode, self._phase)
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.02)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_field(
            painter,
            rect,
            fill_alpha=5,
            frame_alpha=16,
            signal_alpha=22 if self._mode != "error" else 14,
            corner=12.0,
        )
        tone = _NODE_WARN if self._mode == "error" else _NODE_HOT
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(14, 7, -14, -7),
            self._phase + 0.24,
            density=10,
            tone=tone,
            signal_alpha=6 if self._mode != "error" else 4,
        )
        if rect.width() > 420:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 46, rect.top() + 14, 24, 20),
                self._phase + 0.37,
                tone=tone,
                alpha=4,
            )
        painter.end()


class _InlineReviewSignalPath(QFrame):
    """Small paragraph -> cue -> replay signal."""

    _NODES = ("段落", "线索", "复盘")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "idle"
        self.setMinimumSize(150, 44)
        self.setMaximumHeight(48)
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(156, 46)

    def set_state(self, mode: str, phase: float) -> None:
        self._mode = mode
        self._phase = phase % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4, 5, -4, -5)
        floor = rect.adjusted(2, 8, -2, -5)
        self._paint_floor(painter, floor)
        tone = _NODE_WARN if self._mode == "error" else _NODE_HOT
        paint_twinkling_star_specks(
            painter,
            floor.adjusted(7, 4, -7, -4),
            self._phase + 0.12,
            density=6,
            tone=tone,
            signal_alpha=4,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(floor.right() - 24, floor.top() + 6, 18, 15),
            self._phase + 0.53,
            tone=tone,
            alpha=3,
        )
        self._paint_signal(painter, floor)
        painter.end()

    def _paint_floor(self, painter: QPainter, floor: QRectF) -> None:
        _paint_source_field(painter, floor, fill_alpha=4, frame_alpha=13, signal_alpha=12, corner=9.0)
        for index in range(4):
            t = index / 3
            x = floor.left() + floor.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 8), 0.7))
            painter.drawLine(QPointF(x, floor.top()), QPointF(x, floor.bottom()))

    def _paint_signal(self, painter: QPainter, floor: QRectF) -> None:
        left = floor.left() + 12
        right = floor.right() - 12
        y = floor.center().y() - 1
        width = max(1.0, right - left)
        points = [QPointF(left + width * i / 2, y) for i in range(3)]
        tone = _NODE_WARN if self._mode == "error" else _NODE_HOT
        amp = min(7.0, floor.height() * 0.24)

        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.0))
        painter.drawLine(QPointF(left, y + 1.6), QPointF(right, y + 1.6))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        wave_points = []
        for sample in range(28):
            t = sample / 27
            x = left + width * t
            wave_y = y + math.sin(t * math.tau * 1.4 + self._phase * math.tau) * amp
            wave_points.append(QPointF(x, wave_y))
        painter.setPen(QPen(_tone(tone, 70), 1.2))
        for index in range(len(wave_points) - 1):
            painter.drawLine(wave_points[index], wave_points[index + 1])

        pulse_x = left + width * self._phase
        painter.setPen(QPen(_tone(tone, 72), 1.6))
        painter.drawLine(QPointF(max(left, pulse_x - width * 0.18), y), QPointF(pulse_x, y))

        active_index = {"idle": 0, "running": 1, "answering": 2, "error": 1}.get(self._mode, 0)
        for index, point in enumerate(points):
            active = index == active_index
            node_tone = _NODE_WARN if self._mode == "error" and active else (_NODE_HOT if active else _NODE_DIM)
            width = 14.6 if active else 12.2
            height = 10.4 if active else 8.8
            _paint_source_port(
                painter,
                QRectF(point.x() - width / 2, point.y() - height / 2, width, height),
                active=active,
                emphasis=active,
                tone=node_tone,
                alpha=112 if active else 60,
            )

            code = ("PARA", "CUE", "RECAP")[index]
            label_size = _pixel_text_size(code, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(point.x() - label_size.width() / 2, floor.bottom() - 9),
                code,
                scale=1,
                color=QColor(theme.FG if active else theme.FG_FAINT),
            )


class _InlineReviewRecoveryField(QFrame):
    """Text-backed recovery field for paragraph review failures."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InlineReviewRecoveryField")
        self.setAccessibleName("段落复盘恢复场")
        self.setVisible(False)
        self.setMinimumHeight(128)
        self.setStyleSheet(
            "QFrame#InlineReviewRecoveryField { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(_PixelLabel("RECOVERY NODE", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignVCenter)
        self._status_node = QLabel("复盘中断")
        self._status_node.setAccessibleName("段落复盘恢复状态源节点")
        self._status_node.setStyleSheet(
            f"color: {_NODE_WARN}; background: {theme.FIELD_BG_FAINT_QSS}; "
            "border: none; border-top: 1px solid rgba(255,255,255,16); "
            "border-bottom: 1px solid rgba(255,255,255,6); "
            f"padding: 3px 7px; font-size: 10px; font-weight: 750; font-family: {theme.FONT_MONO};"
        )
        top.addWidget(self._status_node, 0)
        hint = QLabel("段落上下文已保留")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO};")
        top.addWidget(hint, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._path = _InlineReviewSignalPath()
        self._path.set_state("error", 0.76)
        self._path.setMinimumWidth(0)
        self._path.setMaximumWidth(10_000)
        root.addWidget(self._path)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(5)

        title = QLabel("这次短复盘没有完成")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        copy.addWidget(title)

        self._message = QLabel("未知错误")
        self._message.setWordWrap(True)
        self._message.setTextFormat(Qt.TextFormat.PlainText)
        self._message.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 11px; line-height: 140%; "
            f"background: {theme.FIELD_BG_MUTED_QSS}; border: none; "
            "border-top: 1px solid rgba(255,255,255,13); "
            "border-bottom: 1px solid rgba(255,255,255,5); "
            "padding: 7px 8px;"
        )
        copy.addWidget(self._message)

        guidance = QLabel("检查模型连接后点「重试」，或回到本页复盘流继续处理同一段。")
        guidance.setWordWrap(True)
        guidance.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        copy.addWidget(guidance)
        root.addLayout(copy)

    def set_message(self, message: str) -> None:
        detail = _shorten(message or "未知错误", 140)
        self._message.setText(detail)
        self.setAccessibleDescription(f"段落复盘中断: {detail}")

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_field(painter, rect, fill_alpha=5, frame_alpha=16, signal_alpha=18, corner=12.0)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(14, 8, -14, -8),
            0.76,
            density=12,
            tone=_NODE_WARN,
            signal_alpha=4,
        )
        if rect.width() > 360:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 42, rect.top() + 12, 24, 20),
                0.29,
                tone=_NODE_WARN,
                alpha=4,
            )
        painter.end()


class InlineReviewWidget(QFrame):
    """A compact in-place review cue box plus streaming answer area."""

    submitted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buffer: list[str] = []
        self.setObjectName("InlineReviewWidget")
        self.setAccessibleName("段落复盘提问面板")
        self.setStyleSheet(
            "QFrame#InlineReviewWidget { background: transparent; border: none; }\n"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(9)

        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title_box.addWidget(_PixelLabel("REVIEW CUE", scale=1, color=_NODE_DIM))
        title = QLabel("段落复盘提问")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        subtitle = QLabel("只围绕当前段落补齐理解，不切走学习现场")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        self._status_label = QLabel("待复盘")
        self._status_label.setObjectName("ReviewStatusNode")
        self._status_label.setAccessibleName("段落复盘提问状态")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setMinimumWidth(72)
        self._status_label.setMaximumHeight(28)
        self._status_label.setStyleSheet(self._status_qss(theme.FG_FAINT, "#15171A"))
        header.addWidget(self._status_label, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._input = _QuestionInput()
        self._input.setAccessibleName("段落复盘提问输入框")
        self._input.setPlaceholderText("把没懂的地方绑定到这一段")
        self._input.setMinimumHeight(34)
        self._input.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {theme.FG}; border: none; "
            "padding: 6px 8px; selection-background-color: rgba(255,255,255,54); }"
            "QLineEdit:focus { border: none; }"
            f"QLineEdit:disabled {{ color: {theme.FG_FAINT}; }}"
        )
        self._input.submitted.connect(self._on_submit)
        self._input_slot = _InlineQuestionSourceSlot(self._input)
        row.addWidget(self._input_slot, 1)

        self._submit_btn = _InlineSubmitButton("复盘")
        self._submit_btn.setAccessibleName("提交段落复盘提问")
        self._submit_btn.clicked.connect(self._on_submit)
        row.addWidget(self._submit_btn)

        self._cancel_btn = _InlineCollapseButton("收起")
        self._cancel_btn.clicked.connect(self.cancelled.emit)
        row.addWidget(self._cancel_btn)
        layout.addLayout(row)

        answer_header = QHBoxLayout()
        answer_header.setContentsMargins(0, 0, 0, 0)
        answer_header.setSpacing(8)
        answer_header.addWidget(_PixelLabel("ANSWER RECEIPT", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignVCenter)
        self._answer_label = QLabel("短复盘会在这里形成")
        self._answer_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        answer_header.addWidget(self._answer_label, 1)
        layout.addLayout(answer_header)

        self._signal = _InlineReviewSignal()
        layout.addWidget(self._signal)

        self._recovery_field = _InlineReviewRecoveryField()
        layout.addWidget(self._recovery_field)

        self._answer = QTextBrowser()
        self._answer.setAccessibleName("段落短复盘")
        self._answer.setOpenExternalLinks(True)
        self._answer.setMinimumHeight(58)
        self._answer.setMaximumHeight(260)
        self._answer.setVisible(False)
        self._answer.setStyleSheet(
            f"QTextBrowser {{ background: transparent; color: {theme.FG}; "
            "border: none; padding: 10px; }"
        )
        layout.addWidget(self._answer)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_field(painter, rect, fill_alpha=5, frame_alpha=17, signal_alpha=24, corner=14.0)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18, 10, -18, -10),
            0.42,
            density=14,
            tone=_NODE_HOT,
            signal_alpha=3,
        )
        if rect.width() > 520:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 52, rect.top() + 18, 26, 22),
                0.64,
                tone=_NODE_MID,
                alpha=3,
            )
        painter.end()

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _status_qss(self, color: str, background: str) -> str:
        return (
            f"color: {color}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,22); "
            "border-bottom: 1px solid rgba(255,255,255,8); "
            f"padding: 4px 8px; font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
        )

    def _set_status(self, text: str, color: str, background: str | None = None) -> None:
        self._status_label.setText(text)
        self._status_label.setStyleSheet(self._status_qss(color, background or "#15171A"))

    def _on_submit(self) -> None:
        question = self._input.text().strip()
        if not question:
            return
        self._buffer = []
        self._input.clear()
        self._input.setEnabled(False)
        self._input_slot.set_state("generating")
        self._submit_btn.setEnabled(False)
        self._submit_btn.setText("梳理中")
        self._set_status("生成中", _NODE_HOT)
        self._answer_label.setText("AI 正在把复盘提问对齐到当前段落")
        self._recovery_field.hide()
        self._signal.show_running()
        self._answer.setVisible(True)
        self._answer.setPlainText("正在对齐段落证据...")
        self.submitted.emit(question)

    def append_chunk(self, text: str) -> None:
        if not text:
            return
        self._buffer.append(text)
        self._input_slot.set_state("answering")
        self._set_status("复盘中", _NODE_HOT)
        self._answer_label.setText("保持在当前段落内解释")
        self._recovery_field.hide()
        self._signal.show_answering()
        self._answer.setPlainText("".join(self._buffer))
        self._answer.moveCursor(self._answer.textCursor().MoveOperation.End)

    def mark_done(self, full_text: str) -> None:
        final = full_text or "".join(self._buffer)
        self._recovery_field.hide()
        self._answer.setVisible(True)
        self._answer.setPlainText(final.strip() or "(AI 这次没有生成回复)")
        self._input.setEnabled(True)
        self._input_slot.set_state("answered")
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("继续复盘")
        self._set_status("可复盘", _NODE_MID)
        self._answer_label.setText("已生成段落复盘，可以继续绑定线索")
        self._signal.stop()
        self._input.setPlaceholderText("继续复盘这一段")
        self._input.setFocus()

    def append_error(self, message: str) -> None:
        self._answer.setVisible(False)
        self._set_status("需重试", _NODE_WARN)
        self._answer_label.setText("这次没有完成，可以重试或回到复盘流")
        self._signal.stop()
        self._input_slot.set_state("error")
        self._recovery_field.set_message(message)
        self._recovery_field.show()
        self._input.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("重试")
        self._input.setFocus()

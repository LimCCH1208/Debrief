"""AI 对话面板。流式输出，最小化气泡。"""
from __future__ import annotations

import asyncio
import math
import traceback
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QKeyEvent, QLinearGradient, QPainter, QPainterPath, QPen,
    QPolygonF, QTextCharFormat, QTextCursor, QTextLength, QTextTableCellFormat, QTextTableFormat,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QTextBrowser, QTextEdit,
    QVBoxLayout, QWidget,
)

from . import theme
from .explanation_card import ExplanationCard
from .icon_loader import load_icon


class StreamWorker(QObject):
    """跑一次 LLM 流式调用的 QThread worker。"""
    chunk = Signal(str)
    finished = Signal(str)   # 完整文本
    failed = Signal(str)

    def __init__(self, build_stream: Callable):
        super().__init__()
        self._build = build_stream

    def run(self) -> None:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            text = loop.run_until_complete(self._consume())
            self.finished.emit(text)
        except Exception:
            self.failed.emit(traceback.format_exc())
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

    async def _consume(self) -> str:
        out: list[str] = []
        async for chunk in self._build():
            out.append(chunk)
            self.chunk.emit(chunk)
        return "".join(out)


class _ChatInput(QTextEdit):
    submitted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("AI 复盘输入框")
        self.setPlaceholderText("继续追问这一行代码，Enter 发送，Shift+Enter 换行")
        self.setFixedHeight(64)
        self.setStyleSheet(
            f"QTextEdit {{ background: transparent; color: {theme.FG}; border: none; padding: 8px 9px; }}"
            f"QTextEdit:focus {{ border: none; }}"
        )

    def take_text(self) -> str:
        text = self.toPlainText().strip()
        if text:
            self.clear()
        return text

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            text = self.take_text()
            if text:
                self.submitted.emit(text)
            event.accept()
            return
        super().keyPressEvent(event)


def _tone(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


class _ComposerInputShell(QFrame):
    """Static material slot around the replay input."""

    def __init__(self, input_widget: _ChatInput, parent=None):
        super().__init__(parent)
        self._input = input_widget
        self._bound_line: int | None = None
        self.setAccessibleName("复盘输入材料槽")
        self.setMinimumHeight(76)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(0)
        layout.addWidget(self._input, 1)

    def set_bound_line(self, line: int | None) -> None:
        self._bound_line = line if line and line > 0 else None
        if self._bound_line:
            self.setAccessibleDescription(f"输入已绑定第 {self._bound_line} 行代码证据")
        else:
            self.setAccessibleDescription("输入尚未绑定代码证据")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._bound_line is not None
        tone = theme.ACCENT if active else theme.FG_FAINT

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9 if active else 6))
        material.setColorAt(0.46, _tone(tone, 18 if active else 8))
        material.setColorAt(1.0, QColor(0, 0, 0, 30))
        painter.setPen(QPen(_tone(tone, 72 if active else 26), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        glow = QLinearGradient(QPointF(rect.left(), rect.top()), QPointF(rect.left(), rect.bottom()))
        glow.setColorAt(0.0, _tone(tone, 0))
        glow.setColorAt(0.5, _tone(tone, 112 if active else 40))
        glow.setColorAt(1.0, _tone(tone, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 9, 2.2, rect.height() - 18), 1.1, 1.1)

        floor = QRectF(rect.left() + 13, rect.bottom() - 9, rect.width() - 26, 2)
        painter.setBrush(_tone(tone, 36 if active else 16))
        painter.drawRoundedRect(floor, 1, 1)

        for idx in range(3):
            x = rect.right() - 27 + idx * 8
            radius = 2.1 if active and idx == 1 else 1.7
            painter.setPen(QPen(QColor(255, 255, 255, 30 if active else 16), 0.8))
            painter.setBrush(_tone(tone, 126 if active and idx == 1 else 42))
            painter.drawEllipse(QPointF(x, rect.top() + 13), radius, radius)
        painter.end()


def _shorten(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(4, limit - 1)] + "…"


def _pill_qss(color: str = theme.FG_DIM, background: str | None = None) -> str:
    return (
        f"color: {color}; background: {background or theme.BG_ELEVATED}; "
        f"border: 1px solid #343840; border-radius: {theme.RADIUS_LG}px; "
        "padding: 5px 9px; font-size: 11px; font-weight: 600;"
    )


class _ChatRepairLens(QWidget):
    """Empty-state lens that turns a selected code line into a repair prompt."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_path = ""
        self._line = 0
        self._line_text = ""
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(46)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(260)
        self.setAccessibleName("AI 复盘修复镜头")
        self.setToolTip("选中代码行后, debrief 会把代码证据接入 AI 复盘和练习固化")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(420, 300)

    def set_context(self, file_path: str | None, line: int | None, line_text: str | None) -> None:
        self._file_path = file_path or ""
        self._line = max(0, int(line or 0))
        self._line_text = (line_text or "").strip()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(12, 12, -12, -12)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.46, _tone(theme.DEBT_PRIMARY, 20))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        cx = rect.center().x()
        cy = rect.center().y() - rect.height() * 0.06
        radius = min(rect.width(), rect.height()) * 0.24
        self._paint_lens(painter, QPointF(cx, cy), radius)
        self._paint_copy(painter, rect, cy, radius)
        painter.end()

    def _paint_lens(self, painter: QPainter, center: QPointF, radius: float) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for layer in range(3):
            stretch = 0.52 + layer * 0.18
            alpha = 42 - layer * 10
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawEllipse(center, radius * (0.78 + layer * 0.18), radius * stretch)

        points = [
            ("代码证据", -0.55, theme.DEBT_PRIMARY),
            ("疑问", 0.0, theme.ACCENT),
            ("复盘", 0.55, theme.DEBT_RISK),
        ]
        node_points: list[QPointF] = []
        for _label, offset, _tone_color in points:
            node_points.append(QPointF(center.x() + radius * 1.08 * offset, center.y()))

        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.0))
        painter.drawLine(QPointF(node_points[0].x(), center.y() + 1.6), QPointF(node_points[-1].x(), center.y() + 1.6))
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.1))
        painter.drawLine(node_points[0], node_points[-1])

        pulse_x = node_points[0].x() + (node_points[-1].x() - node_points[0].x()) * self._phase
        pulse = QPointF(pulse_x, center.y())
        tail = QPointF(max(node_points[0].x(), pulse_x - radius * 0.46), center.y())
        painter.setPen(QPen(_tone(theme.DEBT_PRIMARY, 64), 1.8))
        painter.drawLine(tail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_tone(theme.FG, 82))
        painter.drawEllipse(pulse, 2.7, 2.7)

        for idx, (label, _offset, tone_color) in enumerate(points):
            point = node_points[idx]
            active = idx == (0 if self._file_path else 1)
            node_r = 7 if active else 5.4
            node_material = QLinearGradient(
                QPointF(point.x() - node_r, point.y() - node_r),
                QPointF(point.x() + node_r, point.y() + node_r),
            )
            node_material.setColorAt(0, QColor(255, 255, 255, 56 if active else 32))
            node_material.setColorAt(0.45, _tone(tone_color, 108 if active else 74))
            node_material.setColorAt(1, QColor(0, 0, 0, 48))
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 2), node_r + 2, node_r + 2)
            painter.setBrush(QBrush(node_material))
            painter.drawEllipse(point, node_r, node_r)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_tone(tone_color, 118), 1.0))
            painter.drawEllipse(point, node_r, node_r)

            font = QFont()
            font.setPointSize(8)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG_DIM if not active else theme.FG)))
            painter.drawText(QRectF(point.x() - 38, point.y() + 11, 76, 14), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_copy(self, painter: QPainter, rect: QRectF, cy: float, radius: float) -> None:
        has_context = bool(self._file_path and self._line)
        top = rect.top() + 16
        label = "AI 复盘镜头"
        title = "选中一行代码, 让 debrief 开始复盘" if not has_context else f"{self._file_path}:{self._line}"
        body = (
            "左侧点代码行后, 这里会把证据、问题和练习动作接成一条路径。"
            if not has_context
            else _shorten(self._line_text or "这一行代码会作为 AI 复盘证据。", 72)
        )

        eyebrow = QFont()
        eyebrow.setPointSize(8)
        eyebrow.setBold(True)
        painter.setFont(eyebrow)
        painter.setPen(QPen(QColor(theme.ACCENT)))
        painter.drawText(QRectF(rect.left() + 18, top, rect.width() - 36, 14), Qt.AlignmentFlag.AlignCenter, label)

        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QPen(QColor(theme.FG)))
        painter.drawText(
            QRectF(rect.left() + 28, cy + radius * 0.75, rect.width() - 56, 20),
            Qt.AlignmentFlag.AlignCenter,
            _shorten(title, 52),
        )

        body_font = QFont()
        body_font.setPointSize(9)
        painter.setFont(body_font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        painter.drawText(
            QRectF(rect.left() + 34, cy + radius * 0.75 + 25, rect.width() - 68, 38),
            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
            body,
        )


class _ChatReplayHelix(QWidget):
    """Compact spatial signal for the chat replay generation state."""

    _STAGES = ("代码", "问题", "复盘")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self.setMinimumSize(178, 72)
        self.setAccessibleName("复盘生成信号图")
        self.setToolTip("代码证据、用户问题和 AI 复盘正在连接")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(198, 78)

    def set_state(self, mode: str, phase: float) -> None:
        self._mode = mode if mode in {"running", "error"} else "running"
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(4, 7, -4, -7)
        floor = rect.adjusted(4, 11, -2, -11)

        deck = QPolygonF([
            QPointF(floor.left() + 20, floor.top()),
            QPointF(floor.right() - 10, floor.top()),
            QPointF(floor.right(), floor.bottom()),
            QPointF(floor.left(), floor.bottom()),
        ])
        material = QLinearGradient(floor.topLeft(), floor.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 12))
        material.setColorAt(0.45, _tone(theme.DEBT_PRIMARY, 26))
        material.setColorAt(1.0, QColor(0, 0, 0, 28))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawPolygon(deck)

        self._paint_floor_grid(painter, floor)
        self._paint_helix(painter, floor)
        painter.end()

    def _paint_floor_grid(self, painter: QPainter, floor: QRectF) -> None:
        for row in range(1, 4):
            t = row / 4
            y = floor.top() + floor.height() * t
            inset = 18 * (1 - t)
            painter.setPen(QPen(QColor(255, 255, 255, 10 + row * 3), 0.7))
            painter.drawLine(QPointF(floor.left() + inset, y), QPointF(floor.right() - inset, y))

        for index in range(7):
            t = index / 6
            x_top = floor.left() + 18 + (floor.width() - 30) * t
            x_bottom = floor.left() + floor.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
            painter.drawLine(QPointF(x_top, floor.top()), QPointF(x_bottom, floor.bottom()))

        if self._mode == "running":
            beam_center = floor.left() + floor.width() * (0.12 + 0.76 * self._phase)
            beam = QRectF(beam_center - 30, floor.top(), 60, floor.height())
            glow = QLinearGradient(beam.topLeft(), beam.bottomRight())
            glow.setColorAt(0.0, QColor(255, 255, 255, 0))
            glow.setColorAt(0.5, _tone(theme.ACCENT, 28))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawRoundedRect(beam, theme.RADIUS_LG, theme.RADIUS_LG)

    def _paint_helix(self, painter: QPainter, floor: QRectF) -> None:
        center_y = floor.center().y() - 2
        left = floor.left() + 16
        right = floor.right() - 14
        width = max(1.0, right - left)
        amp = min(13.0, floor.height() * 0.22)
        phase = self._phase * math.tau
        samples = 34
        tone = theme.DEBT_RISK if self._mode == "error" else theme.DEBT_PRIMARY

        paths: list[QPainterPath] = []
        for strand in (0, math.pi):
            path = QPainterPath()
            for sample in range(samples):
                t = sample / (samples - 1)
                x = left + width * t
                y = center_y + math.sin(t * math.tau * 1.35 + phase + strand) * amp
                if sample == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            paths.append(path)

        painter.setPen(QPen(QColor(0, 0, 0, 58), 3.4))
        for path in paths:
            painter.drawPath(path.translated(1.5, 2.2))

        painter.setPen(QPen(_tone(tone, 78), 1.5))
        painter.drawPath(paths[0])
        painter.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
        painter.drawPath(paths[1])

        for sample in range(0, samples, 5):
            t = sample / (samples - 1)
            x = left + width * t
            y1 = center_y + math.sin(t * math.tau * 1.35 + phase) * amp
            y2 = center_y + math.sin(t * math.tau * 1.35 + phase + math.pi) * amp
            painter.setPen(QPen(QColor(255, 255, 255, 17), 0.8))
            painter.drawLine(QPointF(x, y1), QPointF(x, y2))

        active_index = 1 if self._mode == "error" else int(self._phase * len(self._STAGES)) % len(self._STAGES)
        stage_y = floor.bottom() - 2
        for index, label in enumerate(self._STAGES):
            x = left + width * index / max(1, len(self._STAGES) - 1)
            active = index == active_index
            radius = 6.8 if active else 5.2
            node_tone = theme.DEBT_RISK if self._mode == "error" and active else (
                theme.ACCENT if active else theme.DEBT_SECONDARY
            )
            node = QLinearGradient(QPointF(x - radius, center_y - radius), QPointF(x + radius, center_y + radius))
            node.setColorAt(0.0, QColor(255, 255, 255, 52 if active else 30))
            node.setColorAt(0.48, _tone(node_tone, 126 if active else 78))
            node.setColorAt(1.0, QColor(0, 0, 0, 64))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 52))
            painter.drawEllipse(QPointF(x + 1.2, center_y + 2.0), radius + 2.6, radius + 2.6)
            painter.setPen(QPen(_tone(node_tone, 128), 1.0))
            painter.setBrush(QBrush(node))
            painter.drawEllipse(QPointF(x, center_y), radius, radius)

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(QRectF(x - 26, stage_y - 7, 52, 13), Qt.AlignmentFlag.AlignCenter, label)


class _ChatReplaySignal(QFrame):
    """Text-backed micro interaction for chat replay generation and interruption."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self._visibility_token = 0
        self.setObjectName("ChatReplaySignal")
        self.setAccessibleName("复盘生成状态")
        self.setVisible(False)
        self.setMinimumHeight(94)
        self.setStyleSheet("QFrame#ChatReplaySignal { background: transparent; border: none; } QLabel { background: transparent; }")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 12, 14, 12)
        layout.setSpacing(14)

        copy = QVBoxLayout()
        copy.setSpacing(4)
        self._title_label = QLabel("复盘信号生成中")
        self._title_label.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 750;")
        self._detail_label = QLabel("")
        self._detail_label.setWordWrap(True)
        self._detail_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; line-height: 1.35;")
        self._meta_label = QLabel("")
        self._meta_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-weight: 600;")
        copy.addWidget(self._title_label)
        copy.addWidget(self._detail_label)
        copy.addWidget(self._meta_label)
        layout.addLayout(copy, 1)

        self._helix = _ChatReplayHelix()
        layout.addWidget(self._helix, 0, Qt.AlignmentFlag.AlignVCenter)

        self._timer = QTimer(self)
        self._timer.setInterval(46)
        self._timer.timeout.connect(self._advance)

    def show_running(self, context_label: str | None = None) -> None:
        self._visibility_token += 1
        self._mode = "running"
        self._title_label.setText("复盘信号生成中")
        self._detail_label.setText("正在把当前代码证据、你的问题和 AI 解释接成一条可回放的学习路径。")
        self._meta_label.setText(f"{context_label or '代码证据'} · 证据 → 推理 → 复盘")
        self.setAccessibleDescription(self._detail_label.text())
        self._helix.set_state(self._mode, self._phase)
        self.setVisible(True)
        if theme.reduce_motion_enabled():
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def show_error(self, reason: str, *, auto_hide_ms: int = 10000) -> None:
        self._visibility_token += 1
        token = self._visibility_token
        self._mode = "error"
        self._timer.stop()
        short_reason = _shorten(reason, 92)
        self._title_label.setText("复盘中断")
        self._detail_label.setText(short_reason)
        self._meta_label.setText("上下文已保留 · 检查模型连接后可直接重试")
        self.setAccessibleDescription(f"复盘中断: {short_reason}")
        self._helix.set_state(self._mode, 0.72)
        self.setVisible(True)
        if auto_hide_ms > 0:
            QTimer.singleShot(auto_hide_ms, lambda: self._hide_if_current(token))

    def stop(self) -> None:
        self._visibility_token += 1
        if self._timer.isActive():
            self._timer.stop()
        self.setVisible(False)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._helix.set_state(self._mode, self._phase)
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.018)

    def _hide_if_current(self, token: int) -> None:
        if token == self._visibility_token:
            self.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = theme.DEBT_RISK if self._mode == "error" else theme.DEBT_PRIMARY

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.38, _tone(tone, 20))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        beam = QLinearGradient(QPointF(rect.left(), rect.top()), QPointF(rect.left() + 18, rect.bottom()))
        beam.setColorAt(0.0, _tone(tone, 0))
        beam.setColorAt(0.52, _tone(tone, 92))
        beam.setColorAt(1.0, _tone(tone, 0))
        painter.setBrush(QBrush(beam))
        painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 8, 3, rect.height() - 16), 1.5, 1.5)
        painter.end()


class ChatPanel(QWidget):
    """聊天面板。

    外部接口：
      • set_current_context(file_path, line, line_text) — 主窗口告知当前选中点
      • request_debrief(question, on_assistant_done) — 调 LLM, 流式渲染
      • clear() — 清空显示
    """
    user_sent = Signal(str)                 # 用户输入了问题
    assistant_finished = Signal(str)        # 完整回复
    explain_line_requested = Signal(int)    # 「解释第 N 行」按钮 — main_window 用这条触发 anchor 模式
    expansion_requested = Signal(str)       # 3 按钮 — kind: principle/alternatives/if_not

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"ChatPanel {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 8, 8)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self._context_label = QLabel("尚未选中代码")
        # Workflow B+: 加左 2px accent 竖线让 "选中代码上下文" 区域有视觉锚点
        self._context_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent; "
            f"border-left: 2px solid {theme.ACCENT}; padding-left: 10px;"
        )
        # Step 2e+: 防止长文件路径/长行 snippet 撑宽 chat 区导致 splitter 抖动
        from PySide6.QtWidgets import QSizePolicy
        self._context_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._context_label.setMinimumWidth(0)
        header_row.addWidget(self._context_label, 1)

        self._quick_btn = QPushButton("解释这一行")
        self._quick_btn.setObjectName("primaryQuickBtn")
        self._quick_btn.setAccessibleName("解释这一行")
        # Workflow B+: 加 light-bulb SVG, 跟 chat 区其它按钮的视觉一致
        try:
            self._quick_btn.setIcon(load_icon("light-bulb", 14, theme.FG))
        except Exception:
            pass
        self._quick_btn.setStyleSheet(
            f"QPushButton#primaryQuickBtn {{"
            f"  background: {theme.BG_ELEVATED}; color: {theme.FG}; font-weight: 700;"
            f"  border: 1px solid {theme.BORDER_HOT}; border-radius: 7px;"
            f"  padding: 8px 17px;"
            f"}}"
            f"QPushButton#primaryQuickBtn:hover {{"
            f"  background: {theme.BG_SELECTED};"
            f"}}"
            f"QPushButton#primaryQuickBtn:pressed {{"
            f"  background: {theme.BG_HOVER};"
            f"}}"
            f"QPushButton#primaryQuickBtn:disabled {{"
            f"  background: {theme.BG_HOVER}; color: {theme.FG_DIM};"
            f"  border: 1px solid {theme.BORDER};"
            f"}}"
        )
        self._quick_btn.setEnabled(False)  # 没选中行时不可点
        self._quick_btn.clicked.connect(self._on_quick_btn_clicked)
        header_row.addWidget(self._quick_btn)
        layout.addLayout(header_row)

        # Step 2 Part A: 跟踪当前选中行 + 文件, 按钮文字 / enabled 状态同步
        self._current_line: int | None = None
        self._current_file_path: str | None = None

        self._body_stack = QStackedWidget()
        self._body_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self._lens = _ChatRepairLens()
        self._body_stack.addWidget(self._lens)

        self._view = QTextBrowser()
        self._view.setOpenExternalLinks(True)
        self._view.document().setDocumentMargin(12)
        f = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        f.setPointSize(10)
        self._view.setFont(f)
        self._view.setStyleSheet(
            f"QTextBrowser {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            f"stop:0 {theme.BG_SURFACE}, stop:1 {theme.BG_PANEL}); color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 4px; }}"
            f"QTextBrowser QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px 4px 2px; }}"
            f"QTextBrowser QScrollBar::handle:vertical {{ background: rgba(255,255,255,42); "
            f"border-radius: 4px; min-height: 34px; }}"
            f"QTextBrowser QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,66); }}"
            f"QTextBrowser QScrollBar::add-line:vertical, QTextBrowser QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QTextBrowser QScrollBar::add-page:vertical, QTextBrowser QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        self._body_stack.addWidget(self._view)
        self._body_stack.setCurrentWidget(self._lens)
        layout.addWidget(self._body_stack, 1)

        self._thinking_signal = _ChatReplaySignal()
        layout.addWidget(self._thinking_signal)
        self._thinking_timer = self._thinking_signal._timer
        self._thinking_dots = 0

        self._composer = QFrame()
        self._composer.setObjectName("ChatComposer")
        self._composer.setAccessibleName("AI 复盘输入台")
        self._composer.setStyleSheet(
            f"QFrame#ChatComposer {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        composer_layout = QVBoxLayout(self._composer)
        composer_layout.setContentsMargins(10, 8, 10, 10)
        composer_layout.setSpacing(7)
        composer_head = QHBoxLayout()
        composer_head.setSpacing(8)
        composer_title = QLabel("带着代码证据问")
        composer_title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 700;")
        composer_head.addWidget(composer_title)
        composer_head.addStretch(1)
        self._composer_scope = QLabel("未绑定代码")
        self._composer_scope.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._composer_scope.setMinimumWidth(82)
        self._composer_scope.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
        composer_head.addWidget(self._composer_scope)
        composer_layout.addLayout(composer_head)

        composer_body = QHBoxLayout()
        composer_body.setSpacing(8)
        self._input = _ChatInput()
        self._input.setPlaceholderText("先在左侧点一行代码，再问 AI")
        self._input.submitted.connect(self._on_user_submit)
        self._input_shell = _ComposerInputShell(self._input)
        self._input_shell.set_bound_line(None)
        composer_body.addWidget(self._input_shell, 1)
        self._send_btn = QPushButton("发送")
        self._send_btn.setObjectName("chatSendButton")
        self._send_btn.setAccessibleName("发送复盘问题")
        self._send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        try:
            self._send_btn.setIcon(load_icon("message-circle", 14, theme.FG))
        except Exception:
            pass
        self._send_btn.setStyleSheet(
            f"QPushButton#chatSendButton {{"
            f"  background: {theme.BG_SELECTED}; color: {theme.FG}; font-weight: 700;"
            f"  border: 1px solid {theme.BORDER_HOT}; border-radius: 8px;"
            f"  padding: 10px 16px;"
            f"}}"
            f"QPushButton#chatSendButton:hover {{ background: {theme.BG_ELEVATED}; }}"
            f"QPushButton#chatSendButton:pressed {{ background: {theme.BG_HOVER}; }}"
        )
        self._send_btn.clicked.connect(self._submit_input_text)
        composer_body.addWidget(self._send_btn)
        composer_layout.addLayout(composer_body)
        layout.addWidget(self._composer)

        self._thread: QThread | None = None
        self._worker: StreamWorker | None = None
        self._buffer: list[str] = []
        self._streaming = False
        self._assistant_response_cursor: QTextCursor | None = None
        self._has_messages = False
        self._explanation_card: ExplanationCard | None = None
        # 当前流式属于哪种模式 — main_window 在 start_stream 前用 set_stream_mode 标好
        # "anchor" 表示这次流完要插 3 按钮卡片, "free" 表示不要
        self._stream_mode: str = "free"

    # ---------- 上下文显示 ----------
    def set_current_context(self, file_path: str | None, line: int | None, line_text: str | None) -> None:
        # 切到无选中状态 (e.g. 切项目, 还没开文件): 灰按钮 + 默认文字 + 清掉老的展开卡片
        if not file_path or line is None or line < 1:
            if self._current_line is not None:
                self.clear_explanation_card()
            self._current_line = None
            self._current_file_path = None
            self._context_label.setText("尚未选中代码")
            self._context_label.setTextFormat(Qt.TextFormat.PlainText)
            self._quick_btn.setText("解释这一行")
            self._quick_btn.setAccessibleName("解释这一行")
            self._quick_btn.setEnabled(False)
            self._lens.set_context(None, None, None)
            self._composer_scope.setText("未绑定代码")
            self._composer_scope.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
            self._input_shell.set_bound_line(None)
            self._input.setPlaceholderText("先在左侧点一行代码，再问 AI")
            return
        # Step 2 Part C: 行或文件变了, 老的 3 按钮卡片不再适用, 清掉
        if (self._current_line != line) or (self._current_file_path != file_path):
            self.clear_explanation_card()
        snippet = (line_text or "").strip()
        if len(snippet) > 50:
            snippet = snippet[:50] + "…"
        # 文件路径也截断, 只显示最后 2 段, 防止深层路径撑宽
        from pathlib import PurePosixPath
        try:
            parts = PurePosixPath(file_path.replace("\\", "/")).parts
            short_path = "/".join(parts[-2:]) if len(parts) > 2 else file_path
        except Exception:
            short_path = file_path
        self._context_label.setText(
            f"<b>代码证据</b> <code>{short_path}</code>:{line} — "
            f"<span style='color:{theme.FG_FAINT}'>{snippet}</span>"
        )
        self._context_label.setTextFormat(Qt.TextFormat.RichText)
        self._lens.set_context(short_path, line, line_text)
        # Step 2 Part A: 按钮文字带行号 + 启用
        self._current_line = line
        self._current_file_path = file_path
        self._quick_btn.setText(f"解释第 {line} 行")
        self._quick_btn.setAccessibleName(f"解释第 {line} 行")
        self._quick_btn.setEnabled(True)
        self._composer_scope.setText(f"绑定第 {line} 行")
        self._composer_scope.setStyleSheet(_pill_qss(theme.ACCENT, theme.BG_PANEL))
        self._input_shell.set_bound_line(line)
        self._input.setPlaceholderText("继续追问这一行代码，Enter 发送，Shift+Enter 换行")

    def _on_quick_btn_clicked(self) -> None:
        """按钮点击: 发 explain_line_requested 信号, main_window 用 anchor 模式调 LLM."""
        if self._current_line is None:
            return  # disabled 状态下不该走到这里, 兜底
        # 先把"你"气泡显示出来, 让用户知道按了"解释第 N 行"
        self._append_bubble("user", f"解释第 {self._current_line} 行")
        # 切走老卡片 (上一行的)
        self.clear_explanation_card()
        self.explain_line_requested.emit(self._current_line)

    # ---------- ExplanationCard 管理 (Step 2 Part B) ----------
    def show_explanation_card(self) -> None:
        """流式锚点结束后调用. 在输入框上方插入 3 按钮卡片. 老卡片自动顶掉."""
        self.clear_explanation_card()
        card = ExplanationCard()
        card.expansion_requested.connect(self.expansion_requested.emit)
        # 插入到 _input 之前 (layout 最末项是 _input)
        layout = self.layout()
        layout.insertWidget(layout.count() - 1, card)
        self._explanation_card = card

    def clear_explanation_card(self) -> None:
        if self._explanation_card is not None:
            self._explanation_card.disable_all()
            self._explanation_card.setParent(None)
            self._explanation_card.deleteLater()
            self._explanation_card = None

    # ---------- 流式输出 ----------
    def _on_user_submit(self, text: str) -> None:
        self.user_sent.emit(text)
        self._append_bubble("user", text)

    def _submit_input_text(self) -> None:
        text = self._input.take_text()
        if not text:
            self._input.setFocus()
            return
        self._on_user_submit(text)

    # ---------- 思考中 / 思考失败 指示器 (Step 2c+) ----------
    def _start_thinking_indicator(self) -> None:
        self._thinking_dots = 0
        context = f"第 {self._current_line} 行" if self._current_line else "代码证据"
        self._thinking_signal.show_running(context)

    def _tick_thinking(self) -> None:
        self._thinking_dots = (self._thinking_dots + 1) % 4
        self._thinking_signal.set_animation_phase(self._thinking_signal._phase + 0.12)

    def _stop_thinking_indicator(self) -> None:
        self._thinking_signal.stop()

    def _show_thinking_failed(self, reason: str) -> None:
        self._thinking_signal.show_error(reason)

    def _current_evidence_meta(self) -> str:
        if self._current_line:
            return f"绑定代码证据 · 第 {self._current_line} 行"
        return "未绑定代码证据"

    def _insert_replay_article_card(
        self,
        cur: QTextCursor,
        *,
        accent: str,
        background: str,
        border: QColor,
        eyebrow: str,
        title: str,
        body: str,
        meta: str,
        title_color: str = theme.FG,
        body_color: str = theme.FG_DIM,
        response_slot: bool = False,
    ) -> QTextCursor:
        """Insert a quiet web-style replay card and return the next writing cursor."""
        table_fmt = QTextTableFormat()
        table_fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        table_fmt.setBorder(1)
        table_fmt.setBorderBrush(QBrush(border))
        table_fmt.setBackground(QBrush(QColor(background)))
        table_fmt.setCellPadding(0)
        table_fmt.setCellSpacing(0)
        table_fmt.setTopMargin(6)
        table_fmt.setBottomMargin(6)
        table_fmt.setColumnWidthConstraints([
            QTextLength(QTextLength.Type.FixedLength, 4),
            QTextLength(QTextLength.Type.PercentageLength, 100),
        ])

        table = cur.insertTable(1, 2, table_fmt)

        rail = table.cellAt(0, 0)
        rail_fmt = QTextTableCellFormat()
        rail_fmt.setBackground(QBrush(_tone(accent, 130)))
        rail_fmt.setPadding(0)
        rail.setFormat(rail_fmt)

        body_cell = table.cellAt(0, 1)
        body_fmt = QTextTableCellFormat()
        body_fmt.setBackground(QBrush(QColor(background)))
        body_fmt.setLeftPadding(14)
        body_fmt.setRightPadding(14)
        body_fmt.setTopPadding(12)
        body_fmt.setBottomPadding(12)
        body_cell.setFormat(body_fmt)

        body_cursor = body_cell.firstCursorPosition()
        body_cursor.insertHtml(
            f'<div style="color:{accent}; font-size:10px; font-weight:700;">'
            f'{_escape(eyebrow)}</div>'
            f'<div style="color:{title_color}; font-size:14px; font-weight:700; margin-top:4px;">'
            f'{_escape(title)}</div>'
            f'<div style="color:{body_color}; font-size:12px; margin-top:7px; line-height:1.45;">'
            f'{_escape(body)}</div>'
            f'<div style="color:{theme.FG_FAINT}; font-size:11px; margin-top:10px;">'
            f'{_escape(meta)}</div>'
        )
        if response_slot:
            body_cursor.insertBlock()
            return body_cursor

        next_cursor = QTextCursor(cur)
        next_cursor.movePosition(QTextCursor.MoveOperation.End)
        return next_cursor

    def append_assistant_start(self) -> None:
        """流式开头：插入"复盘"标题，把光标定位到正文起点。"""
        self._show_chat_body()
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_assistant_replay_header(cur)
        # 设置 char format 让后续 insertText 在 answer card 内保持正文色
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(245, 246, 248))
        cur.setCharFormat(fmt)
        block_fmt = cur.blockFormat()
        block_fmt.setTopMargin(3)
        block_fmt.setBottomMargin(12)
        cur.setBlockFormat(block_fmt)
        self._view.setTextCursor(cur)
        self._assistant_response_cursor = cur
        self._buffer = []
        self._streaming = True
        self._view.ensureCursorVisible()
        # 启动「思考中」指示器, 等第一个 chunk 到了再关
        self._start_thinking_indicator()

    def append_assistant_chunk(self, chunk: str) -> None:
        if not self._streaming or not chunk:
            return
        # 第一个 chunk = 思考完, 关掉指示器
        if not self._buffer:
            self._stop_thinking_indicator()
        self._buffer.append(chunk)
        cur = self._assistant_response_cursor or self._view.textCursor()
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(theme.FG))
        cur.insertText(chunk, fmt)
        self._assistant_response_cursor = cur
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def append_assistant_done(self) -> None:
        self._streaming = False
        # 兜底: 万一一个 chunk 都没收到 (LLM 立即结束 stream) 也要关指示器
        self._stop_thinking_indicator()
        full = "".join(self._buffer)
        self._buffer = []
        # 万一 LLM 流完返回空, 给用户一个明确反馈, 别只挂个秃秃的 "🤖 复盘" 头
        if not full.strip():
            cur = self._view.textCursor()
            cur.movePosition(QTextCursor.MoveOperation.End)
            self._insert_empty_replay_card(cur)
            self._view.setTextCursor(cur)
        self._assistant_response_cursor = None
        # 收尾：插一个空 block 给下一条消息留间距
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        cur.setBlockFormat(cur.blockFormat())  # reset 缩进
        self._view.setTextCursor(cur)
        self.assistant_finished.emit(full)

    def _insert_empty_replay_card(self, cur: QTextCursor) -> None:
        self._insert_replay_article_card(
            cur,
            accent=theme.DEBT_RISK,
            background=theme.BG_PANEL,
            border=_tone(theme.DEBT_RISK, 48),
            eyebrow="需要重试",
            title="复盘未形成",
            body="AI 这次没有返回可读内容。当前代码证据和问题已保留，可以直接重试这次复盘。",
            meta="代码证据 → 问题 → 复盘 · 等待重新生成",
        )

    def append_error(self, msg: str) -> None:
        self._streaming = False
        self._assistant_response_cursor = None
        self._show_chat_body()
        # 短的原因贴到"思考失败"红框, 长的细节贴到聊天区
        short = msg.split("\n")[0].strip()[:80] or "未知原因"
        self._show_thinking_failed(short)
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_replay_article_card(
            cur,
            accent=theme.DEBT_RISK,
            background=theme.BG_SURFACE,
            border=QColor(255, 255, 255, 30),
            eyebrow="Replay interrupted",
            title="AI 复盘中断",
            body=f"这次回复没有完成，当前代码上下文已经保留。\n\n{msg}",
            meta="检查模型连接 · 保留当前行 · 可以直接重试这次问题",
        )
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def add_user_bubble(self, text: str) -> None:
        """对外暴露的 "贴一个你的气泡" — main_window 在 3 按钮回调里用."""
        self._append_bubble("user", text)

    def _append_bubble(self, role: str, text: str) -> None:
        self._show_chat_body()
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if role == "user":
            self._insert_user_replay_card(cur, text)
            return
        else:
            html = f'<div style="margin:10px 0;color:#ff6b6b">{_escape(text)}</div>'
        cur.insertHtml(html)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def _insert_user_replay_card(self, cur: QTextCursor, text: str) -> None:
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_replay_article_card(
            cur,
            accent=theme.ACCENT,
            background=theme.BG_ELEVATED,
            border=_tone(theme.ACCENT, 44),
            eyebrow="你的问题",
            title=text,
            body="debrief 会把这次追问接到当前代码证据上，而不是当成孤立聊天。",
            meta=f"{self._current_evidence_meta()} · 等待 AI 复盘",
        )
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def _insert_assistant_replay_header(self, cur: QTextCursor) -> QTextCursor:
        title = "从这行代码展开复盘" if self._current_line else "把问题整理成可回放的理解路径"
        return self._insert_replay_article_card(
            cur,
            accent=theme.DEBT_PRIMARY,
            background=theme.BG_PANEL,
            border=QColor(255, 255, 255, 26),
            eyebrow="AI 复盘草稿",
            title=title,
            body="先定位代码证据，再解释推理过程，最后沉淀成可练习的理解路径。",
            meta=f"{self._current_evidence_meta()} · 代码证据 → 推理 → 练习固化",
            response_slot=True,
        )

    def set_stream_mode(self, mode: str) -> None:
        """main_window 在 start_stream 前调一下, 告诉 panel 这次是 anchor 还是 free.
        anchor 模式下流完会插 3 按钮卡片 (前提是 LLM 真按格式回了)."""
        self._stream_mode = mode

    # ---------- 启动 worker ----------
    def start_stream(self, build_stream: Callable) -> None:
        """启动后台流式调用。build_stream() 必须返回 async generator。"""
        if self._thread is not None:
            return  # 简化：一次只跑一个
        self.append_assistant_start()
        self._thread = QThread()
        self._worker = StreamWorker(build_stream)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.chunk.connect(self.append_assistant_chunk)
        self._worker.finished.connect(self._on_stream_done)
        self._worker.failed.connect(self._on_stream_failed)
        self._thread.start()

    def _on_stream_done(self, full: str) -> None:
        self.append_assistant_done()
        self._cleanup_thread()
        # Step 2 Part B/C: anchor 模式且 LLM 严格按 2 段格式回了, 才挂 3 按钮卡片
        if self._stream_mode == "anchor":
            if "💡" in full and "🎯" in full:
                self.show_explanation_card()
            else:
                # 兜底降级 — LLM 没按格式, 不挂卡片. 普通解释照样可读.
                from loguru import logger
                logger.info("anchor 输出未含 💡/🎯, 跳过 ExplanationCard 挂载")
            # 模式只对当次流式有效, 用完归零
            self._stream_mode = "free"

    def _on_stream_failed(self, err: str) -> None:
        self.append_error(f"LLM 调用失败:\n{err}")
        self._cleanup_thread()

    def _cleanup_thread(self) -> None:
        if self._thread:
            self._thread.quit()
            self._thread.wait(2000)
            self._thread = None
            self._worker = None

    def clear(self) -> None:
        self._view.clear()
        self._buffer = []
        self._assistant_response_cursor = None
        self._has_messages = False
        self._body_stack.setCurrentWidget(self._lens)

    def _show_chat_body(self) -> None:
        if not self._has_messages:
            self._has_messages = True
            self._body_stack.setCurrentWidget(self._view)


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )

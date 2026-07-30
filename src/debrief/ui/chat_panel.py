"""AI replay panel rendered as source articles."""
from __future__ import annotations

import asyncio
import math
from threading import Event
from typing import AsyncIterator, Callable

from loguru import logger

from PySide6.QtCore import QEvent, QPointF, QRectF, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QKeyEvent, QLinearGradient, QPainter, QPainterPath, QPen,
    QTextCharFormat, QTextCursor, QTextLength, QTextTableCellFormat, QTextTableFormat,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QTextBrowser, QTextEdit,
    QVBoxLayout, QWidget,
)

from . import theme
from ..core.model_catalog import model_display_name
from ..util.async_worker import new_worker_event_loop, shutdown_asyncio_loop
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .explanation_card import ExplanationField
from .visual_helpers import (
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


StreamRetryCallback = Callable[[dict], None]
StreamBuilder = Callable[[StreamRetryCallback], AsyncIterator[str]]


def _stream_error_status(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _friendly_stream_error(exc: BaseException) -> str:
    status = _stream_error_status(exc)
    if status in {401, 403}:
        return "模型凭据未通过验证，请在“选择大模型”中检查 API Key。"
    if status == 429:
        return "模型服务当前请求较多，自动重试后仍未恢复。当前代码上下文已保留。"
    if isinstance(exc, TimeoutError):
        return "模型响应超时，自动重试后仍未完成。当前代码上下文已保留。"
    if isinstance(exc, (ConnectionError, OSError)) or status in {408, 500, 502, 503, 504}:
        return "模型连接暂时不可用，自动重试后仍未恢复。当前代码上下文已保留。"
    return "模型没有完成这次复盘。当前代码上下文已保留，可以直接重试。"


class StreamWorker(QObject):
    """跑一次 LLM 流式调用的 QThread worker。"""
    chunk = Signal(str)
    progress = Signal(object)
    finished = Signal(str)   # 完整文本
    failed = Signal(str)

    _STAGES = ("整理上下文", "连接模型", "接收回复", "完成复盘")

    def __init__(self, build_stream: StreamBuilder, model: str = ""):
        super().__init__()
        self._build = build_stream
        self._model = str(model or "").strip()
        self._chars = 0
        self._reported_chars = 0
        self._stop_requested = Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None

    def request_stop(self) -> None:
        self._stop_requested.set()
        loop = self._loop
        task = self._task
        if loop is not None and task is not None and not task.done():
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass

    def _emit_progress(
        self,
        active_index: int,
        *,
        error: bool = False,
        retry_event: dict | None = None,
    ) -> None:
        active_index = max(0, min(len(self._STAGES) - 1, int(active_index)))
        queue = []
        for index, label in enumerate(self._STAGES):
            if error and index == active_index:
                state = "error"
            elif active_index == len(self._STAGES) - 1:
                state = "done"
            elif index < active_index:
                state = "done"
            elif index == active_index:
                state = "active"
            else:
                state = "pending"
            queue.append({"code": f"{index + 1:02d}", "label": label, "state": state})
        title = self._STAGES[active_index]
        display_model = model_display_name(self._model)
        message = f"{display_model} 流式连接中"
        if retry_event is not None:
            reason_labels = {
                "rate_limit": "请求较多",
                "timeout": "响应超时",
                "connection": "连接中断",
                "service_unavailable": "服务暂不可用",
            }
            reason = reason_labels.get(str(retry_event.get("kind") or ""), "连接波动")
            delay = float(retry_event.get("delay_seconds") or 0)
            next_attempt = int(retry_event.get("next_attempt") or 1)
            max_attempts = int(retry_event.get("max_attempts") or next_attempt)
            wait_text = f"{delay:g} 秒后" if delay else "立即"
            title = f"正在重新连接 {display_model}"
            message = f"{reason}，{wait_text}进行第 {next_attempt}/{max_attempts} 次连接。"
        elif active_index == 2:
            message = f"已接收 {self._chars} 字符"
        elif active_index == 3:
            message = f"回复完成，共 {self._chars} 字符"
        elif error:
            message = f"{display_model} 连接中断"
        event = {
            "task": "chat_replay",
            "active_index": active_index,
            "title": title,
            "message": message,
            "chars": self._chars,
            "model": self._model,
            "queue": queue,
        }
        if retry_event is not None:
            event["retry"] = dict(retry_event)
        self.progress.emit(event)

    def _report_retry(self, event: dict) -> None:
        self._emit_progress(1, retry_event=event)

    def run(self) -> None:
        loop = new_worker_event_loop()
        self._loop = loop
        try:
            asyncio.set_event_loop(loop)
            self._emit_progress(0)
            task = loop.create_task(self._consume())
            self._task = task
            if self._stop_requested.is_set():
                task.cancel()
            text = loop.run_until_complete(task)
            self._emit_progress(3)
            self.finished.emit(text)
        except asyncio.CancelledError:
            self.failed.emit("复盘已取消")
        except Exception as exc:
            self._emit_progress(2 if self._chars else 1, error=True)
            logger.error(
                "LLM stream failed: type={} status={}",
                type(exc).__name__,
                _stream_error_status(exc),
            )
            self.failed.emit(_friendly_stream_error(exc))
        finally:
            self._task = None
            shutdown_asyncio_loop(loop)
            try:
                loop.close()
            except Exception:
                pass
            self._loop = None

    async def _consume(self) -> str:
        out: list[str] = []
        self._emit_progress(1)
        async for chunk in self._build(self._report_retry):
            out.append(chunk)
            self._chars += len(chunk)
            if self._reported_chars == 0 or self._chars - self._reported_chars >= 96:
                self._reported_chars = self._chars
                self._emit_progress(2)
            self.chunk.emit(chunk)
        return "".join(out)


class _ChatInput(QTextEdit):
    submitted = Signal(str)
    BODY_POINT_SIZE = 13

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("代码证据复盘输入框")
        self.setPlaceholderText("写下复盘线索 · Enter 发送 · Shift+Enter 换行")
        self.setFixedHeight(64)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        self.viewport().setStyleSheet("background: transparent; border: none;")
        font = self.font()
        font.setPointSize(self.BODY_POINT_SIZE)
        self.setFont(font)
        self.setStyleSheet(
            f"QTextEdit {{ background-color: transparent; color: {theme.FG}; "
            "border: none; padding: 8px 9px; selection-background-color: rgba(255,255,255,28); }"
            "QTextEdit:focus { border: none; }"
        )

    def uses_evidence_review_prompt(self) -> bool:
        return True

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


class _ReviewIdentityNode(QWidget):
    """Quiet identity coordinate for the evidence-backed review engine."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(146, 34)
        self.setAccessibleName("debrief 代码教学引擎")
        self.setAccessibleDescription("基于当前代码证据进行解释、提问和验证")
        self.setToolTip("debrief · 代码证据教学")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_evidence_engine_identity(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor(theme.ACCENT)
        points = (QPointF(8, 24), QPointF(18, 10), QPointF(30, 20))
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 86), 0.7))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])
        painter.drawLine(points[0], points[2])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        for point in points:
            painter.drawRect(QRectF(point.x() - 1.5, point.y() - 1.5, 3, 3))
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 36, rect.top() + 7),
            "DEBRIEF",
            scale=1,
            color=accent,
        )
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 36, rect.top() + 18, rect.width() - 40, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "代码证据教学",
        )
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.5))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.end()


def _tone(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _paint_signal_pixel(
    painter: QPainter, point: QPointF, size: float, color: QColor
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(
        QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
    )


def _paint_source_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 5,
    edge_alpha: int = 14,
) -> None:
    base = QColor(theme.BG_SURFACE if active else theme.BG_PANEL)
    base.setAlpha(118 if active else 70)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field_wash.setColorAt(0.0, QColor(255, 255, 255, min(6, fill_alpha + (2 if active else 1))))
    field_wash.setColorAt(0.52, QColor(255, 255, 255, max(1, fill_alpha // 4)))
    field_wash.setColorAt(1.0, QColor(0, 0, 0, 13 if active else 8))
    painter.setBrush(QBrush(field_wash))
    painter.drawRect(rect.adjusted(0.4, 0.4, -0.4, -0.4))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, max(1, int(edge_alpha * 0.64) + (3 if active else 0))), 0.42))
    painter.drawRect(rect)


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 10,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.22, QColor(255, 255, 255, max(1, signal_alpha // 7)))
    bottom.setColorAt(0.76, QColor(214, 232, 238, max(1, signal_alpha // 8)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.32))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.2, rect.top() + 13),
        QPointF(rect.left() + 2.2, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.42, QColor(255, 255, 255, max(1, int(signal_alpha * 0.46))))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(QRectF(rect.left() + 2.2, rect.top() + 13, 0.48, rect.height() - 26))


def _paint_source_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 5,
    frame_alpha: int = 16,
    signal_alpha: int = 18,
) -> None:
    _paint_source_surface(
        painter,
        rect,
        active=frame_alpha >= 28,
        fill_alpha=fill_alpha,
        edge_alpha=max(7, min(24, frame_alpha)),
    )
    paint_black_field_lumen(
        painter,
        rect.adjusted(1.5, 1.5, -1.5, -1.5),
        0.16 + min(0.24, signal_alpha / 180.0),
        tone="#D6E8EE",
        intensity=min(0.14, max(0.035, signal_alpha / 210.0)),
        upper_bias=0.32,
    )
    edge = QLinearGradient(QPointF(rect.left() + 10, rect.top()), QPointF(rect.right() - 10, rect.top()))
    edge.setColorAt(0.0, QColor(255, 255, 255, 0))
    edge.setColorAt(0.32, QColor(255, 255, 255, max(1, signal_alpha // 6)))
    edge.setColorAt(0.68, QColor(214, 232, 238, max(1, signal_alpha // 8)))
    edge.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(edge), 0.34))
    painter.drawLine(QPointF(rect.left() + 10, rect.top() + 0.6), QPointF(rect.right() - 10, rect.top() + 0.6))
    _paint_source_scan_spine(painter, rect, signal_alpha=signal_alpha)


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    enabled: bool = True,
    active: bool = False,
    engaged: bool = False,
) -> None:
    if active or engaged:
        wash = QLinearGradient(port.topLeft(), port.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 8 if active else 5))
        wash.setColorAt(0.50, QColor(174, 231, 255, 4 if active else 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(4.4, max(2.6, port.width() * 0.22))
    frame_alpha = 64 if engaged else 44 if active else 26 if enabled else 12
    cross_alpha = 24 if engaged else 15 if active else 9 if enabled else 4
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_tone(theme.FG, frame_alpha), 0.50))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_tone(theme.FG, cross_alpha), 0.38))
    painter.drawLine(QPointF(port.left() + corner, port.center().y()), QPointF(port.right() - corner, port.center().y()))
    painter.drawLine(QPointF(port.center().x(), port.top() + corner), QPointF(port.center().x(), port.bottom() - corner))


class _LineExplainCommandButton(QPushButton):
    """Open command for reviewing the selected line."""

    LABEL_POINT_SIZE = 12

    def __init__(self, text: str = "复盘这一行", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(164, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        if engaged or pressed:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 0))
            wash.setColorAt(1.0, QColor(174, 231, 255, 8 if pressed else 5))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.5, QColor(255, 255, 255, 32 if engaged else 16 if enabled else 6))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 0.65))
        painter.drawLine(QPointF(rect.left(), rect.top() + 6), QPointF(rect.left(), rect.bottom() - 6))

        font = painter.font()
        font.setPointSize(self.LABEL_POINT_SIZE)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 12,
            rect.top(),
            max(34, rect.width() - 34),
            rect.height(),
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        x = rect.right() - 13
        y = rect.center().y()
        painter.setPen(QPen(_tone(theme.FG, 132 if engaged else 82 if enabled else 30), 1.0))
        painter.drawLine(QPointF(x - 5, y), QPointF(x + 2, y))
        painter.drawLine(QPointF(x - 1, y - 3), QPointF(x + 2, y))
        painter.drawLine(QPointF(x - 1, y + 3), QPointF(x + 2, y))
        painter.end()


class _ComposerSourceField(QFrame):
    """Evidence-bound source field around the replay input."""

    def __init__(self, input_widget: _ChatInput, parent=None):
        super().__init__(parent)
        self._input = input_widget
        self._bound_line: int | None = None
        self._hovered = False
        self._focused = False
        self._phase = 0.0
        self._quiet_segment_mode = True
        self.setAccessibleName("复盘输入源场")
        self.setMinimumHeight(72)
        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(44, 6, 18, 6)
        layout.setSpacing(0)
        layout.addWidget(self._input, 1)
        self._input.installEventFilter(self)

        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._advance)

    def set_bound_line(self, line: int | None) -> None:
        self._bound_line = line if line and line > 0 else None
        if self._bound_line:
            self.setAccessibleDescription(f"输入已绑定第 {self._bound_line} 行代码证据")
        else:
            self.setAccessibleDescription("输入尚未绑定代码证据")
        self._sync_motion()
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        input_widget = getattr(self, "_input", None)
        if input_widget is not None and watched is input_widget:
            if event.type() == QEvent.Type.FocusIn:
                self._focused = True
                self._sync_motion()
                self.update()
            elif event.type() == QEvent.Type.FocusOut:
                self._focused = False
                self._sync_motion()
                self.update()
            elif event.type() == QEvent.Type.Enter:
                self._hovered = True
                self._sync_motion()
                self.update()
        return super().eventFilter(watched, event)

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = True
        self._sync_motion()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = False
        self._sync_motion()
        self.update()
        super().leaveEvent(event)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_motion(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.004)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._bound_line is not None
        engaged = active or self._focused or self._hovered

        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_SURFACE))
            painter.setPen(QPen(QColor(255, 255, 255, 15 if engaged else 8), 0.62))
            painter.drawLine(QPointF(rect.left() + 12, rect.top()), QPointF(rect.right() - 12, rect.top()))
            painter.drawLine(QPointF(rect.left() + 12, rect.bottom()), QPointF(rect.right() - 12, rect.bottom()))
            tone = QColor(theme.ACCENT if active else theme.FG_FAINT)
            tone.setAlpha(188 if active else 72)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            painter.drawRect(QRectF(rect.left() + 17, rect.center().y() - 2, 4, 4))
            painter.setPen(QPen(QColor(255, 255, 255, 16), 0.62))
            painter.drawLine(QPointF(rect.left() + 25, rect.center().y()), QPointF(rect.right() - 16, rect.center().y()))
            if active:
                label = f"L{self._bound_line}"
                _draw_pixel_text(
                    painter,
                    QPointF(rect.left() + 12, rect.top() + 9),
                    label,
                    scale=1,
                    color=tone,
                )
            painter.end()
            return

        _paint_source_field(
            painter,
            rect,
            fill_alpha=2 if engaged else 1,
            frame_alpha=18 if engaged else 7,
            signal_alpha=15 if engaged else 5,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        if engaged:
            paint_twinkling_star_specks(
                painter,
                rect.adjusted(14.0, 8.0, -14.0, -9.0),
                phase + 0.27,
                density=3,
                tone=theme.ACCENT_CYAN,
                signal_alpha=3 if active else 1,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 54.0, rect.center().y() - 9.0, 18.0, 15.0),
                phase + 0.42,
                tone=QColor(246, 248, 250),
                alpha=2 if active else 1,
            )

        port_y = rect.center().y()
        port = QRectF(rect.left() + 14.0, port_y - 9.0, 18.0, 18.0)
        _paint_source_port(painter, port, enabled=True, active=active, engaged=engaged)
        port_center = port.center()
        painter.setPen(QPen(QColor(255, 255, 255, 30 if engaged else 10), 0.52))
        painter.drawLine(QPointF(port_center.x() - 4, port_center.y()), QPointF(port_center.x() + 4, port_center.y()))
        painter.drawLine(QPointF(port_center.x(), port_center.y() - 4), QPointF(port_center.x(), port_center.y() + 4))
        for offset in (-20, 20):
            dot = QPointF(port_center.x(), port_center.y() + offset)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 18 if active else 7))
            painter.drawRect(QRectF(dot.x() - 1.1, dot.y() - 1.1, 2.2, 2.2))
            painter.setPen(QPen(QColor(255, 255, 255, 7 if active else 3), 0.34))
            painter.drawLine(
                QPointF(dot.x(), dot.y() + (2 if offset < 0 else -2)),
                QPointF(port_center.x(), port_center.y() + (offset * 0.42)),
            )

        rail = QRectF(rect.left() + 48, rect.bottom() - 11, rect.width() - 76, 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 7 if active else 2))
        painter.drawRect(rail)
        if engaged:
            pulse_x = rail.left() + rail.width() * (0.08 + 0.84 * self._phase)
            pulse = QLinearGradient(QPointF(pulse_x - 28, rail.center().y()), QPointF(pulse_x + 28, rail.center().y()))
            pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
            pulse.setColorAt(0.5, QColor(255, 255, 255, 16 if active else 7))
            pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(pulse), 0.40))
            painter.drawLine(QPointF(pulse_x - 28, rail.center().y()), QPointF(pulse_x + 28, rail.center().y()))

        if active:
            line_label = f"L{self._bound_line}"
            pixel_size = _pixel_text_size(line_label, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(port_center.x() - pixel_size.width() / 2, rect.top() + 10),
                line_label,
                scale=1,
                color=QColor(255, 255, 255, 68),
            )

        for idx in range(3):
            x = rect.right() - 27 + idx * 8
            size = 3.2 if active and idx == int(self._phase * 3) % 3 else 2.4
            painter.setPen(QPen(QColor(255, 255, 255, 10 if engaged else 4), 0.34))
            painter.setBrush(QColor(255, 255, 255, 30 if active and idx == int(self._phase * 3) % 3 else 9))
            painter.drawRect(QRectF(x - size / 2, rect.top() + 13 - size / 2, size, size))
        painter.end()


class _ComposerRouteStrip(QFrame):
    """Micro route for the evidence-bound chat composer."""

    _STEPS = ("CODE", "CUE", "REVIEW")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bound_line: int | None = None
        self.setMinimumWidth(190)
        self.setMaximumWidth(300)
        self.setFixedHeight(24)
        self.setAccessibleName("复盘输入路径")
        self.setAccessibleDescription("等待代码证据 -> 复盘线索 -> AI 复盘")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_bound_line(self, line: int | None) -> None:
        self._bound_line = line if line and line > 0 else None
        if self._bound_line:
            self.setAccessibleDescription(
                f"第 {self._bound_line} 行代码证据 -> 复盘线索 -> AI 复盘"
            )
        else:
            self.setAccessibleDescription("等待代码证据 -> 复盘线索 -> AI 复盘")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)
        active = self._bound_line is not None

        rail_y = rect.center().y() + 2
        left = rect.left() + 12
        right = rect.right() - 12
        painter.setPen(QPen(QColor(255, 255, 255, 18 if active else 8), 0.62))
        painter.drawLine(QPointF(left, rail_y), QPointF(right, rail_y))

        for index, label in enumerate(self._STEPS):
            x = left + (right - left) * index / (len(self._STEPS) - 1)
            completed = active and index == 0
            current = active and index == 1
            tone = QColor(theme.FG if completed else theme.ACCENT if current else theme.FG_FAINT)
            tone.setAlpha(154 if completed else 190 if current else 58)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            size = 4.0 if current else 3.0
            painter.drawRect(QRectF(x - size / 2, rail_y - size / 2, size, size))
            _draw_pixel_text(
                painter,
                QPointF(x - _pixel_text_size(label[:2], scale=1).width() / 2, rect.top() + 1),
                label[:2],
                scale=1,
                color=tone,
            )

        if active:
            code = f"L{self._bound_line}"
            size = _pixel_text_size(code, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(rect.right() - size.width() - 4, rect.top() + 1),
                code,
                scale=1,
                color=QColor(255, 255, 255, 74),
            )
        painter.end()


class _ChatComposerFrame(QFrame):
    """Thin spatial dock for the evidence-bound prompt composer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._bound_line: int | None = None
        self._quiet_segment_mode = True
        self.setObjectName("ChatComposer")
        self.setAccessibleName("AI 复盘输入台")
        self.setAccessibleDescription("输入台尚未绑定代码证据")
        self.setStyleSheet("QFrame#ChatComposer { background: transparent; border: none; } QLabel { background: transparent; }")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_bound_line(self, line: int | None) -> None:
        self._bound_line = line if line and line > 0 else None
        if self._bound_line:
            self.setAccessibleDescription(f"输入台已绑定第 {self._bound_line} 行代码证据")
        else:
            self.setAccessibleDescription("输入台尚未绑定代码证据")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._bound_line is not None

        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_PANEL))
            painter.setPen(QPen(QColor(255, 255, 255, 12 if active else 7), 0.62))
            painter.drawLine(QPointF(rect.left() + 12, rect.top()), QPointF(rect.right() - 12, rect.top()))
            painter.drawLine(QPointF(rect.left() + 12, rect.bottom()), QPointF(rect.right() - 12, rect.bottom()))
            painter.end()
            return

        _paint_source_field(
            painter,
            rect,
            fill_alpha=2 if active else 1,
            frame_alpha=12 if active else 6,
            signal_alpha=12 if active else 4,
        )

        divider = QLinearGradient(QPointF(rect.left() + 16, rect.top() + 32), QPointF(rect.right() - 16, rect.top() + 32))
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.30, QColor(255, 255, 255, 3))
        divider.setColorAt(0.70, QColor(214, 232, 238, 3 if active else 1))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 0.38))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 32), QPointF(rect.right() - 16, rect.top() + 32))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(9):
            alpha = 18 if active and index in {1, 4, 7} else 7
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawRect(int(rect.left() + 16 + index * 7), int(rect.top() + 13), 2, 2)

        route = QPainterPath()
        route.moveTo(rect.left() + 16, rect.top() + 40)
        route.lineTo(rect.left() + 16, rect.bottom() - 24)
        route.quadTo(rect.left() + 16, rect.bottom() - 13, rect.left() + 28, rect.bottom() - 13)
        route.lineTo(rect.right() - 72, rect.bottom() - 13)
        route_pen = QLinearGradient(QPointF(rect.left() + 16, rect.top() + 40), QPointF(rect.right() - 72, rect.bottom() - 13))
        route_pen.setColorAt(0.0, QColor(255, 255, 255, 10 if active else 5))
        route_pen.setColorAt(0.72, QColor(214, 232, 238, 4 if active else 2))
        route_pen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(route_pen), 0.38))
        painter.drawPath(route)

        _paint_source_port(
            painter,
            QRectF(rect.left() + 11, rect.top() + 40, 10, 10),
            enabled=True,
            active=active,
            engaged=active,
        )
        painter.end()


class _SendNodeButton(QPushButton):
    """Unboxed send command at the end of the review input."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("")
        self.setAccessibleName("发送复盘线索")
        self.setToolTip("发送复盘线索")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(44, 72)
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        if engaged or pressed:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 0))
            wash.setColorAt(1.0, QColor(174, 231, 255, 9 if pressed else 5))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.5, QColor(255, 255, 255, 32 if engaged else 14 if enabled else 5))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 0.65))
        painter.drawLine(QPointF(rect.left(), rect.top() + 10), QPointF(rect.left(), rect.bottom() - 10))

        center = QPointF(rect.center().x(), rect.center().y())
        pen = QPen(QColor(255, 255, 255, 118 if enabled else 40), 1.12)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(QPointF(center.x() - 5, center.y()), QPointF(center.x() + 5, center.y()))
        path = QPainterPath()
        path.moveTo(center.x() + 1, center.y() - 5)
        path.lineTo(center.x() + 6, center.y())
        path.lineTo(center.x() + 1, center.y() + 5)
        painter.drawPath(path)

        painter.end()


class _ReplayLedgerView(QTextBrowser):
    """Black-field replay ledger behind source articles."""

    BODY_POINT_SIZE = 11

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setAccessibleName("AI 复盘源流")
        self.setOpenExternalLinks(True)
        self.document().setDocumentMargin(14)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(self.BODY_POINT_SIZE)
        self.setFont(font)
        self.setStyleSheet(
            f"QTextBrowser {{ background: transparent; color: {theme.FG}; "
            "border: none; padding: 5px; selection-background-color: rgba(255,255,255,28); }"
            f"QTextBrowser QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px 4px 2px; }}"
            f"QTextBrowser QScrollBar::handle:vertical {{ background: rgba(255,255,255,36); "
            f"min-height: 34px; }}"
            f"QTextBrowser QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,62); }}"
            f"QTextBrowser QScrollBar::add-line:vertical, QTextBrowser QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QTextBrowser QScrollBar::add-page:vertical, QTextBrowser QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_replay_coordinate_aperture(self) -> bool:
        return True

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.viewport().update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.viewport().rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() > 0 and rect.height() > 0:
            painter.fillRect(rect, QColor(14, 15, 13))
            _paint_source_surface(painter, rect, fill_alpha=3, edge_alpha=8)
            paint_black_field_lumen(
                painter,
                rect.adjusted(2.0, 2.0, -2.0, -2.0),
                0.27,
                tone="#D6E8EE",
                intensity=0.08,
                upper_bias=0.30,
            )

            field = rect.adjusted(16, 14, -16, -14)
            painter.setPen(QPen(QColor(255, 255, 255, 2), 0.32))
            for index in range(1, 5):
                x = field.left() + field.width() * index / 5
                painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))
            for index in range(1, 4):
                y = field.top() + field.height() * index / 4
                painter.drawLine(QPointF(field.left(), y), QPointF(field.right(), y))

            _paint_source_scan_spine(painter, rect, signal_alpha=6)
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(9):
                hot = index in {2, 5, 8}
                painter.setBrush(QColor(255, 255, 255, 10 if hot else 4))
                painter.drawRect(
                    QRectF(rect.left() + 15 + index * 8, rect.top() + 12, 1.8, 1.8)
                )
            self._paint_replay_coordinate_aperture(painter, rect)
        painter.end()
        super().paintEvent(event)

    def _paint_replay_coordinate_aperture(self, painter: QPainter, rect: QRectF) -> None:
        if rect.width() < 380 or rect.height() < 220:
            return

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        pane = QRectF(
            rect.right() - min(216.0, rect.width() * 0.34),
            rect.top() + 22.0,
            min(192.0, rect.width() * 0.30),
            52.0,
        )
        painter.save()
        wash = QLinearGradient(pane.topLeft(), pane.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.42, QColor(246, 248, 250, 3))
        wash.setColorAt(0.72, QColor(214, 232, 238, 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(pane)

        edge = 7.0
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 11), 0.36))
        painter.drawLine(pane.topLeft(), QPointF(pane.left() + edge, pane.top()))
        painter.drawLine(pane.topLeft(), QPointF(pane.left(), pane.top() + edge))
        painter.drawLine(QPointF(pane.right() - edge, pane.top()), pane.topRight())
        painter.drawLine(pane.topRight(), QPointF(pane.right(), pane.top() + edge))
        painter.drawLine(QPointF(pane.left(), pane.bottom() - edge), pane.bottomLeft())
        painter.drawLine(pane.bottomLeft(), QPointF(pane.left() + edge, pane.bottom()))
        painter.drawLine(QPointF(pane.right() - edge, pane.bottom()), pane.bottomRight())
        painter.drawLine(pane.bottomRight(), QPointF(pane.right(), pane.bottom() - edge))

        lane_y = pane.center().y() + 7.0
        left = pane.left() + 18.0
        right = pane.right() - 18.0
        guide = QLinearGradient(QPointF(left, lane_y), QPointF(right, lane_y))
        guide.setColorAt(0.0, QColor(255, 255, 255, 0))
        guide.setColorAt(0.28, QColor(246, 248, 250, 7))
        guide.setColorAt(0.66, QColor(214, 232, 238, 5))
        guide.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(guide), 0.34))
        painter.drawLine(QPointF(left, lane_y), QPointF(right, lane_y))

        labels = ("SRC", "CUE", "REV")
        for index, label in enumerate(labels):
            x = left + (right - left) * index / 2
            pulse = (1 + math.sin((phase + index * 0.21) * math.tau)) / 2
            active = index == int((phase * 3) % 3)
            size = 3.4 if active else 2.4
            painter.setPen(QPen(QColor(246, 248, 250, 38 if active else 18), 0.28))
            painter.setBrush(QColor(214, 232, 238, int((24 if active else 10) + pulse * 5)))
            painter.drawRect(QRectF(x - size / 2, lane_y - size / 2, size, size))
            _draw_pixel_text(
                painter,
                QPointF(x - _pixel_text_size(label, scale=1).width() / 2, pane.top() + 10.0),
                label,
                scale=1,
                color=QColor(246, 248, 250, 58 if active else 34),
            )

        sweep_x = left + (right - left) * ((phase * 0.62 + 0.16) % 1.0)
        sweep = QLinearGradient(QPointF(sweep_x - 24.0, lane_y), QPointF(sweep_x + 10.0, lane_y))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.64, QColor(214, 232, 238, 12))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 0.28))
        painter.drawLine(QPointF(max(left, sweep_x - 24.0), lane_y), QPointF(min(right, sweep_x + 10.0), lane_y))
        painter.restore()


def _shorten(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(4, limit - 1)] + "…"


def _source_node_qss(color: str = theme.FG_DIM) -> str:
    return (
        f"color: {color}; background: transparent; "
        "border: none; border-top: 1px solid rgba(255,255,255,12); "
        "border-bottom: 1px solid rgba(174,231,255,4); "
        "padding: 5px 6px 3px 6px; font-size: 11px; font-weight: 600;"
    )


def _html_color(color: str) -> str:
    qcolor = QColor(color)
    return qcolor.name() if qcolor.isValid() else color


def _replay_article_code(eyebrow: str, *, response_slot: bool = False) -> str:
    normalized = (eyebrow or "").strip().lower()
    if response_slot or "ai" in normalized:
        return "AI"
    if "interrupted" in normalized or "需要重试" in normalized:
        return "ERR"
    if "复盘线索" in eyebrow:
        return "USER"
    return "SRC"


class _ChatRepairLens(QWidget):
    """Empty-state lens that turns selected code evidence into a replay route."""

    BODY_POINT_SIZE = 11
    STAGE_POINT_SIZE = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file_path = ""
        self._line = 0
        self._line_text = ""
        self._phase = 0.0
        self._quiet_segment_mode = True
        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(260)
        self.setAccessibleName("复盘证据接入镜头")
        self.setToolTip("选中代码行后, debrief 会把代码证据接入 AI 复盘和练习固化")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(420, 300)

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_evidence_route_lens(self) -> bool:
        return False

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_context(self, file_path: str | None, line: int | None, line_text: str | None) -> None:
        self._file_path = file_path or ""
        self._line = max(0, int(line or 0))
        self._line_text = (line_text or "").strip()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._timer.isActive():
            self._timer.stop()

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
        self._phase = (self._phase + 0.0028) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        if self._quiet_segment_mode:
            self._paint_quiet_route(painter, rect)
            painter.end()
            return

        _paint_source_surface(painter, rect, fill_alpha=1, edge_alpha=6)
        _paint_source_scan_spine(painter, rect, signal_alpha=5)
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            phase + 0.23,
            tone="#D6E8EE",
            intensity=0.08,
            upper_bias=0.30,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 16.0, -18.0, -18.0),
            phase + 0.31,
            density=3,
            tone=theme.ACCENT_CYAN,
            signal_alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 68.0, rect.top() + 31.0, 22.0, 18.0),
            phase + 0.42,
            tone=QColor(246, 248, 250),
            alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.left() + 33.0, rect.bottom() - 59.0, 18.0, 15.0),
            phase + 0.78,
            tone=QColor(214, 232, 238),
            alpha=1,
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 16, rect.top() + 14),
            "REPLAY LENS",
            scale=1,
            color=QColor(255, 255, 255, 68),
        )

        cx = rect.center().x()
        cy = rect.center().y() - rect.height() * 0.06
        radius = min(rect.width(), rect.height()) * 0.24
        self._paint_lens(painter, QPointF(cx, cy), radius)
        self._paint_copy(painter, rect, cy, radius)
        painter.end()

    def _paint_quiet_route(self, painter: QPainter, rect: QRectF) -> None:
        has_context = bool(self._file_path and self._line)
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12, rect.top() + 10),
            "REVIEW ROUTE",
            scale=1,
            color=QColor(theme.FG_FAINT),
        )
        title = f"复盘第 {self._line} 行" if has_context else "选择代码证据"
        title_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 15)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 28, rect.width() - 24, 30),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )
        body = (
            _shorten(self._line_text or "这一行代码会成为复盘证据。", 64)
            if has_context
            else "从左侧选择一行代码，把证据、理解线索和复盘结果接在一起。"
        )
        painter.setFont(
            QFont(theme.FONT_UI.split(",")[0].strip(' "'), self.BODY_POINT_SIZE)
        )
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 62, rect.width() - 24, 36),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            body,
        )
        left = rect.left() + 18
        right = rect.right() - 18
        y = rect.top() + min(136.0, rect.height() * 0.56)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.68))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        for index, label in enumerate(("证据", "线索", "复盘")):
            x = left + (right - left) * index / 2
            completed = has_context and index == 0
            current = (has_context and index == 1) or (not has_context and index == 0)
            tone = QColor(theme.FG if completed else theme.ACCENT if current else theme.FG_FAINT)
            tone.setAlpha(164 if completed else 194 if current else 60)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            size = 5.0 if current else 3.6
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
            painter.setFont(
                QFont(
                    theme.FONT_UI.split(",")[0].strip(' "'),
                    self.STAGE_POINT_SIZE,
                )
            )
            painter.setPen(tone)
            painter.drawText(QRectF(x - 28, y + 9, 56, 14), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_lens(self, painter: QPainter, center: QPointF, radius: float) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for layer in range(3):
            stretch = 0.52 + layer * 0.18
            alpha = 18 - layer * 4
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.44))
            width = radius * (1.56 + layer * 0.36)
            height = radius * stretch * 2
            painter.drawRect(QRectF(center.x() - width / 2, center.y() - height / 2, width, height))

        points = [
            ("代码证据", -0.55),
            ("线索", 0.0),
            ("复盘", 0.55),
        ]
        node_points: list[QPointF] = []
        for _label, offset in points:
            node_points.append(QPointF(center.x() + radius * 1.08 * offset, center.y()))

        self._paint_route_field(painter, center, radius, phase)

        painter.setPen(QPen(QColor(0, 0, 0, 32), 2.2))
        painter.drawLine(QPointF(node_points[0].x(), center.y() + 1.6), QPointF(node_points[-1].x(), center.y() + 1.6))
        painter.setPen(QPen(QColor(255, 255, 255, 15), 0.56))
        painter.drawLine(node_points[0], node_points[-1])

        pulse_x = node_points[0].x() + (node_points[-1].x() - node_points[0].x()) * self._phase
        pulse = QPointF(pulse_x, center.y())
        tail = QPointF(max(node_points[0].x(), pulse_x - radius * 0.46), center.y())
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.76))
        painter.drawLine(tail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 42))
        painter.drawRect(QRectF(pulse.x() - 1.1, pulse.y() - 1.1, 2.2, 2.2))

        for idx, (label, _offset) in enumerate(points):
            point = node_points[idx]
            active = idx == (0 if self._file_path else 1)
            size = 11.2 if active else 9.0
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                enabled=True,
                active=active,
                engaged=active,
            )

            font = QFont()
            font.setPointSize(8)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG_DIM if not active else theme.FG)))
            painter.drawText(QRectF(point.x() - 38, point.y() + 11, 76, 14), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_route_field(self, painter: QPainter, center: QPointF, radius: float, phase: float) -> None:
        painter.save()
        width = radius * 2.95
        height = radius * 1.42
        field = QRectF(center.x() - width / 2, center.y() - height / 2, width, height)
        for index, y_ratio in enumerate((0.22, 0.50, 0.78)):
            y = field.top() + field.height() * y_ratio
            line = QLinearGradient(QPointF(field.left(), y), QPointF(field.right(), y))
            line.setColorAt(0.0, QColor(255, 255, 255, 0))
            line.setColorAt(0.32, QColor(255, 255, 255, 3 + index))
            line.setColorAt(0.68, QColor(214, 232, 238, 2 + index))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.30))
            painter.drawLine(QPointF(field.left(), y), QPointF(field.right(), y))

        for index, x_ratio in enumerate((0.16, 0.36, 0.64, 0.84)):
            x = field.left() + field.width() * x_ratio
            alpha = 3 + int((1 + math.sin(phase * math.tau + index * 0.72)) * 2)
            painter.setPen(QPen(QColor(255, 255, 255, max(1, alpha - 1)), 0.26))
            painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))

        for index in range(3):
            t = (phase + index * 0.27) % 1.0
            x = field.left() + field.width() * t
            y = center.y() + math.sin((t + index * 0.16) * math.tau) * radius * 0.22
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 15 - index * 3))
            painter.drawRect(QRectF(x - 0.8, y - 0.8, 1.6, 1.6))
        painter.restore()

    def _paint_copy(self, painter: QPainter, rect: QRectF, cy: float, radius: float) -> None:
        has_context = bool(self._file_path and self._line)
        top = rect.top() + 16
        label = "AI 复盘镜头"
        title = "选中一行代码, 让 debrief 开始复盘" if not has_context else f"{self._file_path}:{self._line}"
        body = (
            "选中代码后, debrief 只保留证据、线索和练习三个必要节点。"
            if not has_context
            else _shorten(self._line_text or "这一行代码会作为 AI 复盘证据。", 72)
        )

        eyebrow = QFont()
        eyebrow.setPointSize(8)
        eyebrow.setBold(True)
        painter.setFont(eyebrow)
        _ = label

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


class _ChatReplayTrace(QWidget):
    """Compact spatial signal for the replay generation state."""

    _STAGES = ("上下文", "模型", "回复", "完成")
    LABEL_POINT_SIZE = 9

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self._active_index = 0
        self._queue_rows: list[dict[str, str]] = []
        self._queue_revision = 0
        self._chars = 0
        self.setMinimumSize(184, 44)
        self.setMaximumHeight(50)
        self.setAccessibleName("复盘生成信号图")
        self.setToolTip("代码证据、复盘线索和 AI 复盘正在连接")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(198, 78)

    def uses_source_ports(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_realtime_backend_queue(self) -> bool:
        return True

    def uses_open_backend_route(self) -> bool:
        return True

    def set_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        rows = []
        for raw in event.get("queue") or []:
            if not isinstance(raw, dict):
                continue
            rows.append(
                {
                    "code": str(raw.get("code") or f"{len(rows) + 1:02d}"),
                    "label": str(raw.get("label") or "等待"),
                    "state": str(raw.get("state") or "pending"),
                }
            )
        if rows != self._queue_rows:
            self._queue_revision += 1
        self._queue_rows = rows
        try:
            self._active_index = max(0, min(max(0, len(rows or self._STAGES) - 1), int(event.get("active_index", 0))))
        except (TypeError, ValueError):
            self._active_index = 0
        try:
            self._chars = max(0, int(event.get("chars") or 0))
        except (TypeError, ValueError):
            self._chars = 0
        self._mode = "error" if any(row["state"] == "error" for row in rows) else "running"
        self.setAccessibleDescription(
            f"实时复盘队列: 第 {self._active_index + 1} 阶段; {self._chars} 字符; 事件 {self._queue_revision}"
        )
        self.update()

    def queue_snapshot(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._queue_rows]

    def queue_event_clock(self) -> dict[str, int]:
        return {"revision": self._queue_revision, "active_index": self._active_index, "chars": self._chars}

    def set_state(self, mode: str, phase: float) -> None:
        self._mode = mode if mode in {"running", "error"} else "running"
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(8, 5, -8, -5)
        rows = self._queue_rows or [
            {"code": f"{index + 1:02d}", "label": label, "state": "active" if index == self._active_index else "pending"}
            for index, label in enumerate(self._STAGES)
        ]
        active_index = max(0, min(len(rows) - 1, self._active_index))
        left = rect.left() + 10
        right = rect.right() - 10
        y = rect.center().y() + 5
        span = max(1.0, right - left)
        points = [
            QPointF(left + span * index / max(1, len(rows) - 1), y)
            for index in range(len(rows))
        ]
        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.58))
        painter.drawLine(points[0], points[-1])

        if active_index > 0:
            tone = theme.DEBT_RISK if self._mode == "error" else theme.ACCENT
            painter.setPen(QPen(_tone(tone, 66), 0.72))
            painter.drawLine(points[0], points[active_index])

        if self._mode == "running":
            start = points[max(0, active_index - 1)]
            end = points[active_index]
            signal = QPointF(
                start.x() + (end.x() - start.x()) * self._phase,
                y,
            )
            _paint_signal_pixel(painter, signal, 2.2, _tone(theme.ACCENT, 180))

        for index, row in enumerate(rows):
            point = points[index]
            active = index == active_index
            complete = row.get("state") == "done"
            error = row.get("state") == "error"
            tone = theme.DEBT_RISK if error else theme.ACCENT if active else theme.FG
            _paint_signal_pixel(
                painter,
                point,
                4.0 if active else 2.6,
                _tone(tone, 220 if active else 130 if complete else 54),
            )
            font = QFont()
            font.setPointSize(self.LABEL_POINT_SIZE)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            label = self._STAGES[index] if index < len(self._STAGES) else row["label"]
            painter.drawText(
                QRectF(point.x() - 25, rect.top(), 50, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _ChatReplaySignal(QFrame):
    """Text-backed micro interaction for chat replay generation and interruption."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._mode = "running"
        self._generation_progress: dict = {}
        self._visibility_token = 0
        self.setObjectName("ChatReplaySignal")
        self.setAccessibleName("复盘生成状态")
        self.setVisible(False)
        self.setMinimumHeight(74)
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
        self._meta_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px; font-weight: 600;")
        copy.addWidget(self._title_label)
        copy.addWidget(self._detail_label)
        copy.addWidget(self._meta_label)
        layout.addLayout(copy, 1)

        self._trace = _ChatReplayTrace()
        layout.addWidget(self._trace, 0, Qt.AlignmentFlag.AlignVCenter)

        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._advance)
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._hide_after_error)
        self._auto_hide_token = 0

    def uses_source_ports(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_backend_progress_binding(self) -> bool:
        return True

    def uses_open_backend_route(self) -> bool:
        return self._trace.uses_open_backend_route()

    def show_running(self, context_label: str | None = None) -> None:
        self._visibility_token += 1
        self._auto_hide_timer.stop()
        self._mode = "running"
        self._title_label.setText("复盘信号生成中")
        self._detail_label.setText("正在把当前代码证据、复盘线索和 AI 复盘接成一条可回放的学习路径。")
        self._meta_label.setText(f"{context_label or '代码证据'} · 证据 → 线索 → 复盘")
        self.setAccessibleDescription(self._detail_label.text())
        initial = {
            "task": "chat_replay",
            "active_index": 0,
            "title": "整理上下文",
            "message": "正在整理当前代码证据与复盘线索",
            "chars": 0,
            "queue": [
                {"code": "01", "label": "整理上下文", "state": "active"},
                {"code": "02", "label": "连接模型", "state": "pending"},
                {"code": "03", "label": "接收回复", "state": "pending"},
                {"code": "04", "label": "完成复盘", "state": "pending"},
            ],
        }
        self._generation_progress = initial
        self._trace.set_progress(initial)
        self._trace.set_state(self._mode, self._phase)
        self.setVisible(True)
        if theme.reduce_motion_enabled():
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def show_error(self, reason: str, *, auto_hide_ms: int = 10000) -> None:
        self._visibility_token += 1
        token = self._visibility_token
        self._auto_hide_timer.stop()
        self._mode = "error"
        self._timer.stop()
        short_reason = _shorten(reason, 92)
        self._title_label.setText("复盘中断")
        self._detail_label.setText(short_reason)
        self._meta_label.setText("上下文已保留 · 检查模型连接后可直接重试")
        self.setAccessibleDescription(f"复盘中断: {short_reason}")
        error_event = {
            "task": "chat_replay",
            "active_index": 1,
            "title": "连接中断",
            "message": short_reason,
            "chars": int(self._generation_progress.get("chars") or 0),
            "queue": [
                {"code": "01", "label": "整理上下文", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "error"},
                {"code": "03", "label": "接收回复", "state": "pending"},
                {"code": "04", "label": "完成复盘", "state": "pending"},
            ],
        }
        self._generation_progress = error_event
        self._trace.set_progress(error_event)
        self._trace.set_state(self._mode, 0.72)
        self.setVisible(True)
        if auto_hide_ms > 0:
            self._auto_hide_token = token
            self._auto_hide_timer.start(auto_hide_ms)

    def stop(self) -> None:
        self._visibility_token += 1
        self._auto_hide_timer.stop()
        if self._timer.isActive():
            self._timer.stop()
        self.setVisible(False)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._trace.set_state(self._mode, self._phase)
        self.update()

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict) or event.get("task") != "chat_replay":
            return
        self._auto_hide_timer.stop()
        self._generation_progress = dict(event)
        title = str(event.get("title") or "复盘生成中")
        model = str(event.get("model") or "").strip()
        display_model = model_display_name(model)
        message = str(event.get("message") or f"{display_model} 正在处理当前复盘")
        chars = int(event.get("chars") or 0)
        self._mode = "error" if any(
            isinstance(row, dict) and row.get("state") == "error"
            for row in event.get("queue") or []
        ) else "running"
        self._title_label.setText(title)
        self._detail_label.setText(message)
        self._meta_label.setText(f"{display_model} 实时事件 · {chars} 字符")
        self.setAccessibleDescription(f"{title}: {message}")
        self._trace.set_progress(event)
        self._trace.set_state(self._mode, self._phase)
        self.setVisible(True)
        if theme.reduce_motion_enabled():
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()

    def current_generation_progress(self) -> dict:
        return dict(self._generation_progress)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.004)

    def _hide_if_current(self, token: int) -> None:
        if token == self._visibility_token:
            self.stop()

    def _hide_after_error(self) -> None:
        self._hide_if_current(self._auto_hide_token)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._auto_hide_timer.stop()
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        line = QLinearGradient(rect.topLeft(), rect.topRight())
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.18, QColor(255, 255, 255, 18))
        line.setColorAt(0.72, _tone(theme.ACCENT, 18 if self._mode == "running" else 8))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.56))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        painter.end()


class ChatPanel(QWidget):
    """代码证据复盘面板。

    外部接口：
      • set_current_context(file_path, line, line_text) — 主窗口告知当前选中点
      • request_debrief(question, on_assistant_done) — 调 LLM, 流式渲染
      • clear() — 清空显示
    """
    user_sent = Signal(str)                 # 用户输入了复盘线索
    assistant_finished = Signal(str)        # 完整回复
    explain_line_requested = Signal(int)    # legacy signal name; 「复盘第 N 行」按钮触发 anchor 模式
    retry_line_requested = Signal(int)      # 重试同一次 anchor，不重复写入复盘线索
    expansion_requested = Signal(str)       # 3 按钮 — kind: principle/alternatives/if_not

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ambient_phase = 0.0
        self._quiet_segment_mode = True
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(180)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        self.setStyleSheet("ChatPanel { background: transparent; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 8, 8)
        layout.setSpacing(8)

        header_row = QHBoxLayout()
        self._context_label = QLabel("尚未选中代码")
        self._context_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,16); "
            "border-bottom: 1px solid rgba(255,255,255,7); "
            "padding: 5px 8px 4px 8px;"
        )
        # Step 2e+: 防止长文件路径/长行 snippet 撑宽 chat 区导致 splitter 抖动
        from PySide6.QtWidgets import QSizePolicy
        self._context_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._context_label.setMinimumWidth(0)
        header_row.addWidget(self._context_label, 1)

        self._review_identity = _ReviewIdentityNode()
        header_row.addWidget(self._review_identity)

        self._quick_btn = _LineExplainCommandButton("复盘这一行")
        self._quick_btn.setAccessibleName("复盘这一行")
        self._quick_btn.setEnabled(False)  # 没选中行时不可点
        self._quick_btn.clicked.connect(self._on_quick_btn_clicked)
        header_row.addWidget(self._quick_btn)
        layout.addLayout(header_row)

        # Step 2 Part A: 跟踪当前选中行 + 文件, 按钮文字 / enabled 状态同步
        self._current_line: int | None = None
        self._current_file_path: str | None = None
        self._anchor_retry_available = False
        self._active_stream_line: int | None = None

        self._body_stack = QStackedWidget()
        self._body_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")
        self._lens = _ChatRepairLens()
        self._body_stack.addWidget(self._lens)

        self._view = _ReplayLedgerView()
        self._body_stack.addWidget(self._view)
        self._body_stack.setCurrentWidget(self._lens)
        layout.addWidget(self._body_stack, 1)

        self._thinking_signal = _ChatReplaySignal()
        layout.addWidget(self._thinking_signal)
        self._thinking_timer = self._thinking_signal._timer
        self._thinking_dots = 0

        self._composer = _ChatComposerFrame()
        composer_layout = QVBoxLayout(self._composer)
        composer_layout.setContentsMargins(12, 9, 10, 10)
        composer_layout.setSpacing(7)
        composer_head = QHBoxLayout()
        composer_head.setSpacing(8)
        composer_title = _PixelLabel("REVIEW INPUT", scale=1, color=theme.FG_FAINT)
        composer_head.addWidget(composer_title, 0)
        self._composer_route = _ComposerRouteStrip()
        composer_head.addWidget(self._composer_route, 1, Qt.AlignmentFlag.AlignVCenter)
        self._composer_scope = QLabel("未绑定代码")
        self._composer_scope.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._composer_scope.setMinimumWidth(82)
        self._composer_scope.setStyleSheet(_source_node_qss(theme.FG_FAINT))
        composer_head.addWidget(self._composer_scope)
        composer_layout.addLayout(composer_head)

        composer_body = QHBoxLayout()
        composer_body.setSpacing(8)
        self._input = _ChatInput()
        self._input.setPlaceholderText("先在左侧选择代码证据，再输入复盘线索")
        self._input.submitted.connect(self._on_user_submit)
        self._input_shell = _ComposerSourceField(self._input)
        self._input_shell.set_bound_line(None)
        composer_body.addWidget(self._input_shell, 1)
        self._send_btn = _SendNodeButton()
        self._send_btn.setObjectName("chatSendButton")
        self._send_btn.clicked.connect(self._submit_input_text)
        composer_body.addWidget(self._send_btn)
        composer_layout.addLayout(composer_body)
        layout.addWidget(self._composer)

        self._thread: QThread | None = None
        self._worker: StreamWorker | None = None
        self._buffer: list[str] = []
        self._streaming = False
        self._stream_retired = False
        self._assistant_response_cursor: QTextCursor | None = None
        self._active_attempt_start: int | None = None
        self._recoverable_attempt_start: int | None = None
        self._has_messages = False
        self._explanation_field: ExplanationField | None = None
        # 当前流式属于哪种模式 — main_window 在 start_stream 前用 set_stream_mode 标好
        # "anchor" 表示这次流完要插 3 按钮源场, "free" 表示不要
        self._stream_mode: str = "free"

    def has_replay_context(self) -> bool:
        return bool(
            self._has_messages
            and self._current_file_path
            and self._current_line is not None
        )

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._ambient_timer.stop()
            return
        self._ambient_phase = (self._ambient_phase + 0.0024) % 1.0
        self._view.set_visual_phase(self._ambient_phase)
        self.update()

    def uses_replay_black_field(self) -> bool:
        return False

    def uses_replay_motion_accents(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_shared_micro_scene_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_replay_teaching_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        content = rect.adjusted(8, 8, -8, -8)
        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_PANEL))
            painter.setPen(QPen(QColor(255, 255, 255, 11), 0.62))
            painter.drawLine(QPointF(content.left(), content.top()), QPointF(content.right(), content.top()))
            painter.end()
            return
        self._paint_replay_black_field(painter, content)
        self._paint_replay_motion_accents(painter, content)
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        paint_micro_scene_accents(
            painter,
            content.adjusted(12, 10, -12, -14),
            phase + 0.24,
            density=4,
            tone=theme.ACCENT_CYAN,
            signal_alpha=2,
            wire_volume=True,
            scan=True,
        )
        paint_twinkling_star_specks(
            painter,
            content.adjusted(18.0, 14.0, -18.0, -18.0),
            phase + 0.39,
            density=3,
            tone=theme.ACCENT_CYAN,
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.right() - 82.0,
                content.top() + content.height() * 0.18,
                20.0,
                16.0,
            ),
            phase + 0.64,
            tone=QColor(246, 248, 250),
            alpha=1,
        )

        spacing = 76
        phase_px = int(phase * spacing)
        for x in range(int(content.left()) - spacing + phase_px, int(content.right()) + spacing, spacing):
            for y in range(int(content.top()) + 6, int(content.bottom()), spacing):
                shimmer = (1 + math.sin(phase * math.tau + x * 0.023 + y * 0.017)) / 2
                alpha = 1 + int(shimmer * 1)
                if (x * 11 + y * 5) % 19 == 0:
                    alpha += 1
                painter.setPen(QPen(QColor(255, 255, 255, min(alpha, 3)), 1))
                painter.drawPoint(QPointF(x, y))

        route = QPainterPath()
        y = content.top() + content.height() * 0.34
        route.moveTo(content.left() + 8, y)
        route.cubicTo(
            content.left() + content.width() * 0.36,
            y - 58 + math.sin(phase * math.tau) * 10,
            content.left() + content.width() * 0.68,
            y + 62,
            content.right() - 12,
            y + 8,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
        painter.drawPath(route)
        painter.end()

    def _paint_replay_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(22, 23, 20, 246))
        base.setColorAt(0.42, QColor(15, 16, 14, 252))
        base.setColorAt(1.0, QColor(9, 10, 9, 255))
        painter.fillRect(content, QBrush(base))
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        paint_black_field_lumen(
            painter,
            content.adjusted(2.0, 1.0, -2.0, -1.0),
            phase + 0.14,
            tone="#D6E8EE",
            intensity=0.14,
            upper_bias=0.24,
        )

        sweep = QLinearGradient(
            QPointF(content.left() + content.width() * 0.06, content.top() + content.height() * 0.08),
            QPointF(content.left() + content.width() * 0.84, content.top() + content.height() * 0.22),
        )
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.44, QColor(246, 248, 250, 3))
        sweep.setColorAt(0.68, QColor(214, 232, 238, 1))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(sweep))
        painter.drawRect(
            QRectF(
                content.left() + content.width() * 0.06,
                content.top() + content.height() * 0.08,
                content.width() * 0.72,
                content.height() * 0.22,
            )
        )

        fade = QLinearGradient(QPointF(content.center().x(), content.top()), QPointF(content.center().x(), content.bottom()))
        fade.setColorAt(0.0, QColor(0, 0, 0, 0))
        fade.setColorAt(0.54, QColor(0, 0, 0, 26))
        fade.setColorAt(1.0, QColor(0, 0, 0, 112))
        painter.setBrush(QBrush(fade))
        painter.drawRect(content)

    def _paint_replay_motion_accents(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        marks = (
            (0.12, 0.16, 0.11),
            (0.28, 0.32, 0.47),
            (0.49, 0.14, 0.78),
            (0.72, 0.26, 0.34),
            (0.88, 0.18, 0.62),
            (0.18, 0.76, 0.91),
            (0.43, 0.68, 0.22),
            (0.68, 0.82, 0.56),
            (0.90, 0.64, 0.39),
        )
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        for index, (rx, ry, seed) in enumerate(marks):
            signal = (1 + math.sin((phase + seed) * math.tau + index * 0.41)) / 2
            if signal < 0.22:
                continue
            x = content.left() + content.width() * rx + math.sin((phase + seed * 0.29) * math.tau) * 1.2
            y = content.top() + content.height() * ry + math.cos((phase + seed * 0.51) * math.tau) * 0.9
            alpha = 1 + int(signal * 6)
            painter.setBrush(QColor(214, 232, 238, alpha if index in {2, 6} else max(3, alpha - 3)))
            size = 0.8 + (0.4 if signal > 0.74 else 0.0)
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
            if signal > 0.82:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(246, 248, 250, min(alpha + 2, 10)), 0.20))
                painter.drawLine(QPointF(x - 1.8, y), QPointF(x + 1.8, y))
                painter.drawLine(QPointF(x, y - 1.8), QPointF(x, y + 1.8))
                painter.setPen(Qt.PenStyle.NoPen)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        self._paint_replay_wire_space(
            painter,
            center=QPointF(content.left() + content.width() * 0.82, content.top() + content.height() * 0.22),
            scale=18,
            phase=(phase + 0.24) % 1.0,
        )
        self._paint_replay_wire_space(
            painter,
            center=QPointF(content.left() + content.width() * 0.26, content.top() + content.height() * 0.74),
            scale=14,
            phase=(phase + 0.59) % 1.0,
        )

    def _paint_replay_wire_space(self, painter: QPainter, *, center: QPointF, scale: float, phase: float) -> None:
        angle = phase * math.tau
        ca = math.cos(angle)
        sa = math.sin(angle)
        raw_points = (
            (-0.92, -0.56, -0.70),
            (0.92, -0.56, -0.70),
            (-0.92, 0.56, -0.70),
            (0.92, 0.56, -0.70),
            (-0.60, -0.38, 0.70),
            (0.60, -0.38, 0.70),
            (-0.60, 0.38, 0.70),
            (0.60, 0.38, 0.70),
        )
        projected: list[tuple[QPointF, float]] = []
        for x, y, z in raw_points:
            rotated = x * ca - z * sa
            depth = x * sa + z * ca
            projected.append((
                QPointF(center.x() + rotated * scale, center.y() + (y * 0.82 - depth * 0.30) * scale),
                depth,
            ))
        edges = (
            (0, 1),
            (1, 3),
            (3, 2),
            (2, 0),
            (4, 5),
            (5, 7),
            (7, 6),
            (6, 4),
            (0, 4),
            (1, 5),
            (2, 6),
            (3, 7),
        )
        for start, end in edges:
            point_a, depth_a = projected[start]
            point_b, depth_b = projected[end]
            depth = (depth_a + depth_b) / 2
            alpha = 2 + int((depth + 1.0) * 3)
            painter.setPen(QPen(QColor(214, 232, 238, max(1, min(alpha, 8))), 0.26))
            painter.drawLine(point_a, point_b)
        painter.setPen(Qt.PenStyle.NoPen)
        for point, depth in projected:
            alpha = 3 + int((depth + 1.0) * 3)
            painter.setBrush(QColor(246, 248, 250, max(2, min(alpha, 10))))
            painter.drawRect(QRectF(point.x() - 0.55, point.y() - 0.55, 1.1, 1.1))

    # ---------- 上下文显示 ----------
    def set_current_context(self, file_path: str | None, line: int | None, line_text: str | None) -> None:
        # 切到无选中状态 (e.g. 切项目, 还没开文件): 灰按钮 + 默认文字 + 清掉老的展开源场
        if not file_path or line is None or line < 1:
            if self._current_line is not None:
                self.clear_explanation_field()
            self._current_line = None
            self._current_file_path = None
            self._anchor_retry_available = False
            self._context_label.setTextFormat(Qt.TextFormat.PlainText)
            self._context_label.setText("尚未选中代码")
            self._quick_btn.setText("复盘这一行")
            self._quick_btn.setAccessibleName("复盘这一行")
            self._quick_btn.setEnabled(False)
            self._lens.set_context(None, None, None)
            self._composer_scope.setText("未绑定代码")
            self._composer_scope.setStyleSheet(_source_node_qss(theme.FG_FAINT))
            self._composer.set_bound_line(None)
            self._composer_route.set_bound_line(None)
            self._input_shell.set_bound_line(None)
            self._input.setPlaceholderText("先在左侧选择代码证据，再输入复盘线索")
            return
        # Step 2 Part C: 行或文件变了, 老的 3 按钮源场不再适用, 清掉
        if (self._current_line != line) or (self._current_file_path != file_path):
            self.clear_explanation_field()
            self._anchor_retry_available = False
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
        self._context_label.setTextFormat(Qt.TextFormat.RichText)
        self._context_label.setText(
            f"<b>代码证据</b> "
            f"<span style='font-family:{theme.FONT_MONO}'>{_escape(short_path)}</span>:{line} — "
            f"<span style='color:{theme.FG_FAINT}'>{_escape(snippet)}</span>"
        )
        self._lens.set_context(short_path, line, line_text)
        # Step 2 Part A: 按钮文字带行号 + 启用
        self._current_line = line
        self._current_file_path = file_path
        running = self._thread is not None
        action = f"正在复盘第 {line} 行" if running else f"复盘第 {line} 行"
        self._quick_btn.setText(action)
        self._quick_btn.setAccessibleName(action)
        self._quick_btn.setEnabled(not running)
        self._composer_scope.setText(f"绑定第 {line} 行")
        self._composer_scope.setStyleSheet(_source_node_qss(theme.FG))
        self._composer.set_bound_line(line)
        self._composer_route.set_bound_line(line)
        self._input_shell.set_bound_line(line)
        self._input.setPlaceholderText("写下复盘线索 · Enter 发送 · Shift+Enter 换行")

    def _on_quick_btn_clicked(self) -> None:
        """按钮点击: 发 legacy explain_line_requested 信号, main_window 用 anchor 模式调 LLM."""
        if self._current_line is None or self._thread is not None:
            return  # disabled 状态下不该走到这里, 兜底
        if self._anchor_retry_available:
            self.clear_explanation_field()
            self._discard_recoverable_attempt()
            self.retry_line_requested.emit(self._current_line)
            return
        self._append_replay_entry("user", f"复盘第 {self._current_line} 行")
        # 切走上一行的复盘路线源场
        self.clear_explanation_field()
        self.explain_line_requested.emit(self._current_line)

    # ---------- ExplanationField 管理 (Step 2 Part B) ----------
    def show_explanation_field(self) -> None:
        """流式锚点结束后调用. 在输入框上方插入 3 按钮源场. 旧源场自动顶掉."""
        self.clear_explanation_field()
        field = ExplanationField()
        field.expansion_requested.connect(self.expansion_requested.emit)
        # 插入到 _input 之前 (layout 最末项是 _input)
        layout = self.layout()
        layout.insertWidget(layout.count() - 1, field)
        self._explanation_field = field

    def clear_explanation_field(self) -> None:
        if self._explanation_field is not None:
            self._explanation_field.disable_all()
            self._explanation_field.setParent(None)
            self._explanation_field.deleteLater()
            self._explanation_field = None

    # ---------- 流式输出 ----------
    def _on_user_submit(self, text: str) -> None:
        if self._thread is not None:
            return
        self.user_sent.emit(text)
        self._append_replay_entry("user", text)

    def _submit_input_text(self) -> None:
        if self._thread is not None:
            return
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

    def apply_stream_progress(self, event: dict | object) -> None:
        if self._stream_retired:
            return
        self._thinking_signal.apply_generation_progress(event)

    def current_stream_progress(self) -> dict:
        return self._thinking_signal.current_generation_progress()

    def _current_evidence_meta(self) -> str:
        if self._current_line:
            return f"绑定代码证据 · 第 {self._current_line} 行"
        return "未绑定代码证据"

    def _insert_replay_source_article(
        self,
        cur: QTextCursor,
        *,
        eyebrow: str,
        title: str,
        body: str,
        meta: str,
        title_color: str = theme.FG,
        body_color: str = theme.FG_DIM,
        response_slot: bool = False,
    ) -> QTextCursor:
        """Insert a quiet replay source article and return the next writing cursor."""
        table_fmt = QTextTableFormat()
        table_fmt.setWidth(QTextLength(QTextLength.Type.PercentageLength, 100))
        table_fmt.setBorder(0.55)
        surface = QColor(7, 8, 10, 88)
        table_fmt.setBorderBrush(QBrush(QColor(255, 255, 255, 8)))
        table_fmt.setBackground(QBrush(surface))
        table_fmt.setCellPadding(0)
        table_fmt.setCellSpacing(0)
        table_fmt.setTopMargin(6)
        table_fmt.setBottomMargin(6)
        table_fmt.setColumnWidthConstraints([
            QTextLength(QTextLength.Type.PercentageLength, 100),
        ])

        table = cur.insertTable(1, 1, table_fmt)

        body_cell = table.cellAt(0, 0)
        body_fmt = QTextTableCellFormat()
        body_fmt.setBackground(QBrush(surface))
        body_fmt.setLeftPadding(14)
        body_fmt.setRightPadding(14)
        body_fmt.setTopPadding(12)
        body_fmt.setBottomPadding(12)
        body_cell.setFormat(body_fmt)

        body_cursor = body_cell.firstCursorPosition()
        eyebrow_color = _html_color(theme.FG_FAINT)
        title_hex = _html_color(title_color)
        body_hex = _html_color(body_color)
        faint_hex = _html_color(theme.FG_FAINT)
        node_code = _replay_article_code(eyebrow, response_slot=response_slot)
        body_cursor.insertHtml(
            f'<div style="color:{faint_hex}; font-size:9px; font-weight:700;">'
            f'REPLAY SOURCE / {_escape(node_code)} / EVIDENCE - CUE - REVIEW</div>'
            f'<div style="color:{eyebrow_color}; font-size:10px; font-weight:700;">'
            f'{_escape(eyebrow)}</div>'
            f'<div style="color:{title_hex}; font-size:15px; font-weight:700; margin-top:4px;">'
            f'{_escape(title)}</div>'
            f'<div style="color:{body_hex}; font-size:13px; margin-top:7px; line-height:1.5;">'
            f'{_escape(body)}</div>'
            f'<div style="color:{faint_hex}; font-size:11px; margin-top:10px;">'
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
        self._active_attempt_start = cur.position()
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_assistant_replay_header(cur)
        # 设置 char format 让后续 insertText 在 replay source article 内保持正文色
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
        self._active_attempt_start = None
        self._recoverable_attempt_start = None
        # 兜底: 万一一个 chunk 都没收到 (LLM 立即结束 stream) 也要关指示器
        self._stop_thinking_indicator()
        full = "".join(self._buffer)
        self._buffer = []
        # 万一 LLM 流完返回空, 给用户一个明确的 replay receipt。
        if not full.strip():
            cur = self._view.textCursor()
            cur.movePosition(QTextCursor.MoveOperation.End)
            self._insert_empty_replay_source_receipt(cur)
            self._view.setTextCursor(cur)
        self._assistant_response_cursor = None
        # 收尾：插一个空 block 给下一条消息留间距
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        cur.setBlockFormat(cur.blockFormat())  # reset 缩进
        self._view.setTextCursor(cur)
        self.assistant_finished.emit(full)

    def _insert_empty_replay_source_receipt(self, cur: QTextCursor) -> None:
        self._insert_replay_source_article(
            cur,
            eyebrow="需要重试",
            title="复盘未形成",
            body="AI 这次没有返回可读内容。当前代码证据和复盘线索已保留，可以直接重试这次复盘。",
            meta="代码证据 → 复盘线索 → 复盘 · 等待重新生成",
        )

    def append_error(self, msg: str) -> None:
        self._streaming = False
        self._assistant_response_cursor = None
        self._show_chat_body()
        # 短的原因贴到"思考失败"红框, 长的细节贴到复盘记录区
        short = msg.split("\n")[0].strip()[:80] or "未知原因"
        self._show_thinking_failed(short)
        attempt_start = self._active_attempt_start
        if attempt_start is not None:
            self._remove_document_tail(attempt_start)
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if attempt_start is None:
            attempt_start = cur.position()
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_replay_source_article(
            cur,
            eyebrow="Replay interrupted",
            title="AI 复盘中断",
            body=f"这次回复没有完成，当前代码上下文已经保留。\n\n{msg}",
            meta="检查模型连接 · 保留当前行 · 可以直接重试这次复盘线索",
        )
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()
        self._active_attempt_start = None
        self._recoverable_attempt_start = attempt_start

    def _discard_recoverable_attempt(self) -> None:
        """Remove the failed attempt before retrying while keeping its user cue."""
        start = self._recoverable_attempt_start
        if start is None:
            return
        self._remove_document_tail(start)
        self._recoverable_attempt_start = None

    def _remove_document_tail(self, start: int) -> None:
        document = self._view.document()
        end = max(0, document.characterCount() - 1)
        if start < end:
            cur = QTextCursor(document)
            cur.setPosition(min(start, end))
            cur.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            cur.removeSelectedText()
        cur = QTextCursor(document)
        cur.movePosition(QTextCursor.MoveOperation.End)
        self._view.setTextCursor(cur)

    def add_user_replay_entry(self, text: str) -> None:
        """Insert the user's review cue as a replay source entry."""
        self._append_replay_entry("user", text)

    def _append_replay_entry(self, role: str, text: str) -> None:
        self._show_chat_body()
        cur = self._view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        if role == "user":
            self._insert_user_replay_source_receipt(cur, text)
            return
        else:
            html = f'<div style="margin:10px 0;color:#ff6b6b">{_escape(text)}</div>'
        cur.insertHtml(html)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def _insert_user_replay_source_receipt(self, cur: QTextCursor, text: str) -> None:
        if self._view.document().characterCount() > 1:
            cur.insertBlock()
        cur = self._insert_replay_source_article(
            cur,
            eyebrow="复盘线索",
            title=text,
            body="debrief 会把这条线索接到当前代码证据上，并生成可回放的理解路径。",
            meta=f"{self._current_evidence_meta()} · 等待 AI 复盘",
        )
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertBlock()
        self._view.setTextCursor(cur)
        self._view.ensureCursorVisible()

    def _insert_assistant_replay_header(self, cur: QTextCursor) -> QTextCursor:
        title = "从这行代码展开复盘" if self._current_line else "把复盘线索整理成可回放的理解路径"
        return self._insert_replay_source_article(
            cur,
            eyebrow="AI 复盘草稿",
            title=title,
            body="先定位代码证据，再整理复盘线索，最后沉淀成可练习的理解路径。",
            meta=f"{self._current_evidence_meta()} · 代码证据 → 复盘线索 → 练习固化",
            response_slot=True,
        )

    def set_stream_mode(self, mode: str) -> None:
        """main_window 在 start_stream 前调一下, 告诉 panel 这次是 anchor 还是 free.
        anchor 模式下流完会插 3 按钮源场 (前提是 LLM 真按格式回了)."""
        self._stream_mode = mode

    def _set_stream_controls_running(self) -> None:
        self._input.setReadOnly(True)
        self._send_btn.setEnabled(False)
        if self._current_line is not None:
            action = f"正在复盘第 {self._current_line} 行"
            self._quick_btn.setText(action)
            self._quick_btn.setAccessibleName(action)
        self._quick_btn.setEnabled(False)

    def _restore_stream_controls(self, *, retry_anchor: bool = False) -> None:
        self._input.setReadOnly(False)
        self._send_btn.setEnabled(True)
        if self._current_line is None:
            self._quick_btn.setText("复盘这一行")
            self._quick_btn.setAccessibleName("复盘这一行")
            self._quick_btn.setToolTip("")
            self._quick_btn.setEnabled(False)
            return
        if retry_anchor:
            self._quick_btn.setText("重试本次复盘")
            self._quick_btn.setAccessibleName(
                f"重新复盘第 {self._current_line} 行"
            )
            self._quick_btn.setToolTip(
                f"重试第 {self._current_line} 行的代码复盘"
            )
        else:
            action = f"复盘第 {self._current_line} 行"
            self._quick_btn.setText(action)
            self._quick_btn.setAccessibleName(action)
            self._quick_btn.setToolTip("")
        self._quick_btn.setEnabled(True)

    # ---------- 启动 worker ----------
    def start_stream(self, build_stream: StreamBuilder, *, model: str = "") -> bool:
        """启动后台流式调用。build_stream(retry_callback) 返回 async generator。"""
        if self._thread is not None:
            return False  # 简化：一次只跑一个
        self._stream_retired = False
        self._active_stream_line = self._current_line
        self._set_stream_controls_running()
        self.append_assistant_start()
        self._thread = QThread()
        self._worker = StreamWorker(build_stream, model=model)
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.apply_stream_progress)
        self._worker.chunk.connect(self.append_assistant_chunk)
        self._worker.finished.connect(self._on_stream_done)
        self._worker.failed.connect(self._on_stream_failed)
        self._worker.finished.connect(self._thread.quit, Qt.ConnectionType.DirectConnection)
        self._worker.failed.connect(self._thread.quit, Qt.ConnectionType.DirectConnection)
        self._thread.start()
        return True

    def _on_stream_done(self, full: str) -> None:
        if self._stream_retired:
            self._cleanup_thread()
            self._stream_retired = False
            self._restore_stream_controls(retry_anchor=self._anchor_retry_available)
            return
        completed_mode = self._stream_mode
        self.append_assistant_done()
        self._cleanup_thread()
        # Step 2 Part B/C: anchor 模式且 LLM 严格按 2 段格式回了, 才挂 3 按钮源场
        if completed_mode == "anchor":
            if "💡" in full and "🎯" in full:
                self.show_explanation_field()
            else:
                # 兜底降级 — LLM 没按格式, 不挂源场. 普通解释照样可读.
                from loguru import logger
                logger.info("anchor 输出未含 💡/🎯, 跳过 ExplanationField 挂载")
            # 模式只对当次流式有效, 用完归零
            self._stream_mode = "free"
        self._anchor_retry_available = False
        self._active_stream_line = None
        self._restore_stream_controls()

    def _on_stream_failed(self, err: str) -> None:
        if self._stream_retired:
            self._cleanup_thread()
            self._stream_retired = False
            self._restore_stream_controls(retry_anchor=self._anchor_retry_available)
            return
        failed_mode = self._stream_mode
        failed_line = self._active_stream_line
        self.append_error(f"LLM 调用失败:\n{err}")
        self._cleanup_thread()
        self._stream_mode = "free"
        self._active_stream_line = None
        self._anchor_retry_available = bool(
            failed_mode == "anchor"
            and failed_line is not None
            and failed_line == self._current_line
        )
        self._restore_stream_controls(retry_anchor=self._anchor_retry_available)

    def _cleanup_thread(self) -> None:
        if self._thread:
            thread = self._thread
            thread.quit()
            thread.wait(2000)
            thread.deleteLater()
            self._thread = None
            self._worker = None

    def isRunning(self) -> bool:  # noqa: N802 - shutdown task protocol
        return bool(self._thread is not None and self._thread.isRunning())

    def request_stop(self) -> None:
        if self._worker is not None:
            self._worker.request_stop()
        if self._thread is not None:
            self._thread.requestInterruption()
            self._thread.quit()

    def retire_for_model_change(self) -> bool:
        """Stop an old-model stream without accepting any queued completion."""
        if self._thread is None:
            return False
        self._stream_retired = True
        self.request_stop()
        self.append_error(
            "复盘模型已切换，旧模型的回复已停止。当前代码证据和复盘线索已保留。"
        )
        self._anchor_retry_available = self._active_stream_line is not None
        self._active_stream_line = None
        self._stream_mode = "free"
        self._input.setReadOnly(True)
        self._send_btn.setEnabled(False)
        self._quick_btn.setText("正在结束旧模型连接")
        self._quick_btn.setAccessibleName("正在结束旧模型连接")
        self._quick_btn.setEnabled(False)
        return True

    def retire_for_project_change(self) -> bool:
        """Stop a project-owned stream before the next project clears the panel."""
        if self._thread is None:
            self._streaming = False
            return False
        self._stream_retired = True
        self.request_stop()
        self._streaming = False
        self._assistant_response_cursor = None
        self._active_attempt_start = None
        self._recoverable_attempt_start = None
        self._anchor_retry_available = False
        self._active_stream_line = None
        self._stream_mode = "free"
        self._stop_thinking_indicator()
        return True

    def wait(self, wait_ms: int) -> bool:
        return self._thread is None or self._thread.wait(wait_ms)

    def clear(self) -> None:
        self._view.clear()
        self._buffer = []
        self._streaming = False
        self._assistant_response_cursor = None
        self._active_attempt_start = None
        self._recoverable_attempt_start = None
        self._has_messages = False
        self._anchor_retry_available = False
        self._active_stream_line = None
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

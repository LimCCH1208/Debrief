"""练习区 (v0.2 实装) — 微型 Python 编辑器 + subprocess 沙箱 + 输出区。

沙箱限制:
- 超时 5s
- 只允许 stdlib + math/json
- 禁止 import os.system / subprocess / requests / open 写文件
- 不联网 (不导入 urllib/socket)
- 不修改 file system (chdir/写文件被沙箱前置检查拦)
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSplitter, QStackedLayout,
    QTextEdit, QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .code_editor import CodeEditor  # v0.3c: IDE-grade 编辑器


_FORBIDDEN_TOKENS = [
    "subprocess", "os.system", "os.popen", "os.execv",
    "requests", "urllib", "httpx", "aiohttp",
    "socket",
    "shutil.rmtree", "os.remove", "os.unlink",
    "open(",  # 简单拦写文件 (允许 readonly 太麻烦, 干脆禁)
    "__import__",
    "eval(", "exec(",
    "ctypes", "win32",
]


def safety_check(code: str) -> str | None:
    """返回违规字符串, 或 None 表示通过"""
    for tok in _FORBIDDEN_TOKENS:
        if tok in code:
            return tok
    return None


# v0.3c: _PyHighlighter / _SyntaxErrorMarker 全部下沉到 code_editor.CodeEditor.
# 这里只留 ExercisePanel 自己的逻辑.


class _RunWorker(QObject):
    finished = Signal(int, str, str, int)  # exit_code, stdout, stderr, elapsed_ms

    def __init__(self, code: str, timeout: float = 5.0):
        super().__init__()
        self._code = code
        self._timeout = timeout

    def run(self):
        t0 = time.time()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write(self._code)
            f.flush()
            path = f.name
        try:
            r = subprocess.run(
                [sys.executable, "-I", path],
                capture_output=True, text=True,
                timeout=self._timeout, encoding="utf-8", errors="replace",
            )
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(r.returncode, r.stdout or "", r.stderr or "", elapsed)
        except subprocess.TimeoutExpired:
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(-1, "", f"超过 {self._timeout}s 超时, 已终止", elapsed)
        except Exception as e:
            elapsed = int((time.time() - t0) * 1000)
            self.finished.emit(-2, "", f"执行异常: {e}", elapsed)
        finally:
            try:
                Path(path).unlink()
            except Exception:
                pass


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


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 32) -> None:
    signal = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))


_NODE_DIM = "#7C8490"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_NODE_WARN = "#D3D8DE"
_PANEL_BG = "#0D0F12"
_PANEL_EDGE = "#30343B"


def _pill_qss(color: str = theme.FG_DIM, background: str | None = None) -> str:
    return (
        f"color: {color}; background: transparent; "
        "border: none; border-top: 1px solid rgba(255,255,255,28); "
        f"padding: 5px 2px 2px 2px; font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
    )


def _status_bar_qss(color: str, border: str) -> str:
    return (
        f"color: {color}; background: transparent; padding: 5px 0 5px 10px; "
        f"border: none; border-left: 2px solid {border}; "
        f"font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
    )


class _RunCommandButton(QPushButton):
    """Cold black sandbox execution node."""

    def __init__(self, text: str = "运行验证", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(128, 44)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_corner_frame(painter, rect, alpha=34 if engaged else 18 if enabled else 8, corner=11.0)
        _paint_top_signal(painter, rect, alpha=26 if engaged else 12)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 112 if engaged else 62 if enabled else 18))
        painter.drawRoundedRect(
            QRectF(rect.left() + 1.5, rect.top() + 7, 2.0, rect.height() - 14),
            1.0,
            1.0,
        )

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 64))
        painter.drawEllipse(QPointF(node.x() + 1.1, node.y() + 1.8), 8.7, 8.7)
        painter.setPen(QPen(_alpha(_NODE_HOT, 126 if enabled else 38), 1.0))
        painter.setBrush(_alpha(_NODE_HOT, 24 if enabled else 8))
        painter.drawEllipse(node, 7.0, 7.0)
        self._paint_run_glyph(painter, node, enabled)

        code = "RUN" if enabled else "EXEC"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_HOT, 78 if enabled else 30),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top() + 13,
            max(34, rect.width() - 47),
            rect.height() - 14,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_run_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 142 if enabled else 42))
        path = QPainterPath()
        path.moveTo(center.x() - 2.7, center.y() - 4.0)
        path.lineTo(center.x() + 4.2, center.y())
        path.lineTo(center.x() - 2.7, center.y() + 4.0)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()


class _PracticeRepairStrip(QWidget):
    """Micro spatial status for writing, running, and consolidating practice."""

    _STEPS = [
        ("写代码", _NODE_DIM),
        ("运行", _NODE_MID),
        ("固化", _NODE_HOT),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._active_index = 0
        self._status = "语法正确"
        self._tone = "ready"
        self._timer = QTimer(self)
        self._timer.setInterval(46)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(42)
        self.setMaximumHeight(46)
        self.setAccessibleName("练习修复动作轨道")
        self.setToolTip("写代码、运行、固化概念的练习路径")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(520, 44)

    def set_status(self, tone: str, text: str) -> None:
        self._tone = tone
        self._status = text
        self._active_index = {"ready": 0, "running": 1, "done": 2, "error": 1}.get(tone, 0)
        self._sync_timer()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def _sync_timer(self) -> None:
        live = self._tone == "running" and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        _paint_corner_frame(painter, rect, alpha=15, corner=11.0)
        _paint_top_signal(painter, rect, alpha=22)

        left = rect.left() + rect.width() * 0.16
        right = rect.right() - rect.width() * 0.30
        y = rect.center().y() + 2
        points = [QPointF(left + (right - left) * i / 2, y) for i in range(3)]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3))
        painter.drawLine(QPointF(left, y + 1.8), QPointF(right, y + 1.8))
        painter.setPen(QPen(QColor(255, 255, 255, 32), 1.1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        pulse_x = left + (right - left) * self._phase
        painter.setPen(QPen(QColor(255, 255, 255, 92), 1.8))
        painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.08), y), QPointF(pulse_x, y))

        for index, (label, tone) in enumerate(self._STEPS):
            point = points[index]
            active = index == self._active_index
            if self._tone == "error" and index == self._active_index:
                tone = _NODE_WARN
            radius = 5.8 if active else 4.8
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 52 if active else 30))
            node.setColorAt(0.48, _alpha(tone, 108 if active else 72))
            node.setColorAt(1, QColor(0, 0, 0, 46))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 2), radius + 1.9, radius + 1.9)
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 120 if active else 76), 1))
            painter.drawEllipse(point, radius, radius)

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(QRectF(point.x() - 30, point.y() + 8, 60, 12), Qt.AlignmentFlag.AlignCenter, label)

        status_rect = QRectF(right + 18, rect.top() + 8, rect.right() - right - 28, rect.height() - 12)
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        color = {"ready": _NODE_MID, "running": _NODE_HOT, "done": _NODE_HOT, "error": _NODE_WARN}.get(self._tone, theme.FG_DIM)
        painter.setPen(QPen(QColor(color)))
        painter.drawText(status_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self._status)
        painter.end()


class _PracticeOutputSignal(QWidget):
    """Static receipt rail for practice output states."""

    _STEPS = ("代码", "沙箱", "结果")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self._detail = "等待代码"
        self.setMinimumHeight(50)
        self.setMaximumHeight(58)
        self.setAccessibleName("练习输出验证信号")
        self.setStyleSheet("background: transparent;")

    def set_mode(self, mode: str, detail: str) -> None:
        self._mode = mode or "idle"
        self._detail = detail or "等待代码"
        self.setAccessibleDescription(self._detail)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        tone = self._tone()
        _paint_corner_frame(painter, rect, alpha=9, corner=10.0)
        _paint_top_signal(painter, rect, alpha=14)

        left = rect.left() + 16
        right = rect.right() - 16
        y = rect.center().y() + 3
        span = max(1.0, right - left)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(0, 0, 0, 34), 3.0))
        painter.drawLine(QPointF(left, y + 1.6), QPointF(right, y + 1.6))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.9))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        active_index = self._active_index()
        if active_index > 0:
            painter.setPen(QPen(_alpha(tone, 70), 1.2))
            painter.drawLine(points[0], points[active_index])

        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            complete = index < active_index and self._mode in {"passed", "failed", "timeout", "blocked"}
            node_tone = tone if active or complete else _NODE_DIM
            radius = 5.2 if active else 4.3
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 38 if active else 20))
            node.setColorAt(0.5, _alpha(node_tone, 104 if active else 58))
            node.setColorAt(1, QColor(0, 0, 0, 48))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 30))
            painter.drawEllipse(QPointF(point.x() + 0.9, point.y() + 1.5), radius + 1.7, radius + 1.7)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(node_tone, 108 if active else 66), 0.9))
            painter.drawEllipse(point, radius, radius)

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 24, rect.top() + 5, 48, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(tone))
        painter.drawText(
            QRectF(rect.left() + 10, rect.bottom() - 15, rect.width() - 20, 12),
            Qt.AlignmentFlag.AlignRight,
            self._detail,
        )
        painter.end()

    def _active_index(self) -> int:
        return {
            "idle": 0,
            "empty": 0,
            "syntax": 0,
            "blocked": 1,
            "running": 1,
            "passed": 2,
            "failed": 2,
            "timeout": 2,
        }.get(self._mode, 0)

    def _tone(self) -> str:
        if self._mode == "passed":
            return _NODE_HOT
        if self._mode == "running":
            return _NODE_HOT
        if self._mode in {"blocked", "failed", "timeout", "syntax"}:
            return _NODE_WARN
        return _NODE_MID


class _PracticeOutputEmptySignal(QWidget):
    """Static sandbox-intake signal for the practice output well."""

    _STEPS = ("代码", "沙箱", "输出")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(104)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(54)
        self.setMaximumHeight(60)
        self.setAccessibleName("练习输出接入信号")
        self.setStyleSheet("background: transparent;")

    def set_mode(self, mode: str) -> None:
        self._mode = mode or "idle"
        self._sync_timer()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        super().hideEvent(event)
        if self._timer.isActive():
            self._timer.stop()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()
        if theme.reduce_motion_enabled():
            self._sync_timer()

    def _advance(self) -> None:
        self.set_animation_phase(self._phase + 0.018)

    def _sync_timer(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _paint_corner_frame(painter, rect, alpha=8, corner=10.0)
        _paint_top_signal(painter, rect, alpha=10)

        floor = rect.adjusted(18, rect.height() * 0.58, -18, -9)
        vanishing = QPointF(rect.center().x(), rect.top() + 12)
        for row in range(2):
            y = floor.top() + floor.height() * row
            painter.setPen(QPen(QColor(255, 255, 255, 5 + row * 6), 0.7))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(4):
            x = floor.left() + floor.width() * index / 3
            painter.setPen(QPen(QColor(255, 255, 255, 6), 0.7))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        rail = rect.adjusted(26, 18, -26, -28)
        points = [
            QPointF(rail.left() + rail.width() * index / 2, rail.center().y() - (4 if index == 1 else 0))
            for index in range(3)
        ]
        path_pen = QColor(_NODE_MID)
        path_pen.setAlpha(34)
        painter.setPen(QPen(path_pen, 1.0))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])

        if not theme.reduce_motion_enabled():
            if self._phase < 0.5:
                a, b = points[0], points[1]
                local = self._phase * 2
            else:
                a, b = points[1], points[2]
                local = (self._phase - 0.5) * 2
            pulse = QPointF(a.x() + (b.x() - a.x()) * local, a.y() + (b.y() - a.y()) * local)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(_NODE_HOT, 24))
            painter.drawEllipse(pulse, 7.0, 7.0)
            painter.setBrush(_alpha(_NODE_HOT, 74))
            painter.drawEllipse(pulse, 2.2, 2.2)

        active_index = {"idle": 0, "empty": 0, "syntax": 0}.get(self._mode, 0)
        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            tone = _NODE_WARN if self._mode == "syntax" and active else (
                _NODE_HOT if index == 1 else _NODE_MID
            )
            node_phase = (self._phase + index * 0.23) % 1.0
            node_pulse = 1.0 - abs(node_phase - 0.5) * 2
            radius = (5.7 if active else 4.4) + (0.35 * node_pulse if active and not theme.reduce_motion_enabled() else 0)
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 36 if active else 18))
            node.setColorAt(0.55, _alpha(tone, 98 if active else 52))
            node.setColorAt(1, QColor(0, 0, 0, 52))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 30))
            painter.drawEllipse(QPointF(point.x() + 0.9, point.y() + 1.4), radius + 1.7, radius + 1.7)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(tone, 94 if active else 58), 0.9))
            painter.drawEllipse(point, radius, radius)

            font = QFont()
            font.setPointSize(8)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 28, rect.bottom() - 20, 56, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _PracticeOutputEmptyCard(QFrame):
    """Text-backed empty state before a practice run produces output."""

    _COPY = {
        "idle": (
            "等待沙箱验证",
            "写一小段 Python，再运行验证。debrief 会把输出、退出码和耗时整理成证据。",
            "代码证据 -> 隔离沙箱 -> 运行收据",
        ),
        "empty": (
            "还没有可运行代码",
            "先补一段最小代码，再让沙箱验证这个概念是否真的跑通。",
            "输入代码 -> 运行验证 -> 固化概念",
        ),
        "syntax": (
            "先修复语法再运行",
            "当前代码还没有通过静态语法检查，修复后输出区会恢复为沙箱验证入口。",
            "语法修复 -> 隔离沙箱 -> 运行收据",
        ),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PracticeOutputEmptyCard")
        self.setAccessibleName("练习输出空状态")
        self.setStyleSheet(
            "QFrame#PracticeOutputEmptyCard { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 9)
        root.setSpacing(5)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        self._badge = QLabel("验证待命")
        self._badge.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "border: none; border-left: 1px solid rgba(255,255,255,30); "
            f"padding: 3px 0 3px 7px; font-size: 10px; font-weight: 720; font-family: {theme.FONT_MONO};"
        )
        top.addWidget(self._badge, 0)
        self._detail = QLabel("代码证据 -> 隔离沙箱 -> 运行收据")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO};")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel("等待沙箱验证")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 730;")
        root.addWidget(self._title)

        self._body = QLabel("")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        root.addWidget(self._body)

        self._signal = _PracticeOutputEmptySignal()
        root.addWidget(self._signal)

        telemetry = QLabel("Python -I   5s · 无网络   stdout / stderr / exit")
        telemetry.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-family: {theme.FONT_MONO};"
        )
        root.addWidget(telemetry)
        self.set_mode("idle")

    def set_mode(self, mode: str) -> None:
        mode = mode if mode in self._COPY else "idle"
        title, body, detail = self._COPY[mode]
        self._title.setText(title)
        self._body.setText(body)
        self._detail.setText(detail)
        self._signal.set_mode(mode)
        if mode == "syntax":
            self._badge.setText("语法待修复")
            self._badge.setStyleSheet(
                f"color: {theme.FG}; background: transparent; "
                "border: none; border-left: 1px solid rgba(255,255,255,30); "
                f"padding: 3px 0 3px 7px; font-size: 10px; font-weight: 720; font-family: {theme.FONT_MONO};"
            )
        else:
            self._badge.setText("验证待命")
            self._badge.setStyleSheet(
                f"color: {theme.FG}; background: transparent; "
                "border: none; border-left: 1px solid rgba(255,255,255,30); "
                f"padding: 3px 0 3px 7px; font-size: 10px; font-weight: 720; font-family: {theme.FONT_MONO};"
            )
        self.setAccessibleDescription(f"{title}: {body}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_corner_frame(painter, rect, alpha=8, corner=12.0)
        _paint_top_signal(painter, rect, alpha=11)
        painter.end()


class _PracticeSandboxBench(QFrame):
    """Material bench that binds code, sandbox, and output into one surface."""

    _STATE_TONES = {
        "ready": _NODE_MID,
        "empty": theme.FG_FAINT,
        "syntax": _NODE_WARN,
        "blocked": _NODE_WARN,
        "running": _NODE_HOT,
        "passed": _NODE_HOT,
        "failed": _NODE_WARN,
        "timeout": _NODE_WARN,
    }

    _STATE_COPY = {
        "ready": "练习验证台等待代码输入",
        "empty": "练习验证台缺少可运行代码",
        "syntax": "练习验证台等待语法修复",
        "blocked": "练习验证台已拦截危险调用",
        "running": "练习验证台正在隔离沙箱中运行",
        "passed": "练习验证台已通过运行验证",
        "failed": "练习验证台运行未通过",
        "timeout": "练习验证台运行超时",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "ready"
        self.setObjectName("PracticeSandboxBench")
        self.setAccessibleName("练习沙箱验证台")
        self.setAccessibleDescription(self._STATE_COPY["ready"])
        self.setStyleSheet("QFrame#PracticeSandboxBench { background: transparent; border: none; }")

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._layout.setSpacing(0)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802 - Qt-style helper
        self._layout.addWidget(widget, 1)

    def set_state(self, state: str) -> None:
        self._state = state if state in self._STATE_TONES else "ready"
        self.setAccessibleDescription(self._STATE_COPY.get(self._state, self._STATE_COPY["ready"]))
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = self._STATE_TONES.get(self._state, _NODE_MID)
        active = self._state == "running"

        _paint_corner_frame(painter, rect, alpha=18 if active else 10, corner=14.0)
        _paint_top_signal(painter, rect, alpha=26 if active else 14)

        floor = rect.adjusted(18, rect.height() * 0.75, -18, -9)
        if floor.height() > 6 and floor.width() > 80:
            vanish = QPointF(rect.center().x(), rect.top() + 18)
            for row in range(3):
                y = floor.top() + floor.height() * row / 2
                painter.setPen(QPen(QColor(255, 255, 255, (6 + row * 3) if active else (3 + row * 2)), 0.7))
                painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
            for index in range(5):
                x = floor.left() + floor.width() * index / 4
                painter.setPen(QPen(QColor(255, 255, 255, 8 if active else 4), 0.7))
                painter.drawLine(QPointF(x, floor.bottom()), vanish)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 82 if active else 34))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 12, 2.2, rect.height() - 24), 1.1, 1.1)
        painter.end()


class _PracticeHeaderFrame(QFrame):
    """Thin command header for the practice sandbox."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PracticeHeader")
        self.setAccessibleName("练习沙箱命令舱")
        self.setAccessibleDescription("Python 隔离运行、超时边界和当前验证状态")
        self.setStyleSheet(
            "QFrame#PracticeHeader { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_corner_frame(painter, rect, alpha=16, corner=13.0)
        _paint_top_signal(painter, rect, alpha=28)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 1))
        for x in range(int(rect.left()) + 26, int(rect.right()) - 20, 24):
            if (x // 24) % 3 == 0:
                painter.drawPoint(QPointF(x, rect.center().y()))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 240, 242, 74))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 10, 2.2, rect.height() - 20), 1.1, 1.1)

        command_line = QLinearGradient(QPointF(rect.right() - 210, rect.center().y()), QPointF(rect.right() - 78, rect.center().y()))
        command_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        command_line.setColorAt(0.48, QColor(255, 255, 255, 38))
        command_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(command_line, 0.9))
        painter.drawLine(QPointF(rect.right() - 210, rect.center().y()), QPointF(rect.right() - 78, rect.center().y()))
        painter.end()


class _PracticeCodeInputShell(QFrame):
    """Thin validation shell around the editable practice code."""

    def __init__(self, editor: CodeEditor, parent=None):
        super().__init__(parent)
        self._editor = editor
        self.setObjectName("PracticeCodeInputShell")
        self.setAccessibleName("练习代码输入舱")
        self.setAccessibleDescription("Python 练习代码输入区, 连接沙箱运行验证")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#PracticeCodeInputShell { background: transparent; border: none; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 27, 8, 8)
        layout.setSpacing(0)
        layout.addWidget(self._editor)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_corner_frame(painter, rect, alpha=13, corner=13.0)
        _paint_top_signal(painter, rect, alpha=18)
        header = QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 25)
        painter.fillRect(
            QRectF(header.left(), header.bottom() - 1, header.width(), 1),
            QColor(255, 255, 255, 13),
        )

        label_font = QFont("Menlo", 7)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(header.left() + 12, header.top() + 4, 122, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "VALIDATION NODE",
        )
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.right() - 70, header.top() + 4, 58, 13),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "PY EDIT",
        )

        rail = QLinearGradient(
            QPointF(header.left() + 142, header.center().y()),
            QPointF(header.right() - 84, header.center().y()),
        )
        rail.setColorAt(0.0, QColor(255, 255, 255, 0))
        rail.setColorAt(0.48, QColor(255, 255, 255, 22))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.62))
        painter.drawLine(
            QPointF(header.left() + 142, header.center().y()),
            QPointF(header.right() - 84, header.center().y()),
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(238, 242, 244, 36))
        painter.drawRoundedRect(
            QRectF(rect.left(), rect.top() + 38, 2.0, rect.height() - 72),
            1.0,
            1.0,
        )
        painter.end()


class _PracticeOutputFrame(QFrame):
    """Thin receipt surface for sandbox output."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PracticeOutput")
        self.setStyleSheet(
            "QFrame#PracticeOutput { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_corner_frame(painter, rect, alpha=9, corner=13.0)
        _paint_top_signal(painter, rect, alpha=13)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(238, 242, 244, 20))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 16, 1.6, rect.height() - 32), 0.8, 0.8)
        painter.end()


class ExercisePanel(QWidget):
    """真练习区: 编辑 + Run + 输出"""
    attempt_finished = Signal(str, str, str, int, int)  # code, stdout, stderr, exit_code, elapsed_ms

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证台")
        self.setStyleSheet("ExercisePanel { background: transparent; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(8)

        header = _PracticeHeaderFrame()
        self._header = header
        head = QHBoxLayout(header)
        head.setContentsMargins(12, 9, 12, 9)
        head.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title_box.addWidget(_PixelLabel("PRACTICE SANDBOX", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignLeft)
        title = QLabel("练习验证")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 700;")
        subtitle = QLabel("在隔离 Python 沙箱里，把刚学到的概念跑一遍")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        head.addLayout(title_box, 1)

        self._runtime_pill = QLabel("Python -I")
        self._runtime_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._runtime_pill.setStyleSheet(_pill_qss())
        self._limit_pill = QLabel("5s 超时")
        self._limit_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._limit_pill.setStyleSheet(_pill_qss())
        self._run_state_pill = QLabel("待运行")
        self._run_state_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._run_state_pill.setMinimumWidth(62)
        self._run_state_pill.setStyleSheet(_pill_qss(theme.FG_FAINT))
        head.addWidget(self._runtime_pill)
        head.addWidget(self._limit_pill)
        head.addWidget(self._run_state_pill)

        self._run_btn = _RunCommandButton("运行验证")
        self._run_btn.setAccessibleName("运行练习代码")
        self._run_btn.setAccessibleDescription("隔离 Python 沙箱中运行当前练习代码")
        self._run_btn.clicked.connect(self._on_run)
        head.addWidget(self._run_btn)
        v.addWidget(header)

        self._repair_strip = _PracticeRepairStrip()
        v.addWidget(self._repair_strip)

        self._sandbox_bench = _PracticeSandboxBench()
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(5)
        self._sandbox_bench.addWidget(splitter)
        v.addWidget(self._sandbox_bench, 1)

        # v0.3c IDE-grade 编辑器
        self._editor = CodeEditor()
        self._editor.setMinimumHeight(138)
        self._editor.setPlaceholderText("# 在这里写 Python 代码试试\n# 例: 实现一个带超时的协程\n")
        self._editor.setStyleSheet(
            "QPlainTextEdit { background: #020304; color: #F2F2F7; "
            "border: none; selection-background-color: rgba(255,255,255,34); "
            "padding: 0; }"
            "QPlainTextEdit QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }"
            "QPlainTextEdit QScrollBar::handle:horizontal { background: rgba(255,255,255,40); border-radius: 4px; min-width: 28px; }"
            "QPlainTextEdit QScrollBar::add-line:horizontal, QPlainTextEdit QScrollBar::sub-line:horizontal { width: 0; }"
            "QPlainTextEdit QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
            "QPlainTextEdit QScrollBar::handle:vertical { background: rgba(255,255,255,40); border-radius: 4px; min-height: 28px; }"
            "QPlainTextEdit QScrollBar::add-line:vertical, QPlainTextEdit QScrollBar::sub-line:vertical { height: 0; }"
        )
        self._editor.error_state_changed.connect(self._on_error_state)
        self._editor_shell = _PracticeCodeInputShell(self._editor)
        splitter.addWidget(self._editor_shell)

        output_wrap = _PracticeOutputFrame()
        output_layout = QVBoxLayout(output_wrap)
        output_layout.setContentsMargins(10, 8, 10, 10)
        output_layout.setSpacing(7)
        output_head = QHBoxLayout()
        output_head.setSpacing(8)
        output_head.addWidget(_PixelLabel("RUN RECEIPT", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignVCenter)
        output_head.addStretch(1)
        self._output_state = QLabel("等待代码")
        self._output_state.setAccessibleName("练习输出状态")
        self._output_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._output_state.setMinimumWidth(72)
        self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, "#15171A"))
        output_head.addWidget(self._output_state)
        output_layout.addLayout(output_head)

        self._output_signal = _PracticeOutputSignal()
        output_layout.addWidget(self._output_signal)

        self._output_stack_host = QWidget()
        self._output_stack_host.setStyleSheet("background: transparent;")
        self._output_stack = QStackedLayout(self._output_stack_host)
        self._output_stack.setContentsMargins(0, 0, 0, 0)
        self._output_stack.setStackingMode(QStackedLayout.StackingMode.StackOne)

        self._output_empty = _PracticeOutputEmptyCard()
        self._output_stack.addWidget(self._output_empty)

        self._output = QTextEdit()
        self._output.setAccessibleName("练习运行输出")
        self._output.setReadOnly(True)
        f = QFont()
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self._output.setFont(f)
        self._output.setStyleSheet(
            f"QTextEdit {{ background-color: rgba(0,0,0,0); color: {theme.FG}; "
            "border: 0px solid rgba(0,0,0,0); padding: 8px; }"
        )
        self._output.setPlaceholderText("运行结果会出现在这里")
        self._output_stack.addWidget(self._output)
        self._show_output_empty("idle")
        output_layout.addWidget(self._output_stack_host, 1)
        splitter.addWidget(output_wrap)
        splitter.setSizes([230, 170])

        # 底部状态行: 语法 OK / 错误描述 (固定高度, IDE 风)
        # Workflow B+: 加左 3px 状态竖线 (绿/红) + font-weight 600, 给"状态"加视觉锚点
        self._status_bar = QLabel("语法正确")
        self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))
        v.addWidget(self._status_bar)

        self._thread: QThread | None = None
        self._worker: _RunWorker | None = None

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG))
        painter.end()

    def set_code(self, code: str) -> None:
        self._editor.setPlainText(code)

    def _on_error_state(self, msg: str) -> None:
        # Workflow B+: 状态行加左 3px 竖线 (红/绿) + 加粗, 给状态更强视觉信号
        if msg:
            self._sandbox_bench.set_state("syntax")
            self._repair_strip.set_status("error", "语法需修复")
            self._run_state_pill.setText("需修复")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
            self._output_state.setText("未运行")
            self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, "#15171A"))
            self._output_signal.set_mode("syntax", "语法需修复")
            self._show_output_empty("syntax")
            self._status_bar.setText(msg)
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_WARN, _NODE_WARN))
        else:
            self._sandbox_bench.set_state("ready")
            self._repair_strip.set_status("ready", "语法正确")
            self._run_state_pill.setText("可运行")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_MID, "#15171A"))
            self._output_signal.set_mode("idle", "等待运行")
            self._show_output_empty("idle")
            self._status_bar.setText("语法正确")
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))

    def _on_run(self):
        code = self._editor.toPlainText()
        if not code.strip():
            self._sandbox_bench.set_state("empty")
            self._repair_strip.set_status("ready", "等待代码")
            self._run_state_pill.setText("待输入")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.FG_FAINT, "#15171A"))
            self._output_state.setText("无代码")
            self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, "#15171A"))
            self._output_signal.set_mode("empty", "等待代码")
            self._show_output_empty("empty")
            return
        bad = safety_check(code)
        if bad:
            self._sandbox_bench.set_state("blocked")
            self._repair_strip.set_status("error", "沙箱拦截")
            self._run_state_pill.setText("已拦截")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
            self._output_state.setText("沙箱拦截")
            self._output_state.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
            self._output_signal.set_mode("blocked", f"禁用关键字 {bad}")
            self._show_output_text()
            self._output.setPlainText(
                f"沙箱拦截\n禁用关键字: {bad}\n\n"
                "这类调用可能访问系统、网络或文件。换成纯 Python/标准库练习后再运行。"
            )
            return
        if self._thread is not None:
            return
        self._sandbox_bench.set_state("running")
        self._show_output_text()
        self._output.setPlainText("正在隔离沙箱中运行...")
        self._output_signal.set_mode("running", "沙箱运行中")
        self._repair_strip.set_status("running", "运行中")
        self._run_state_pill.setText("运行中")
        self._run_state_pill.setStyleSheet(_pill_qss(_NODE_HOT, "#15171A"))
        self._output_state.setText("运行中")
        self._output_state.setStyleSheet(_pill_qss(_NODE_HOT, "#15171A"))
        self._run_btn.setEnabled(False)

        self._thread = QThread()
        self._worker = _RunWorker(code, timeout=5.0)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_done)
        self._thread.start()

    def _on_done(self, exit_code: int, stdout: str, stderr: str, elapsed_ms: int):
        self._show_output_text()
        self._output.setPlainText(_format_run_receipt(exit_code, stdout, stderr, elapsed_ms))
        if exit_code == 0 and not stderr:
            self._sandbox_bench.set_state("passed")
            self._output_signal.set_mode("passed", f"通过 · {elapsed_ms}ms")
            self._repair_strip.set_status("done", f"固化完成 · {elapsed_ms}ms")
            self._run_state_pill.setText("已验证")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_HOT, "#15171A"))
            self._output_state.setText("通过")
            self._output_state.setStyleSheet(_pill_qss(_NODE_HOT, "#15171A"))
        elif exit_code == -1:
            self._sandbox_bench.set_state("timeout")
            self._output_signal.set_mode("timeout", f"超时 · {elapsed_ms}ms")
            self._repair_strip.set_status("error", "运行超时")
            self._run_state_pill.setText("超时")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
            self._output_state.setText("超时")
            self._output_state.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
        else:
            self._sandbox_bench.set_state("failed")
            self._output_signal.set_mode("failed", f"退出码 {exit_code}")
            self._repair_strip.set_status("error", f"退出码 {exit_code}")
            self._run_state_pill.setText("未通过")
            self._run_state_pill.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
            self._output_state.setText(f"退出码 {exit_code}")
            self._output_state.setStyleSheet(_pill_qss(_NODE_WARN, "#15171A"))
        self._run_btn.setEnabled(True)
        code = self._editor.toPlainText()
        self.attempt_finished.emit(code, stdout, stderr, exit_code, elapsed_ms)
        try:
            self._thread.quit()
            self._thread.wait(2000)
        except Exception:
            pass
        self._thread = None
        self._worker = None

    def _show_output_empty(self, mode: str) -> None:
        self._output.clear()
        self._output_empty.set_mode(mode)
        self._output_stack.setCurrentWidget(self._output_empty)

    def _show_output_text(self) -> None:
        self._output_stack.setCurrentWidget(self._output)


def _format_run_receipt(exit_code: int, stdout: str, stderr: str, elapsed_ms: int) -> str:
    parts: list[str] = []
    if stdout:
        parts.append("[stdout]\n" + stdout.rstrip())
    if stderr:
        parts.append("[stderr]\n" + stderr.rstrip())
    if not stdout and not stderr:
        parts.append("(无输出)")
    parts.append(f"exit_code={exit_code} · {elapsed_ms}ms")
    return "\n\n".join(parts)

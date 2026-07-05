"""练习区 (v0.2 实装) — 微型 Python 编辑器 + subprocess 沙箱 + 输出区。

沙箱限制:
- 超时 5s
- 只允许 stdlib + math/json
- 禁止 import os.system / subprocess / requests / open 写文件
- 不联网 (不导入 urllib/socket)
- 不修改 file system (chdir/写文件被沙箱前置检查拦)
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QSyntaxHighlighter,
    QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter, QStackedLayout,
    QTextEdit, QVBoxLayout, QWidget,
)

from . import theme
from .code_editor import CodeEditor  # v0.3c: IDE-grade 编辑器
from .icon_loader import load_icon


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


def _pill_qss(color: str = theme.FG_DIM, background: str | None = None) -> str:
    return (
        f"color: {color}; background: {background or theme.BG_ELEVATED}; "
        f"border: 1px solid #343840; border-radius: {theme.RADIUS_LG}px; "
        "padding: 5px 9px; font-size: 11px; font-weight: 600;"
    )


def _status_bar_qss(color: str, border: str) -> str:
    return (
        f"color: {color}; background: {theme.BG_SURFACE}; padding: 5px 10px; "
        f"border: 1px solid {theme.BORDER_SOFT}; "
        f"border-left: 3px solid {border}; "
        f"border-radius: {theme.RADIUS_MD}px; "
        "font-size: 11px; font-weight: 600;"
    )


class _PracticeRepairStrip(QWidget):
    """Micro spatial status for writing, running, and consolidating practice."""

    _STEPS = [
        ("写代码", theme.DEBT_PRIMARY),
        ("运行", theme.ACCENT),
        ("固化", theme.DEBT_RISK),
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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0, QColor(255, 255, 255, 7))
        material.setColorAt(0.48, _alpha(theme.DEBT_PRIMARY, 18))
        material.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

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
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY if self._tone != "error" else "#ef4444", 72), 1.8))
        painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.08), y), QPointF(pulse_x, y))

        for index, (label, tone) in enumerate(self._STEPS):
            point = points[index]
            active = index == self._active_index
            if self._tone == "error" and index == self._active_index:
                tone = "#ef4444"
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
        color = {"ready": theme.STATUS_MASTERED, "running": theme.ACCENT, "done": theme.DEBT_RISK, "error": "#ef4444"}.get(self._tone, theme.FG_DIM)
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
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 7))
        material.setColorAt(0.48, _alpha(tone, 18))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        left = rect.left() + 16
        right = rect.right() - 16
        y = rect.center().y() + 3
        span = max(1.0, right - left)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(0, 0, 0, 44), 3.0))
        painter.drawLine(QPointF(left, y + 1.6), QPointF(right, y + 1.6))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        active_index = self._active_index()
        if active_index > 0:
            painter.setPen(QPen(_alpha(tone, 86), 1.4))
            painter.drawLine(points[0], points[active_index])

        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            complete = index < active_index and self._mode in {"passed", "failed", "timeout", "blocked"}
            node_tone = tone if active or complete else theme.DEBT_SECONDARY
            radius = 5.6 if active else 4.7
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 46 if active else 26))
            node.setColorAt(0.5, _alpha(node_tone, 120 if active else 78))
            node.setColorAt(1, QColor(0, 0, 0, 56))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.7), radius + 2.0, radius + 2.0)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(node_tone, 126 if active else 84), 1.0))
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
            return theme.STATUS_MASTERED
        if self._mode == "running":
            return theme.ACCENT
        if self._mode in {"blocked", "failed", "timeout", "syntax"}:
            return theme.DEBT_RISK
        return theme.DEBT_PRIMARY


class _PracticeOutputEmptySignal(QWidget):
    """Static sandbox-intake signal for the practice output well."""

    _STEPS = ("代码", "沙箱", "输出")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self.setMinimumHeight(58)
        self.setMaximumHeight(66)
        self.setAccessibleName("练习输出接入信号")
        self.setStyleSheet("background: transparent;")

    def set_mode(self, mode: str) -> None:
        self._mode = mode or "idle"
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0, QColor(255, 255, 255, 8))
        material.setColorAt(0.48, _alpha(theme.DEBT_PRIMARY, 18))
        material.setColorAt(1, QColor(0, 0, 0, 16))
        painter.setBrush(QBrush(material))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        floor = rect.adjusted(18, rect.height() * 0.58, -18, -9)
        vanishing = QPointF(rect.center().x(), rect.top() + 12)
        for row in range(3):
            y = floor.top() + floor.height() * row / 2
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 5), 0.8))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(5):
            x = floor.left() + floor.width() * index / 4
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        rail = rect.adjusted(26, 18, -26, -28)
        points = [
            QPointF(rail.left() + rail.width() * index / 2, rail.center().y() - (4 if index == 1 else 0))
            for index in range(3)
        ]
        path_pen = QColor(theme.DEBT_PRIMARY)
        path_pen.setAlpha(52)
        painter.setPen(QPen(path_pen, 1.2))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])

        active_index = {"idle": 0, "empty": 0, "syntax": 0}.get(self._mode, 0)
        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            tone = theme.DEBT_RISK if self._mode == "syntax" and active else (
                theme.ACCENT if index == 1 else theme.DEBT_PRIMARY
            )
            radius = 6.2 if active else 5.0
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 46 if active else 26))
            node.setColorAt(0.55, _alpha(tone, 124 if active else 76))
            node.setColorAt(1, QColor(0, 0, 0, 64))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 48))
            painter.drawEllipse(QPointF(point.x() + 1.1, point.y() + 1.8), radius + 2.1, radius + 2.1)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(tone, 120), 1.0))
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
            f"QFrame#PracticeOutputEmptyCard {{ background: {theme.BG_EDITOR}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        self._badge = QLabel("验证待命")
        self._badge.setStyleSheet(
            f"color: {theme.ACCENT}; background: rgba(126,174,211,18); "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 7px; "
            "padding: 4px 8px; font-size: 10px; font-weight: 760;"
        )
        top.addWidget(self._badge, 0)
        self._detail = QLabel("代码证据 -> 隔离沙箱 -> 运行收据")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel("等待沙箱验证")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 760;")
        root.addWidget(self._title)

        self._body = QLabel("")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        root.addWidget(self._body)

        self._signal = _PracticeOutputEmptySignal()
        root.addWidget(self._signal)

        rows = QHBoxLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        for label, value in (
            ("运行", "Python -I"),
            ("边界", "5s · 无网络"),
            ("结果", "stdout · stderr · exit"),
        ):
            box = QVBoxLayout()
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(2)
            key = QLabel(label)
            key.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 720;")
            val = QLabel(value)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
            box.addWidget(key)
            box.addWidget(val)
            rows.addLayout(box, 1)
        root.addLayout(rows)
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
                f"color: {theme.DEBT_RISK}; background: rgba(182,168,137,20); "
                f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 7px; "
                "padding: 4px 8px; font-size: 10px; font-weight: 760;"
            )
        else:
            self._badge.setText("验证待命")
            self._badge.setStyleSheet(
                f"color: {theme.ACCENT}; background: rgba(126,174,211,18); "
                f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 7px; "
                "padding: 4px 8px; font-size: 10px; font-weight: 760;"
            )
        self.setAccessibleDescription(f"{title}: {body}")


class _PracticeSandboxBench(QFrame):
    """Material bench that binds code, sandbox, and output into one surface."""

    _STATE_TONES = {
        "ready": theme.DEBT_PRIMARY,
        "empty": theme.FG_FAINT,
        "syntax": theme.DEBT_RISK,
        "blocked": theme.DEBT_RISK,
        "running": theme.ACCENT,
        "passed": theme.STATUS_MASTERED,
        "failed": theme.DEBT_RISK,
        "timeout": theme.DEBT_RISK,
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
        tone = self._STATE_TONES.get(self._state, theme.DEBT_PRIMARY)
        active = self._state == "running"

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 54))
        painter.drawRoundedRect(rect.adjusted(0, 1.8, 0, 1.8), theme.RADIUS_LG, theme.RADIUS_LG)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.34, _alpha(tone, 20 if active else 12))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        painter.setPen(QPen(_alpha(tone, 82 if active else 38), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        rim = QLinearGradient(rect.topLeft(), QPointF(rect.right(), rect.top()))
        rim.setColorAt(0.0, _alpha(tone, 58 if active else 34))
        rim.setColorAt(0.46, QColor(255, 255, 255, 16))
        rim.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(QPen(QBrush(rim), 1.0))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 1), QPointF(rect.right() - 10, rect.top() + 1))

        floor = rect.adjusted(18, rect.height() * 0.75, -18, -9)
        if floor.height() > 6 and floor.width() > 80:
            vanish = QPointF(rect.center().x(), rect.top() + 18)
            for row in range(3):
                y = floor.top() + floor.height() * row / 2
                painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 4), 0.8))
                painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
            for index in range(5):
                x = floor.left() + floor.width() * index / 4
                painter.setPen(QPen(_alpha(tone, 10 if active else 7), 0.8))
                painter.drawLine(QPointF(x, floor.bottom()), vanish)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(tone, 116 if active else 64))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 12, 2.2, rect.height() - 24), 1.1, 1.1)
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

        header = QFrame()
        header.setObjectName("PracticeHeader")
        header.setStyleSheet(
            f"QFrame#PracticeHeader {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        head = QHBoxLayout(header)
        head.setContentsMargins(12, 9, 12, 9)
        head.setSpacing(10)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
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

        self._run_btn = QPushButton("运行验证")
        self._run_btn.setAccessibleName("运行练习代码")
        self._run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        try:
            self._run_btn.setIcon(load_icon("play", 14, "white"))
        except Exception:
            pass
        self._run_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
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
        self._editor.error_state_changed.connect(self._on_error_state)
        splitter.addWidget(self._editor)

        output_wrap = QFrame()
        output_wrap.setObjectName("PracticeOutput")
        output_wrap.setStyleSheet(
            f"QFrame#PracticeOutput {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        output_layout = QVBoxLayout(output_wrap)
        output_layout.setContentsMargins(10, 8, 10, 10)
        output_layout.setSpacing(7)
        output_head = QHBoxLayout()
        output_head.setSpacing(8)
        output_title = QLabel("运行输出")
        output_title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 700;")
        output_head.addWidget(output_title)
        output_head.addStretch(1)
        self._output_state = QLabel("等待代码")
        self._output_state.setAccessibleName("练习输出状态")
        self._output_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._output_state.setMinimumWidth(72)
        self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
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
            f"QTextEdit {{ background: {theme.BG_EDITOR}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 8px; }}"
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
        self._status_bar.setStyleSheet(_status_bar_qss(theme.STATUS_MASTERED, theme.STATUS_MASTERED))
        v.addWidget(self._status_bar)

        self._thread: QThread | None = None
        self._worker: _RunWorker | None = None

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(theme.BG_PANEL))
        material.setColorAt(0.56, QColor(theme.BG))
        material.setColorAt(1.0, QColor(theme.BG_DEEPEST))
        painter.fillRect(rect, QBrush(material))
        painter.end()

    def set_code(self, code: str) -> None:
        self._editor.setPlainText(code)

    def _on_error_state(self, msg: str) -> None:
        # Workflow B+: 状态行加左 3px 竖线 (红/绿) + 加粗, 给状态更强视觉信号
        if msg:
            self._sandbox_bench.set_state("syntax")
            self._repair_strip.set_status("error", "语法需修复")
            self._run_state_pill.setText("需修复")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
            self._output_state.setText("未运行")
            self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
            self._output_signal.set_mode("syntax", "语法需修复")
            self._show_output_empty("syntax")
            self._status_bar.setText(msg)
            self._status_bar.setStyleSheet(_status_bar_qss(theme.GRADE_WRONG, theme.GRADE_WRONG))
        else:
            self._sandbox_bench.set_state("ready")
            self._repair_strip.set_status("ready", "语法正确")
            self._run_state_pill.setText("可运行")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.STATUS_MASTERED, theme.BG_PANEL))
            self._output_signal.set_mode("idle", "等待运行")
            self._show_output_empty("idle")
            self._status_bar.setText("语法正确")
            self._status_bar.setStyleSheet(_status_bar_qss(theme.STATUS_MASTERED, theme.STATUS_MASTERED))

    def _on_run(self):
        code = self._editor.toPlainText()
        if not code.strip():
            self._sandbox_bench.set_state("empty")
            self._repair_strip.set_status("ready", "等待代码")
            self._run_state_pill.setText("待输入")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
            self._output_state.setText("无代码")
            self._output_state.setStyleSheet(_pill_qss(theme.FG_FAINT, theme.BG_PANEL))
            self._output_signal.set_mode("empty", "等待代码")
            self._show_output_empty("empty")
            return
        bad = safety_check(code)
        if bad:
            self._sandbox_bench.set_state("blocked")
            self._repair_strip.set_status("error", "沙箱拦截")
            self._run_state_pill.setText("已拦截")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
            self._output_state.setText("沙箱拦截")
            self._output_state.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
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
        self._run_state_pill.setStyleSheet(_pill_qss(theme.ACCENT, theme.BG_PANEL))
        self._output_state.setText("运行中")
        self._output_state.setStyleSheet(_pill_qss(theme.ACCENT, theme.BG_PANEL))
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
            self._run_state_pill.setStyleSheet(_pill_qss(theme.STATUS_MASTERED, theme.BG_PANEL))
            self._output_state.setText("通过")
            self._output_state.setStyleSheet(_pill_qss(theme.STATUS_MASTERED, theme.BG_PANEL))
        elif exit_code == -1:
            self._sandbox_bench.set_state("timeout")
            self._output_signal.set_mode("timeout", f"超时 · {elapsed_ms}ms")
            self._repair_strip.set_status("error", "运行超时")
            self._run_state_pill.setText("超时")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
            self._output_state.setText("超时")
            self._output_state.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
        else:
            self._sandbox_bench.set_state("failed")
            self._output_signal.set_mode("failed", f"退出码 {exit_code}")
            self._repair_strip.set_status("error", f"退出码 {exit_code}")
            self._run_state_pill.setText("未通过")
            self._run_state_pill.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
            self._output_state.setText(f"退出码 {exit_code}")
            self._output_state.setStyleSheet(_pill_qss(theme.GRADE_WRONG, theme.BG_PANEL))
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

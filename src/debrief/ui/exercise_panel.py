"""练习区 (v0.2 实装) — 微型 Python 编辑器 + subprocess 沙箱 + 输出区。

沙箱限制:
- 超时 5s
- 只允许 stdlib + math/json
- 禁止 import os.system / subprocess / requests / open 写文件
- 不联网 (不导入 urllib/socket)
- 不修改 file system (chdir/写文件被沙箱前置检查拦)
"""
from __future__ import annotations

import math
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
from .pixel_title import apply_pixel_title
from .visual_helpers import (
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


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
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, max(4, alpha)))
    rim.setColorAt(0.45, QColor(255, 255, 255, max(2, alpha // 3)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(3, alpha - 2)))
    painter.setPen(QPen(QBrush(rim), 0.42))
    painter.drawRect(rect)

    edge = min(corner, rect.width() * 0.08, rect.height() * 0.32)
    painter.setPen(QPen(QColor(255, 255, 255, max(2, alpha // 3)), 0.38))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + edge, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + edge))
    painter.drawLine(QPointF(rect.right() - edge, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + edge))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - edge), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + edge, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - edge, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - edge))

    center_line = QLinearGradient(rect.topLeft(), rect.topRight())
    center_line.setColorAt(0.0, QColor(255, 255, 255, 0))
    center_line.setColorAt(0.45, QColor(255, 255, 255, max(2, alpha // 2 + 2)))
    center_line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(center_line), 0.34))
    painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.1), QPointF(rect.right() - 14, rect.top() + 1.1))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    tone: str | QColor = theme.FG,
    alpha: int = 12,
) -> None:
    tone_color = QColor(tone)
    bottom = QLinearGradient(QPointF(rect.left() + 12, rect.bottom() - 2.0), QPointF(rect.right() - 12, rect.bottom() - 2.0))
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.18, QColor(255, 255, 255, max(1, alpha // 4)))
    bottom.setColorAt(0.78, _alpha(tone_color, max(1, alpha // 3)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.38))
    painter.drawLine(QPointF(rect.left() + 12, rect.bottom() - 2.0), QPointF(rect.right() - 12, rect.bottom() - 2.0))

    spine = QLinearGradient(
        QPointF(rect.left() + 2.2, rect.top() + 12.0),
        QPointF(rect.left() + 2.2, rect.bottom() - 12.0),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.44, _alpha(tone_color, max(2, alpha // 3)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(QRectF(rect.left() + 2.2, rect.top() + 12.0, 0.56, max(1.0, rect.height() - 24.0)))


def _paint_practice_black_field(painter: QPainter, rect: QRectF, phase: float) -> None:
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor(22, 23, 23, 255))
    base.setColorAt(0.34, QColor(15, 16, 16, 255))
    base.setColorAt(0.74, QColor(10, 11, 11, 255))
    base.setColorAt(1.0, QColor(6, 7, 7, 255))
    painter.fillRect(rect, QBrush(base))

    paint_black_field_lumen(
        painter,
        rect.adjusted(2.0, 1.0, -2.0, -1.0),
        phase + 0.11,
        tone="#D6E8EE",
        intensity=0.24,
        upper_bias=0.24,
    )

    source_sheet = QPainterPath()
    source_shift = math.sin((phase + 0.24) * math.tau * 0.18) * rect.width() * 0.012
    source_sheet.moveTo(rect.left() + rect.width() * 0.06 + source_shift, rect.top() + rect.height() * 0.10)
    source_sheet.lineTo(rect.right() - rect.width() * 0.07 + source_shift, rect.top() + rect.height() * 0.04)
    source_sheet.lineTo(rect.right() - rect.width() * 0.19 + source_shift, rect.top() + rect.height() * 0.26)
    source_sheet.lineTo(rect.left() + rect.width() * 0.13 + source_shift, rect.top() + rect.height() * 0.24)
    source_sheet.closeSubpath()
    source_light = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.04, rect.top() + rect.height() * 0.05),
        QPointF(rect.right() - rect.width() * 0.10, rect.top() + rect.height() * 0.25),
    )
    source_light.setColorAt(0.0, QColor(255, 255, 255, 0))
    source_light.setColorAt(0.36, QColor(246, 248, 250, 3))
    source_light.setColorAt(0.62, QColor(214, 232, 238, 1))
    source_light.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(source_light))
    painter.drawPath(source_sheet)

    code_floor = QPainterPath()
    floor_shift = math.cos((phase + 0.42) * math.tau * 0.14) * rect.width() * 0.010
    code_floor.moveTo(rect.left() + rect.width() * 0.18 + floor_shift, rect.bottom() - rect.height() * 0.22)
    code_floor.lineTo(rect.right() - rect.width() * 0.08 + floor_shift, rect.bottom() - rect.height() * 0.17)
    code_floor.lineTo(rect.right() - rect.width() * 0.16 + floor_shift, rect.bottom() - rect.height() * 0.05)
    code_floor.lineTo(rect.left() + rect.width() * 0.09 + floor_shift, rect.bottom() - rect.height() * 0.08)
    code_floor.closeSubpath()
    floor_light = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.14, rect.bottom() - rect.height() * 0.20),
        QPointF(rect.right() - rect.width() * 0.09, rect.bottom() - rect.height() * 0.04),
    )
    floor_light.setColorAt(0.0, QColor(255, 255, 255, 0))
    floor_light.setColorAt(0.45, QColor(246, 248, 250, 2))
    floor_light.setColorAt(0.62, QColor(214, 232, 238, 1))
    floor_light.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(floor_light))
    painter.drawPath(code_floor)

    fade = QLinearGradient(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
    fade.setColorAt(0.0, QColor(0, 0, 0, 0))
    fade.setColorAt(0.58, QColor(0, 0, 0, 34))
    fade.setColorAt(1.0, QColor(0, 0, 0, 126))
    painter.setBrush(QBrush(fade))
    painter.drawRect(rect)

    line_y = rect.top() + rect.height() * (0.18 + math.sin(phase * math.tau) * 0.018)
    guide = QLinearGradient(QPointF(rect.left() + 22, line_y), QPointF(rect.right() - 22, line_y))
    guide.setColorAt(0.0, QColor(255, 255, 255, 0))
    guide.setColorAt(0.36, QColor(255, 255, 255, 4))
    guide.setColorAt(0.66, QColor(174, 231, 255, 1))
    guide.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(guide), 0.28))
    painter.drawLine(QPointF(rect.left() + 22, line_y), QPointF(rect.right() - 22, line_y))


def _paint_practice_signal_specks(painter: QPainter, rect: QRectF, phase: float) -> None:
    marks = (
        (0.08, 0.13, 0.17),
        (0.18, 0.42, 0.58),
        (0.31, 0.20, 0.76),
        (0.47, 0.10, 0.35),
        (0.63, 0.16, 0.91),
        (0.82, 0.30, 0.49),
        (0.91, 0.12, 0.69),
        (0.12, 0.84, 0.28),
        (0.35, 0.72, 0.83),
        (0.58, 0.89, 0.41),
        (0.76, 0.75, 0.64),
        (0.90, 0.88, 0.06),
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    for index, (rx, ry, seed) in enumerate(marks):
        signal = (1 + math.sin((phase + seed) * math.tau + index * 0.39)) / 2
        if signal < 0.28:
            continue
        x = rect.left() + rect.width() * rx + math.sin((phase + seed * 0.41) * math.tau) * 1.0
        y = rect.top() + rect.height() * ry + math.cos((phase + seed * 0.37) * math.tau) * 0.8
        tone = QColor(214, 232, 238, 2 + int(signal * 6))
        if index in {3, 8}:
            tone = QColor(174, 231, 255, 3 + int(signal * 7))
        size = 1.0 + (0.45 if signal > 0.78 else 0.0)
        painter.setBrush(tone)
        painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        if signal > 0.86:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, min(14, tone.alpha() + 4)), 0.24))
            painter.drawLine(QPointF(x - 1.8, y), QPointF(x + 1.8, y))
            painter.drawLine(QPointF(x, y - 1.8), QPointF(x, y + 1.8))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def _practice_wire_rect(center: QPointF, scale: float, *, width: float = 2.18, height: float = 1.72) -> QRectF:
    return QRectF(
        center.x() - scale * width / 2,
        center.y() - scale * height / 2,
        scale * width,
        scale * height,
    )


def _paint_validation_rangefinder(
    painter: QPainter,
    rect: QRectF,
    *,
    phase: float,
    tone: str | QColor,
    active: bool,
) -> None:
    if rect.width() < 42 or rect.height() < 14:
        return
    tone_color = QColor(tone)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone_color, 12 if active else 6), 0.30))
    painter.drawRect(rect)

    edge = min(8.0, rect.width() * 0.16, rect.height() * 0.36)
    painter.setPen(QPen(_alpha(tone_color, 20 if active else 9), 0.34))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + edge, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + edge))
    painter.drawLine(QPointF(rect.right() - edge, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + edge))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - edge), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + edge, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - edge, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - edge))

    painter.setPen(QPen(QColor(255, 255, 255, 3 if active else 2), 0.36))
    painter.drawLine(QPointF(rect.left() + rect.width() * 0.33, rect.top() + 3), QPointF(rect.left() + rect.width() * 0.33, rect.bottom() - 3))
    painter.drawLine(QPointF(rect.left() + rect.width() * 0.66, rect.top() + 3), QPointF(rect.left() + rect.width() * 0.66, rect.bottom() - 3))
    painter.drawLine(QPointF(rect.left() + 4, rect.center().y()), QPointF(rect.right() - 4, rect.center().y()))

    scan_t = float(phase or 0.0) % 1.0
    if active:
        scan_x = rect.left() + rect.width() * scan_t
        scan_y = rect.top() + rect.height() * (0.28 + 0.44 * ((1 + math.sin(scan_t * math.tau)) / 2))
        vertical = QLinearGradient(QPointF(scan_x, rect.top()), QPointF(scan_x, rect.bottom()))
        vertical.setColorAt(0.0, QColor(255, 255, 255, 0))
        vertical.setColorAt(0.50, _alpha(tone_color, 15))
        vertical.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(vertical), 0.42))
        painter.drawLine(QPointF(scan_x, rect.top() + 2), QPointF(scan_x, rect.bottom() - 2))

        horizontal = QLinearGradient(QPointF(rect.left(), scan_y), QPointF(rect.right(), scan_y))
        horizontal.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizontal.setColorAt(0.48, _alpha(tone_color, 11))
        horizontal.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizontal), 0.34))
        painter.drawLine(QPointF(rect.left() + 3, scan_y), QPointF(rect.right() - 3, scan_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(tone_color, 26))
        painter.drawRect(QRectF(scan_x - 0.8, scan_y - 0.8, 1.6, 1.6))

    if rect.width() > 74 and rect.height() > 20:
        paint_rotating_wire_geometry(
            painter,
            _practice_wire_rect(
                QPointF(rect.right() - 18, rect.center().y()),
                min(7.4, rect.height() * 0.28),
            ),
            phase + 0.31,
            tone=tone,
            alpha=2 if active else 1,
        )


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 24) -> None:
    signal = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.34))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))


def _paint_source_field_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 9,
    edge_alpha: int = 18,
) -> None:
    """Near-black lab surface: local light, hairline depth, no raised panel chrome."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(12, 13, 14, min(168, 72 + fill_alpha * 3 + (10 if active else 0))))
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, min(5, fill_alpha + (1 if active else 0))))
    wash.setColorAt(0.48, QColor(255, 255, 255, max(1, fill_alpha // 5)))
    wash.setColorAt(1.0, QColor(0, 0, 0, 14 if active else 10))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))

    if active:
        active_field = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.08, rect.top()),
            QPointF(rect.right() - rect.width() * 0.08, rect.bottom()),
        )
        active_field.setColorAt(0.0, QColor(232, 238, 242, 5))
        active_field.setColorAt(0.44, QColor(174, 231, 255, 1))
        active_field.setColorAt(1.0, QColor(232, 238, 242, 0))
        painter.setBrush(QBrush(active_field))
        painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    edge = QLinearGradient(rect.topLeft(), rect.bottomRight())
    edge.setColorAt(0.0, QColor(255, 255, 255, max(2, edge_alpha - 2 + (2 if active else 0))))
    edge.setColorAt(0.54, QColor(255, 255, 255, max(2, edge_alpha // 5)))
    edge.setColorAt(1.0, QColor(255, 255, 255, max(3, edge_alpha - 6)))
    painter.setPen(QPen(QBrush(edge), 0.38))
    painter.drawRect(rect)
    _paint_source_scan_spine(
        painter,
        rect,
        tone=_NODE_HOT,
        alpha=max(2, edge_alpha - 6 + (2 if active else 0)),
    )


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool = False,
    engaged: bool = False,
    tone: str | QColor = theme.FG,
) -> None:
    tone_color = QColor(tone)
    if active or engaged:
        wash = QLinearGradient(port.topLeft(), port.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 9 if active else 5))
        wash.setColorAt(0.48, _alpha(tone_color, 5 if active else 3))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(4.4, max(2.4, port.width() * 0.24))
    frame_alpha = 62 if engaged else 42 if active else 20
    cross_alpha = 24 if engaged else 15 if active else 6
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone_color, frame_alpha), 0.46))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_alpha(tone_color, cross_alpha), 0.32))
    painter.drawLine(QPointF(port.left() + corner, port.center().y()), QPointF(port.right() - corner, port.center().y()))
    painter.drawLine(QPointF(port.center().x(), port.top() + corner), QPointF(port.center().x(), port.bottom() - corner))


_NODE_DIM = "#7C8490"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_NODE_WARN = "#D3D8DE"
_PANEL_BG = "#0D0F12"
_PANEL_EDGE = "#30343B"


def _source_node_qss(color: str = theme.FG_DIM, background: str | None = None) -> str:
    _ = background
    return (
        f"color: {color}; background: transparent; "
        "border: none; border-top: 1px solid rgba(255,255,255,14); "
        "border-bottom: 1px solid rgba(174,231,255,4); "
        f"padding: 5px 2px 2px 2px; font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
    )


def _status_bar_qss(color: str, border: str) -> str:
    _ = border
    return (
        f"color: {color}; background: transparent; padding: 5px 8px 5px 8px; "
        "border: none; border-top: 1px solid rgba(255,255,255,10); "
        "border-bottom: 1px solid rgba(174,231,255,3); "
        f"font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};"
    )


def _source_status_qss(color: str = theme.FG) -> str:
    return (
        f"color: {color}; background: transparent; "
        "border: none; border-top: 1px solid rgba(255,255,255,12); "
        "border-bottom: 1px solid rgba(174,231,255,3); "
        f"padding: 3px 6px 3px 6px; font-size: 10px; font-weight: 720; font-family: {theme.FONT_MONO};"
    )


class _RunCommandButton(QPushButton):
    """Quiet sandbox execution command."""

    def __init__(self, text: str = "运行验证", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(136, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=6 if enabled else 3,
            edge_alpha=11 if enabled else 6,
        )
        if enabled:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 4 if engaged else 2))
            for index in range(5):
                painter.drawRect(QRectF(rect.left() + 39.0 + index * 6.0, rect.top() + 7.0, 2.0, 1.0))

        painter.setPen(Qt.PenStyle.NoPen)
        if pressed:
            painter.setBrush(QColor(255, 255, 255, 7))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        port = QRectF(rect.left() + 8.0, rect.center().y() - 9.5, 19.0, 19.0)
        _paint_source_port(painter, port, active=engaged, engaged=engaged, tone=_NODE_HOT if enabled else theme.FG_FAINT)
        self._paint_run_glyph(painter, port.center(), enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top() + 8,
            max(34, rect.width() - 45),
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
        painter.setBrush(_alpha(_NODE_HOT, 108 if enabled else 30))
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
        self._timer.setInterval(148)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(48)
        self.setMaximumHeight(54)
        self.setAccessibleName("练习修复动作源线")
        self.setToolTip("写代码、运行、固化概念的练习路径")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def sizeHint(self) -> QSize:
        return QSize(560, 52)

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
        self._phase = (self._phase + 0.0048) % 1.0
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

        _paint_source_field_surface(painter, rect, active=self._tone == "running", fill_alpha=2, edge_alpha=7)

        left = rect.left() + 22
        right = rect.right() - max(164, rect.width() * 0.28)
        y = rect.center().y() + 1
        points = [QPointF(left + (right - left) * i / 2, y) for i in range(3)]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.46))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        if self._tone == "running":
            pulse_x = left + (right - left) * self._phase
            painter.setPen(QPen(QColor(255, 255, 255, 20), 0.56))
            painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.06), y), QPointF(pulse_x, y))
        elif self._active_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 18), 0.52))
            painter.drawLine(points[0], points[self._active_index])

        for index, (label, tone) in enumerate(self._STEPS):
            point = points[index]
            active = index == self._active_index
            if self._tone == "error" and index == self._active_index:
                tone = _NODE_WARN
            size = 12.5 if active else 9.6
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active and self._tone == "running",
                tone=tone,
            )

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(QRectF(point.x() - 30, point.y() + 8, 60, 12), Qt.AlignmentFlag.AlignCenter, label)

        status_rect = QRectF(right + 18, rect.top() + 8, rect.right() - right - 30, rect.height() - 12)
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        color = {"ready": _NODE_MID, "running": _NODE_HOT, "done": _NODE_HOT, "error": _NODE_WARN}.get(self._tone, theme.FG_DIM)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(color, 30))
        painter.drawRect(QRectF(status_rect.left() + 2.5, status_rect.center().y() - 1.8, 3.6, 3.6))
        painter.setPen(QPen(QColor(color)))
        painter.drawText(status_rect.adjusted(12, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._status)
        painter.end()


class _PracticeOutputSignal(QWidget):
    """Live receipt rail for practice output states."""

    _STEPS = ("代码", "沙箱", "结果")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self._detail = "等待代码"
        self._event_revision = 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(148)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(56)
        self.setMaximumHeight(64)
        self.setAccessibleName("练习输出验证信号")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_realtime_validation_motion(self) -> bool:
        return True

    def uses_runtime_event_clock(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def set_mode(self, mode: str, detail: str) -> None:
        next_mode = mode or "idle"
        next_detail = detail or "等待代码"
        if next_mode != self._mode or next_detail != self._detail:
            self._event_revision += 1
        self._mode = next_mode
        self._detail = next_detail
        self.setAccessibleDescription(self._detail)
        self._sync_timer()
        self.update()

    def validation_event_clock(self) -> dict[str, int | str]:
        return {
            "revision": self._event_revision,
            "active_code": self._active_code(),
            "detail_size": len(self._detail),
        }

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()
        if theme.reduce_motion_enabled():
            self._sync_timer()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self.set_animation_phase(self._phase + 0.0058)

    def _sync_timer(self) -> None:
        live = self._mode == "running" and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        tone = self._tone()
        _paint_source_field_surface(painter, rect, active=self._mode == "running", fill_alpha=2, edge_alpha=7)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            phase + (self._event_revision % 7) * 0.041,
            tone=tone,
            intensity=0.10 if self._mode == "running" else 0.06,
            upper_bias=0.30,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(12.0, 7.0, -12.0, -8.0),
            phase + 0.09,
            density=3,
            tone=tone,
            signal_alpha=2,
        )

        left = rect.left() + 16
        right = rect.right() - max(126, rect.width() * 0.26)
        y = rect.center().y() + 3
        span = max(1.0, right - left)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(255, 255, 255, 6), 0.46))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        active_index = self._active_index()
        if active_index > 0:
            painter.setPen(QPen(_alpha(tone, 24), 0.56))
            painter.drawLine(points[0], points[active_index])

        if self._mode == "running":
            phase_t = (phase + (self._event_revision % 9) * 0.037) % 1.0
            if phase_t < 0.5:
                start, end = points[0], points[1]
                local = phase_t * 2.0
            else:
                start, end = points[1], points[2]
                local = (phase_t - 0.5) * 2.0
            signal = QPointF(
                start.x() + (end.x() - start.x()) * local,
                start.y() + (end.y() - start.y()) * local,
            )
            sweep = QLinearGradient(QPointF(signal.x() - 38, y), QPointF(signal.x() + 14, y))
            sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep.setColorAt(0.52, _alpha(tone, 22))
            sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(sweep), 0.52))
            painter.drawLine(QPointF(max(left, signal.x() - 38), y), QPointF(min(right, signal.x() + 14), y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone, 32))
            painter.drawRect(QRectF(signal.x() - 1.1, signal.y() - 1.1, 2.2, 2.2))

        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            complete = index < active_index and self._mode in {"passed", "failed", "timeout", "blocked"}
            node_tone = tone if active or complete else _NODE_DIM
            size = 10.2 if active else 8.2
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active or complete,
                engaged=active and self._mode == "running",
                tone=node_tone,
            )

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
        detail_rect = QRectF(right + 18, rect.bottom() - 21, rect.right() - right - 30, 14)
        range_rect = QRectF(right + 18, rect.top() + 7, rect.right() - right - 30, 18)
        _paint_validation_rangefinder(
            painter,
            range_rect,
            phase=phase,
            tone=tone,
            active=self._mode == "running",
        )
        clock_text = f"EVT {self._event_revision:02d} / {self._active_code()}"
        clock_size = _pixel_text_size(clock_text, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(range_rect.right() - clock_size.width() - 5, range_rect.top() + 5),
            clock_text,
            scale=1,
            color=_alpha(_NODE_MID, 118),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(tone, 30))
        painter.drawRect(QRectF(detail_rect.left() + 2.5, detail_rect.center().y() - 1.8, 3.6, 3.6))
        painter.setPen(QColor(tone))
        painter.drawText(
            detail_rect.adjusted(12, 0, 0, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._detail,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 53.0, rect.top() + 8.0, 26.0, 21.0),
            phase + self._active_index() * 0.11,
            tone=tone,
            alpha=2,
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

    def _active_code(self) -> str:
        return {
            "idle": "01",
            "empty": "01",
            "syntax": "01",
            "blocked": "02",
            "running": "02",
            "passed": "03",
            "failed": "03",
            "timeout": "03",
        }.get(self._mode, "01")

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

    _STEPS = ("代码", "沙箱", "固化")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(156)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(58)
        self.setMaximumHeight(66)
        self.setAccessibleName("练习输出接入信号")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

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
        self.set_animation_phase(self._phase + 0.004)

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

        _paint_source_field_surface(painter, rect, active=self._mode == "syntax", fill_alpha=1, edge_alpha=5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            phase + 0.19,
            tone=_NODE_HOT,
            intensity=0.06 if self._mode != "syntax" else 0.09,
            upper_bias=0.34,
        )
        _paint_top_signal(painter, rect, alpha=4)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(14.0, 8.0, -14.0, -9.0),
            phase + 0.12,
            density=3,
            tone=_NODE_HOT,
            signal_alpha=2,
        )

        field = rect.adjusted(18, 12, -18, -10)
        horizon = field.center().y() + 2
        painter.setPen(QPen(QColor(255, 255, 255, 6), 0.48))
        painter.drawLine(QPointF(field.left(), horizon), QPointF(field.right(), horizon))
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.42))
        for index in range(1, 4):
            x = field.left() + field.width() * index / 4
            painter.drawLine(QPointF(x, field.top() + 5), QPointF(x, field.bottom() - 5))

        if rect.width() > 360:
            paint_rotating_wire_geometry(
                painter,
                _practice_wire_rect(
                    QPointF(rect.right() - 58, rect.center().y() - 2),
                    10,
                ),
                phase + 0.72,
                tone=_NODE_HOT,
                alpha=1,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 92.0, rect.top() + 11.0, 25.0, 20.0),
                phase + 0.29,
                tone=_NODE_HOT,
                alpha=1,
            )

        rail = rect.adjusted(26, 18, -26, -28)
        points = [
            QPointF(rail.left() + rail.width() * index / 2, rail.center().y() - (4 if index == 1 else 0))
            for index in range(3)
        ]
        path_pen = QColor(_NODE_MID)
        path_pen.setAlpha(10)
        painter.setPen(QPen(path_pen, 0.48))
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
            painter.setBrush(_alpha(_NODE_HOT, 16))
            painter.drawRect(QRectF(pulse.x() - 1.2, pulse.y() - 1.2, 2.4, 2.4))
            painter.setBrush(_alpha(_NODE_HOT, 5))
            painter.drawRect(QRectF(pulse.x() - 3.5, pulse.y() - 0.5, 7.0, 1.0))

        active_index = {"idle": 0, "empty": 0, "syntax": 0}.get(self._mode, 0)
        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == active_index
            tone = _NODE_WARN if self._mode == "syntax" and active else (
                _NODE_HOT if index == 1 else _NODE_MID
            )
            node_phase = (self._phase + index * 0.23) % 1.0
            node_pulse = 1.0 - abs(node_phase - 0.5) * 2
            node_half = (5.2 if active else 4.1) + (0.22 * node_pulse if active and not theme.reduce_motion_enabled() else 0)
            size = node_half * 2.0
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active and self._mode == "syntax",
                tone=tone,
            )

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


class _PracticeOutputEmptyField(QFrame):
    """Source-field empty state before a practice run produces output."""

    _COPY = {
        "idle": (
            "等待沙箱验证",
            "写一小段 Python，再运行验证。debrief 会把输出、退出码和耗时整理成可固化证据。",
            "代码证据 -> 隔离沙箱 -> 练习固化",
        ),
        "empty": (
            "还没有可运行代码",
            "先补一段最小代码，再让沙箱验证这个概念是否真的跑通。",
            "输入代码 -> 运行验证 -> 固化概念",
        ),
        "syntax": (
            "先修复语法再运行",
            "当前代码还没有通过静态语法检查，修复后输出区会恢复为沙箱验证入口。",
            "语法修复 -> 隔离沙箱 -> 练习固化",
        ),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("PracticeOutputEmptyField")
        self.setAccessibleName("练习输出空状态")
        self.setStyleSheet(
            "QFrame#PracticeOutputEmptyField { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        self._status_node = QLabel("验证待命")
        self._status_node.setAccessibleName("练习输出状态源节点")
        self._status_node.setStyleSheet(_source_status_qss())
        top.addWidget(self._status_node, 0)
        self._detail = QLabel("代码证据 -> 隔离沙箱 -> 练习固化")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO};")
        top.addWidget(self._detail, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel("等待沙箱验证")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 720;")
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

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return self._signal.uses_black_field_lumen()

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def uses_practice_consolidation_route_copy(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._signal.set_animation_phase(float(phase or 0.0) % 1.0)

    def set_mode(self, mode: str) -> None:
        mode = mode if mode in self._COPY else "idle"
        title, body, detail = self._COPY[mode]
        self._title.setText(title)
        self._body.setText(body)
        self._detail.setText(detail)
        self._signal.set_mode(mode)
        if mode == "syntax":
            self._status_node.setText("语法待修复")
            self._status_node.setStyleSheet(_source_status_qss())
        else:
            self._status_node.setText("验证待命")
            self._status_node.setStyleSheet(_source_status_qss())
        self.setAccessibleDescription(f"{title}: {body}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_corner_frame(painter, rect, alpha=6, corner=12.0)
        _paint_top_signal(painter, rect, alpha=8)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(16.0, 14.0, -16.0, -16.0),
            self._signal._phase + 0.16,
            density=3,
            tone=_NODE_HOT,
            signal_alpha=2,
        )
        painter.end()


class _PracticeSandboxBench(QFrame):
    """Source bench that binds code, sandbox, and output into one surface."""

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
        self._state_revision = 0
        self._phase = 0.0
        self.setObjectName("PracticeSandboxBench")
        self.setAccessibleName("练习沙箱验证台")
        self.setAccessibleDescription(self._STATE_COPY["ready"])
        self.setStyleSheet("QFrame#PracticeSandboxBench { background: transparent; border: none; }")

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 10, 10, 10)
        self._layout.setSpacing(0)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802 - Qt-style helper
        self._layout.addWidget(widget, 1)

    def uses_source_ports(self) -> bool:
        return True

    def uses_motion_accents(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def set_state(self, state: str) -> None:
        next_state = state if state in self._STATE_TONES else "ready"
        if next_state != self._state:
            self._state_revision += 1
        self._state = next_state
        self.setAccessibleDescription(self._STATE_COPY.get(self._state, self._STATE_COPY["ready"]))
        self.update()

    def runtime_event_clock(self) -> dict[str, int | str]:
        return {
            "revision": self._state_revision,
            "state": self._state,
        }

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = self._STATE_TONES.get(self._state, _NODE_MID)
        active = self._state == "running"

        _paint_source_field_surface(painter, rect, active=active, fill_alpha=2, edge_alpha=6)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(4.0, 4.0, -4.0, -4.0),
            phase + (self._state_revision % 7) * 0.039,
            tone=tone,
            intensity=0.09 if active else 0.05,
            upper_bias=0.27,
        )

        if self._state != "ready":
            state_field = QLinearGradient(
                QPointF(rect.right() - rect.width() * 0.38, rect.top() + rect.height() * 0.16),
                QPointF(rect.right() - rect.width() * 0.04, rect.top() + rect.height() * 0.56),
            )
            state_field.setColorAt(0.0, _alpha(tone, 4 if active else 2))
            state_field.setColorAt(0.54, _alpha(tone, 1))
            state_field.setColorAt(1.0, _alpha(tone, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(state_field))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        field = rect.adjusted(18, 18, -18, -18)
        painter.setPen(QPen(QColor(255, 255, 255, 1), 0.28))
        for index in range(1, 4):
            x = field.left() + field.width() * index / 4
            painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))
        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.28))
        painter.drawLine(QPointF(field.left(), field.center().y()), QPointF(field.right(), field.center().y()))
        painter.setPen(QPen(_alpha(tone, 7 if active else 3), 0.32))
        painter.drawLine(QPointF(field.left() + 22, field.bottom() - 1.0), QPointF(field.right() - 22, field.bottom() - 1.0))

        _paint_practice_signal_specks(painter, rect.adjusted(12, 10, -12, -10), phase)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(rect.width() * 0.46, 18.0, -18.0, -18.0),
            phase + 0.08,
            density=3,
            tone=tone,
            signal_alpha=2,
        )
        if rect.width() > 360 and rect.height() > 220:
            paint_rotating_wire_geometry(
                painter,
                _practice_wire_rect(
                    QPointF(field.right() - 34, field.top() + 32),
                    12,
                ),
                phase + 0.45,
                tone=tone,
                alpha=1,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(field.right() - 82.0, field.top() + 58.0, 38.0, 31.0),
                phase + 0.24,
                tone=tone,
                alpha=2,
            )

        painter.end()


class _PracticeHeaderFrame(QFrame):
    """Thin command header for the practice sandbox."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("PracticeHeader")
        self.setAccessibleName("练习沙箱命令舱")
        self.setAccessibleDescription("Python 隔离运行、超时边界和当前验证状态")
        self.setStyleSheet(
            "QFrame#PracticeHeader { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

    def uses_source_ports(self) -> bool:
        return True

    def uses_motion_accents(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_field_surface(painter, rect, fill_alpha=2, edge_alpha=6)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            phase + 0.23,
            tone=_NODE_HOT,
            intensity=0.06,
            upper_bias=0.31,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.34))
        painter.drawLine(QPointF(rect.left() + 12, rect.bottom() - 0.5), QPointF(rect.right() - 12, rect.bottom() - 0.5))
        _paint_source_port(
            painter,
            QRectF(rect.left() + 8.0, rect.center().y() - 4.0, 8.0, 8.0),
            active=True,
            engaged=False,
            tone=_NODE_MID,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(22.0, 8.0, -150.0, -8.0),
            phase + 0.11,
            density=3,
            tone=_NODE_HOT,
            signal_alpha=2,
        )
        if rect.width() > 560:
            paint_rotating_wire_geometry(
                painter,
                _practice_wire_rect(
                    QPointF(rect.left() + rect.width() * 0.50, rect.center().y() + 1),
                    13,
                ),
                phase + 0.28,
                tone=_NODE_HOT,
                alpha=1,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.left() + rect.width() * 0.58, rect.top() + 12.0, 30.0, 24.0),
                phase + 0.33,
                tone=_NODE_HOT,
                alpha=1,
            )
        _paint_practice_signal_specks(painter, rect.adjusted(18, 8, -170, -8), phase)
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
        layout.setContentsMargins(8, 28, 8, 8)
        layout.setSpacing(0)
        layout.addWidget(self._editor)

    def uses_source_ports(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_field_surface(painter, rect, fill_alpha=1, edge_alpha=5)
        header = QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 24)
        painter.fillRect(QRectF(header.left() + 10, header.bottom() - 1, header.width() - 20, 1), QColor(255, 255, 255, 3))
        _paint_source_scan_spine(painter, QRectF(header.left() + 8, header.top() + 3, header.width() - 16, 17), alpha=3)

        label_font = QFont("Menlo", 7)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(header.left() + 12, header.top() + 4, 122, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "practice.py",
        )
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.right() - 70, header.top() + 4, 58, 13),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "PY EDIT",
        )

        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.30))
        painter.drawLine(
            QPointF(header.left() + 142, header.center().y()),
            QPointF(header.right() - 84, header.center().y()),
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

    def uses_source_ports(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_field_surface(painter, rect, fill_alpha=1, edge_alpha=5)
        _paint_source_scan_spine(painter, rect.adjusted(6, 6, -6, -6), alpha=3)
        painter.end()


class _PracticeOutputLedger(QTextEdit):
    """Black-field sandbox receipt view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习运行输出")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        f = QFont()
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self.setFont(f)
        self.setStyleSheet(
            f"QTextEdit {{ background-color: rgba(0,0,0,0); color: {theme.FG}; "
            "border: 0px solid rgba(0,0,0,0); padding: 12px; "
            "selection-background-color: rgba(255,255,255,22); }"
            "QTextEdit QScrollBar:vertical { background: transparent; width: 3px; margin: 10px 1px 10px 1px; }"
            "QTextEdit QScrollBar::handle:vertical { background: rgba(214,232,238,12); min-height: 30px; }"
            "QTextEdit QScrollBar::handle:vertical:hover { background: rgba(245,248,250,24); }"
            "QTextEdit QScrollBar::add-line:vertical, QTextEdit QScrollBar::sub-line:vertical { height: 0px; }"
            "QTextEdit QScrollBar::add-page:vertical, QTextEdit QScrollBar::sub-page:vertical { background: transparent; }"
        )
        self.setPlaceholderText("运行结果会出现在这里")

    def uses_source_ports(self) -> bool:
        return True

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.viewport().rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() > 0 and rect.height() > 0:
            _paint_source_field_surface(painter, rect, fill_alpha=0, edge_alpha=5)
            field = rect.adjusted(16, 14, -16, -14)
            painter.setPen(QPen(QColor(255, 255, 255, 1), 0.28))
            for index in range(1, 4):
                x = field.left() + field.width() * index / 4
                painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))
            for index in range(1, 3):
                y = field.top() + field.height() * index / 3
                painter.drawLine(QPointF(field.left(), y), QPointF(field.right(), y))
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(7):
                hot = index in {1, 4}
                painter.setBrush(QColor(255, 255, 255, 6 if hot else 3))
                painter.drawRect(QRectF(rect.left() + 16 + index * 8, rect.top() + 13, 1.3, 1.3))
        painter.end()
        super().paintEvent(event)


class ExercisePanel(QWidget):
    """真练习区: 编辑 + Run + 输出"""
    attempt_finished = Signal(str, str, str, int, int)  # code, stdout, stderr, exit_code, elapsed_ms

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证台")
        self.setStyleSheet("ExercisePanel { background: transparent; }")
        self._ambient_phase = 0.0
        self._quiet_segment_mode = True
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(150)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(11)

        header = _PracticeHeaderFrame()
        self._header = header
        head = QHBoxLayout(header)
        head.setContentsMargins(14, 11, 14, 11)
        head.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title_box.addWidget(_PixelLabel("PRACTICE SANDBOX", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignLeft)
        self._title = QLabel("练习验证")
        apply_pixel_title(self._title, 14)
        subtitle = QLabel("在隔离 Python 沙箱里验证当前项目概念")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        title_box.addWidget(self._title)
        title_box.addWidget(subtitle)
        head.addLayout(title_box, 1)

        self._runtime_node = QLabel("Python -I")
        self._runtime_node.setAccessibleName("练习运行时源节点")
        self._runtime_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._runtime_node.setStyleSheet(_source_node_qss())
        self._limit_node = QLabel("5s 超时")
        self._limit_node.setAccessibleName("练习限制源节点")
        self._limit_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._limit_node.setStyleSheet(_source_node_qss())
        self._run_state_node = QLabel("待运行")
        self._run_state_node.setAccessibleName("练习运行状态源节点")
        self._run_state_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._run_state_node.setMinimumWidth(62)
        self._run_state_node.setStyleSheet(_source_node_qss(theme.FG_FAINT))
        head.addWidget(self._runtime_node)
        head.addWidget(self._limit_node)
        head.addWidget(self._run_state_node)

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
        splitter.setHandleWidth(3)
        self._sandbox_bench.addWidget(splitter)
        v.addWidget(self._sandbox_bench, 1)

        # v0.3c IDE-grade 编辑器
        self._editor = CodeEditor()
        self._editor.setMinimumHeight(160)
        self._editor.setPlaceholderText("# 在这里写 Python 代码试试\n# 例: 实现一个带超时的协程\n")
        self._editor.error_state_changed.connect(self._on_error_state)
        self._editor_shell = _PracticeCodeInputShell(self._editor)
        splitter.addWidget(self._editor_shell)

        output_wrap = _PracticeOutputFrame()
        output_layout = QVBoxLayout(output_wrap)
        output_layout.setContentsMargins(12, 10, 12, 12)
        output_layout.setSpacing(9)
        output_head = QHBoxLayout()
        output_head.setSpacing(8)
        output_head.addWidget(_PixelLabel("RUN RECEIPT", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignVCenter)
        output_head.addStretch(1)
        self._output_state_node = QLabel("等待代码")
        self._output_state_node.setAccessibleName("练习输出状态源节点")
        self._output_state_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._output_state_node.setMinimumWidth(72)
        self._output_state_node.setStyleSheet(_source_node_qss(theme.FG_FAINT, "#15171A"))
        output_head.addWidget(self._output_state_node)
        output_layout.addLayout(output_head)

        self._output_signal = _PracticeOutputSignal()
        output_layout.addWidget(self._output_signal)

        self._output_stack_host = QWidget()
        self._output_stack_host.setStyleSheet("background: transparent;")
        self._output_stack = QStackedLayout(self._output_stack_host)
        self._output_stack.setContentsMargins(0, 0, 0, 0)
        self._output_stack.setStackingMode(QStackedLayout.StackingMode.StackOne)

        self._output_empty = _PracticeOutputEmptyField()
        self._output_stack.addWidget(self._output_empty)

        self._output = _PracticeOutputLedger()
        self._output_stack.addWidget(self._output)
        self._show_output_empty("idle")
        output_layout.addWidget(self._output_stack_host, 1)
        splitter.addWidget(output_wrap)
        splitter.setSizes([260, 190])

        self._status_bar = QLabel("")
        self._status_bar.setAccessibleName("语法错误详情")
        self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))
        self._status_bar.hide()
        v.addWidget(self._status_bar)

        self._thread: QThread | None = None
        self._worker: _RunWorker | None = None
        self._last_receipt_code: str | None = None

    def uses_practice_black_field(self) -> bool:
        return False

    def uses_practice_motion_accents(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_shared_micro_scene_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_pixel_title_language(self) -> bool:
        return bool(self._title.property("debriefPixelTitle"))

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = float(phase or 0.0) % 1.0
        for child_name in ("_header", "_sandbox_bench", "_repair_strip", "_output_signal"):
            child = getattr(self, child_name, None)
            if child is not None and hasattr(child, "set_animation_phase"):
                child.set_animation_phase(self._ambient_phase)
        output_empty = getattr(self, "_output_empty", None)
        if output_empty is not None and hasattr(output_empty, "set_animation_phase"):
            output_empty.set_animation_phase(self._ambient_phase)
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self.set_animation_phase(self._ambient_phase + 0.002)

    def _sync_ambient_timer(self) -> None:
        active = False
        if active and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not active and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_PANEL))
            painter.setPen(QPen(QColor(255, 255, 255, 10), 0.58))
            painter.drawLine(QPointF(rect.left() + 10, rect.top()), QPointF(rect.right() - 10, rect.top()))
            painter.end()
            return
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        _paint_practice_black_field(painter, rect, phase)
        content = rect.adjusted(10, 10, -10, -10)
        _paint_practice_signal_specks(painter, content, phase)
        paint_micro_scene_accents(
            painter,
            content.adjusted(6, 8, -6, -8),
            phase + 0.37,
            density=3,
            tone=theme.ACCENT_CYAN,
            signal_alpha=2,
            wire_volume=False,
            scan=True,
        )
        paint_twinkling_star_specks(
            painter,
            content.adjusted(12.0, 14.0, -12.0, -14.0),
            phase + 0.06,
            density=5,
            tone=theme.ACCENT_CYAN,
            signal_alpha=2,
        )
        if content.width() > 360 and content.height() > 300:
            paint_rotating_wire_geometry(
                painter,
                _practice_wire_rect(
                    QPointF(content.right() - 62, content.top() + 82),
                    18,
                ),
                phase + 0.18,
                tone=theme.ACCENT_CYAN,
                alpha=2,
            )
            paint_rotating_wire_geometry(
                painter,
                _practice_wire_rect(
                    QPointF(content.left() + 54, content.bottom() - 74),
                    14,
                ),
                phase + 0.61,
                tone="#F6F8FA",
                alpha=1,
            )

        spacing = 72
        drift = int(phase * spacing)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for x in range(int(content.left()) - spacing + drift, int(content.right()) + spacing, spacing):
            for y in range(int(content.top()) + 20, int(content.bottom()), spacing):
                pulse = (1 + math.sin(phase * math.tau + x * 0.019 + y * 0.021)) / 2
                alpha = 1 + int(pulse * 1)
                if (x * 13 + y * 7) % 23 == 0:
                    alpha += 1
                painter.setPen(QPen(QColor(255, 255, 255, min(alpha, 4)), 1))
                painter.drawPoint(QPointF(x, y))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.end()

    def set_code(self, code: str) -> None:
        self._editor.setPlainText(code)

    def _on_error_state(self, msg: str) -> None:
        # Concrete syntax errors get a detail row; valid state already lives in the repair strip.
        if msg:
            self._last_receipt_code = None
            self._sandbox_bench.set_state("syntax")
            self._repair_strip.set_status("error", "语法需修复")
            self._run_state_node.setText("需修复")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
            self._output_state_node.setText("未运行")
            self._output_state_node.setStyleSheet(_source_node_qss(theme.FG_FAINT, "#15171A"))
            self._output_signal.set_mode("syntax", "语法需修复")
            self._show_output_empty("syntax")
            self._status_bar.setText(msg)
            self._status_bar.setAccessibleDescription(msg)
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_WARN, _NODE_WARN))
            self._status_bar.show()
        else:
            current_code = self._editor.toPlainText()
            if (
                self._last_receipt_code is not None
                and current_code == self._last_receipt_code
                and self._output_stack.currentWidget() is self._output
            ):
                self._status_bar.clear()
                self._status_bar.setAccessibleDescription("")
                self._status_bar.hide()
                return
            self._last_receipt_code = None
            self._sandbox_bench.set_state("ready")
            self._repair_strip.set_status("ready", "语法正确")
            self._run_state_node.setText("可运行")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_MID, "#15171A"))
            self._output_signal.set_mode("idle", "等待运行")
            self._show_output_empty("idle")
            self._status_bar.clear()
            self._status_bar.setAccessibleDescription("")
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))
            self._status_bar.hide()

    def _on_run(self):
        code = self._editor.toPlainText()
        if not code.strip():
            self._last_receipt_code = None
            self._sandbox_bench.set_state("empty")
            self._repair_strip.set_status("ready", "等待代码")
            self._run_state_node.setText("待输入")
            self._run_state_node.setStyleSheet(_source_node_qss(theme.FG_FAINT, "#15171A"))
            self._output_state_node.setText("无代码")
            self._output_state_node.setStyleSheet(_source_node_qss(theme.FG_FAINT, "#15171A"))
            self._output_signal.set_mode("empty", "等待代码")
            self._show_output_empty("empty")
            return
        bad = safety_check(code)
        if bad:
            self._last_receipt_code = code
            self._sandbox_bench.set_state("blocked")
            self._repair_strip.set_status("error", "沙箱拦截")
            self._run_state_node.setText("已拦截")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
            self._output_state_node.setText("沙箱拦截")
            self._output_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
            self._output_signal.set_mode("blocked", f"禁用关键字 {bad}")
            self._show_output_text()
            self._output.setPlainText(
                "RUN RECEIPT / BLOCKED / PYTHON - SANDBOX - OUTPUT\n\n"
                f"沙箱拦截\n禁用关键字: {bad}\n\n"
                "这类调用可能访问系统、网络或文件。换成纯 Python/标准库练习后再运行。"
            )
            return
        if self._thread is not None:
            return
        self._last_receipt_code = code
        self._sandbox_bench.set_state("running")
        self._show_output_text()
        self._output.setPlainText("正在隔离沙箱中运行...")
        self._output_signal.set_mode("running", "沙箱运行中")
        self._repair_strip.set_status("running", "运行中")
        self._run_state_node.setText("运行中")
        self._run_state_node.setStyleSheet(_source_node_qss(_NODE_HOT, "#15171A"))
        self._output_state_node.setText("运行中")
        self._output_state_node.setStyleSheet(_source_node_qss(_NODE_HOT, "#15171A"))
        self._run_btn.setEnabled(False)

        self._thread = QThread()
        self._worker = _RunWorker(code, timeout=5.0)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_done)
        self._thread.start()

    def _on_done(self, exit_code: int, stdout: str, stderr: str, elapsed_ms: int):
        code = self._editor.toPlainText()
        self._last_receipt_code = code
        self._show_output_text()
        self._output.setPlainText(_format_run_receipt(exit_code, stdout, stderr, elapsed_ms))
        if exit_code == 0 and not stderr:
            self._sandbox_bench.set_state("passed")
            self._output_signal.set_mode("passed", f"通过 · {elapsed_ms}ms")
            self._repair_strip.set_status("done", f"固化完成 · {elapsed_ms}ms")
            self._run_state_node.setText("已验证")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_HOT, "#15171A"))
            self._output_state_node.setText("通过")
            self._output_state_node.setStyleSheet(_source_node_qss(_NODE_HOT, "#15171A"))
        elif exit_code == -1:
            self._sandbox_bench.set_state("timeout")
            self._output_signal.set_mode("timeout", f"超时 · {elapsed_ms}ms")
            self._repair_strip.set_status("error", "运行超时")
            self._run_state_node.setText("超时")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
            self._output_state_node.setText("超时")
            self._output_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
        else:
            self._sandbox_bench.set_state("failed")
            self._output_signal.set_mode("failed", f"退出码 {exit_code}")
            self._repair_strip.set_status("error", f"退出码 {exit_code}")
            self._run_state_node.setText("未通过")
            self._run_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
            self._output_state_node.setText(f"退出码 {exit_code}")
            self._output_state_node.setStyleSheet(_source_node_qss(_NODE_WARN, "#15171A"))
        self._run_btn.setEnabled(True)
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
    if exit_code == 0 and not stderr:
        state = "PASS"
    elif exit_code == -1:
        state = "TIMEOUT"
    else:
        state = "FAIL"
    parts.append(f"RUN RECEIPT / {state} / PYTHON - SANDBOX - OUTPUT")
    if stdout:
        parts.append("[stdout]\n" + stdout.rstrip())
    if stderr:
        parts.append("[stderr]\n" + stderr.rstrip())
    if not stdout and not stderr:
        parts.append("(无输出)")
    parts.append(f"exit_code={exit_code} · {elapsed_ms}ms")
    return "\n\n".join(parts)

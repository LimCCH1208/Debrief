"""练习区 (v0.2 实装) — 语言感知编辑器 + 隔离子进程 + 输出区。

跨平台沙箱限制:
- 超时 5s，输出和代码各不超过 64 KB
- 只开放适合入门练习的标准库
- 无网络访问，文件访问仅限私有临时目录和 Python 运行时
- macOS 使用 Seatbelt，Linux 使用 Bubblewrap，Windows 安装版使用 AppContainer
"""
from __future__ import annotations

import math
from threading import Event

from PySide6.QtCore import (
    QPointF,
    QRectF,
    QObject,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
    Slot,
)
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
from .visual_helpers import (
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)
from ..engine.exercise_sandbox import (
    ExerciseRuntimeSupport,
    exercise_runtime_support,
    run_exercise_code,
    validate_exercise_code,
)
from ..engine.project_language import profile_for_language


def safety_check(code: str, language: str = "Python") -> str | None:
    """返回违规字符串, 或 None 表示通过"""
    return validate_exercise_code(code, language)


# v0.3c: _PyHighlighter / _SyntaxErrorMarker 全部下沉到 code_editor.CodeEditor.
# 这里只留 ExercisePanel 自己的逻辑.


class _RunWorker(QObject):
    finished = Signal(int, int, str, str, int, str)

    def __init__(
        self,
        code: str,
        generation: int,
        *,
        language: str = "Python",
        timeout: float = 5.0,
    ):
        super().__init__()
        self._code = code
        self._generation = generation
        self._language = language
        self._timeout = timeout
        self._stop_requested = Event()

    def request_stop(self) -> None:
        self._stop_requested.set()

    def run(self):
        try:
            result = run_exercise_code(
                self._code,
                timeout=self._timeout,
                stop_event=self._stop_requested,
                language=self._language,
            )
            self.finished.emit(
                self._generation,
                result.exit_code,
                result.stdout,
                result.stderr,
                result.elapsed_ms,
                self._code,
            )
        except Exception as exc:
            self.finished.emit(
                self._generation,
                -2,
                "",
                f"练习运行环境异常: {exc}",
                0,
                self._code,
            )

_DRAFT_SAVE_DELAY_MS = 450
_DRAFT_RETRY_MAX_MS = 30_000


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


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


def _paint_open_practice_band(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    edge_alpha: int = 10,
) -> None:
    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 1))
    wash.setColorAt(0.55, QColor(174, 231, 255, 5 if active else 2))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect)

    edge = QLinearGradient(rect.topLeft(), rect.topRight())
    edge.setColorAt(0.0, QColor(255, 255, 255, 0))
    edge.setColorAt(0.12, QColor(255, 255, 255, edge_alpha + (4 if active else 0)))
    edge.setColorAt(0.78, QColor(174, 231, 255, max(3, edge_alpha // 2)))
    edge.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(edge), 0.58))
    painter.drawLine(rect.topLeft(), rect.topRight())
    painter.drawLine(rect.bottomLeft(), rect.bottomRight())


def _paint_open_practice_command(
    painter: QPainter,
    rect: QRectF,
    *,
    engaged: bool,
    pressed: bool,
    enabled: bool,
) -> None:
    if engaged or pressed:
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 2))
        wash.setColorAt(1.0, QColor(174, 231, 255, 9 if pressed else 5))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)

    divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    divider.setColorAt(0.0, QColor(255, 255, 255, 0))
    divider.setColorAt(0.30, QColor(255, 255, 255, 28 if engaged else 15 if enabled else 6))
    divider.setColorAt(0.70, QColor(174, 231, 255, 20 if engaged else 8 if enabled else 3))
    divider.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(divider), 0.62))
    painter.drawLine(QPointF(rect.left(), rect.top() + 6), QPointF(rect.left(), rect.bottom() - 6))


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


def _status_bar_qss(color: str, border: str) -> str:
    _ = border
    return (
        f"color: {color}; background: transparent; padding: 5px 8px 5px 8px; "
        "border: none; border-top: 1px solid rgba(255,255,255,10); "
        "border-bottom: 1px solid rgba(174,231,255,3); "
        f"font-size: 12px; font-weight: 650; font-family: {theme.FONT_MONO};"
    )


def _inline_state_qss(color: str = theme.FG_DIM) -> str:
    return (
        f"color: {color}; background: transparent; border: none; "
        f"padding: 3px 4px; font-size: 11px; font-weight: 700; font-family: {theme.FONT_MONO};"
    )


class _RunCommandButton(QPushButton):
    """Open sandbox execution command."""

    def __init__(self, text: str = "运行验证", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(122, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_open_command_surface(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_open_practice_command(
            painter, rect, engaged=engaged, pressed=pressed, enabled=enabled
        )

        glyph_center = QPointF(rect.left() + 17.5, rect.center().y())
        self._paint_run_glyph(painter, glyph_center, enabled)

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
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_realtime_validation_motion(self) -> bool:
        return True

    def uses_runtime_event_clock(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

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
        _paint_open_practice_band(
            painter, rect, active=self._mode == "running", edge_alpha=8
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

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
            size = 5.0 if active else 3.0
            _paint_signal_pixel(
                painter,
                point,
                size,
                _alpha(node_tone, 210 if active else 118 if complete else 48),
            )

            font = QFont()
            font.setPointSize(9)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 24, rect.top() + 5, 48, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        font = QFont()
        font.setPointSize(9)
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


class _PracticeOutputEmptyField(QFrame):
    """Source-field empty state before a practice run produces output."""

    _COPY = {
        "idle": (
            "等待沙箱验证",
            "写一小段 Python，再运行验证。debrief 会把输出、退出码和耗时整理成可固化证据。",
        ),
        "empty": (
            "还没有可运行代码",
            "先补一段最小代码，再让沙箱验证这个概念是否真的跑通。",
        ),
        "syntax": (
            "先修复语法再运行",
            "当前代码还没有通过静态语法检查，修复后输出区会恢复为沙箱验证入口。",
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

        self._title = QLabel("等待沙箱验证")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        root.addWidget(self._title)

        self._body = QLabel("")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        root.addWidget(self._body)

        telemetry = QLabel("Python -I   5s · 无网络   stdout / stderr / exit")
        telemetry.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO};"
        )
        root.addWidget(telemetry)
        self.set_mode("idle")

    def uses_source_ports(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def uses_practice_consolidation_route_copy(self) -> bool:
        return False

    def set_mode(self, mode: str) -> None:
        mode = mode if mode in self._COPY else "idle"
        title, body = self._COPY[mode]
        self._title.setText(title)
        self._body.setText(body)
        self.setAccessibleDescription(f"{title}: {body}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.5))
        painter.drawLine(rect.topLeft(), rect.topRight())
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
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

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
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.5))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.setPen(QPen(_alpha(tone, 14 if self._state == "running" else 7), 0.5))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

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
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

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

        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.5))
        painter.drawLine(QPointF(rect.left() + 12, rect.bottom() - 0.5), QPointF(rect.right() - 12, rect.bottom() - 0.5))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_MID, 130))
        painter.drawRect(QRectF(rect.left() + 9.0, rect.center().y() - 1.5, 3.0, 3.0))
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

        label_font = QFont("Menlo", 9)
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
        f.setFamilies(list(theme.FONT_MONO_FAMILIES))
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
    attempt_started = Signal(str)  # code
    attempt_finished = Signal(str, str, str, int, int)  # code, stdout, stderr, exit_code, elapsed_ms
    draft_changed = Signal(str)  # exact editor contents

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
        self._pixel_eyebrow = _PixelLabel("PRACTICE SANDBOX", scale=1, color=theme.FG_FAINT)
        title_box.addWidget(self._pixel_eyebrow, 0, Qt.AlignmentFlag.AlignLeft)
        self._title = QLabel("练习验证")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        self._subtitle = QLabel()
        self._subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        self._subtitle.setWordWrap(True)
        title_box.addWidget(self._title)
        title_box.addWidget(self._subtitle)
        head.addLayout(title_box, 1)

        self._runtime_contract = _PixelLabel(
            "PYTHON / 5S / OFFLINE", scale=1, color=theme.FG_FAINT
        )
        self._runtime_contract.setAccessibleName("练习运行协议")
        self._run_state_node = QLabel("待运行")
        self._run_state_node.setAccessibleName("练习运行状态源节点")
        self._run_state_node.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._run_state_node.setMinimumWidth(54)
        self._run_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
        head.addWidget(self._runtime_contract)
        head.addWidget(self._run_state_node)

        self._run_btn = _RunCommandButton("运行验证")
        self._run_btn.setAccessibleName("运行练习代码")
        self._run_btn.clicked.connect(self._on_run)
        head.addWidget(self._run_btn)
        v.addWidget(header)

        self._sandbox_bench = _PracticeSandboxBench()
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(3)
        self._sandbox_bench.addWidget(splitter)
        v.addWidget(self._sandbox_bench, 1)

        # v0.3c IDE-grade 编辑器
        self._editor = CodeEditor()
        self._editor.setMinimumHeight(160)
        self._editor.error_state_changed.connect(self._on_error_state)
        self._draft_save_timer = QTimer(self)
        self._draft_save_timer.setSingleShot(True)
        self._draft_save_timer.setInterval(_DRAFT_SAVE_DELAY_MS)
        self._draft_save_timer.timeout.connect(self.flush_draft)
        self._loading_draft = False
        self._last_draft_emitted: str | None = ""
        self._draft_retry_attempts = 0
        self._editor.textChanged.connect(self._schedule_draft_save)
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
        self._output_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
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
        self._status_bar.setAccessibleName("练习运行提示")
        self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))
        self._status_bar.hide()
        v.addWidget(self._status_bar)

        self._thread: QThread | None = None
        self._worker: _RunWorker | None = None
        self._run_generation = 0
        self._last_receipt_code: str | None = None
        self._language_name = ""
        self._runtime_support = ExerciseRuntimeSupport(
            False,
            "Python",
            "Python",
            "正在检查本机安全运行环境",
        )
        self._pending_language: str | None = None
        self._apply_language("Python")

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
        return self._pixel_eyebrow.text() == "PRACTICE SANDBOX"

    def uses_quiet_practice_workspace(self) -> bool:
        return True

    def uses_calm_practice_console(self) -> bool:
        return True

    def uses_single_runtime_route(self) -> bool:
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
        self.flush_draft()
        self.request_stop()
        if not self.wait(1500):
            event.ignore()
            return
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = float(phase or 0.0) % 1.0
        for child_name in ("_header", "_sandbox_bench", "_output_signal"):
            child = getattr(self, child_name, None)
            if child is not None and hasattr(child, "set_animation_phase"):
                child.set_animation_phase(self._ambient_phase)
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
        value = str(code or "")
        self._draft_save_timer.stop()
        self._loading_draft = True
        try:
            self._editor.setPlainText(value)
        finally:
            self._loading_draft = False
        self._last_draft_emitted = value
        self._draft_retry_attempts = 0

    def current_code(self) -> str:
        return self._editor.toPlainText()

    def current_language(self) -> str:
        return self._language_name or "Python"

    def _schedule_draft_save(self) -> None:
        if self._loading_draft:
            return
        self._draft_retry_attempts = 0
        self._draft_save_timer.start(_DRAFT_SAVE_DELAY_MS)

    def flush_draft(self) -> None:
        self._draft_save_timer.stop()
        code = self.current_code()
        if code == self._last_draft_emitted:
            return
        self._last_draft_emitted = code
        self.draft_changed.emit(code)

    def mark_draft_saved(self, code: str) -> bool:
        recovered = self._draft_retry_attempts > 0
        self._last_draft_emitted = str(code or "")
        self._draft_retry_attempts = 0
        self._draft_save_timer.setInterval(_DRAFT_SAVE_DELAY_MS)
        return recovered

    def mark_draft_save_failed(self) -> None:
        self._last_draft_emitted = None
        self._draft_retry_attempts += 1
        retry_ms = min(
            _DRAFT_RETRY_MAX_MS,
            _DRAFT_SAVE_DELAY_MS
            * (2 ** min(self._draft_retry_attempts - 1, 7)),
        )
        self._draft_save_timer.start(retry_ms)

    def set_language(self, language: str) -> None:
        """Bind the practice surface to the selected evidence language."""
        normalized = profile_for_language(language).name
        if normalized == self._language_name and self._pending_language is None:
            if not self._runtime_support.available:
                self._show_runtime_unavailable()
            return
        if self._thread is not None:
            self._pending_language = normalized
            self.request_stop()
            return
        self._apply_language(normalized)

    def _apply_language(self, language: str) -> None:
        self._language_name = profile_for_language(language).name
        self._runtime_support = exercise_runtime_support(self._language_name)
        self._runtime_contract.set_text(
            f"{self._language_name.upper()} / 5S / OFFLINE"
        )
        self._runtime_contract.setAccessibleName("练习运行协议")
        self._run_btn.setAccessibleDescription(
            f"隔离 {self._language_name} 沙箱中运行当前练习代码"
        )
        self._editor.set_syntax_language(self._language_name)
        self._editor.setPlaceholderText(self._editor_placeholder())
        if self._runtime_support.available:
            self._subtitle.setText(
                f"在隔离 {self._language_name} 沙箱里验证当前项目概念"
            )
            self._run_btn.setEnabled(self._thread is None)
            self._run_state_node.setText("待运行")
            self._run_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
            self._status_bar.clear()
            self._status_bar.setAccessibleDescription("")
            self._status_bar.hide()
            return
        self._show_runtime_unavailable()

    def _editor_placeholder(self) -> str:
        if self._language_name == "Python":
            return "# 在这里写 Python 代码试试\n# 例: print(6 * 7)\n"
        if self._language_name == "JavaScript":
            return "// 在这里写 JavaScript 代码试试\n// 例: console.log(6 * 7)\n"
        if self._language_name == "TypeScript":
            return (
                "// 在这里写 TypeScript 代码试试\n"
                "// 例: const answer: number = 6 * 7\n"
            )
        return f"在这里阅读或整理 {self._language_name} 代码"

    def _show_runtime_unavailable(self) -> None:
        detail = (
            self._runtime_support.detail
            or f"{self._language_name} 本地运行验证暂不可用"
        )
        message = f"{self._language_name} 本地运行暂不可用：{detail}"
        self._subtitle.setText(message)
        self._run_btn.setEnabled(False)
        self._run_btn.setAccessibleDescription(message)
        self._sandbox_bench.set_state("blocked")
        self._run_state_node.setText("不可用")
        self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
        self._output_state_node.setText("本机未接入")
        self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
        self._output_signal.set_mode("blocked", "安全运行环境不可用")
        self._show_output_text()
        self._output.setPlainText(
            f"RUN RECEIPT / UNAVAILABLE / {self._language_name.upper()} - "
            f"SANDBOX - OUTPUT\n\n{message}\n\n"
            "课程中的理解题仍可继续；本页不会在缺少隔离边界时直接执行代码。"
        )
        self._status_bar.setText(message)
        self._status_bar.setAccessibleDescription(message)
        self._status_bar.setStyleSheet(_status_bar_qss(_NODE_WARN, _NODE_WARN))
        self._status_bar.show()

    def _on_error_state(self, msg: str) -> None:
        # Concrete syntax errors get a detail row; the shared runtime route carries the state.
        if msg:
            self._last_receipt_code = None
            self._sandbox_bench.set_state("syntax")
            self._run_state_node.setText("需修复")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_state_node.setText("未运行")
            self._output_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
            self._output_signal.set_mode("syntax", "语法需修复")
            self._show_output_empty("syntax")
            self._status_bar.setText(msg)
            self._status_bar.setAccessibleDescription(msg)
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_WARN, _NODE_WARN))
            self._status_bar.show()
        else:
            if not self._runtime_support.available:
                self._show_runtime_unavailable()
                return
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
            self._run_state_node.setText("可运行")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_MID))
            self._output_signal.set_mode("idle", "等待运行")
            self._show_output_empty("idle")
            self._status_bar.clear()
            self._status_bar.setAccessibleDescription("")
            self._status_bar.setStyleSheet(_status_bar_qss(_NODE_MID, _NODE_HOT))
            self._status_bar.hide()

    def _on_run(self):
        if not self._runtime_support.available:
            self._show_runtime_unavailable()
            return
        code = self._editor.toPlainText()
        if not code.strip():
            self._last_receipt_code = None
            self._sandbox_bench.set_state("empty")
            self._run_state_node.setText("待输入")
            self._run_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
            self._output_state_node.setText("无代码")
            self._output_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
            self._output_signal.set_mode("empty", "等待代码")
            self._show_output_empty("empty")
            return
        bad = safety_check(code, self._language_name)
        if bad:
            self._last_receipt_code = code
            self._sandbox_bench.set_state("blocked")
            self._run_state_node.setText("已拦截")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_state_node.setText("沙箱拦截")
            self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_signal.set_mode("blocked", f"受限能力 {bad}")
            self._show_output_text()
            self._output.setPlainText(
                f"RUN RECEIPT / BLOCKED / {self._language_name.upper()} "
                "- SANDBOX - OUTPUT\n\n"
                f"沙箱拦截\n受限能力: {bad}\n\n"
                "当前练习允许纯计算和标准库中的内存操作；"
                "文件、网络、进程和动态执行仍保持隔离。"
            )
            return
        if self._thread is not None:
            return
        self._last_receipt_code = code
        self._sandbox_bench.set_state("running")
        self._show_output_text()
        self._output.setPlainText("正在隔离沙箱中运行...")
        self._output_signal.set_mode("running", "沙箱运行中")
        self._run_state_node.setText("运行中")
        self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_HOT))
        self._output_state_node.setText("运行中")
        self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_HOT))
        self._run_btn.setEnabled(False)

        self._run_generation += 1
        run_generation = self._run_generation
        self._thread = QThread()
        self._worker = _RunWorker(
            code,
            run_generation,
            language=self._language_name,
            timeout=5.0,
        )
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_done_for_generation)
        self._worker.finished.connect(self._thread.quit, Qt.ConnectionType.DirectConnection)
        self.attempt_started.emit(code)
        self._thread.start()

    @Slot(int, int, str, str, int, str)
    def _on_done_for_generation(
        self,
        generation: int,
        exit_code: int,
        stdout: str,
        stderr: str,
        elapsed_ms: int,
        run_code: str | None = None,
    ) -> None:
        if generation != self._run_generation:
            self._release_run_thread()
            self._run_btn.setEnabled(self._runtime_support.available)
            return
        self._on_done(
            exit_code,
            stdout,
            stderr,
            elapsed_ms,
            run_code=run_code,
        )

    def _on_done(
        self,
        exit_code: int,
        stdout: str,
        stderr: str,
        elapsed_ms: int,
        *,
        run_code: str | None = None,
    ):
        current_code = self._editor.toPlainText()
        code = current_code if run_code is None else run_code
        stale_receipt = run_code is not None and current_code != run_code
        self._last_receipt_code = code
        self._show_output_text()
        receipt = _format_run_receipt(
            exit_code,
            stdout,
            stderr,
            elapsed_ms,
            language=self._language_name,
        )
        if stale_receipt:
            receipt = (
                "代码已在运行期间修改；以下回执对应修改前的代码。"
                "请重新运行当前版本。\n\n"
                + receipt
            )
        self._output.setPlainText(receipt)
        if exit_code == 0 and not stderr:
            self._sandbox_bench.set_state("passed")
            self._output_signal.set_mode("passed", f"通过 · {elapsed_ms}ms")
            self._run_state_node.setText("已验证")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_HOT))
            self._output_state_node.setText("通过")
            self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_HOT))
        elif exit_code == -1:
            self._sandbox_bench.set_state("timeout")
            self._output_signal.set_mode("timeout", f"超时 · {elapsed_ms}ms")
            self._run_state_node.setText("超时")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_state_node.setText("超时")
            self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
        elif exit_code in (125, 126):
            self._sandbox_bench.set_state("blocked")
            self._output_signal.set_mode("blocked", "安全运行环境不可用")
            self._run_state_node.setText("已停止")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_state_node.setText("安全拦截")
            self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
        else:
            self._sandbox_bench.set_state("failed")
            self._output_signal.set_mode("failed", f"退出码 {exit_code}")
            self._run_state_node.setText("未通过")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
            self._output_state_node.setText(f"退出码 {exit_code}")
            self._output_state_node.setStyleSheet(_inline_state_qss(_NODE_WARN))
        if stale_receipt:
            self._sandbox_bench.set_state("ready")
            self._output_signal.set_mode("idle", "代码已修改 · 请重新运行")
            self._run_state_node.setText("需重跑")
            self._run_state_node.setStyleSheet(_inline_state_qss(_NODE_MID))
            self._output_state_node.setText("旧回执")
            self._output_state_node.setStyleSheet(_inline_state_qss(theme.FG_DIM))
        self._run_btn.setEnabled(self._runtime_support.available)
        self.attempt_finished.emit(code, stdout, stderr, exit_code, elapsed_ms)
        self._release_run_thread()

    def _release_run_thread(self) -> None:
        try:
            thread = self._thread
            if thread is not None:
                thread.quit()
                thread.wait(2000)
                thread.deleteLater()
        except Exception:
            pass
        self._thread = None
        self._worker = None
        if self._pending_language is not None:
            pending_language = self._pending_language
            self._pending_language = None
            self._apply_language(pending_language)

    def isRunning(self) -> bool:  # noqa: N802 - shutdown task protocol
        return bool(self._thread is not None and self._thread.isRunning())

    def request_stop(self) -> None:
        if self._worker is not None:
            self._worker.request_stop()
        if self._thread is not None:
            self._thread.requestInterruption()
            self._thread.quit()

    def reset_project_context(self) -> None:
        """Retire old-project output without letting its callback repaint this panel."""
        self._run_generation += 1
        self.request_stop()
        self.set_code("")
        self._last_receipt_code = None
        self._sandbox_bench.set_state("empty")
        self._run_state_node.setText("待输入")
        self._run_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
        self._output_state_node.setText("无代码")
        self._output_state_node.setStyleSheet(_inline_state_qss(theme.FG_FAINT))
        self._output_signal.set_mode("empty", "等待代码")
        self._show_output_empty("empty")
        self._status_bar.clear()
        self._status_bar.hide()
        self._run_btn.setEnabled(
            self._thread is None and self._runtime_support.available
        )

    def wait(self, wait_ms: int) -> bool:
        return self._thread is None or self._thread.wait(wait_ms)

    def _show_output_empty(self, mode: str) -> None:
        self._output.clear()
        self._output_signal.show()
        self._output_empty.set_mode(mode)
        self._output_stack.setCurrentWidget(self._output_empty)

    def _show_output_text(self) -> None:
        self._output_signal.show()
        self._output_stack.setCurrentWidget(self._output)


def _format_run_receipt(
    exit_code: int,
    stdout: str,
    stderr: str,
    elapsed_ms: int,
    *,
    language: str = "Python",
) -> str:
    parts: list[str] = []
    if exit_code == 0 and not stderr:
        state = "PASS"
    elif exit_code == -1:
        state = "TIMEOUT"
    elif exit_code in (125, 126):
        state = "BLOCKED"
    else:
        state = "FAIL"
    parts.append(
        f"RUN RECEIPT / {state} / {language.upper()} - SANDBOX - OUTPUT"
    )
    if stdout:
        parts.append("[stdout]\n" + stdout.rstrip())
    if stderr:
        parts.append("[stderr]\n" + stderr.rstrip())
    if not stdout and not stderr:
        parts.append("(无输出)")
    parts.append(f"exit_code={exit_code} · {elapsed_ms}ms")
    return "\n\n".join(parts)

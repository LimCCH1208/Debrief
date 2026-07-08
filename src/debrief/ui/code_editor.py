"""IDE-grade 可编辑代码编辑器 (PySide6).

参考 VSCode / PyCharm 的"标准反馈集":
- 行号边栏 + 当前行号高亮
- 当前行整行淡色背景
- Pygments 语法高亮 (Python)
- 括号配对高亮 ( () [] {} )
- 自动缩进 (回车继承上行缩进, 冒号尾自动 +4)
- Smart Tab (4 空格; 多行选中后 Tab 缩进, Shift+Tab 反缩进)
- Ctrl+/ 行注释切换
- 红波浪线错误标记 (ast.parse) + 错误状态行回调

不依赖 QScintilla (PySide6 无官方绑定). 全 PySide6 原生 + Pygments.
"""
from __future__ import annotations

import ast
import math
from typing import Callable

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPen,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QTextEdit, QWidget

from .code_panel import PythonHighlighter
from . import theme
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


# 配色
_LINE_BG_CURRENT = QColor(255, 255, 255, 16)
_LINE_NUMBER_BG  = QColor(theme.BG_EDITOR_GUTTER)
_LINE_NUMBER_FG  = QColor(245, 246, 248, 104)
_LINE_NUMBER_HOT = QColor(246, 248, 250, 218)
_BRACE_BG        = QColor(246, 248, 250, 58)
_ERROR_UNDERLINE = QColor(theme.ACCENT_CORAL)


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_motion_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: int = 26,
) -> None:
    if rect.width() < 8 or rect.height() < 8:
        return
    painter.setPen(Qt.PenStyle.NoPen)
    for index in range(max(6, int(density))):
        x_ratio = ((index * 43 + 17) % 113) / 112
        y_ratio = ((index * 67 + 29) % 109) / 108
        wave = (math.sin(phase * math.tau * 1.08 + index * 0.83) + 1.0) / 2.0
        drift = math.sin(phase * math.tau + index * 0.41)
        x = rect.left() + rect.width() * x_ratio + drift * 1.35
        y = rect.top() + rect.height() * y_ratio + math.cos(phase * math.tau + index * 0.37) * 0.75
        alpha = int(3 + wave * (13 if index % 6 == 0 else 8))
        tone = QColor(174, 231, 255, alpha) if index % 6 == 0 else QColor(255, 255, 255, alpha)
        size = 0.72 + (index % 3) * 0.22 + wave * 0.34
        painter.setBrush(tone)
        painter.drawRect(QRectF(x, y, size, size))


def _paint_wire_prism(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    alpha: int = 12,
) -> None:
    if rect.width() < 16 or rect.height() < 14:
        return
    center = rect.center()
    scale = min(rect.width(), rect.height()) * 0.58
    angle_y = phase * math.tau
    angle_x = phase * math.tau * 0.42 + 0.31
    cos_y, sin_y = math.cos(angle_y), math.sin(angle_y)
    cos_x, sin_x = math.cos(angle_x), math.sin(angle_x)

    points: list[tuple[QPointF, float]] = []
    for x, y, z in (
        (-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
        (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1),
    ):
        xz = x * cos_y + z * sin_y
        zz = -x * sin_y + z * cos_y
        yy = y * cos_x - zz * sin_x
        depth = max(1.8, 2.8 + (y * sin_x + zz * cos_x) * 0.3)
        points.append((
            QPointF(center.x() + xz * scale / depth, center.y() + yy * scale / depth),
            depth,
        ))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    for edge_index, (start, end) in enumerate((
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
        (0, 6), (1, 7),
    )):
        start_point, start_depth = points[start]
        end_point, end_depth = points[end]
        depth_mix = min(1.0, max(0.0, (start_depth + end_depth - 3.4) / 3.1))
        edge = QColor(214, 232, 238, int(alpha * (0.42 + depth_mix * 0.58)))
        painter.setPen(QPen(edge, 0.42 + (edge_index % 3) * 0.05))
        painter.drawLine(start_point, end_point)


def _paint_code_density_rail(
    painter: QPainter,
    rect: QRectF,
    lines: list[str],
    cursor_line: int,
    phase: float,
) -> None:
    if rect.width() < 16 or rect.height() < 64:
        return
    total = max(1, len(lines))
    non_empty = sum(1 for line in lines if line.strip())
    structure_rows = {
        index
        for index, line in enumerate(lines)
        if line.lstrip().startswith(("def ", "class ", "async def "))
    }
    rail = QRectF(rect.left() + 6.0, rect.top() + 20.0, 14.0, max(32.0, rect.height() - 42.0))
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(QPen(QColor(246, 248, 250, 18), 0.48))
    painter.drawLine(QPointF(rail.center().x(), rail.top()), QPointF(rail.center().x(), rail.bottom()))

    for index, line in enumerate(lines[:220]):
        y = rail.top() + rail.height() * (index + 0.5) / total
        if not line.strip():
            alpha = 8
            width = 1.4
        elif index in structure_rows:
            alpha = 56
            width = 8.0
        else:
            alpha = 22
            width = 4.4
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(246, 248, 250, alpha))
        painter.drawRect(QRectF(rail.center().x() - width / 2, y, width, 1.0))

    cursor_index = max(0, min(total - 1, cursor_line))
    focus_y = rail.top() + rail.height() * (cursor_index + 0.5) / total
    painter.setBrush(QColor(214, 232, 238, 96))
    painter.drawRect(QRectF(rail.left(), focus_y - 1.0, rail.width(), 2.0))

    density = non_empty / total
    readout_h = max(4.0, rail.height() * density)
    readout = QLinearGradient(QPointF(rail.left(), rail.bottom() - readout_h), QPointF(rail.left(), rail.bottom()))
    readout.setColorAt(0.0, QColor(214, 232, 238, 0))
    readout.setColorAt(0.64, QColor(214, 232, 238, 16))
    readout.setColorAt(1.0, QColor(246, 248, 250, 30))
    painter.setBrush(QBrush(readout))
    painter.drawRect(QRectF(rail.left() + 1.0, rail.bottom() - readout_h, rail.width() - 2.0, readout_h))

    packet_t = phase % 1.0
    packet_y = rail.top() + rail.height() * packet_t
    _paint_signal_pixel(painter, QPointF(rail.center().x(), packet_y), 1.6, QColor(246, 248, 250, 104))
    painter.restore()


def _paint_current_line_rangefinder(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
) -> None:
    if not caret.isValid() or not rect.contains(caret.center()):
        return
    line_y = caret.center().y()
    column_x = caret.left() + max(1.0, caret.width() / 2)
    field = QRectF(rect.left() + 10.0, line_y - 12.0, rect.width() - 28.0, 24.0)
    if field.width() < 80:
        return

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    row_top = QLinearGradient(field.topLeft(), field.topRight())
    row_top.setColorAt(0.0, QColor(255, 255, 255, 0))
    row_top.setColorAt(0.22, QColor(246, 248, 250, 10))
    row_top.setColorAt(0.52, QColor(214, 232, 238, 14))
    row_top.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(row_top), 0.42))
    painter.drawLine(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))

    row_bottom = QLinearGradient(field.bottomLeft(), field.bottomRight())
    row_bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    row_bottom.setColorAt(0.46, QColor(246, 248, 250, 12))
    row_bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(row_bottom), 0.36))
    painter.drawLine(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))

    column = QLinearGradient(QPointF(column_x, field.top() - 22.0), QPointF(column_x, field.bottom() + 22.0))
    column.setColorAt(0.0, QColor(255, 255, 255, 0))
    column.setColorAt(0.44, QColor(214, 232, 238, 28))
    column.setColorAt(0.56, QColor(246, 248, 250, 36))
    column.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(column), 0.46))
    painter.drawLine(QPointF(column_x, field.top() - 22.0), QPointF(column_x, field.bottom() + 22.0))

    tick_alpha = 26
    painter.setPen(QPen(QColor(246, 248, 250, tick_alpha), 0.36))
    for ratio in (0.18, 0.34, 0.50, 0.66, 0.82):
        x = field.left() + field.width() * ratio
        painter.drawLine(QPointF(x, line_y - 3.0), QPointF(x, line_y + 3.0))

    scan_x = field.left() + field.width() * ((phase * 0.64 + 0.18) % 1.0)
    packet = QLinearGradient(QPointF(scan_x - 26.0, field.top()), QPointF(scan_x + 26.0, field.bottom()))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(0.52, QColor(214, 232, 238, 22))
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.42))
    painter.drawLine(QPointF(scan_x - 16.0, field.top() + 2.0), QPointF(scan_x + 16.0, field.bottom() - 2.0))

    painter.setPen(Qt.PenStyle.NoPen)
    _paint_signal_pixel(painter, QPointF(column_x, line_y), 2.0, QColor(246, 248, 250, 118))
    _paint_signal_pixel(painter, QPointF(scan_x, line_y), 1.35, QColor(214, 232, 238, 72))
    painter.restore()


def _paint_lesson_relay_lane(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
) -> None:
    if rect.width() < 300 or rect.height() < 150 or not caret.isValid():
        return
    line_y = caret.center().y()
    lane_y = rect.bottom() - 18.0
    lane_left = rect.left() + rect.width() * 0.20
    lane_right = rect.right() - rect.width() * 0.12
    if lane_right - lane_left < 180:
        return

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    source_x = max(rect.left() + 10.0, min(rect.right() - 22.0, caret.left() + max(1.0, caret.width() / 2)))
    lead = QLinearGradient(QPointF(source_x, line_y), QPointF(lane_left, lane_y))
    lead.setColorAt(0.0, QColor(246, 248, 250, 42))
    lead.setColorAt(0.54, QColor(214, 232, 238, 12))
    lead.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lead), 0.42))
    painter.drawLine(QPointF(source_x, line_y), QPointF(lane_left, lane_y))

    lane = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.22, QColor(246, 248, 250, 20))
    lane.setColorAt(0.56, QColor(214, 232, 238, 18))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.58))
    painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))

    labels = ("概念", "证据", "练习")
    font = QFont()
    font.setPointSize(7)
    painter.setFont(font)
    for index, label in enumerate(labels):
        t = (index + 1) / (len(labels) + 1)
        x = lane_left + (lane_right - lane_left) * t
        pulse = (1 + math.sin(phase * math.tau + index * 0.74)) / 2
        node_alpha = int(50 + pulse * 58)
        painter.setPen(QPen(QColor(246, 248, 250, 28), 0.38))
        painter.drawLine(QPointF(x, lane_y - 5.0), QPointF(x, lane_y + 5.0))
        _paint_signal_pixel(painter, QPointF(x, lane_y), 2.0, QColor(246, 248, 250, node_alpha))
        painter.setPen(QColor(245, 248, 250, 72))
        painter.drawText(
            QRectF(x - 20.0, lane_y + 4.0, 40.0, 12.0),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )

    packet_x = lane_left + (lane_right - lane_left) * ((phase * 0.78 + 0.13) % 1.0)
    packet = QLinearGradient(QPointF(packet_x - 34.0, lane_y), QPointF(packet_x + 12.0, lane_y))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(0.68, QColor(214, 232, 238, 48))
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.62))
    painter.drawLine(QPointF(max(lane_left, packet_x - 34.0), lane_y), QPointF(min(lane_right, packet_x + 12.0), lane_y))
    _paint_signal_pixel(painter, QPointF(packet_x, lane_y), 1.55, QColor(214, 232, 238, 104))
    painter.restore()


def _code_editor_viewport_qss() -> str:
    return (
        f"QPlainTextEdit {{ background: {theme.EDITOR_BG_QSS}; color: {theme.FG}; "
        "border: none; selection-background-color: rgba(255,255,255,42); "
        "padding: 0; }"
        "QPlainTextEdit QScrollBar:horizontal { background: transparent; height: 7px; margin: 0; }"
        "QPlainTextEdit QScrollBar::handle:horizontal { "
        "background: rgba(214,232,238,32); min-width: 30px; }"
        "QPlainTextEdit QScrollBar::handle:horizontal:hover { background: rgba(245,248,250,56); }"
        "QPlainTextEdit QScrollBar::handle:horizontal:pressed { background: rgba(245,248,250,82); }"
        "QPlainTextEdit QScrollBar::add-line:horizontal, "
        "QPlainTextEdit QScrollBar::sub-line:horizontal { width: 0; height: 0; }"
        "QPlainTextEdit QScrollBar:vertical { background: transparent; width: 7px; margin: 0; }"
        "QPlainTextEdit QScrollBar::handle:vertical { "
        "background: rgba(214,232,238,32); min-height: 30px; }"
        "QPlainTextEdit QScrollBar::handle:vertical:hover { background: rgba(245,248,250,56); }"
        "QPlainTextEdit QScrollBar::handle:vertical:pressed { background: rgba(245,248,250,82); }"
        "QPlainTextEdit QScrollBar::add-line:vertical, "
        "QPlainTextEdit QScrollBar::sub-line:vertical { width: 0; height: 0; }"
    )


# ---------- 行号区 ----------

class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self._editor.line_number_area_paint_event(event)


class _CodeDensityArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.code_density_area_width(), 0)

    def paintEvent(self, event):
        self._editor.code_density_area_paint_event(event)


# ---------- 错误标记 (ast.parse 静态) ----------

class _SyntaxErrorMarker:
    def __init__(self, editor: "CodeEditor"):
        self._editor = editor
        self._timer = QTimer(editor)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._check)
        editor.textChanged.connect(lambda: self._timer.start(350))
        self._last_msg = ""

    @property
    def last_error(self) -> str:
        return self._last_msg

    def _check(self) -> None:
        code = self._editor.toPlainText()
        if not code.strip():
            self._last_msg = ""
            self._editor.set_error_underline(None)
            self._editor.error_state_changed.emit("")
            return
        try:
            ast.parse(code)
        except SyntaxError as e:
            lineno = e.lineno or 1
            offset = e.offset or 1
            end = e.end_offset
            msg = e.msg or "SyntaxError"
            self._last_msg = f"第 {lineno} 行: {msg}"
            self._editor.set_error_underline((lineno, offset, end, msg))
            self._editor.error_state_changed.emit(self._last_msg)
            return
        except Exception as e:
            self._last_msg = f"{e}"
            self._editor.error_state_changed.emit(self._last_msg)
            return
        self._last_msg = ""
        self._editor.set_error_underline(None)
        self._editor.error_state_changed.emit("")


# ---------- 主编辑器 ----------

_BRACE_OPEN = "([{"
_BRACE_CLOSE = ")]}"
_BRACE_PAIR = {"(": ")", "[": "]", "{": "}", ")": "(", "]": "[", "}": "{"}


class CodeEditor(QPlainTextEdit):
    """IDE-grade Python 代码编辑器."""
    error_state_changed = Signal(str)  # "" 表示无错; 否则错误描述

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTabChangesFocus(False)
        f = QFont()
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(10)
        self.setFont(f)
        # Tab 宽度 = 4 字符
        self.setTabStopDistance(QFontMetrics(self.font()).horizontalAdvance(" ") * 4)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setStyleSheet(_code_editor_viewport_qss())

        # 子组件
        self._line_number_area = _LineNumberArea(self)
        self._code_density_area = _CodeDensityArea(self)
        self._highlighter = PythonHighlighter(self.document())
        self._error_marker = _SyntaxErrorMarker(self)
        self._error_extra: list[QTextEdit.ExtraSelection] = []
        self._current_line_extra: list[QTextEdit.ExtraSelection] = []
        self._brace_extra: list[QTextEdit.ExtraSelection] = []
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(180)
        self._ambient_timer.timeout.connect(self._advance_ambient)

        # 信号
        self.blockCountChanged.connect(self._update_lna_width)
        self.updateRequest.connect(self._update_lna)
        self.cursorPositionChanged.connect(self._on_cursor_position)
        self._update_lna_width(0)
        self._on_cursor_position()

    def uses_source_ports(self) -> bool:
        return True

    def uses_source_scrollbar(self) -> bool:
        qss = self.styleSheet()
        return (
            "QScrollBar::handle:vertical:hover" in qss
            and "QScrollBar::handle:horizontal:pressed" in qss
            and "background: transparent" in qss
        )

    def uses_black_field_viewport(self) -> bool:
        return self.uses_cursor_codex_viewport()

    def uses_dark_viewport(self) -> bool:
        return self.uses_black_field_viewport()

    def uses_cursor_codex_viewport(self) -> bool:
        return theme.EDITOR_BG_QSS in self.styleSheet()

    def uses_code_reading_field(self) -> bool:
        return True

    def uses_micro_motion_field(self) -> bool:
        return True

    def uses_wire_prism_accent(self) -> bool:
        return True

    def uses_code_density_rail(self) -> bool:
        return True

    def uses_current_line_rangefinder(self) -> bool:
        return True

    def uses_lesson_relay_lane(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = phase % 1.0
        self.viewport().update()
        self._line_number_area.update()
        self._code_density_area.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_motion()
            return
        self.set_animation_phase(self._ambient_phase + 0.018)

    def _sync_ambient_motion(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not should_animate and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    # ---------- 行号区 ----------

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 14 + QFontMetrics(self.font()).horizontalAdvance("9") * digits

    def code_density_area_width(self) -> int:
        return 34

    def _update_lna_width(self, _new_count: int) -> None:
        self.setViewportMargins(
            self.line_number_area_width(),
            0,
            self.code_density_area_width(),
            0,
        )

    def _update_lna(self, rect, dy):
        if dy:
            self._line_number_area.scroll(0, dy)
            self._code_density_area.update()
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
            self._code_density_area.update()
        if rect.contains(self.viewport().rect()):
            self._update_lna_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            cr.left(), cr.top(), self.line_number_area_width(), cr.height()
        )
        self._code_density_area.setGeometry(
            cr.right() - self.code_density_area_width() + 1,
            cr.top(),
            self.code_density_area_width(),
            cr.height(),
        )

    def line_number_area_paint_event(self, event):
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), _LINE_NUMBER_BG)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
        painter.drawLine(
            self._line_number_area.width() - 1,
            event.rect().top(),
            self._line_number_area.width() - 1,
            event.rect().bottom(),
        )
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        offset_y = self.contentOffset().y()
        top = int(self.blockBoundingGeometry(block).translated(0, offset_y).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        fm = QFontMetrics(self.font())
        cur_line = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                if block_number == cur_line:
                    painter.fillRect(
                        0,
                        top,
                        self._line_number_area.width(),
                        fm.height(),
                        _LINE_BG_CURRENT,
                    )
                    painter.fillRect(
                        QRect(
                            self._line_number_area.width() - 4,
                            top + 4,
                            2,
                            max(1, fm.height() - 8),
                        ),
                        QColor(246, 248, 250, 126),
                    )
                number = str(block_number + 1)
                painter.setPen(_LINE_NUMBER_HOT if block_number == cur_line else _LINE_NUMBER_FG)
                painter.drawText(
                    0, top, self._line_number_area.width() - 8, fm.height(),
                    Qt.AlignmentFlag.AlignRight, number,
                )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def code_density_area_paint_event(self, event):
        painter = QPainter(self._code_density_area)
        painter.fillRect(event.rect(), QColor(theme.BG_EDITOR_GUTTER))
        rect = QRectF(self._code_density_area.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        spine = QLinearGradient(QPointF(rect.left() + 1.0, rect.top()), QPointF(rect.left() + 1.0, rect.bottom()))
        spine.setColorAt(0.0, QColor(255, 255, 255, 0))
        spine.setColorAt(0.36, QColor(255, 255, 255, 13))
        spine.setColorAt(0.72, QColor(174, 231, 255, 8))
        spine.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(spine), 0.58))
        painter.drawLine(QPointF(rect.left() + 1.0, rect.top()), QPointF(rect.left() + 1.0, rect.bottom()))
        _paint_code_density_rail(
            painter,
            rect,
            self.toPlainText().splitlines() or [""],
            self.textCursor().blockNumber(),
            self._ambient_phase,
        )
        painter.end()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.viewport().rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0 or rect.height() <= 0:
            painter.end()
            return

        field = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.06, rect.top()),
            QPointF(rect.right() - rect.width() * 0.08, rect.bottom()),
        )
        field.setColorAt(0.0, QColor(255, 255, 255, 0))
        field.setColorAt(0.34, QColor(229, 236, 241, 5))
        field.setColorAt(0.58, QColor(160, 184, 198, 2))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        _paint_motion_specks(painter, rect.adjusted(14, 10, -14, -10), self._ambient_phase, density=32)
        paint_twinkling_star_specks(
            painter,
            QRectF(
                rect.left() + rect.width() * 0.52,
                rect.top() + 18.0,
                rect.width() * 0.40,
                min(rect.height() * 0.52, 220.0),
            ),
            self._ambient_phase + 0.11,
            density=18,
            tone="#D6E8EE",
            signal_alpha=10,
        )
        if rect.width() >= 360 and rect.height() >= 120:
            _paint_wire_prism(
                painter,
                QRectF(rect.right() - 76.0, rect.top() + 18.0, 48.0, 38.0),
                self._ambient_phase + 0.22,
                alpha=11,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 106.0, rect.top() + 68.0, 34.0, 28.0),
                self._ambient_phase + 0.37,
                tone="#D6E8EE",
                alpha=8,
            )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index in range(6):
            y = rect.top() + 18.0 + index * 34.0
            if y >= rect.bottom() - 12:
                break
            line = QLinearGradient(QPointF(rect.left() + 12, y), QPointF(rect.right() - 12, y))
            line.setColorAt(0.0, QColor(255, 255, 255, 0))
            line.setColorAt(0.34, QColor(255, 255, 255, 3))
            line.setColorAt(0.74, QColor(174, 231, 255, 2))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.42))
            painter.drawLine(QPointF(rect.left() + 12, y), QPointF(rect.right() - 12, y))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(rect.top()) + 11, int(rect.bottom()) - 9, 19):
            for x in range(int(rect.left()) + 11, int(rect.right()) - 9, 31):
                checksum = (x * 13 + y * 17) % 83
                if checksum in {0, 11}:
                    painter.setBrush(QColor(255, 255, 255, 4))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        caret = QRectF(self.cursorRect(self.textCursor()))
        if caret.isValid() and rect.contains(caret.center()):
            _paint_current_line_rangefinder(painter, rect, caret, self._ambient_phase)
            line_center_y = caret.center().y()
            source_x = rect.left() + 7.0
            target_x = rect.right() - 16.0
            signal = QLinearGradient(
                QPointF(source_x, line_center_y),
                QPointF(target_x, line_center_y),
            )
            signal.setColorAt(0.0, QColor(255, 255, 255, 45))
            signal.setColorAt(0.12, QColor(255, 255, 255, 13))
            signal.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(signal), 0.7))
            painter.drawLine(
                QPointF(source_x, line_center_y),
                QPointF(target_x, line_center_y),
            )
            sweep_x = source_x + max(1.0, target_x - source_x) * self._ambient_phase
            pulse = QLinearGradient(
                QPointF(max(source_x, sweep_x - 42.0), line_center_y),
                QPointF(sweep_x + 8.0, line_center_y),
            )
            pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
            pulse.setColorAt(0.76, QColor(214, 232, 238, 42))
            pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(pulse), 0.62))
            painter.drawLine(QPointF(max(source_x, sweep_x - 42.0), line_center_y), QPointF(sweep_x + 8.0, line_center_y))
            _paint_signal_pixel(painter, QPointF(sweep_x, line_center_y), 1.55, QColor(214, 232, 238, 92))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 124))
            painter.drawRect(QRectF(source_x - 1.1, line_center_y - 7.0, 2.2, 14.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(246, 248, 250, 56), 0.58))
            painter.drawRect(QRectF(source_x - 5.4, line_center_y - 5.0, 10.8, 10.0))
            _paint_signal_pixel(
                painter,
                QPointF(source_x, line_center_y),
                2.6,
                QColor(246, 248, 250, 154),
            )
            _paint_signal_pixel(
                painter,
                QPointF(source_x + 6.8, line_center_y),
                1.35,
                QColor(174, 231, 255, 72),
            )
            _paint_lesson_relay_lane(painter, rect, caret, self._ambient_phase)
        painter.end()

    # ---------- ExtraSelection 三套 (合并应用) ----------

    def _apply_all_selections(self) -> None:
        self.setExtraSelections(
            self._current_line_extra + self._brace_extra + self._error_extra
        )

    def _on_cursor_position(self) -> None:
        # 1) 当前行整行淡色背景
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(_LINE_BG_CURRENT)
        sel.format.setProperty(QTextCharFormat.Property.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        self._current_line_extra = [sel]
        # 2) 括号配对
        self._compute_brace_match()
        # 行号区刷新
        self._line_number_area.update()
        self._code_density_area.update()
        self._apply_all_selections()

    def _compute_brace_match(self) -> None:
        self._brace_extra = []
        cursor = self.textCursor()
        if cursor.hasSelection():
            return
        text = self.toPlainText()
        if not text:
            return
        pos = cursor.position()
        # 检查光标右边/左边相邻字符是否括号
        for probe_pos in (pos, pos - 1):
            if 0 <= probe_pos < len(text):
                ch = text[probe_pos]
                if ch in _BRACE_OPEN or ch in _BRACE_CLOSE:
                    match_pos = self._find_match(text, probe_pos, ch)
                    if match_pos is not None:
                        self._brace_extra = [
                            self._make_bg_sel(probe_pos),
                            self._make_bg_sel(match_pos),
                        ]
                    return

    def _make_bg_sel(self, pos: int) -> QTextEdit.ExtraSelection:
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(_BRACE_BG)
        cur = QTextCursor(self.document())
        cur.setPosition(pos)
        cur.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
        sel.cursor = cur
        return sel

    def _find_match(self, text: str, pos: int, ch: str) -> int | None:
        """简单括号配对 (不识别字符串/注释)."""
        if ch in _BRACE_OPEN:
            target = _BRACE_PAIR[ch]
            depth = 0
            for i in range(pos, len(text)):
                if text[i] == ch:
                    depth += 1
                elif text[i] == target:
                    depth -= 1
                    if depth == 0:
                        return i
        else:
            target = _BRACE_PAIR[ch]
            depth = 0
            for i in range(pos, -1, -1):
                if text[i] == ch:
                    depth += 1
                elif text[i] == target:
                    depth -= 1
                    if depth == 0:
                        return i
        return None

    def set_error_underline(self, info: tuple | None) -> None:
        """info = (lineno, offset, end_offset, msg) 或 None 清空."""
        if info is None:
            self._error_extra = []
        else:
            lineno, offset, end_offset, msg = info
            doc = self.document()
            block = doc.findBlockByNumber(max(0, lineno - 1))
            if not block.isValid():
                self._error_extra = []
            else:
                line_text = block.text()
                start = max(0, min((offset or 1) - 1, len(line_text)))
                if end_offset and end_offset > offset:
                    end = min(end_offset - 1, len(line_text))
                else:
                    end = len(line_text)
                if end <= start:
                    end = min(start + 1, max(start + 1, len(line_text)))
                cur = QTextCursor(self.document())
                cur.setPosition(block.position() + start)
                cur.setPosition(block.position() + end, QTextCursor.MoveMode.KeepAnchor)
                fmt = QTextCharFormat()
                fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
                fmt.setUnderlineColor(_ERROR_UNDERLINE)
                fmt.setToolTip(f"SyntaxError: {msg}")
                sel = QTextEdit.ExtraSelection()
                sel.cursor = cur
                sel.format = fmt
                self._error_extra = [sel]
        self._apply_all_selections()

    # ---------- 智能键盘 ----------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        # Ctrl + / 切换行注释
        if mods & Qt.KeyboardModifier.ControlModifier and event.text() == "/":
            self._toggle_line_comment()
            return

        # Tab / Shift+Tab — 多行选中时缩进/反缩进
        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ShiftModifier):
            if self._handle_tab(indent=True):
                return
            # 单光标: 4 空格
            self.insertPlainText("    ")
            return
        if key == Qt.Key.Key_Backtab or (key == Qt.Key.Key_Tab and mods & Qt.KeyboardModifier.ShiftModifier):
            self._handle_tab(indent=False)
            return

        # Enter — 自动缩进
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & Qt.KeyboardModifier.ShiftModifier):
            self._auto_indent_newline()
            return

        # 输入开括号 → 自动补闭括号 (VSCode 风)
        if event.text() in _BRACE_OPEN:
            self._insert_brace_pair(event.text())
            return
        # 引号自动配对
        if event.text() in ("'", '"'):
            self._insert_quote_pair(event.text())
            return

        super().keyPressEvent(event)

    def _auto_indent_newline(self) -> None:
        cur = self.textCursor()
        block = cur.block()
        line = block.text()
        # 当前行缩进
        indent = ""
        for ch in line:
            if ch in (" ", "\t"):
                indent += ch
            else:
                break
        # 行尾冒号 → 额外 +4
        stripped = line.rstrip()
        extra = "    " if stripped.endswith(":") else ""
        cur.insertText("\n" + indent + extra)

    def _handle_tab(self, indent: bool) -> bool:
        cur = self.textCursor()
        if not cur.hasSelection():
            if not indent:
                # 反缩进单行: 删行首 4 个空格 (或到第一个非空格)
                block = cur.block()
                text = block.text()
                trim = 0
                for i, ch in enumerate(text[:4]):
                    if ch == " ":
                        trim += 1
                    else:
                        break
                if trim:
                    new_cur = QTextCursor(block)
                    new_cur.setPosition(block.position())
                    new_cur.setPosition(block.position() + trim, QTextCursor.MoveMode.KeepAnchor)
                    new_cur.removeSelectedText()
                return True
            return False
        # 多行选中
        start, end = cur.selectionStart(), cur.selectionEnd()
        cur.setPosition(start)
        start_block = cur.block()
        cur.setPosition(end)
        end_block = cur.block()
        doc = self.document()
        cur.beginEditBlock()
        block = start_block
        while True:
            cur2 = QTextCursor(block)
            cur2.setPosition(block.position())
            if indent:
                cur2.insertText("    ")
            else:
                t = block.text()
                trim = 0
                for ch in t[:4]:
                    if ch == " ":
                        trim += 1
                    else:
                        break
                if trim:
                    cur2.setPosition(block.position())
                    cur2.setPosition(block.position() + trim, QTextCursor.MoveMode.KeepAnchor)
                    cur2.removeSelectedText()
            if block == end_block:
                break
            block = block.next()
            if not block.isValid():
                break
        cur.endEditBlock()
        return True

    def _toggle_line_comment(self) -> None:
        cur = self.textCursor()
        if cur.hasSelection():
            start, end = cur.selectionStart(), cur.selectionEnd()
            cur.setPosition(start)
            start_block = cur.block()
            cur.setPosition(end)
            end_block = cur.block()
        else:
            start_block = end_block = cur.block()
        # 决定加注释 or 删注释: 若所有行都已注释 → 删
        all_commented = True
        block = start_block
        while True:
            t = block.text().lstrip()
            if t and not t.startswith("#"):
                all_commented = False
            if block == end_block:
                break
            block = block.next()
            if not block.isValid():
                break
        cur.beginEditBlock()
        block = start_block
        while True:
            t = block.text()
            if all_commented:
                # 删 "# " 或 "#"
                stripped_idx = len(t) - len(t.lstrip())
                if t[stripped_idx:stripped_idx + 2] == "# ":
                    rm_len = 2
                elif t[stripped_idx:stripped_idx + 1] == "#":
                    rm_len = 1
                else:
                    rm_len = 0
                if rm_len:
                    c = QTextCursor(block)
                    c.setPosition(block.position() + stripped_idx)
                    c.setPosition(block.position() + stripped_idx + rm_len, QTextCursor.MoveMode.KeepAnchor)
                    c.removeSelectedText()
            else:
                # 加 "# "
                c = QTextCursor(block)
                stripped_idx = len(t) - len(t.lstrip())
                c.setPosition(block.position() + stripped_idx)
                c.insertText("# ")
            if block == end_block:
                break
            block = block.next()
            if not block.isValid():
                break
        cur.endEditBlock()

    def _insert_brace_pair(self, opener: str) -> None:
        closer = _BRACE_PAIR[opener]
        cur = self.textCursor()
        if cur.hasSelection():
            # 包裹选区
            txt = cur.selectedText()
            cur.insertText(f"{opener}{txt}{closer}")
            return
        cur.insertText(opener + closer)
        cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
        self.setTextCursor(cur)

    def _insert_quote_pair(self, q: str) -> None:
        cur = self.textCursor()
        # 如果光标右边已是同样引号, 直接跳过 (不重复)
        text = self.toPlainText()
        if cur.position() < len(text) and text[cur.position()] == q:
            cur.movePosition(QTextCursor.MoveOperation.NextCharacter)
            self.setTextCursor(cur)
            return
        if cur.hasSelection():
            sel = cur.selectedText()
            cur.insertText(f"{q}{sel}{q}")
            return
        cur.insertText(q + q)
        cur.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
        self.setTextCursor(cur)

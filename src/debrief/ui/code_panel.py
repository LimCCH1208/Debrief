"""代码阅读器：文件树 + Pygments 高亮的只读代码区。"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen,
    QStandardItem, QStandardItemModel, QSyntaxHighlighter, QTextBlockFormat,
    QTextCharFormat, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSizePolicy, QSplitter, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QTreeView, QVBoxLayout,
    QWidget,
)

from pygments import lex
from pygments.lexers import get_lexer_for_filename
from pygments.lexers.special import TextLexer
from pygments.token import Token
from pygments.util import ClassNotFound

from ..engine import concept_extractor
from ..engine.project_scanner import (
    first_code_file,
    is_safe_project_file,
    list_programming_files,
)
from . import theme
from .agent_discovery_view import _PixelLabel
from .visual_helpers import (
    paint_black_field_lumen,
    paint_code_depth_field,
    paint_cursor_codex_reading_surface,
    paint_code_reading_beam,
    paint_focus_coordinate_slice,
    paint_rotating_wire_geometry,
    paint_source_caret_emitter,
    paint_twinkling_star_specks,
)


# ---------- Pygments-driven syntax highlighter ----------

_TOKEN_COLORS: dict = {
    Token.Keyword:                "#8FAFC0",
    Token.Keyword.Namespace:      "#8FAFC0",
    Token.Keyword.Constant:       "#AAA4BC",
    Token.Name.Function:          "#D7DEE3",
    Token.Name.Class:             "#AAA4BC",
    Token.Name.Builtin:           "#8FAFC0",
    Token.Name.Decorator:         "#89B4A5",
    Token.String:                 "#89B4A5",
    Token.String.Doc:             "#747D87",
    Token.Number:                 "#AAA4BC",
    Token.Comment:                "#68717B",
    Token.Operator:               "#9CA7AE",
    Token.Punctuation:            "#818C94",
}


def _resolve_color(tok) -> str | None:
    cur = tok
    while cur is not None:
        if cur in _TOKEN_COLORS:
            return _TOKEN_COLORS[cur]
        cur = cur.parent
    return None


class _MiddleElideLabel(QLabel):
    """Keep both ends of a file path visible without widening the header."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full_text = ""
        self.setMinimumWidth(0)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text
        self.setAccessibleName(text)
        self.setToolTip(text)
        self._refresh_text()

    def full_text(self) -> str:
        return self._full_text

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._refresh_text()

    def _refresh_text(self) -> None:
        width = max(32, self.contentsRect().width())
        self.setText(
            QFontMetrics(self.font()).elidedText(
                self._full_text,
                Qt.TextElideMode.ElideMiddle,
                width,
            )
        )


def _paint_indent_guides(editor: QPlainTextEdit, painter: QPainter, clip: QRectF) -> None:
    """Paint low-contrast guides only where source lines actually indent."""
    if clip.width() < 180 or editor.blockCount() < 2:
        return
    space_width = max(1.0, float(QFontMetrics(editor.font()).horizontalAdvance(" ")))
    indent_step = space_width * 4.0
    text_left = float(editor.contentOffset().x()) + float(editor.document().documentMargin())
    active_block = editor.textCursor().blockNumber()
    block = editor.firstVisibleBlock()
    block_number = block.blockNumber()
    top = editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top()

    painter.save()
    painter.setClipRect(clip)
    while block.isValid() and top <= clip.bottom():
        height = editor.blockBoundingRect(block).height()
        bottom = top + height
        if block.isVisible() and bottom >= clip.top():
            indent = 0
            for char in block.text():
                if char == " ":
                    indent += 1
                elif char == "\t":
                    indent += 4 - (indent % 4)
                else:
                    break
            levels = indent // 4
            for level in range(1, levels + 1):
                x = text_left + indent_step * level
                tone = QColor(theme.ACCENT if block_number == active_block and level == levels else theme.FG_FAINT)
                tone.setAlpha(25 if block_number == active_block and level == levels else 10)
                painter.setPen(QPen(tone, 0.55))
                painter.drawLine(QPointF(x, top + 1.5), QPointF(x, bottom - 1.5))
        block = block.next()
        block_number += 1
        top = bottom
    painter.restore()


def _code_metrics(text: str, filename: str = "evidence.py") -> dict[str, int]:
    lines = text.splitlines()
    non_empty = sum(1 for line in lines if line.strip())
    concepts = concept_extractor.extract_from_source(text, filename)
    classes = sum(1 for item in concepts if item["kind"] in {"class_def", "interface_def"})
    symbols = sum(
        1 for item in concepts
        if item["kind"] in {"class_def", "interface_def", "struct_def", "enum_def", "function_def", "async_def"}
    )
    return {"lines": len(lines), "non_empty": non_empty, "symbols": symbols, "classes": classes}


def _paint_source_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 7,
    edge_alpha: int = 15,
    phase: float = 0.0,
    surface_alpha: int | None = None,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_ELEVATED if active else theme.BG_SURFACE)
    base.setAlpha(max(0, min(255, surface_alpha if surface_alpha is not None else (188 if active else 164))))
    painter.setBrush(base)
    painter.drawRect(rect)

    field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field_wash.setColorAt(0.0, QColor(255, 255, 255, min(7, fill_alpha + (2 if active else 0))))
    field_wash.setColorAt(0.50, QColor(255, 255, 255, max(1, fill_alpha // 3)))
    field_wash.setColorAt(1.0, QColor(0, 0, 0, 10 if active else 7))
    painter.setBrush(QBrush(field_wash))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
    paint_black_field_lumen(
        painter,
        rect.adjusted(1.5, 1.5, -1.5, -1.5),
        phase,
        tone="#D6E8EE",
        intensity=0.24 if active else 0.16,
        upper_bias=0.26 if active else 0.31,
    )

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, max(1, int(edge_alpha * 0.58) + (2 if active else 0))), 0.42))
    painter.drawRect(rect)
    _paint_source_brackets(
        painter,
        rect.adjusted(1.0, 1.0, -1.0, -1.0),
        alpha=6 + (6 if active else 0),
        corner=10.0,
    )
    _paint_source_scan_spine(painter, rect, signal_alpha=edge_alpha + (8 if active else 0))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 12,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.6),
        QPointF(rect.right() - 12, rect.bottom() - 1.6),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.22, QColor(255, 255, 255, max(1, signal_alpha // 6)))
    bottom.setColorAt(0.74, QColor(174, 231, 255, max(1, signal_alpha // 8)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.34))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.6),
        QPointF(rect.right() - 12, rect.bottom() - 1.6),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 14),
        QPointF(rect.left() + 2.0, rect.bottom() - 14),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.38, QColor(238, 242, 244, max(2, int(signal_alpha * 0.46))))
    spine.setColorAt(0.72, QColor(174, 231, 255, max(1, signal_alpha // 5)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(QRectF(rect.left() + 2.0, rect.top() + 14, 0.48, rect.height() - 28))


def _paint_source_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 24,
    corner: float = 12.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(245, 248, 250, max(1, int(alpha * 0.52))), 0.44))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool = False,
    engaged: bool = False,
) -> None:
    if active or engaged:
        field_wash = QLinearGradient(port.topLeft(), port.bottomRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 7 if active else 4))
        field_wash.setColorAt(0.48, QColor(174, 231, 255, 3 if active else 1))
        field_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(4.2, max(2.4, port.width() * 0.24))
    frame_alpha = 64 if engaged else 44 if active else 24
    cross_alpha = 22 if engaged else 14 if active else 7
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, frame_alpha), 0.48))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(QColor(255, 255, 255, cross_alpha), 0.36))
    painter.drawLine(QPointF(port.left() + corner, port.center().y()), QPointF(port.right() - corner, port.center().y()))
    painter.drawLine(QPointF(port.center().x(), port.top() + corner), QPointF(port.center().x(), port.bottom() - corner))


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor | str) -> None:
    tone = QColor(color)
    fill = QColor(tone)
    fill.setAlpha(max(6, min(148, tone.alpha() + 18)))
    half = size / 2
    rect = QRectF(center.x() - half, center.y() - half, size, size)
    painter.setPen(QPen(tone, 0.42))
    painter.setBrush(fill)
    painter.drawRect(rect)


def _paint_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    count: int = 18,
    tone: QColor | str = theme.FG,
) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    tone_color = QColor(tone)
    width = max(1, int(rect.width()))
    height = max(1, int(rect.height()))
    for index in range(max(0, count)):
        x = rect.left() + ((index * 43 + 17) % width) + math.sin(phase * 2.1 + index * 0.71) * 0.9
        y = rect.top() + ((index * 67 + 31) % height) + math.cos(phase * 1.8 + index * 0.53) * 0.7
        pulse = (1 + math.sin(phase * math.tau + index * 1.13)) / 2
        alpha = 1 + int(pulse * 5)
        if index % 11 == 0:
            alpha += 2
        tone_color.setAlpha(min(13, alpha))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone_color)
        painter.drawRect(QRectF(x, y, 1.0, 1.0))
        if pulse > 0.90 and index % 8 == 0:
            tick = QColor(tone)
            tick.setAlpha(5)
            painter.setPen(QPen(tick, 0.28))
            painter.drawLine(QPointF(x - 1.4, y), QPointF(x + 1.4, y))
            painter.drawLine(QPointF(x, y - 1.4), QPointF(x, y + 1.4))
    painter.restore()


def _paint_lesson_relay_lane(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
) -> None:
    if rect.width() < 300 or rect.height() < 150 or not caret.isValid():
        return
    lane_y = rect.bottom() - 18.0
    lane_left = rect.left() + rect.width() * 0.20
    lane_right = rect.right() - rect.width() * 0.12
    if lane_right - lane_left < 180:
        return

    source_x = max(rect.left() + 10.0, min(rect.right() - 20.0, caret.left() + max(1.0, caret.width() / 2)))
    source_y = caret.center().y()
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    bridge = QLinearGradient(QPointF(source_x, source_y), QPointF(lane_left, lane_y))
    bridge.setColorAt(0.0, QColor(246, 248, 250, 18))
    bridge.setColorAt(0.54, QColor(214, 232, 238, 6))
    bridge.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bridge), 0.42))
    painter.drawLine(QPointF(source_x, source_y), QPointF(lane_left, lane_y))

    lane = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.22, QColor(246, 248, 250, 9))
    lane.setColorAt(0.56, QColor(214, 232, 238, 7))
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
        painter.setPen(QPen(QColor(246, 248, 250, 12), 0.32))
        painter.drawLine(QPointF(x, lane_y - 5.0), QPointF(x, lane_y + 5.0))
        _paint_signal_pixel(painter, QPointF(x, lane_y), 1.5, QColor(246, 248, 250, int(24 + pulse * 26)))
        painter.setPen(QColor(245, 248, 250, 42))
        painter.drawText(
            QRectF(x - 20.0, lane_y + 4.0, 40.0, 12.0),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )

    packet_x = lane_left + (lane_right - lane_left) * ((phase * 0.78 + 0.13) % 1.0)
    packet = QLinearGradient(QPointF(packet_x - 34.0, lane_y), QPointF(packet_x + 12.0, lane_y))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(0.68, QColor(214, 232, 238, 22))
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.44))
    painter.drawLine(QPointF(max(lane_left, packet_x - 34.0), lane_y), QPointF(min(lane_right, packet_x + 12.0), lane_y))
    _paint_signal_pixel(painter, QPointF(packet_x, lane_y), 1.2, QColor(214, 232, 238, 52))
    painter.restore()


def _paint_line_progress_readout(
    painter: QPainter,
    header: QRectF,
    ratio: float,
    phase: float,
) -> None:
    if header.width() < 320:
        return
    value = max(0.0, min(1.0, float(ratio)))
    track = QRectF(
        header.left() + 122.0,
        header.bottom() - 7.0,
        max(48.0, header.width() - 278.0),
        3.0,
    )
    if track.width() <= 8:
        return

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    base = QLinearGradient(track.topLeft(), track.topRight())
    base.setColorAt(0.0, QColor(255, 255, 255, 0))
    base.setColorAt(0.26, QColor(246, 248, 250, 5))
    base.setColorAt(0.68, QColor(214, 232, 238, 4))
    base.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(base), 0.38))
    painter.drawLine(track.left(), track.center().y(), track.right(), track.center().y())

    hot_x = track.left() + track.width() * value
    active = QLinearGradient(QPointF(track.left(), track.center().y()), QPointF(hot_x, track.center().y()))
    active.setColorAt(0.0, QColor(255, 255, 255, 0))
    active.setColorAt(0.36, QColor(246, 248, 250, 18))
    active.setColorAt(0.74, QColor(214, 232, 238, 14))
    active.setColorAt(1.0, QColor(246, 248, 250, 28))
    painter.setPen(QPen(QBrush(active), 0.48))
    painter.drawLine(QPointF(track.left(), track.center().y()), QPointF(hot_x, track.center().y()))

    for index in range(5):
        x = track.left() + track.width() * index / 4
        pulse = (1 + math.sin(phase * math.tau + index * 0.63)) / 2
        painter.setPen(QPen(QColor(246, 248, 250, int(8 + pulse * 10)), 0.30))
        painter.drawLine(QPointF(x, track.center().y() - 3.0), QPointF(x, track.center().y() + 3.0))

    sweep_x = track.left() + track.width() * ((phase * 0.42 + value) % 1.0)
    sweep = QLinearGradient(QPointF(sweep_x - 22.0, track.center().y()), QPointF(sweep_x + 10.0, track.center().y()))
    sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
    sweep.setColorAt(0.68, QColor(214, 232, 238, 16))
    sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(sweep), 0.40))
    painter.drawLine(
        QPointF(max(track.left(), sweep_x - 22.0), track.center().y()),
        QPointF(min(track.right(), sweep_x + 10.0), track.center().y()),
    )
    _paint_signal_pixel(painter, QPointF(hot_x, track.center().y()), 1.35, QColor(246, 248, 250, 58))
    painter.restore()


def _paint_learning_focus_aperture(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    ratio: float,
    phase: float,
) -> None:
    if rect.width() < 620 or rect.height() < 190 or not caret.isValid():
        return

    value = max(0.0, min(1.0, float(ratio)))
    line_y = max(rect.top() + 42.0, min(rect.bottom() - 42.0, caret.center().y()))
    right = rect.right() - 22.0
    left = max(rect.left() + rect.width() * 0.68, right - 188.0)
    if right - left < 128:
        return
    top = max(rect.top() + 30.0, min(line_y - 52.0, rect.bottom() - 112.0))
    aperture = QRectF(left, top, right - left, 96.0)

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pane = QLinearGradient(aperture.topLeft(), aperture.bottomRight())
    pane.setColorAt(0.0, QColor(255, 255, 255, 0))
    pane.setColorAt(0.34, QColor(246, 248, 250, 1))
    pane.setColorAt(0.68, QColor(214, 232, 238, 2))
    pane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(pane))
    painter.drawRect(aperture)

    frame = QLinearGradient(QPointF(aperture.left(), aperture.top()), QPointF(aperture.right(), aperture.bottom()))
    frame.setColorAt(0.0, QColor(255, 255, 255, 8))
    frame.setColorAt(0.52, QColor(214, 232, 238, 5))
    frame.setColorAt(1.0, QColor(255, 255, 255, 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(frame), 0.54))
    painter.drawRect(aperture)
    _paint_source_brackets(painter, aperture.adjusted(1.0, 1.0, -1.0, -1.0), alpha=7, corner=10.0)

    bridge_start = QPointF(max(rect.left() + 18.0, min(aperture.left() - 18.0, caret.right() + 4.0)), line_y)
    bridge_end = QPointF(aperture.left() + 13.0, line_y)
    bridge = QLinearGradient(bridge_start, bridge_end)
    bridge.setColorAt(0.0, QColor(255, 255, 255, 0))
    bridge.setColorAt(0.42, QColor(246, 248, 250, 4))
    bridge.setColorAt(1.0, QColor(214, 232, 238, 10))
    painter.setPen(QPen(QBrush(bridge), 0.54))
    painter.drawLine(bridge_start, bridge_end)

    rail_x = aperture.left() + 18.0
    rail_top = aperture.top() + 20.0
    rail_bottom = aperture.bottom() - 16.0
    rail = QLinearGradient(QPointF(rail_x, rail_top), QPointF(rail_x, rail_bottom))
    rail.setColorAt(0.0, QColor(255, 255, 255, 4))
    rail.setColorAt(0.54, QColor(214, 232, 238, 8))
    rail.setColorAt(1.0, QColor(255, 255, 255, 3))
    painter.setPen(QPen(QBrush(rail), 0.46))
    painter.drawLine(QPointF(rail_x, rail_top), QPointF(rail_x, rail_bottom))

    hot_y = rail_top + (rail_bottom - rail_top) * value
    hot = QLinearGradient(QPointF(rail_x, rail_top), QPointF(rail_x, hot_y))
    hot.setColorAt(0.0, QColor(255, 255, 255, 0))
    hot.setColorAt(0.62, QColor(246, 248, 250, 10))
    hot.setColorAt(1.0, QColor(214, 232, 238, 18))
    painter.setPen(QPen(QBrush(hot), 0.58))
    painter.drawLine(QPointF(rail_x, rail_top), QPointF(rail_x, hot_y))

    label_font = QFont("Menlo", 8)
    label_font.setBold(True)
    painter.setFont(label_font)
    painter.setPen(QColor(246, 248, 250, 54))
    painter.drawText(
        QRectF(aperture.left() + 42.0, aperture.top() + 10.0, aperture.width() - 54.0, 11.0),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "复盘坐标",
    )

    route_font = QFont("Menlo", 8)
    painter.setFont(route_font)
    stage_index = min(2, int(value * 3.0))
    for index, (label, anchor) in enumerate((("源", 0.13), ("复", 0.50), ("练", 0.87))):
        y = rail_top + (rail_bottom - rail_top) * anchor
        engaged = index == stage_index or abs(anchor - value) < 0.16
        tone = QColor(246, 248, 250, 56 if engaged else 28)
        fill = QColor(214, 232, 238, 40 if engaged else 12)
        painter.setPen(QPen(tone, 0.46))
        painter.setBrush(fill)
        size = 4.4 if engaged else 3.0
        painter.drawRect(QRectF(rail_x - size / 2, y - size / 2, size, size))
        tick = QLinearGradient(QPointF(rail_x + 8.0, y), QPointF(aperture.right() - 16.0, y))
        tick.setColorAt(0.0, QColor(214, 232, 238, 12 if engaged else 4))
        tick.setColorAt(0.66, QColor(255, 255, 255, 4 if engaged else 1))
        tick.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(tick), 0.44 if engaged else 0.34))
        painter.drawLine(QPointF(rail_x + 8.0, y), QPointF(aperture.right() - 16.0, y))
        painter.setPen(QColor(246, 248, 250, 76 if engaged else 36))
        painter.drawText(
            QRectF(rail_x + 12.0, y - 6.0, aperture.width() - 38.0, 12.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

    sweep_y = rail_top + (rail_bottom - rail_top) * ((phase * 0.62 + value) % 1.0)
    sweep = QLinearGradient(QPointF(aperture.left() + 14.0, sweep_y), QPointF(aperture.right() - 12.0, sweep_y))
    sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
    sweep.setColorAt(0.52, QColor(246, 248, 250, 14))
    sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(sweep), 0.42))
    painter.drawLine(QPointF(aperture.left() + 14.0, sweep_y), QPointF(aperture.right() - 12.0, sweep_y))
    _paint_signal_pixel(painter, QPointF(rail_x, hot_y), 1.6, QColor(246, 248, 250, 58))
    painter.restore()


def _wire_volume_rect(center: QPointF, extent: float, *, width: float = 1.86, height: float = 1.38) -> QRectF:
    return QRectF(
        center.x() - extent * width / 2,
        center.y() - extent * height / 2,
        extent * width,
        extent * height,
    )


def _metric_label_qss(color: str = theme.FG_DIM) -> str:
    return (
        f"color: {color}; background: transparent; "
        "border: none; border-top: 1px solid rgba(255,255,255,18); "
        "padding: 5px 2px 2px 2px; font-size: 11px; font-weight: 640;"
    )


class PygmentsHighlighter(QSyntaxHighlighter):
    def __init__(self, doc, filename: str = "evidence.py"):
        super().__init__(doc)
        self.set_filename(filename)

    def set_filename(self, filename: str) -> None:
        try:
            self._lexer = get_lexer_for_filename(filename or "evidence.txt", stripnl=False)
        except ClassNotFound:
            self._lexer = TextLexer(stripnl=False)
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        if not text:
            return
        index = 0
        for ttype, value in lex(text, self._lexer):
            length = len(value)
            color = _resolve_color(ttype)
            if color:
                fmt = QTextCharFormat()
                fmt.setForeground(QColor(color))
                self.setFormat(index, length, fmt)
            index += length


# Kept for the editable Python sandbox, which imports the historical name.
PythonHighlighter = PygmentsHighlighter


# ---------- 带行号的只读代码视图 ----------

class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeView"):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self._editor.line_number_area_paint_event(event)


def _code_viewport_qss() -> str:
    return (
        f"QPlainTextEdit {{ background: {theme.EDITOR_BG_QSS}; "
        f"color: {theme.FG}; border: none; "
        "selection-background-color: rgba(255,255,255,18); }"
        "QPlainTextEdit QScrollBar:horizontal { background: transparent; height: 4px; margin: 0; }"
        "QPlainTextEdit QScrollBar::handle:horizontal { "
        "background: rgba(214,232,238,12); min-width: 30px; }"
        "QPlainTextEdit QScrollBar::handle:horizontal:hover { background: rgba(245,248,250,24); }"
        "QPlainTextEdit QScrollBar::handle:horizontal:pressed { background: rgba(245,248,250,38); }"
        "QPlainTextEdit QScrollBar::add-line:horizontal, "
        "QPlainTextEdit QScrollBar::sub-line:horizontal { width: 0; height: 0; }"
        "QPlainTextEdit QScrollBar:vertical { background: transparent; width: 4px; margin: 0; }"
        "QPlainTextEdit QScrollBar::handle:vertical { "
        "background: rgba(214,232,238,12); min-height: 30px; }"
        "QPlainTextEdit QScrollBar::handle:vertical:hover { background: rgba(245,248,250,24); }"
        "QPlainTextEdit QScrollBar::handle:vertical:pressed { background: rgba(245,248,250,38); }"
        "QPlainTextEdit QScrollBar::add-line:vertical, "
        "QPlainTextEdit QScrollBar::sub-line:vertical { width: 0; height: 0; }"
    )


class CodeView(QPlainTextEdit):
    line_clicked = Signal(int)
    line_hovered = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("代码证据阅读器")
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setCursorWidth(2)
        self.setStyleSheet(_code_viewport_qss())
        f = QFont()
        f.setFamilies(list(theme.FONT_MONO_FAMILIES))
        f.setPointSize(12)
        self.setFont(f)
        self._line_number_area = _LineNumberArea(self)
        self._hovered_block_number: int | None = None
        self._motion_phase = 0.0
        self._quiet_segment_mode = True
        self.blockCountChanged.connect(self._update_lna_width)
        self.updateRequest.connect(self._update_lna)
        self._update_lna_width(0)
        self._highlighter: PygmentsHighlighter | None = None
        self.cursorPositionChanged.connect(self._on_cursor_changed)
        # 当前行使用极淡冷白面提示，避免教学代码区出现强色块。
        self.cursorPositionChanged.connect(self._refresh_line_highlights)
        self._refresh_line_highlights()

    def uses_source_scrollbar(self) -> bool:
        qss = self.styleSheet()
        return (
            "QScrollBar::handle:vertical:hover" in qss
            and "QScrollBar::handle:horizontal:pressed" in qss
            and "background: transparent" in qss
        )

    def uses_black_field_viewport(self) -> bool:
        return self.uses_cursor_codex_viewport()

    def uses_cursor_codex_viewport(self) -> bool:
        return theme.EDITOR_BG_QSS in self.styleSheet()

    def uses_cursor_codex_reading_surface(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_quiet_code_reading_viewport(self) -> bool:
        return "selection-background-color: rgba(255,255,255,18)" in self.styleSheet()

    def uses_quiet_learning_editor_surface(self) -> bool:
        return True

    def uses_indent_guides(self) -> bool:
        return True

    def uses_calibrated_code_depth(self) -> bool:
        return False

    def uses_focus_coordinate_slice(self) -> bool:
        return False

    def uses_code_reading_field(self) -> bool:
        return True

    def uses_code_focus_field(self) -> bool:
        return self.cursorWidth() == 2

    def uses_code_reading_beam(self) -> bool:
        return False

    def uses_learning_focus_aperture(self) -> bool:
        return False

    def uses_source_caret_emitter(self) -> bool:
        return False

    def uses_micro_motion_details(self) -> bool:
        return False

    def uses_lesson_relay_lane(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._motion_phase) < 0.001:
            return
        self._motion_phase = next_phase
        self.viewport().update()

    def _on_cursor_changed(self):
        cur = self.textCursor()
        line = cur.blockNumber() + 1
        self.line_clicked.emit(line)

    def _make_line_selection(self, line_0based: int, color: QColor):
        from PySide6.QtWidgets import QTextEdit
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(color)
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        block = self.document().findBlockByNumber(max(0, line_0based))
        sel.cursor = QTextCursor(block) if block.isValid() else self.textCursor()
        sel.cursor.clearSelection()
        return sel

    def _refresh_line_highlights(self) -> None:
        """Use subtle full-width read lines without pulling focus from code."""
        selections = []
        cur_line = self.textCursor().blockNumber()
        if self._hovered_block_number is not None and self._hovered_block_number != cur_line:
            selections.append(
                self._make_line_selection(self._hovered_block_number, QColor(140, 183, 210, 3))
            )
        selections.append(self._make_line_selection(cur_line, QColor(246, 248, 250, 6)))
        self.setExtraSelections(selections)
        # 行号区一并刷新，让冷白读线提示保持同步。
        self._line_number_area.update()

    def _focus_caret_rect(self) -> QRectF:
        focus_line = self._hovered_block_number
        if focus_line is None:
            return QRectF(self.cursorRect(self.textCursor()))
        block = self.document().findBlockByNumber(max(0, focus_line))
        if not block.isValid():
            return QRectF(self.cursorRect(self.textCursor()))
        block_rect = self.blockBoundingGeometry(block).translated(self.contentOffset())
        x = max(3.0, min(float(self.cursorRect(self.textCursor()).left()), self.viewport().width() * 0.42))
        return QRectF(x, block_rect.top(), 2.0, block_rect.height())

    def set_source(self, text: str, filename: str = "evidence.py") -> None:
        self.blockSignals(True)
        self._hovered_block_number = None
        self.setPlainText(text)
        if self._highlighter is None:
            self._highlighter = PygmentsHighlighter(self.document(), filename)
        else:
            self._highlighter.set_filename(filename)
        # Workflow F: 应用 line-height 1.5 (150% proportional) 给所有 block
        cursor = self.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        block_fmt = QTextBlockFormat()
        # PySide6 要求 (height: float, heightType: int), enum.value 取 int
        block_fmt.setLineHeight(150.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor.mergeBlockFormat(block_fmt)
        self.blockSignals(False)
        self._refresh_line_highlights()

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 12 + QFontMetrics(self.font()).horizontalAdvance("9") * digits

    def _update_lna_width(self, _new_block_count: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_lna(self, rect, dy):
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_lna_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(cr.left(), cr.top(), self.line_number_area_width(), cr.height())

    def line_number_area_paint_event(self, event):
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor(theme.BG_EDITOR_GUTTER))
        gutter_line = QLinearGradient(
            QPointF(self._line_number_area.width() - 1, event.rect().top()),
            QPointF(self._line_number_area.width() - 1, event.rect().bottom()),
        )
        gutter_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        gutter_line.setColorAt(0.36, QColor(255, 255, 255, 3))
        gutter_line.setColorAt(0.72, QColor(174, 231, 255, 2))
        gutter_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(gutter_line), 0.36))
        painter.drawLine(self._line_number_area.width() - 1, event.rect().top(), self._line_number_area.width() - 1, event.rect().bottom())
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        offset_y = self.contentOffset().y()
        top = int(self.blockBoundingGeometry(block).translated(0, offset_y).top())
        bottom = top + int(self.blockBoundingRect(block).height())
        fm = QFontMetrics(self.font())
        cur_line = self.textCursor().blockNumber()
        hovered_line = self._hovered_block_number
        lna_w = self._line_number_area.width()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                # Current line tint extends into the gutter.
                if block_number == cur_line:
                    line_scan = QLinearGradient(QPointF(0, top), QPointF(lna_w, top))
                    line_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
                    line_scan.setColorAt(0.64, QColor(214, 232, 238, 2))
                    line_scan.setColorAt(1.0, QColor(246, 248, 250, 5))
                    painter.fillRect(QRectF(0, top, lna_w, fm.height()), QBrush(line_scan))
                    marker = QColor(theme.ACCENT)
                    marker.setAlpha(28)
                    painter.fillRect(QRectF(lna_w - 3.2, top + 4.0, 1.1, fm.height() - 8.0), marker)
                elif block_number == hovered_line:
                    painter.fillRect(0, top, lna_w, fm.height(), QColor(255, 255, 255, 2))
                number = str(block_number + 1)
                if block_number == cur_line:
                    painter.setPen(QColor(theme.FG))
                elif block_number == hovered_line:
                    painter.setPen(QColor(theme.FG_DIM))
                else:
                    painter.setPen(QColor(theme.FG_FAINT))
                painter.drawText(
                    0, top, lna_w - 6, fm.height(),
                    Qt.AlignmentFlag.AlignRight, number,
                )
            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        block = self.cursorForPosition(event.pos()).block()
        next_hover = block.blockNumber() if block.isValid() else None
        if next_hover != self._hovered_block_number:
            self._hovered_block_number = next_hover
            self._refresh_line_highlights()
            self.line_hovered.emit((next_hover + 1) if next_hover is not None else 0)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        if self._hovered_block_number is not None:
            self._hovered_block_number = None
            self._refresh_line_highlights()
            self.line_hovered.emit(0)
        super().leaveEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        guide_painter = QPainter(self.viewport())
        _paint_indent_guides(self, guide_painter, QRectF(event.rect()))
        guide_painter.end()
        if self._quiet_segment_mode:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.viewport().rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0 or rect.height() <= 0:
            return

        paint_cursor_codex_reading_surface(
            painter,
            rect,
            self._motion_phase,
            tone="#D6E8EE",
            active=True,
        )
        paint_code_depth_field(
            painter,
            rect,
            self._motion_phase + 0.04,
            tone="#D6E8EE",
            alpha_scale=0.24,
        )
        paint_twinkling_star_specks(
            painter,
            QRectF(
                rect.left() + rect.width() * 0.52,
                rect.top() + 22.0,
                rect.width() * 0.40,
                min(rect.height() * 0.46, 210.0),
            ),
            self._motion_phase + 0.08,
            density=1,
            tone="#D6E8EE",
            signal_alpha=1,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        plane = QRectF(
            rect.left() + rect.width() * 0.34,
            rect.top() + 8.0,
            rect.width() * 0.62,
            rect.height() - 18.0,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 1), 0.22))
        painter.drawLine(QPointF(plane.left(), plane.top()), QPointF(plane.right(), plane.top() + 26.0))
        painter.drawLine(QPointF(plane.left() + 24.0, plane.bottom()), QPointF(plane.right(), plane.bottom() - 34.0))
        for index in range(3):
            t = (index + 1) / 6
            start = QPointF(plane.left() + plane.width() * t, plane.bottom())
            end = QPointF(plane.left() + plane.width() * (0.28 + t * 0.42), plane.top())
            trace = QLinearGradient(start, end)
            trace.setColorAt(0.0, QColor(255, 255, 255, 1))
            trace.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(trace), 0.28))
            painter.drawLine(start, end)

        for index in range(3):
            y = rect.top() + 18.0 + index * 34.0
            if y >= rect.bottom() - 12:
                break
            line = QLinearGradient(QPointF(rect.left() + 12, y), QPointF(rect.right() - 12, y))
            line.setColorAt(0.0, QColor(255, 255, 255, 0))
            line.setColorAt(0.34, QColor(255, 255, 255, 1))
            line.setColorAt(0.74, QColor(174, 231, 255, 1))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.34))
            painter.drawLine(QPointF(rect.left() + 12, y), QPointF(rect.right() - 12, y))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(rect.top()) + 11, int(rect.bottom()) - 9, 19):
            for x in range(int(rect.left()) + 11, int(rect.right()) - 9, 31):
                checksum = (x * 13 + y * 17) % 83
                if checksum in {0, 11}:
                    painter.setBrush(QColor(255, 255, 255, 2))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        phase = self._motion_phase
        _paint_signal_specks(
            painter,
            QRectF(
                rect.left() + rect.width() * 0.58,
                rect.top() + 24.0,
                rect.width() * 0.36,
                rect.height() * 0.42,
            ),
            phase,
            count=2,
            tone=QColor(214, 232, 238),
        )
        paint_rotating_wire_geometry(
            painter,
            _wire_volume_rect(
                QPointF(rect.left() + rect.width() * 0.86, rect.top() + rect.height() * 0.22),
                46,
            ),
            phase + 0.07,
            tone="#D6E8EE",
            alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            _wire_volume_rect(
                QPointF(rect.left() + rect.width() * 0.72, rect.top() + rect.height() * 0.76),
                58,
            ),
            phase * 0.66 + 0.29,
            tone="#F6F8FA",
            alpha=1,
        )

        # Cursor-style line evidence marker: a tiny cold-white caret bound to the
        # selected code line. It gives the reading viewport a live focus point
        # without adding a large colored selection band.
        caret = self._focus_caret_rect()
        if caret.isValid() and rect.contains(caret.center()):
            paint_focus_coordinate_slice(
                painter,
                rect,
                caret,
                self._motion_phase,
                tone="#D6E8EE",
                alpha_scale=0.34,
                right_inset=20.0,
            )
            paint_code_reading_beam(
                painter,
                rect,
                caret,
                self._motion_phase,
                tone="#D6E8EE",
                alpha_scale=0.22,
                right_inset=20.0,
            )
            line_center_y = caret.center().y()
            focus_lane = QRectF(rect.left() + 1.0, line_center_y - 13.0, rect.width() - 2.0, 26.0)
            lane_wash = QLinearGradient(focus_lane.topLeft(), focus_lane.topRight())
            lane_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane_wash.setColorAt(0.12, QColor(214, 232, 238, 2))
            lane_wash.setColorAt(0.70, QColor(246, 248, 250, 1))
            lane_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(lane_wash))
            painter.drawRect(focus_lane)
            lane_edge = QLinearGradient(QPointF(focus_lane.left() + 8, line_center_y - 12), QPointF(focus_lane.right() - 8, line_center_y - 12))
            lane_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane_edge.setColorAt(0.18, QColor(214, 232, 238, 2))
            lane_edge.setColorAt(0.74, QColor(255, 255, 255, 1))
            lane_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lane_edge), 0.32))
            painter.drawLine(QPointF(focus_lane.left() + 8, line_center_y - 12), QPointF(focus_lane.right() - 8, line_center_y - 12))
            painter.drawLine(QPointF(focus_lane.left() + 8, line_center_y + 12), QPointF(focus_lane.right() - 8, line_center_y + 12))
            signal = QLinearGradient(
                QPointF(rect.left() + 8.0, line_center_y),
                QPointF(rect.right() - 8.0, line_center_y),
            )
            signal.setColorAt(0.0, QColor(255, 255, 255, 14))
            signal.setColorAt(0.08, QColor(255, 255, 255, 4))
            signal.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(signal), 0.46))
            painter.drawLine(
                QPointF(rect.left() + 8.0, line_center_y),
                QPointF(rect.right() - 18.0, line_center_y),
            )
            painter.setPen(Qt.PenStyle.NoPen)
            _paint_source_port(
                painter,
                QRectF(rect.left() + 4.6, line_center_y - 6.2, 8.8, 12.4),
                active=True,
                engaged=True,
            )
            paint_source_caret_emitter(
                painter,
                rect,
                caret,
                self._motion_phase,
                lane_extent=74.0,
                edge_inset=7.0,
                alpha_scale=0.34,
            )
            focus_line = self._hovered_block_number + 1 if self._hovered_block_number is not None else self.current_line_number()
            line_ratio = focus_line / max(1, self.blockCount())
            _paint_learning_focus_aperture(
                painter,
                rect,
                caret,
                line_ratio,
                self._motion_phase,
            )
            _paint_lesson_relay_lane(painter, rect, caret, self._motion_phase)
        painter.end()

    def current_line_number(self) -> int:
        return self.textCursor().blockNumber() + 1

    def get_line_text(self, line_1based: int) -> str:
        block = self.document().findBlockByNumber(max(0, line_1based - 1))
        return block.text() if block.isValid() else ""

    def get_all_lines(self) -> list[str]:
        return self.toPlainText().splitlines()

    def select_line(self, line_1based: int) -> None:
        block = self.document().findBlockByNumber(max(0, line_1based - 1))
        if not block.isValid():
            return
        cur = QTextCursor(block)
        self.setTextCursor(cur)


# ---------- 文件树 + 代码区 复合组件 ----------

_TREE_PATH_ROLE = int(Qt.ItemDataRole.UserRole) + 1
_TREE_KIND_ROLE = int(Qt.ItemDataRole.UserRole) + 2
_TREE_LOADED_ROLE = int(Qt.ItemDataRole.UserRole) + 3
_TREE_PLACEHOLDER_ROLE = int(Qt.ItemDataRole.UserRole) + 4


class _EvidenceTreeView(QTreeView):
    """Make Return activation deterministic across Qt and macOS AX backends."""

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            index = self.currentIndex()
            if index.isValid():
                self.activated.emit(index)
                event.accept()
                return
        super().keyPressEvent(event)


class _StablePythonTreeModel(QStandardItemModel):
    """Lazy Python tree without QFileSystemModel's background row mutations."""

    def __init__(self, root: Path, parent=None):
        super().__init__(parent)
        self._root = root.resolve()
        self._evidence_files = frozenset(
            path.resolve()
            for path in list_programming_files(self._root)
        )
        evidence_directories: set[Path] = set()
        for path in self._evidence_files:
            parent_path = path.parent
            while parent_path != self._root:
                evidence_directories.add(parent_path)
                parent_path = parent_path.parent
        self._evidence_directories = frozenset(evidence_directories)
        self._root_loaded = False
        self.setHorizontalHeaderLabels(["代码证据"])
        self.populate(QModelIndex())

    def populate(self, index: QModelIndex) -> None:
        item = self.itemFromIndex(index) if index.isValid() else self.invisibleRootItem()
        if index.isValid():
            if bool(item.data(_TREE_LOADED_ROLE)):
                return
            directory = Path(str(item.data(_TREE_PATH_ROLE) or ""))
        else:
            if self._root_loaded:
                return
            directory = self._root

        item.removeRows(0, item.rowCount())
        for path, is_dir in self._entries(directory):
            child = QStandardItem(path.name)
            child.setEditable(False)
            child.setData(str(path), _TREE_PATH_ROLE)
            child.setData("dir" if is_dir else "file", _TREE_KIND_ROLE)
            child.setData(False, _TREE_LOADED_ROLE)
            child.setData(
                f"代码目录 {path.name}" if is_dir else f"代码证据 {path.name}",
                Qt.ItemDataRole.AccessibleTextRole,
            )
            child.setData(
                str(path.relative_to(self._root)),
                Qt.ItemDataRole.AccessibleDescriptionRole,
            )
            if is_dir:
                placeholder = QStandardItem("")
                placeholder.setData(True, _TREE_PLACEHOLDER_ROLE)
                child.appendRow(placeholder)
            item.appendRow(child)

        if index.isValid():
            item.setData(True, _TREE_LOADED_ROLE)
        else:
            self._root_loaded = True

    def ensure_path(self, path: Path) -> QModelIndex:
        try:
            parts = path.relative_to(self._root).parts
        except ValueError:
            return QModelIndex()
        parent = self.invisibleRootItem()
        current = self._root
        found = QModelIndex()
        for part in parts:
            current /= part
            child = next(
                (
                    parent.child(row)
                    for row in range(parent.rowCount())
                    if parent.child(row).data(_TREE_PATH_ROLE) == str(current)
                ),
                None,
            )
            if child is None:
                return QModelIndex()
            found = child.index()
            if child.data(_TREE_KIND_ROLE) == "dir":
                self.populate(found)
                parent = child
        return found

    def file_path(self, index: QModelIndex) -> Path | None:
        value = index.data(_TREE_PATH_ROLE)
        return Path(str(value)) if value else None

    def _entries(self, directory: Path) -> list[tuple[Path, bool]]:
        rows: list[tuple[Path, bool]] = []
        try:
            children = list(directory.iterdir())
        except OSError:
            return rows
        for child in children:
            try:
                if child.is_symlink():
                    continue
                if child.is_dir():
                    if child.resolve() not in self._evidence_directories:
                        continue
                    rows.append((child, True))
                elif child.is_file() and child.resolve() in self._evidence_files:
                    rows.append((child, False))
            except OSError:
                continue
        return sorted(rows, key=lambda row: (not row[1], row[0].name.casefold()))


class _FileEvidenceTreeDelegate(QStyledItemDelegate):
    """Draw the file tree as quiet evidence rows instead of hard IDE selection."""

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_open_file_signal_node(self) -> bool:
        return True

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt override
        base = super().sizeHint(option, index)
        return QSize(base.width(), 36)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(opt.state & QStyle.StateFlag.State_HasFocus)
        engaged = selected or hovered or focused
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        is_dir = bool(index.model().hasChildren(index))

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(2.0, 2.5, -2.0, -2.5)

        row_scan = QLinearGradient(rect.topLeft(), rect.topRight())
        row_scan.setColorAt(0.0, QColor(122, 217, 255, 8 if selected else 0))
        row_scan.setColorAt(0.18, QColor(122, 217, 255, 5 if selected else 2 if hovered else 0))
        row_scan.setColorAt(0.7, QColor(255, 255, 255, 2 if engaged else 0))
        row_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, QBrush(row_scan))

        signal_x = rect.left() + 9.0
        signal_y = rect.center().y()
        signal_color = QColor(theme.FOCUS_RING if selected or focused else theme.FG_FAINT)
        painter.setPen(QPen(signal_color, 0.8 if engaged else 0.5))
        painter.drawLine(QPointF(signal_x - 3.0, signal_y), QPointF(signal_x + 3.0, signal_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(signal_color)
        signal_size = 2.8 if selected or focused else 2.0
        painter.drawRect(QRectF(signal_x - signal_size / 2, signal_y - signal_size / 2, signal_size, signal_size))

        label_left = rect.left() + 20
        label_rect = QRectF(label_left, rect.top() + 5, max(24.0, rect.width() - 76), 15)
        meta_rect = QRectF(label_left, rect.top() + 18, max(24.0, rect.width() - 76), 13)

        label_font = QFont()
        label_font.setPointSize(12)
        label_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG if selected else "#D9DEE3"))
        label = painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, int(label_rect.width()))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

        meta_font = QFont("Menlo", 10)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        meta = "路径分支" if is_dir else "代码证据"
        painter.drawText(meta_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)

        right = rect.right() - 13
        rail_y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 18 if selected else 7), 0.44))
        painter.drawLine(QPointF(right - 19, rail_y), QPointF(right - 4, rail_y))
        endpoint_color = QColor(theme.FOCUS_RING if selected else theme.FG_FAINT)
        endpoint_color.setAlpha(82 if selected else 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(endpoint_color)
        painter.drawRect(QRectF(right - 1.2, rail_y - 1.2, 2.4, 2.4))
        painter.restore()


class _CodeEvidenceIntakeSignal(QWidget):
    """Static project -> evidence -> replay signal for the empty code reader."""

    _STEPS = ("项目", "证据", "复盘")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setAccessibleName("代码证据接入信号")
        self.setMinimumHeight(104)
        self.setMaximumHeight(126)
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        y = rect.center().y() - 4
        left = rect.left() + 42
        right = rect.right() - 42
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.62))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(140, 190, 220, 210) if active else QColor(238, 242, 246, 164))
            size = 4.0 if active else 3.0
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(9)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 25, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _CodeEvidenceIntakeField(QFrame):
    """Text-backed empty field before code evidence is available."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("CodeEvidenceIntakeField")
        self.setAccessibleName("代码证据接入空状态")
        self.setMinimumHeight(320)
        self.setMaximumHeight(390)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#CodeEvidenceIntakeField { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        self._status_node = QLabel("证据待接入")
        self._status_node.setAccessibleName("代码证据接入状态源节点")
        self._status_node.setStyleSheet(
            "color: rgba(242,242,247,190); background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,34); "
            "border-bottom: 1px solid rgba(174,231,255,8); "
            "padding: 4px 7px 4px 7px; font-size: 11px; font-weight: 760; font-family: Menlo;"
        )
        self._status_node.setFixedHeight(28)
        top.addWidget(self._status_node, 0, Qt.AlignmentFlag.AlignTop)
        self._detail = QLabel("项目 -> 代码证据 -> 复盘路线")
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        top.addWidget(self._detail, 0, Qt.AlignmentFlag.AlignTop)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel()
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 20px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        root.addWidget(self._title)

        self._body = QLabel()
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px; line-height: 150%;")
        root.addWidget(self._body)

        self._signal = _CodeEvidenceIntakeSignal()
        root.addWidget(self._signal)

        rows = QHBoxLayout()
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        self._row_values: dict[str, QLabel] = {}
        for label, value in (
            ("来源", "本地项目文件"),
            ("证据", "代码文件 · 符号 · 行号"),
            ("下一步", "选择项目或等待自动载入"),
        ):
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(2)
            key = QLabel(label)
            key.setStyleSheet("color: rgba(116,123,134,210); font-size: 11px; font-weight: 720; font-family: Menlo;")
            val = QLabel(value)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
            item.addWidget(key)
            item.addWidget(val)
            rows.addLayout(item, 1)
            self._row_values[label] = val
        root.addLayout(rows)
        root.addStretch(1)

        self.configure(
            "等待代码证据接入",
            "打开项目后，debrief 会把代码文件里的行级证据接成复盘路线，再沉淀理解线索和练习固化。",
        )

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return self._signal.uses_rotating_wire_geometry()

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return self._signal.uses_cursor_scale_micro_symbols()

    def uses_evidence_to_replay_route_copy(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self._signal.set_visual_phase(next_phase)
        self.update()

    def configure(
        self,
        title: str,
        body: str,
        *,
        source: str = "本地项目文件",
        evidence: str = "代码文件 · 符号 · 行号",
        next_step: str = "选择项目或等待自动载入",
    ) -> None:
        self._title.setText(title)
        self._body.setText(body)
        self._row_values["来源"].setText(source)
        self._row_values["证据"].setText(evidence)
        self._row_values["下一步"].setText(next_step)
        self.setAccessibleDescription(f"{title}。{body}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.5))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.end()


class _FileEvidenceIndexShell(QFrame):
    """Thin index shell around the project evidence tree."""

    def __init__(self, tree: QTreeView, parent=None):
        super().__init__(parent)
        self._tree = tree
        self._phase = 0.0
        self.setObjectName("FileEvidenceIndexShell")
        self.setAccessibleName("代码文件证据索引")
        self.setAccessibleDescription("项目代码文件列表, 用于选择代码证据来源")
        self.setMinimumWidth(198)
        self.setMaximumWidth(382)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#FileEvidenceIndexShell { background: transparent; border: none; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 27, 8, 8)
        layout.setSpacing(0)
        layout.addWidget(self._tree)

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_minimal_index_symbols(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0 or rect.height() <= 0:
            return

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        _paint_source_surface(painter, rect, fill_alpha=1, edge_alpha=6, phase=phase)
        header = QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 25)
        header_line = QLinearGradient(QPointF(header.left(), header.bottom()), QPointF(header.right(), header.bottom()))
        header_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        header_line.setColorAt(0.24, QColor(255, 255, 255, 4))
        header_line.setColorAt(0.72, QColor(174, 231, 255, 3))
        header_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(header_line), 0.54))
        painter.drawLine(QPointF(header.left() + 8, header.bottom() - 0.5), QPointF(header.right() - 8, header.bottom() - 0.5))

        mark = QRectF(header.left() + 13.0, header.top() + 7.0, 9.0, 9.0)
        _paint_source_port(painter, mark, active=True, engaged=True)

        label_font = QFont()
        label_font.setPointSize(10)
        label_font.setWeight(QFont.Weight.DemiBold)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.left() + 28, header.top() + 4, 62, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "索引",
        )
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.right() - 62, header.top() + 4, 50, 13),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "证据",
        )

        inner = rect.adjusted(7.0, 26.0, -7.0, -7.0)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.58))
        painter.drawLine(QPointF(inner.left(), inner.top()), QPointF(inner.right(), inner.top()))
        painter.drawLine(QPointF(inner.left(), inner.bottom()), QPointF(inner.right(), inner.bottom()))

        for index in range(3):
            x = header.left() + 75 + index * 8
            active = index == 1
            size = 2.6 if active else 2.0
            painter.setPen(QPen(QColor(255, 255, 255, 36 if active else 12), 0.38))
            painter.setBrush(QColor(236, 240, 242, 38 if active else 12))
            painter.drawRect(QRectF(x - size / 2, header.center().y() - size / 2, size, size))
        paint_twinkling_star_specks(
            painter,
            inner.adjusted(inner.width() * 0.50, 12.0, -12.0, -12.0),
            phase + 0.31,
            density=3,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(header.right() - 42.0, header.top() + 6.0, 16.0, 13.0),
            phase + 0.46,
            tone="#D6E8EE",
            alpha=1,
        )
        painter.end()
        super().paintEvent(event)


class _CodeEvidenceRouteStrip(QWidget):
    """Compact route strip for the active code evidence context."""

    _LABELS = ("项目", "文件", "行证据")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file = "等待文件"
        self._line = 0
        self._symbols = 0
        self._lines = 0
        self._phase = 0.0
        self.setMinimumWidth(245)
        self.setMaximumWidth(360)
        self.setMinimumHeight(44)
        self.setMaximumHeight(52)
        self.setAccessibleName("代码证据路径")
        self.setAccessibleDescription("等待项目 -> 代码文件 -> 行级证据")
        self.setToolTip("本地项目、代码文件和选中行的代码证据路径")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_motion_source_route(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_minimal_route_symbols(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def set_context(self, file_label: str, *, line: int, lines: int, symbols: int) -> None:
        self._file = file_label or "等待文件"
        self._line = max(0, int(line))
        self._lines = max(0, int(lines))
        self._symbols = max(0, int(symbols))
        focus = f"第 {self._line} 行" if self._line else "未选行"
        self.setAccessibleDescription(
            f"本地项目 -> {self._file} -> {focus}; "
            f"{self._lines} 行, {self._symbols} 个代码定义"
        )
        self.update()

    def reset(self, title: str) -> None:
        self._file = title or "等待文件"
        self._line = 0
        self._lines = 0
        self._symbols = 0
        self.setAccessibleDescription(f"等待代码证据: {self._file}")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        left = rect.left() + 17
        right = rect.right() - 17
        span = max(1.0, right - left)
        y = rect.center().y() - 2

        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        active_index = 2 if self._line else (1 if self._lines else 0)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]
        if active_index > 0:
            painter.setPen(QPen(QColor(theme.ACCENT), 0.96))
            painter.drawLine(points[0], points[active_index])

        for index, point in enumerate(points):
            current = index == active_index
            done = index < active_index
            color = QColor(theme.ACCENT if current else theme.FG if done else theme.FG_FAINT)
            color.setAlpha(196 if current else 160 if done else 68)
            size = 4.8 if current else 3.6
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))

            font = QFont()
            font.setPointSize(9)
            font.setBold(current)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if current or done else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 15, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                self._LABELS[index],
            )

        meta_font = QFont()
        meta_font.setPointSize(9)
        meta_font.setBold(True)
        meta_font.setFamily("Menlo")
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        focus = f"第 {self._line} 行" if self._line else "等待行证据"
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 3, rect.width() - 20, 10),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"证据路径 · {focus}",
        )
        painter.end()


class _CodeViewportShell(QFrame):
    """A restrained instrument frame around the code evidence viewport."""

    def __init__(self, code_view: CodeView, parent=None):
        super().__init__(parent)
        self._code_view = code_view
        self._file = "等待文件"
        self._line = 0
        self._lines = 0
        self._symbols = 0
        self._hover_line = 0
        self._phase = 0.0
        self.setObjectName("CodeViewportShell")
        self.setAccessibleName("代码证据视口")
        self.setAccessibleDescription("等待代码证据接入")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#CodeViewportShell { background: transparent; border: none; }"
        )
        self.setMouseTracking(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 23, 8, 8)
        layout.setSpacing(0)
        layout.addWidget(self._code_view)

        self._code_view.line_hovered.connect(self._set_hover_line)
        self._timer = QTimer(self)
        self._timer.setInterval(240)
        self._timer.timeout.connect(self._tick)

    def uses_source_ports(self) -> bool:
        return True

    def uses_code_reading_field(self) -> bool:
        return self._code_view.uses_code_reading_field()

    def uses_calibrated_code_depth(self) -> bool:
        return self._code_view.uses_calibrated_code_depth()

    def uses_focus_coordinate_slice(self) -> bool:
        return self._code_view.uses_focus_coordinate_slice()

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_line_progress_readout(self) -> bool:
        return True

    def uses_quiet_code_reading_viewport(self) -> bool:
        return self._code_view.uses_quiet_code_reading_viewport()

    def uses_quiet_learning_editor_surface(self) -> bool:
        return self._code_view.uses_quiet_learning_editor_surface()

    def uses_learning_focus_aperture(self) -> bool:
        return self._code_view.uses_learning_focus_aperture()

    def uses_micro_motion_details(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return self._code_view.uses_cursor_scale_micro_symbols()

    def uses_minimal_viewport_symbols(self) -> bool:
        return True

    def set_context(self, file_label: str, *, line: int, lines: int, symbols: int) -> None:
        self._file = file_label or "等待文件"
        self._line = max(0, int(line))
        self._lines = max(0, int(lines))
        self._symbols = max(0, int(symbols))
        focus = f"第 {self._line} 行" if self._line else "未选行"
        self.setAccessibleDescription(
            f"{self._file}; {focus}; {self._lines} 行; "
            f"{self._symbols} 个代码定义"
        )
        self.update()

    def reset(self, title: str) -> None:
        self._file = title or "等待文件"
        self._line = 0
        self._lines = 0
        self._symbols = 0
        self._hover_line = 0
        self.setAccessibleDescription(f"等待代码证据: {self._file}")
        self.update()

    def _set_hover_line(self, line: int) -> None:
        next_line = max(0, int(line))
        if next_line == self._hover_line:
            return
        self._hover_line = next_line
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.003) % 1.0
        self._code_view.set_visual_phase(self._phase)
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0 or rect.height() <= 0:
            return

        _paint_source_surface(
            painter,
            rect,
            fill_alpha=1,
            edge_alpha=3,
            phase=self._phase,
            surface_alpha=148,
        )

        header = QRectF(rect.left() + 1, rect.top() + 1, rect.width() - 2, 21)
        header_line = QLinearGradient(QPointF(header.left(), header.bottom()), QPointF(header.right(), header.bottom()))
        header_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        header_line.setColorAt(0.24, QColor(255, 255, 255, 2))
        header_line.setColorAt(0.66, QColor(174, 231, 255, 3))
        header_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(header_line), 0.34))
        painter.drawLine(QPointF(header.left() + 8, header.bottom() - 0.5), QPointF(header.right() - 8, header.bottom() - 0.5))

        mark = QRectF(header.left() + 13.0, header.top() + 6.0, 8.0, 8.0)
        _paint_source_port(painter, mark, active=True, engaged=True)

        label_font = QFont()
        label_font.setPointSize(10)
        label_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.left() + 27, header.top() + 4, 52, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "阅读",
        )

        file_text = self._file
        if len(file_text) > 34:
            file_text = "..." + file_text[-31:]
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.left() + 76, header.top() + 4, max(40.0, header.width() - 206), 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            file_text,
        )

        focus = f"行 {self._line:03d}" if self._line else "行 ---"
        if self._hover_line:
            focus = f"扫 {self._hover_line:03d} / {focus}"
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(header.right() - 116, header.top() + 4, 102, 13),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            focus,
        )
        line_ratio = (self._line / max(1, self._lines)) if self._line and self._lines else 0.0
        _paint_line_progress_readout(painter, header, line_ratio, self._phase)

        node_y = header.center().y()
        node_right = header.right() - 136
        active_index = 2 if self._line else (1 if self._lines else 0)
        for index in range(3):
            current = index == active_index
            done = index < active_index
            x = node_right + index * 10
            size = 3.8 if current else 2.8
            color = QColor(theme.ACCENT if current else theme.FG if done else theme.FG_FAINT)
            color.setAlpha(184 if current else 140 if done else 54)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QRectF(x - size / 2, node_y - size / 2, size, size))

        painter.end()


class _CodeEvidenceHeader(QFrame):
    """Source-field code-evidence status rail."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("CodeEvidenceHeader")
        self.setMinimumHeight(76)
        self.setMaximumHeight(86)
        self.setStyleSheet(
            "QFrame#CodeEvidenceHeader { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_minimal_code_header_symbols(self) -> bool:
        return True

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.WORKSPACE_PANEL))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor(255, 255, 255, 13), 0.6))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.end()


class CodePanel(QWidget):
    file_opened = Signal(str, int)         # (file_path, line=1)
    line_focused = Signal(str, int, str)   # (file_path, line, line_text)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._scene_timer = QTimer(self)
        self._scene_timer.setInterval(220)
        self._scene_timer.timeout.connect(self._advance_scene)
        self.setStyleSheet(f"CodePanel {{ background: {theme.WORKSPACE_BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 12, 14)
        layout.setSpacing(11)

        self._header = _CodeEvidenceHeader()
        header = self._header
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(13, 10, 13, 10)
        header_layout.setSpacing(11)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title = _PixelLabel("CODE REPLAY", scale=3, color=theme.FG)
        self._file_label = _MiddleElideLabel("打开项目后自动载入第一份代码文件")
        self._file_label.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 680;")
        title_box.addWidget(title)
        title_box.addWidget(self._file_label)
        header_layout.addLayout(title_box, 1)

        self._index_toggle = QToolButton(self)
        self._index_toggle.setText("索引")
        self._index_toggle.setCheckable(True)
        self._index_toggle.setChecked(False)
        self._index_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._index_toggle.setToolTip("展开代码文件索引")
        self._index_toggle.setAccessibleName("展开代码文件索引")
        self._index_toggle.setMinimumHeight(30)
        self._index_toggle.setStyleSheet(
            "QToolButton { background: transparent; border: none; "
            f"color: {theme.FG_DIM}; padding: 4px 7px; font-size: 12px; }}"
            f"QToolButton:hover {{ color: {theme.FG}; }}"
            f"QToolButton:checked {{ color: {theme.FG}; border-bottom: 1px solid {theme.FG_FAINT}; }}"
            f"QToolButton:focus {{ color: {theme.FG}; border-bottom: 1px solid {theme.FOCUS_RING}; }}"
        )
        self._index_toggle.toggled.connect(self.set_index_visible)
        header_layout.addWidget(self._index_toggle, 0, Qt.AlignmentFlag.AlignVCenter)

        self._header_evidence = QFrame()
        self._header_evidence.setObjectName("CodeHeaderEvidenceIndex")
        self._header_evidence.setStyleSheet("QFrame#CodeHeaderEvidenceIndex { background: transparent; border: none; }")
        evidence_layout = QHBoxLayout(self._header_evidence)
        evidence_layout.setContentsMargins(0, 0, 0, 0)
        evidence_layout.setSpacing(11)

        self._route_strip = _CodeEvidenceRouteStrip()
        evidence_layout.addWidget(self._route_strip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._line_metric = QLabel("0 行")
        self._line_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._line_metric.setMinimumWidth(58)
        self._line_metric.setMaximumHeight(30)
        self._line_metric.setStyleSheet(_metric_label_qss())
        self._symbol_metric = QLabel("0 个定义")
        self._symbol_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._symbol_metric.setMinimumWidth(76)
        self._symbol_metric.setMaximumHeight(30)
        self._symbol_metric.setStyleSheet(_metric_label_qss())
        self._focus_metric = QLabel("未选行")
        self._focus_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._focus_metric.setMinimumWidth(68)
        self._focus_metric.setMaximumHeight(30)
        self._focus_metric.setStyleSheet(_metric_label_qss(theme.FG))
        for metric in (self._line_metric, self._symbol_metric, self._focus_metric):
            evidence_layout.addWidget(metric, 0, Qt.AlignmentFlag.AlignVCenter)
        header_layout.addWidget(self._header_evidence, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(header)

        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setStyleSheet(
            "QSplitter::handle { background: rgba(255,255,255,12); }"
        )
        self._tree = _EvidenceTreeView()
        self._tree.setAccessibleName("代码文件证据树")
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(10)
        self._tree.setUniformRowHeights(True)
        self._tree.setAnimated(False)
        self._tree.setMinimumWidth(160)
        self._tree.setMaximumWidth(320)
        self._tree.setStyleSheet(
            "QTreeView { background: transparent; "
            "border: none; padding: 6px; color: rgba(242,242,247,218); }"
            f"QTreeView::item {{ padding: 0; height: 36px; }}"
            "QTreeView::item:hover { background: transparent; }"
            f"QTreeView::item:selected {{ background: transparent; color: {theme.FG}; }}"
            "QTreeView { show-decoration-selected: 0; }"
            "QTreeView::branch { background: transparent; image: none; border: none; }"
        )
        self._tree.setItemDelegate(_FileEvidenceTreeDelegate(self._tree))
        self._tree.clicked.connect(self._on_tree_clicked)
        self._tree.activated.connect(self._on_tree_clicked)
        self._tree.expanded.connect(self._on_tree_expanded)
        self._tree_shell = _FileEvidenceIndexShell(self._tree)

        self._code = CodeView()
        self._code.line_clicked.connect(self._on_line_clicked)
        self._code_shell = _CodeViewportShell(self._code)

        self._splitter.addWidget(self._tree_shell)
        self._splitter.addWidget(self._code_shell)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([190, 650])
        self._tree_shell.hide()

        layout.addWidget(self._splitter, 100)

        self._empty_field = _CodeEvidenceIntakeField()
        layout.addWidget(self._empty_field)
        layout.addStretch(1)
        self._splitter.hide()

        self._project_root: Path | None = None
        self._current_file: Path | None = None
        self._tree_model: _StablePythonTreeModel | None = None
        self._retired_tree_models: list[_StablePythonTreeModel] = []
        self._show_evidence_intake(
            "等待代码证据接入",
            "打开项目后，debrief 会把代码文件里的行级证据接成复盘路线，再沉淀理解线索和练习固化。",
        )
        self._sync_compact_header()

    def set_index_visible(self, visible: bool) -> None:
        """Reveal the project tree on demand without shrinking the default code view."""
        show_index = bool(visible and self._tree_model is not None)
        self._tree_shell.setVisible(show_index)
        if show_index:
            self._splitter.setSizes([210, max(420, self._splitter.width() - 210)])
        if self._index_toggle.isChecked() != show_index:
            self._index_toggle.blockSignals(True)
            self._index_toggle.setChecked(show_index)
            self._index_toggle.blockSignals(False)
        action = "收起代码文件索引" if show_index else "展开代码文件索引"
        self._index_toggle.setToolTip(action)
        self._index_toggle.setAccessibleName(action)

    def index_is_visible(self) -> bool:
        return self._tree_shell.isVisible()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._sync_compact_header()

    def _sync_compact_header(self) -> None:
        width = self.width()
        compact = width < 820
        very_compact = width < 650
        self._route_strip.setVisible(not compact)
        self._symbol_metric.setVisible(not compact)
        self._line_metric.setVisible(not very_compact)

    def uses_code_evidence_plane(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_segment_endpoint_language(self) -> bool:
        return self._route_strip.uses_segment_endpoint_language()

    def uses_quiet_learning_editor_surface(self) -> bool:
        return self._code.uses_quiet_learning_editor_surface()

    def uses_micro_motion_details(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_minimal_code_header_symbols(self) -> bool:
        return True

    def _advance_scene(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.003) % 1.0
        self._header.set_visual_phase(self._phase)
        self._route_strip.set_visual_phase(self._phase)
        self._empty_field.set_visual_phase(self._phase)
        self._tree_shell.set_visual_phase(self._phase)
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        self._scene_timer.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._scene_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.WORKSPACE_BG))
        painter.end()

    def _paint_code_evidence_plane(self, painter: QPainter, rect: QRectF) -> None:
        if rect.width() <= 0 or rect.height() <= 0:
            return
        phase = 0.0 if self._reduced_motion else self._phase
        plane = QRectF(
            rect.left() + rect.width() * 0.15,
            rect.top() + rect.height() * 0.15,
            rect.width() * 0.78,
            rect.height() * 0.72,
        )

        field = QLinearGradient(plane.topLeft(), plane.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 1))
        field.setColorAt(0.30, QColor(214, 232, 238, 2))
        field.setColorAt(0.62, QColor(255, 255, 255, 1))
        field.setColorAt(1.0, QColor(0, 0, 0, 32))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(plane)
        paint_black_field_lumen(
            painter,
            plane,
            phase + 0.09,
            tone="#D6E8EE",
            intensity=0.18,
            upper_bias=0.23,
        )
        paint_twinkling_star_specks(
            painter,
            plane.adjusted(plane.width() * 0.18, 14.0, -plane.width() * 0.12, -14.0),
            phase + 0.05,
            density=6,
            tone="#D6E8EE",
            signal_alpha=2,
        )

        top_line = QLinearGradient(QPointF(plane.left(), plane.top()), QPointF(plane.right(), plane.top()))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.20, QColor(255, 255, 255, 3))
        top_line.setColorAt(0.56, QColor(214, 232, 238, 6))
        top_line.setColorAt(0.88, QColor(255, 255, 255, 2))
        top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_line), 0.58))
        painter.drawLine(QPointF(plane.left() + 8, plane.top()), QPointF(plane.right() - 8, plane.top()))

        bottom_line = QLinearGradient(QPointF(plane.left(), plane.bottom()), QPointF(plane.right(), plane.bottom()))
        bottom_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_line.setColorAt(0.42, QColor(255, 255, 255, 2))
        bottom_line.setColorAt(0.72, QColor(214, 232, 238, 3))
        bottom_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_line), 0.48))
        painter.drawLine(QPointF(plane.left() + 18, plane.bottom()), QPointF(plane.right() - 18, plane.bottom()))

        vanishing = QPointF(plane.left() + plane.width() * 0.62, plane.top() - plane.height() * 0.34)
        for index, ratio in enumerate((0.00, 0.17, 0.34, 0.52, 0.71, 1.00)):
            x = plane.left() + plane.width() * ratio
            ray = QLinearGradient(QPointF(x, plane.bottom()), vanishing)
            ray.setColorAt(0.0, QColor(255, 255, 255, 3 if index in {0, 5} else 2))
            ray.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(ray), 0.42))
            painter.drawLine(QPointF(x, plane.bottom()), vanishing)

        for row in range(5):
            t = (row + 1) / 6
            y = plane.top() + plane.height() * t
            scan = QLinearGradient(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.40, QColor(255, 255, 255, 2))
            scan.setColorAt(0.74, QColor(174, 231, 255, 1))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.40))
            painter.drawLine(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))

        pulse_x = plane.left() + plane.width() * phase
        pulse = QLinearGradient(QPointF(pulse_x - 62, plane.top() + 20), QPointF(pulse_x + 62, plane.bottom() - 20))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.50, QColor(245, 248, 250, 4))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.28))
        painter.drawLine(QPointF(pulse_x - 62, plane.top() + 20), QPointF(pulse_x + 62, plane.bottom() - 20))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        drift = int(phase * 71)
        for y in range(int(plane.top()) + 12, int(plane.bottom()) - 12, 17):
            for x in range(int(plane.left()) + 12, int(plane.right()) - 12, 29):
                checksum = (x * 11 + y * 19 + drift) % 97
                if checksum in {0, 13, 31}:
                    painter.setBrush(QColor(246, 248, 250, 2 + checksum % 4))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        _paint_signal_specks(
            painter,
            plane.adjusted(plane.width() * 0.18, 12, -plane.width() * 0.10, -12),
            phase,
            count=8,
            tone=QColor(214, 232, 238),
        )
        paint_rotating_wire_geometry(
            painter,
            _wire_volume_rect(
                QPointF(plane.right() - plane.width() * 0.20, plane.top() + plane.height() * 0.31),
                50,
            ),
            phase + 0.21,
            tone="#D6E8EE",
            alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                plane.right() - plane.width() * 0.30,
                plane.top() + plane.height() * 0.46,
                30.0,
                24.0,
            ),
            phase + 0.18,
            tone="#D6E8EE",
            alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            _wire_volume_rect(
                QPointF(plane.left() + plane.width() * 0.22, plane.bottom() - plane.height() * 0.23),
                28,
            ),
            phase * 0.72 + 0.33,
            tone="#F6F8FA",
            alpha=1,
        )

    def set_project(self, root: Path) -> None:
        self._project_root = root
        if self._tree_model is not None:
            # Keep old indexes alive while macOS retires its native AX cache.
            self._retired_tree_models.append(self._tree_model)
        self._tree_model = _StablePythonTreeModel(root, self)
        self._tree.setModel(self._tree_model)
        self._tree.setSortingEnabled(False)
        # 自动打开第一份可复盘代码证据。
        first = first_code_file(root)
        if first:
            self.open_file(first)
            self.set_index_visible(False)
        else:
            self._show_evidence_intake(
                "这个项目暂未找到代码证据",
                f"{root.name} 里没有可载入的代码文件。拖入包含源代码的项目后，行级证据会在这里接入复盘路线、理解线索和练习固化。",
                source=root.name,
                evidence="未发现源代码文件",
                next_step="选择含源代码的项目",
            )

    def project_root(self) -> Path | None:
        return self._project_root

    def clear_project(self) -> None:
        if self._tree_model is not None:
            self._retired_tree_models.append(self._tree_model)
        self._tree_model = None
        self._tree.setModel(None)
        self._project_root = None
        self._current_file = None
        self.set_index_visible(False)
        self._header_evidence.hide()
        self._splitter.hide()
        self._show_evidence_intake(
            "等待代码证据接入",
            "重新扫描完成后，进入代码证据页会按需建立新的代码文件索引。",
        )

    def _on_tree_expanded(self, index: QModelIndex) -> None:
        if self._tree_model is None:
            return
        self._tree_model.populate(index)

    def _on_tree_clicked(self, index: QModelIndex):
        if self._tree_model is None:
            return
        path = self._tree_model.file_path(index)
        if path is not None and index.data(_TREE_KIND_ROLE) == "file":
            self.open_file(path)

    def open_file(self, path: Path, *, line: int = 1) -> int | None:
        if self._project_root is None or not is_safe_project_file(self._project_root, path):
            return None
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            self._show_evidence_intake(
                "这份代码证据暂时无法读取",
                f"{path.name} 无法打开。保留项目路径后，可以换一份文件继续绑定行级复盘。",
                source=self._rel(path),
                evidence="读取被系统拒绝",
                next_step="选择另一份代码文件",
            )
            return None
        self._current_file = path
        self._select_tree_path(path)
        self._header_evidence.show()
        self._empty_field.hide()
        self._splitter.setMaximumHeight(16777215)
        self._splitter.show()
        self._code.set_source(text, path.name)
        try:
            requested_line = max(1, int(line or 1))
        except (TypeError, ValueError):
            requested_line = 1
        focused_line = min(requested_line, max(1, self._code.blockCount()))
        self._code.select_line(focused_line)
        rel = self._rel(path)
        self._update_file_context(rel, text)
        self._update_focus_context(focused_line)
        self.file_opened.emit(rel, focused_line)
        self.line_focused.emit(
            rel,
            focused_line,
            self._code.get_line_text(focused_line),
        )
        return focused_line

    def _select_tree_path(self, path: Path) -> None:
        if self._tree_model is None:
            return
        index = self._tree_model.ensure_path(path)
        if not index.isValid():
            return
        parent = index.parent()
        while parent.isValid():
            self._tree.expand(parent)
            parent = parent.parent()
        self._tree.setCurrentIndex(index)
        selection = self._tree.selectionModel()
        if selection is not None:
            selection.select(
                index,
                QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._tree.scrollTo(index, QTreeView.ScrollHint.PositionAtCenter)

    def _on_line_clicked(self, line: int):
        if not self._current_file:
            return
        rel = self._rel(self._current_file)
        self._update_focus_context(line)
        self.line_focused.emit(rel, line, self._code.get_line_text(line))

    def _update_file_context(self, rel: str, text: str) -> None:
        metrics = _code_metrics(text, rel)
        self._file_label.set_full_text(rel)
        self._line_metric.setText(f"{metrics['lines']} 行")
        symbol_label = f"{metrics['symbols']} 个定义"
        if metrics["classes"]:
            symbol_label += f" · {metrics['classes']} 类"
        self._symbol_metric.setText(symbol_label)
        self._symbol_metric.setToolTip(f"{metrics['non_empty']} 行有效代码线索")
        current_line = 1
        try:
            current_line = max(1, self._code.textCursor().blockNumber() + 1)
        except Exception:
            current_line = 1
        self._route_strip.set_context(
            rel,
            line=current_line,
            lines=metrics["lines"],
            symbols=metrics["symbols"],
        )
        self._code_shell.set_context(
            rel,
            line=current_line,
            lines=metrics["lines"],
            symbols=metrics["symbols"],
        )

    def _update_focus_context(self, line: int) -> None:
        snippet = self._code.get_line_text(line).strip()
        if len(snippet) > 28:
            snippet = snippet[:28] + "…"
        self._focus_metric.setText(f"第 {line} 行")
        self._focus_metric.setToolTip(snippet or "空行")
        if self._current_file:
            rel = self._rel(self._current_file)
            metrics = _code_metrics(self._code.toPlainText(), rel)
            self._route_strip.set_context(
                rel,
                line=line,
                lines=metrics["lines"],
                symbols=metrics["symbols"],
            )
            self._code_shell.set_context(
                rel,
                line=line,
                lines=metrics["lines"],
                symbols=metrics["symbols"],
            )

    def _show_evidence_intake(
        self,
        title: str,
        body: str,
        *,
        source: str = "本地项目文件",
        evidence: str = "代码文件 · 符号 · 行号",
        next_step: str = "选择项目或等待自动载入",
    ) -> None:
        self._current_file = None
        self._code.set_source("")
        self._header_evidence.hide()
        self._empty_field.configure(title, body, source=source, evidence=evidence, next_step=next_step)
        self._empty_field.show()
        self._splitter.hide()
        self._splitter.setMaximumHeight(0)
        self._file_label.set_full_text(title)
        self._file_label.setToolTip(body)
        self._line_metric.setText("0 行")
        self._line_metric.setToolTip("等待代码证据")
        self._symbol_metric.setText("0 个定义")
        self._symbol_metric.setToolTip("等待代码符号")
        self._focus_metric.setText("未选行")
        self._focus_metric.setToolTip(next_step)
        self._route_strip.reset(title)
        self._code_shell.reset(title)

    def _rel(self, path: Path) -> str:
        if not self._project_root:
            return str(path)
        try:
            return str(path.relative_to(self._project_root)).replace("\\", "/")
        except ValueError:
            return str(path)

    def current_file_lines(self) -> list[str]:
        return self._code.get_all_lines()

    def current_file_rel(self) -> str | None:
        return self._rel(self._current_file) if self._current_file else None

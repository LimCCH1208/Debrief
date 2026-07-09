"""代码阅读器：文件树 + Pygments 高亮的只读代码区。"""
from __future__ import annotations

import ast
import math
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QPointF, QRectF, QSize, QSortFilterProxyModel, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen,
    QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import (
    QFileSystemModel, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSizePolicy, QSplitter,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeView, QVBoxLayout, QWidget,
)

from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

from . import theme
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
    Token.Keyword:                "#E6EAEE",
    Token.Keyword.Namespace:      "#E6EAEE",
    Token.Keyword.Constant:       "#CAD2D8",
    Token.Name.Function:          "#F0F3F5",
    Token.Name.Class:             "#D7DEE3",
    Token.Name.Builtin:           "#C8D0D6",
    Token.Name.Decorator:         "#B9C3CA",
    Token.String:                 "#B5BEC6",
    Token.String.Doc:             "#747D87",
    Token.Number:                 "#CED5DA",
    Token.Comment:                "#68717B",
    Token.Operator:               "#909AA3",
    Token.Punctuation:            "#89939C",
}


def _resolve_color(tok) -> str | None:
    cur = tok
    while cur is not None:
        if cur in _TOKEN_COLORS:
            return _TOKEN_COLORS[cur]
        cur = cur.parent
    return None


def _code_metrics(text: str) -> dict[str, int]:
    lines = text.splitlines()
    non_empty = sum(1 for line in lines if line.strip())
    try:
        tree = ast.parse(text or "\n")
    except SyntaxError:
        return {"lines": len(lines), "non_empty": non_empty, "symbols": 0, "classes": 0}
    symbols = 0
    classes = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            classes += 1
            symbols += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols += 1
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

    label_font = QFont("Menlo", 6)
    label_font.setBold(True)
    painter.setFont(label_font)
    painter.setPen(QColor(246, 248, 250, 54))
    painter.drawText(
        QRectF(aperture.left() + 42.0, aperture.top() + 10.0, aperture.width() - 54.0, 11.0),
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "复盘坐标",
    )

    route_font = QFont("Menlo", 6)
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


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, doc):
        super().__init__(doc)
        self._lexer = PythonLexer(stripnl=False)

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
        families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
        f.setFamilies(families)
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPointSize(11)
        self.setFont(f)
        self._line_number_area = _LineNumberArea(self)
        self._hovered_block_number: int | None = None
        self._motion_phase = 0.0
        self.blockCountChanged.connect(self._update_lna_width)
        self.updateRequest.connect(self._update_lna)
        self._update_lna_width(0)
        self._highlighter: PythonHighlighter | None = None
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

    def uses_calibrated_code_depth(self) -> bool:
        return True

    def uses_focus_coordinate_slice(self) -> bool:
        return True

    def uses_code_reading_field(self) -> bool:
        return True

    def uses_code_focus_field(self) -> bool:
        return self.cursorWidth() == 2

    def uses_code_reading_beam(self) -> bool:
        return True

    def uses_learning_focus_aperture(self) -> bool:
        return True

    def uses_source_caret_emitter(self) -> bool:
        return True

    def uses_micro_motion_details(self) -> bool:
        return True

    def uses_lesson_relay_lane(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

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

    def set_source(self, text: str) -> None:
        self.blockSignals(True)
        self._hovered_block_number = None
        self.setPlainText(text)
        if self._highlighter is None:
            self._highlighter = PythonHighlighter(self.document())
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

_SKIP_TREE_DIRS = {
    ".venv", "venv", ".git", "__pycache__", "node_modules", ".idea", ".vscode", ".vs",
    "build", "dist", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "site-packages", ".tox", ".eggs", "egg-info",
}


class _PyOnlyProxy(QSortFilterProxyModel):
    """只显示 .py 文件 + 含 .py 的子目录, 排除常见噪音目录。"""
    def __init__(self, fs_model: QFileSystemModel, root: Path):
        super().__init__()
        self.setSourceModel(fs_model)
        self._fs = fs_model
        self._root = root

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        src_index = self._fs.index(source_row, 0, source_parent)
        name = self._fs.fileName(src_index)
        if self._fs.isDir(src_index):
            if name in _SKIP_TREE_DIRS:
                return False
            if name.endswith(".egg-info"):
                return False
            return True
        return name.endswith(".py")


class _FileEvidenceTreeDelegate(QStyledItemDelegate):
    """Draw the file tree as quiet evidence rows instead of hard IDE selection."""

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt override
        base = super().sizeHint(option, index)
        return QSize(base.width(), 34)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(opt.state & QStyle.StateFlag.State_HasFocus)
        engaged = selected or hovered or focused
        name = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        is_dir = bool(index.model().hasChildren(index))
        source_code = "[]" if is_dir else "{}"

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(2.0, 2.5, -2.0, -2.5)

        if engaged:
            _paint_source_surface(
                painter,
                rect,
                active=selected or focused,
                fill_alpha=2 if hovered else 3,
                edge_alpha=10 if hovered else 14,
            )
        else:
            row_scan = QLinearGradient(rect.topLeft(), rect.topRight())
            row_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            row_scan.setColorAt(0.26, QColor(255, 255, 255, 2))
            row_scan.setColorAt(0.82, QColor(255, 255, 255, 4))
            row_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(row_scan), 0.48))
            painter.drawLine(QPointF(rect.left() + 7, rect.top() + 0.6), QPointF(rect.right() - 7, rect.top() + 0.6))
            painter.drawLine(QPointF(rect.left() + 7, rect.bottom() - 0.6), QPointF(rect.right() - 7, rect.bottom() - 0.6))

        port = QRectF(rect.left() + 8.4, rect.center().y() - 5.6, 11.2, 11.2)
        _paint_source_port(painter, port, active=selected, engaged=engaged)

        code_font = QFont("Menlo", 6)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(QColor(theme.FG if selected else theme.FG_FAINT))
        painter.drawText(port, Qt.AlignmentFlag.AlignCenter, source_code)

        label_left = rect.left() + 28
        label_rect = QRectF(label_left, rect.top() + 5, max(24.0, rect.width() - 76), 15)
        meta_rect = QRectF(label_left, rect.top() + 18, max(24.0, rect.width() - 76), 10)

        label_font = QFont()
        label_font.setPointSize(9)
        label_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG if selected else "#D9DEE3"))
        label = painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, int(label_rect.width()))
        painter.drawText(label_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

        meta_font = QFont("Menlo", 6)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM if selected else theme.FG_FAINT))
        meta = "路径分支" if is_dir else "代码证据"
        painter.drawText(meta_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta)

        right = rect.right() - 13
        rail_y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 26 if selected else 10), 0.44))
        painter.drawLine(QPointF(right - 28, rail_y), QPointF(right - 5, rail_y))
        for step in range(3):
            x = right - 28 + step * 11.5
            hot = selected or (not is_dir and step < 2)
            size = 2.3 if hot else 1.8
            painter.setPen(QPen(QColor(255, 255, 255, 42 if hot else 14), 0.42))
            painter.setBrush(QColor(236, 240, 242, 38 if hot else 10))
            painter.drawRect(QRectF(x - size / 2, rail_y - size / 2, size, size))

        if focused:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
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
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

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

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        _paint_source_surface(painter, rect, fill_alpha=3, edge_alpha=10, phase=phase)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(rect.width() * 0.54, 10.0, -18.0, -22.0),
            phase + 0.19,
            density=4,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 60.0, rect.top() + 20.0, 24.0, 20.0),
            phase + 0.28,
            tone="#D6E8EE",
            alpha=2,
        )

        floor = rect.adjusted(26, rect.height() * 0.52, -26, -14)
        vanish = QPointF(rect.center().x(), rect.top() + 16)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 3 + row * 2), 0.46))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 3), 0.42))
            painter.drawLine(QPointF(x, floor.bottom()), vanish)

        y = rect.top() + rect.height() * 0.43
        left = rect.left() + 42
        right = rect.right() - 42
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setPen(QPen(QColor(0, 0, 0, 38), 2.4))
        painter.drawLine(QPointF(left, y + 2.1), QPointF(right, y + 2.1))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.58))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        scan_left = points[1].x() - 34
        scan_rect = QRectF(scan_left, y - 24, 68, 48)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.44))
        painter.drawRect(scan_rect)

        for offset in (-11, 0, 11):
            painter.setPen(QPen(QColor(255, 255, 255, 8), 0.48))
            painter.drawLine(
                QPointF(scan_rect.left() + 10, y + offset),
                QPointF(scan_rect.right() - 10, y + offset),
            )

        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            size = 12.0 if active else 9.2
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active,
            )

            font = QFont()
            font.setPointSize(8)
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
            "padding: 4px 7px 4px 7px; font-size: 10px; font-weight: 760; font-family: Menlo;"
        )
        self._status_node.setFixedHeight(28)
        top.addWidget(self._status_node, 0, Qt.AlignmentFlag.AlignTop)
        self._detail = QLabel("项目 -> Python 证据 -> 复盘路线")
        self._detail.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        top.addWidget(self._detail, 0, Qt.AlignmentFlag.AlignTop)
        top.addStretch(1)
        root.addLayout(top)

        self._title = QLabel()
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 18px; font-weight: 760;")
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
            ("证据", "Python 文件 · 符号 · 行号"),
            ("下一步", "选择项目或等待自动载入"),
        ):
            item = QVBoxLayout()
            item.setContentsMargins(0, 0, 0, 0)
            item.setSpacing(2)
            key = QLabel(label)
            key.setStyleSheet("color: rgba(116,123,134,210); font-size: 10px; font-weight: 720; font-family: Menlo;")
            val = QLabel(value)
            val.setWordWrap(True)
            val.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
            item.addWidget(key)
            item.addWidget(val)
            rows.addLayout(item, 1)
            self._row_values[label] = val
        root.addLayout(rows)
        root.addStretch(1)

        self.configure(
            "等待代码证据接入",
            "打开项目后，debrief 会把 Python 文件里的行级证据接成复盘路线，再沉淀理解线索和练习固化。",
        )

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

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
        evidence: str = "Python 文件 · 符号 · 行号",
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
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        _paint_source_surface(painter, rect, fill_alpha=2, edge_alpha=8, phase=phase)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(rect.width() * 0.56, 16.0, -20.0, -18.0),
            phase + 0.41,
            density=6,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        horizon = QPointF(rect.left() + rect.width() * 0.50, rect.top() + rect.height() * 0.44)
        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.42))
        for index in range(7):
            x = rect.left() + 28 + (rect.width() - 56) * index / 6
            painter.drawLine(QPointF(x, rect.bottom() - 18), horizon)
        painter.end()


class _FileEvidenceIndexShell(QFrame):
    """Thin index shell around the Python evidence tree."""

    def __init__(self, tree: QTreeView, parent=None):
        super().__init__(parent)
        self._tree = tree
        self._phase = 0.0
        self.setObjectName("FileEvidenceIndexShell")
        self.setAccessibleName("Python 文件证据索引")
        self.setAccessibleDescription("项目 Python 文件列表, 用于选择代码证据来源")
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
        label_font.setPointSize(8)
        label_font.setWeight(QFont.Weight.DemiBold)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_FAINT))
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
        self.setAccessibleDescription("等待项目 -> Python 文件 -> 行级证据")
        self.setToolTip("本地项目、Python 文件和选中行的代码证据路径")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_motion_source_route(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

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
            f"本地项目 -> {self._file} -> {focus}; {self._lines} 行, {self._symbols} 个入口"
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

        _paint_source_surface(painter, rect, fill_alpha=1, edge_alpha=4, phase=self._phase)
        _paint_signal_specks(
            painter,
            rect.adjusted(rect.width() * 0.48, 6.0, -12.0, -8.0),
            self._phase,
            count=4,
            tone=QColor(214, 232, 238),
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(rect.width() * 0.58, 5.0, -12.0, -7.0),
            self._phase + 0.52,
            density=2,
            tone="#D6E8EE",
            signal_alpha=2,
        )

        left = rect.left() + 17
        right = rect.right() - 17
        span = max(1.0, right - left)
        y = rect.center().y() - 2

        track = QLinearGradient(QPointF(left, y), QPointF(right, y))
        track.setColorAt(0.0, QColor(255, 255, 255, 0))
        track.setColorAt(0.25, QColor(255, 255, 255, 4))
        track.setColorAt(0.72, QColor(174, 231, 255, 4))
        track.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(track), 0.42))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        active_index = 2 if self._line else (1 if self._lines else 0)
        points = [QPointF(left + span * index / 2, y) for index in range(3)]
        if active_index > 0:
            active_x = points[active_index].x()
            sweep_x = left + max(1.0, active_x - left) * self._phase
            sweep = QLinearGradient(QPointF(max(left, sweep_x - 28.0), y), QPointF(sweep_x + 6.0, y))
            sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
            sweep.setColorAt(0.72, QColor(214, 232, 238, 10))
            sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(sweep), 0.42))
            painter.drawLine(QPointF(max(left, sweep_x - 28.0), y), QPointF(min(active_x, sweep_x + 6.0), y))
            _paint_signal_pixel(painter, QPointF(min(active_x, sweep_x), y), 1.1, QColor(214, 232, 238, 34))

        for index, point in enumerate(points):
            active = index == active_index
            size = 9.8 if active else 7.4
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active,
            )

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 15, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                self._LABELS[index],
            )

        meta_font = QFont()
        meta_font.setPointSize(7)
        meta_font.setBold(True)
        meta_font.setFamily("Menlo")
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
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
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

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
            f"{self._file}; {focus}; {self._lines} 行; {self._symbols} 个入口"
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
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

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
        label_font.setPointSize(8)
        label_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(header.left() + 27, header.top() + 4, 52, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "阅读",
        )

        file_text = self._file
        if len(file_text) > 34:
            file_text = "..." + file_text[-31:]
        painter.setPen(QColor(theme.FG_FAINT))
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

        pulse_x = header.left() + 16 + (header.width() - 32) * self._phase
        scan = QLinearGradient(QPointF(pulse_x - 46, header.bottom() - 1), QPointF(pulse_x + 46, header.bottom() - 1))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, QColor(255, 255, 255, 4))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(scan, 0.30))
        painter.drawLine(QPointF(pulse_x - 46, header.bottom() - 0.8), QPointF(pulse_x + 46, header.bottom() - 0.8))

        node_y = header.center().y()
        node_right = header.right() - 136
        active_index = 2 if self._line else (1 if self._lines else 0)
        for index in range(3):
            active = index == active_index
            x = node_right + index * 10
            size = 3.4 if active else 2.4
            painter.setPen(QPen(QColor(255, 255, 255, 18 if active else 7), 0.30))
            painter.setBrush(QColor(236, 240, 242, 18 if active else 7))
            painter.drawRect(QRectF(x - size / 2, node_y - size / 2, size, size))

        inner = rect.adjusted(7.0, 23.0, -7.0, -7.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.32))
        painter.drawLine(QPointF(inner.left(), inner.top()), QPointF(inner.right(), inner.top()))
        painter.drawLine(QPointF(inner.left(), inner.bottom()), QPointF(inner.right(), inner.bottom()))
        _paint_signal_specks(
            painter,
            inner.adjusted(inner.width() * 0.48, 14, -16, -14),
            self._phase,
            count=2,
            tone=QColor(214, 232, 238),
        )
        paint_twinkling_star_specks(
            painter,
            inner.adjusted(inner.width() * 0.52, 16.0, -20.0, -18.0),
            self._phase + 0.13,
            density=1,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            _wire_volume_rect(QPointF(inner.right() - 70, inner.top() + 58), 42),
            self._phase + 0.11,
            tone="#D6E8EE",
            alpha=1,
        )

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
        return True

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
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        _paint_source_surface(painter, rect, fill_alpha=1, edge_alpha=7, phase=phase)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(rect.width() * 0.58, 8.0, -16.0, -9.0),
            phase + 0.67,
            density=3,
            tone="#D6E8EE",
            signal_alpha=1,
        )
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
        self.setStyleSheet(f"CodePanel {{ background: {theme.BG}; }}")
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
        title = QLabel("代码证据")
        title.setStyleSheet("color: rgba(116,123,134,230); font-size: 10px; font-weight: 760;")
        self._file_label = QLabel("打开项目后自动载入第一份 Python 文件")
        self._file_label.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 720;")
        title_box.addWidget(title)
        title_box.addWidget(self._file_label)
        header_layout.addLayout(title_box, 1)

        self._route_strip = _CodeEvidenceRouteStrip()
        header_layout.addWidget(self._route_strip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._line_metric = QLabel("0 行")
        self._line_metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._line_metric.setMinimumWidth(58)
        self._line_metric.setMaximumHeight(30)
        self._line_metric.setStyleSheet(_metric_label_qss())
        self._symbol_metric = QLabel("0 个入口")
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
            header_layout.addWidget(metric, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(header)

        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setStyleSheet(
            "QSplitter::handle { background: rgba(255,255,255,12); }"
        )
        self._tree = QTreeView()
        self._tree.setAccessibleName("Python 文件证据树")
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(10)
        self._tree.setUniformRowHeights(True)
        self._tree.setAnimated(False)
        self._tree.setMinimumWidth(180)
        self._tree.setMaximumWidth(360)
        self._tree.setStyleSheet(
            "QTreeView { background: transparent; "
            "border: none; padding: 6px; color: rgba(242,242,247,218); }"
            f"QTreeView::item {{ padding: 0; height: 34px; }}"
            "QTreeView::item:hover { background: transparent; }"
            f"QTreeView::item:selected {{ background: transparent; color: {theme.FG}; }}"
            "QTreeView { show-decoration-selected: 0; }"
            "QTreeView::branch { background: transparent; image: none; border: none; }"
        )
        self._tree.setItemDelegate(_FileEvidenceTreeDelegate(self._tree))
        self._tree_shell = _FileEvidenceIndexShell(self._tree)

        self._code = CodeView()
        self._code.line_clicked.connect(self._on_line_clicked)
        self._code_shell = _CodeViewportShell(self._code)

        self._splitter.addWidget(self._tree_shell)
        self._splitter.addWidget(self._code_shell)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([230, 600])

        layout.addWidget(self._splitter, 100)

        self._empty_field = _CodeEvidenceIntakeField()
        layout.addWidget(self._empty_field)
        layout.addStretch(1)
        self._splitter.hide()

        self._project_root: Path | None = None
        self._current_file: Path | None = None
        self._fs_model: QFileSystemModel | None = None
        self._proxy: _PyOnlyProxy | None = None
        self._show_evidence_intake(
            "等待代码证据接入",
            "打开项目后，debrief 会把 Python 文件里的行级证据接成复盘路线，再沉淀理解线索和练习固化。",
        )

    def uses_code_evidence_plane(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_quiet_learning_editor_surface(self) -> bool:
        return self._code.uses_quiet_learning_editor_surface()

    def uses_micro_motion_details(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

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
        if self._reduced_motion:
            self._scene_timer.stop()
            return
        if not self._scene_timer.isActive():
            self._scene_timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._scene_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG))
        self._paint_code_evidence_plane(painter, rect.adjusted(18, 12, -18, -12))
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
        self._fs_model = QFileSystemModel(self)
        self._fs_model.setRootPath(str(root))
        self._fs_model.setNameFilters(["*.py"])
        self._fs_model.setNameFilterDisables(False)
        # 让文件夹排在文件前面
        from PySide6.QtCore import QDir
        self._fs_model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot
        )
        self._proxy = _PyOnlyProxy(self._fs_model, root)
        # SortFilterProxy 默认按文字字典序; QFileSystemModel 还有自己的 DirsFirst
        self._proxy.setDynamicSortFilter(True)
        self._tree.setModel(self._proxy)
        self._tree.setSortingEnabled(False)
        src_root_idx = self._fs_model.index(str(root))
        proxy_root_idx = self._proxy.mapFromSource(src_root_idx)
        self._tree.setRootIndex(proxy_root_idx)
        # 只显示第一列
        for col in range(1, self._fs_model.columnCount()):
            self._tree.setColumnHidden(col, True)
        self._tree.clicked.connect(self._on_tree_clicked)
        # 自动打开第一个 .py
        first = self._find_first_py(root)
        if first:
            self.open_file(first)
        else:
            self._show_evidence_intake(
                "这个项目暂未找到 Python 证据",
                f"{root.name} 里没有可载入的 .py 文件。拖入包含 Python 代码的项目后，行级证据会在这里接入复盘路线、理解线索和练习固化。",
                source=root.name,
                evidence="未发现 .py 文件",
                next_step="选择含 Python 代码的项目",
            )

    def _find_first_py(self, root: Path) -> Path | None:
        from ..engine.project_scanner import list_python_files
        files = list_python_files(root)
        return files[0] if files else None

    def _on_tree_clicked(self, proxy_idx: QModelIndex):
        if not self._proxy or not self._fs_model:
            return
        src_idx = self._proxy.mapToSource(proxy_idx)
        path = Path(self._fs_model.filePath(src_idx))
        if path.is_file() and path.suffix == ".py":
            self.open_file(path)

    def open_file(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            self._show_evidence_intake(
                "这份代码证据暂时无法读取",
                f"{path.name} 无法打开。保留项目路径后，可以换一份文件继续绑定行级复盘。",
                source=self._rel(path),
                evidence="读取被系统拒绝",
                next_step="选择另一份 Python 文件",
            )
            return
        self._current_file = path
        self._select_tree_path(path)
        self._empty_field.hide()
        self._splitter.setMaximumHeight(16777215)
        self._splitter.show()
        self._code.set_source(text)
        self._code.select_line(1)
        rel = self._rel(path)
        self._update_file_context(rel, text)
        self._update_focus_context(1)
        self.file_opened.emit(rel, 1)
        self.line_focused.emit(rel, 1, self._code.get_line_text(1))

    def _select_tree_path(self, path: Path) -> None:
        if not self._proxy or not self._fs_model:
            return
        src_idx = self._fs_model.index(str(path))
        proxy_idx = self._proxy.mapFromSource(src_idx)
        if not proxy_idx.isValid():
            return
        self._tree.setCurrentIndex(proxy_idx)
        selection = self._tree.selectionModel()
        if selection is not None:
            selection.select(
                proxy_idx,
                QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._tree.scrollTo(proxy_idx, QTreeView.ScrollHint.PositionAtCenter)

    def _on_line_clicked(self, line: int):
        if not self._current_file:
            return
        rel = self._rel(self._current_file)
        self._update_focus_context(line)
        self.line_focused.emit(rel, line, self._code.get_line_text(line))

    def _update_file_context(self, rel: str, text: str) -> None:
        metrics = _code_metrics(text)
        self._file_label.setText(rel)
        self._file_label.setToolTip(rel)
        self._line_metric.setText(f"{metrics['lines']} 行")
        symbol_label = f"{metrics['symbols']} 个入口"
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
            metrics = _code_metrics(self._code.toPlainText())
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
        evidence: str = "Python 文件 · 符号 · 行号",
        next_step: str = "选择项目或等待自动载入",
    ) -> None:
        self._current_file = None
        self._code.set_source("")
        self._empty_field.configure(title, body, source=source, evidence=evidence, next_step=next_step)
        self._empty_field.show()
        self._splitter.hide()
        self._splitter.setMaximumHeight(0)
        self._file_label.setText(title)
        self._file_label.setToolTip(body)
        self._line_metric.setText("0 行")
        self._line_metric.setToolTip("等待代码证据")
        self._symbol_metric.setText("0 个入口")
        self._symbol_metric.setToolTip("等待 Python 符号")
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

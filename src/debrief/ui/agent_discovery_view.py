"""Agent discovery = choose a project-memory source.

The surface is intentionally closer to a product web hero than a settings
screen: one cinematic source graph, quiet glass nodes, and a local project
drop fallback.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
    QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..engine.agent_discovery import AgentInfo, AgentProject
from ..engine.agent_profiles import profile_for_agent
from ..engine import project_namer
from . import theme
from .qt_lifecycle import schedule_owned_callback
from .debt_map import repair_order, score_from_project_index
from .project_intake_signal import ProjectIntakeSignal
from .visual_helpers import (
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_DIAGNOSIS_AXES = (
    ("path", "路径"),
    ("concept", "概念"),
    ("test", "测试"),
    ("arch", "架构"),
    ("dep", "依赖"),
)

_SOURCE_CELL_WIDTH = 1180
_SOURCE_CELL_HEIGHT = 180
_SOURCE_GLYPH_WIDTH = 246
_SOURCE_GLYPH_HEIGHT = 154
_SOURCE_ICON_COLUMN_WIDTH = 54
_SOURCE_ROW_ROUTE_LEFT = 150.0
_IDE_PROTOCOL_SIGNATURES = {"qoder", "zcode", "trae", "antigravity", "windsurf", "zed", "augment", "void", "pearai", "kiro"}
_TERMINAL_PROTOCOL_SIGNATURES = {"aider", "opencode", "gemini_cli", "crush", "amp", "amazon_q", "codebuff"}
_TASK_PROTOCOL_SIGNATURES = {"cline", "roo_code", "devin", "jules", "replit_agent", "junie", "factory_droid"}
_ASSIST_PROTOCOL_SIGNATURES = {"github_copilot", "tabnine", "sourcegraph_cody", "tabby", "supermaven", "blackbox"}
_EXTENSION_PROTOCOL_SIGNATURES = {"continue"}
_OPEN_PROTOCOL_SIGNATURES = {"openclaw", "openhands"}
_WEB_PROTOCOL_SIGNATURES = {"bolt", "lovable", "v0"}
_NAMED_PROTOCOL_SIGNATURES = (
    _IDE_PROTOCOL_SIGNATURES
    | _TERMINAL_PROTOCOL_SIGNATURES
    | _TASK_PROTOCOL_SIGNATURES
    | _ASSIST_PROTOCOL_SIGNATURES
    | _EXTENSION_PROTOCOL_SIGNATURES
    | _OPEN_PROTOCOL_SIGNATURES
    | _WEB_PROTOCOL_SIGNATURES
)


def _agent_accent(agent_id: str) -> str:
    return profile_for_agent(agent_id).accent


def _agent_blurb(agent: AgentInfo) -> str:
    return profile_for_agent(agent.id, agent.name).blurb


def _agent_code(agent_id: str) -> str:
    return profile_for_agent(agent_id).code


def _agent_family(agent_id: str) -> str:
    return profile_for_agent(agent_id).family


def _agent_family_label(agent_id: str) -> str:
    family = _agent_family(agent_id)
    return {
        "conversation": "MEMORY",
        "workspace": "WORKSPC",
        "terminal": "TERM",
        "extension": "EXT",
        "assistant": "ASSIST",
        "session": "SESSION",
        "web": "WEB",
        "generic": "AGENT",
    }.get(family, family.upper()[:8])


def _agent_signature_seed(agent_id: str) -> int:
    normalized = profile_for_agent(agent_id).id
    return sum((index + 1) * ord(ch) for index, ch in enumerate(normalized)) % 17


def _agent_has_named_protocol_signature(agent_id: str) -> bool:
    return profile_for_agent(agent_id).id in _NAMED_PROTOCOL_SIGNATURES


def _agent_avatar_palette(agent_id: str) -> tuple[str, str, str]:
    profile = profile_for_agent(agent_id)
    agent_id = profile.id
    if agent_id == "claude_code":
        return "#D64A3C", "#FFDCD6", "#5B1712"
    if agent_id == "codex":
        return "#5EA4FF", "#D8ECFF", "#102A4A"
    if agent_id == "cursor":
        return "#E7ECEF", "#FFFFFF", "#202326"
    if agent_id == "hermes":
        return "#A890FF", "#EEE8FF", "#2D244D"
    if agent_id in {"qoder", "zcode", "trae", "antigravity", "windsurf", "zed", "augment", "void", "pearai", "kiro"}:
        return profile.accent, "#F2F7FA", "#172022"
    if agent_id == "openclaw":
        return "#7BE0A0", "#DDFBE8", "#13351F"
    if profile.family == "terminal":
        return "#D8B978", "#FFF0C8", "#3B2A0E"
    if profile.family in {"agent", "assistant"}:
        return "#9EB9FF", "#E4ECFF", "#182A56"
    return profile.accent, "#F1F4F4", "#202324"


def _short_date(value: str) -> str:
    return value[:10] if value else "未记录"


def _latest_active(projects: list[AgentProject]) -> str:
    if not projects:
        return "暂无项目"
    latest = max((p.last_active for p in projects if p.last_active), default="")
    return f"最近 {_short_date(latest)}" if latest else "最近未记录"


def _agent_memory_queue(projects: list[AgentProject], *, limit: int = 3) -> list[dict[str, str]]:
    ordered = sorted(
        list(projects or []),
        key=lambda project: project.last_active or "",
        reverse=True,
    )
    if not ordered:
        return [{"state": "WAIT", "name": "等待项目", "date": "SOURCE"}]
    rows: list[dict[str, str]] = []
    for index, project in enumerate(ordered[:max(1, limit)]):
        state = "READY" if index == 0 else "MEM"
        rows.append({
            "state": state,
            "name": _clip_line(project.name or Path(project.path).name or "project", 18),
            "date": _short_date(project.last_active),
        })
    return rows


def _with_alpha(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _paint_agent_source_field(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 8,
    edge_alpha: int = 16,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(min(118, 26 + fill_alpha * 4 + (18 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field_wash.setColorAt(0.0, QColor(255, 255, 255, min(10, fill_alpha + (4 if active else 1))))
    field_wash.setColorAt(0.48, QColor(255, 255, 255, max(2, fill_alpha // 3)))
    field_wash.setColorAt(1.0, QColor(0, 0, 0, 16 if active else 10))
    painter.setBrush(QBrush(field_wash))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (8 if active else 0)), 0.52))
    painter.drawRect(rect)
    _paint_source_scan_spine(painter, rect, signal_alpha=max(2, edge_alpha - 4 + (4 if active else 0)))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 14,
    tone: str | QColor = theme.FG,
) -> None:
    tone_color = QColor(tone)
    bottom = QLinearGradient(
        QPointF(rect.left() + 12.0, rect.bottom() - 1.4),
        QPointF(rect.right() - 12.0, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(1, signal_alpha // 4)))
    bottom.setColorAt(0.76, _with_alpha(tone_color, max(1, signal_alpha // 3)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.38))
    painter.drawLine(
        QPointF(rect.left() + 12.0, rect.bottom() - 1.4),
        QPointF(rect.right() - 12.0, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.2, rect.top() + 13.0),
        QPointF(rect.left() + 2.2, rect.bottom() - 13.0),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.42, _with_alpha(tone_color, max(2, signal_alpha)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(QRectF(rect.left() + 2.2, rect.top() + 13.0, 0.56, max(1.0, rect.height() - 26.0)))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool = False,
    engaged: bool = False,
    tone: str | QColor = theme.FG,
) -> None:
    """Draw a crisp source-memory port used by entry, diagnosis, and repair surfaces."""
    tone_color = QColor(tone)
    if active or engaged:
        wash = QLinearGradient(port.topLeft(), port.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 7 if active else 4))
        wash.setColorAt(0.50, _with_alpha(tone_color, 5 if active else 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(5.0, max(2.4, port.width() * 0.24))
    frame_alpha = 58 if engaged else 40 if active else 22
    cross_alpha = 20 if engaged else 12 if active else 6
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_with_alpha(tone_color, frame_alpha), 0.42))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_with_alpha(tone_color, cross_alpha), 0.30))
    painter.drawLine(
        QPointF(port.left() + corner, port.center().y()),
        QPointF(port.right() - corner, port.center().y()),
    )
    painter.drawLine(
        QPointF(port.center().x(), port.top() + corner),
        QPointF(port.center().x(), port.bottom() - corner),
    )


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))


def _paint_micro_source_mark(
    painter: QPainter,
    origin: QPointF,
    *,
    width: float = 42.0,
    alpha: int = 34,
    tone: str | QColor = theme.FG,
) -> None:
    tone_color = QColor(tone)
    y = origin.y() + 8.0
    left = origin.x()
    right = origin.x() + width
    guide = QLinearGradient(QPointF(left, y), QPointF(right, y))
    guide.setColorAt(0.0, QColor(255, 255, 255, 0))
    guide.setColorAt(0.34, _with_alpha(tone_color, alpha))
    guide.setColorAt(0.66, _with_alpha(QColor(214, 232, 238), max(8, alpha - 10)))
    guide.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(guide), 0.30))
    painter.drawLine(QPointF(left + 2.0, y), QPointF(right - 2.0, y))

    for index, x in enumerate((left + 2.0, left + width * 0.50 - 3.0, right - 8.0)):
        port = QRectF(x, y - 3.0, 6.0 if index != 1 else 7.0, 6.0)
        port_alpha = alpha + 12 if index == 1 else alpha
        painter.setPen(QPen(_with_alpha(tone_color, port_alpha), 0.28))
        painter.drawRect(port)
        _paint_signal_pixel(
            painter,
            port.center(),
            0.76 if index == 1 else 0.62,
            _with_alpha(tone_color, min(110, port_alpha + 12)),
        )


def _paint_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    count: int = 18,
    tone: str | QColor = theme.FG,
) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    tone_color = QColor(tone)
    width = max(1, int(rect.width()))
    height = max(1, int(rect.height()))
    for index in range(max(0, count)):
        base_x = (index * 47 + 13) % width
        base_y = (index * 71 + 29) % height
        drift_x = math.sin(phase * 0.23 + index * 0.73) * 1.1
        drift_y = math.cos(phase * 0.19 + index * 0.41) * 0.8
        pulse = (1 + math.sin(phase * 0.82 + index * 1.17)) / 2
        alpha = 1 + int(pulse * 5)
        if index % 9 == 0:
            alpha += 2
        point = QPointF(rect.left() + base_x + drift_x, rect.top() + base_y + drift_y)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_with_alpha(tone_color, min(12, alpha)))
        painter.drawRect(QRectF(point.x(), point.y(), 1.0, 1.0))
        if pulse > 0.86 and index % 7 == 0:
            painter.setPen(QPen(_with_alpha(tone_color, 5), 0.24))
            painter.drawLine(QPointF(point.x() - 1.4, point.y()), QPointF(point.x() + 1.4, point.y()))
            painter.drawLine(QPointF(point.x(), point.y() - 1.4), QPointF(point.x(), point.y() + 1.4))
    painter.restore()


def _paint_field_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: QColor,
    length: float = 12.0,
    width: float = 0.62,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(color, width))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + length, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + length))
    painter.drawLine(QPointF(rect.right() - length, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + length))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - length), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + length, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - length, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - length))


def _paint_memory_route_field(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 224,
    edge_alpha: int = 12,
    surface_alpha: int = 255,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    surface = QColor(theme.BG_SURFACE)
    surface.setAlpha(max(0, min(255, surface_alpha)))
    painter.setBrush(surface)
    painter.drawRect(rect)

    fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
    top = QColor(theme.BG_ELEVATED)
    top.setAlpha(min(255, fill_alpha + (18 if active else 0)))
    mid = QColor(theme.BG_SURFACE)
    mid.setAlpha(min(255, fill_alpha + (12 if active else 0)))
    fill.setColorAt(0.0, top)
    fill.setColorAt(0.46, mid)
    fill.setColorAt(1.0, QColor(0, 0, 0, min(255, fill_alpha + (24 if active else 0))))
    painter.setBrush(QBrush(fill))
    painter.drawRect(rect)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (7 if active else 0)), 0.46))
    painter.drawRect(rect)
    _paint_field_brackets(
        painter,
        rect.adjusted(1.0, 1.0, -1.0, -1.0),
        color=QColor(247, 249, 251, 9 + (10 if active else 0)),
        length=11.0 if active else 7.0,
        width=0.48,
    )
    _paint_source_scan_spine(painter, rect, signal_alpha=7 + (5 if active else 0))


def _clip_line(text: str, limit: int) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip(" ,，。.;；:：/-") + "…"


_ACTIVATION_KEYS = {
    Qt.Key.Key_Return,
    Qt.Key.Key_Enter,
    Qt.Key.Key_Space,
}


_PIXEL_FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("10010", "10010", "10010", "11111", "00010", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    "/": ("00001", "00001", "00010", "00100", "01000", "10000", "10000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
}


def _pixel_text_size(text: str, scale: int = 2, gap: int = 1) -> QSize:
    value = str(text or "").upper()
    if not value:
        return QSize(0, 0)
    char_w = 5 * scale
    width = 0
    for char in value:
        width += (3 * scale if char == " " else char_w) + gap * scale
    width = max(0, width - gap * scale)
    return QSize(width, 7 * scale)


def _draw_pixel_text(
    painter: QPainter,
    point: QPointF,
    text: str,
    *,
    scale: int = 2,
    color: QColor | str = theme.FG_FAINT,
) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    x = int(point.x())
    y = int(point.y())
    for char in str(text or "").upper():
        if char == " ":
            x += 4 * scale
            continue
        glyph = _PIXEL_FONT.get(char)
        if glyph is None:
            x += 6 * scale
            continue
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    painter.drawRect(x + col * scale, y + row * scale, scale, scale)
        x += 6 * scale
    painter.restore()


def _draw_luminous_pixel_text(
    painter: QPainter,
    point: QPointF,
    text: str,
    *,
    scale: int,
    color: QColor,
) -> None:
    """Add a crisp edge light to display-scale pixel type without blur."""
    offset = max(1, scale // 4)
    shadow = QColor(theme.ACCENT)
    shadow.setAlpha(36)
    _draw_pixel_text(
        painter,
        QPointF(point.x(), point.y() + offset),
        text,
        scale=scale,
        color=shadow,
    )
    _draw_pixel_text(painter, point, text, scale=scale, color=color)

    text_size = _pixel_text_size(text, scale)
    highlight = color.lighter(120)
    highlight.setAlpha(min(255, max(96, color.alpha() + 32)))
    painter.save()
    painter.setClipRect(
        QRectF(
            point.x(),
            point.y(),
            text_size.width(),
            max(float(scale), text_size.height() * 0.42),
        )
    )
    _draw_pixel_text(painter, point, text, scale=scale, color=highlight)
    painter.restore()


class _PixelLabel(QFrame):
    """Crisp 5x7 status typography for machine-facing labels only."""

    def __init__(
        self,
        text: str,
        *,
        scale: int = 2,
        color: str = theme.FG_FAINT,
        parent=None,
    ):
        super().__init__(parent)
        self._text = str(text or "")
        self._scale = max(1, int(scale))
        self._color = QColor(color)
        self._lit = False
        self.setAccessibleName(self._text)
        self.setStyleSheet("background: transparent; border: none;")
        size = self._visual_size()
        self.setMinimumSize(size.width(), size.height())
        self.setMaximumHeight(size.height())
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        size = self._visual_size()
        if self._lit:
            return QSize(size.width() + 12, size.height() + 8)
        return size

    def _visual_size(self) -> QSize:
        size = _pixel_text_size(self._text, self._scale)
        extra = 2 if self.uses_luminous_pixel_title() else 0
        return QSize(size.width() + extra, size.height() + extra)

    def text(self) -> str:
        return self._text

    def set_text(self, text: str) -> None:
        self._text = str(text or "")
        self.setAccessibleName(self._text)
        self.set_lit(self._lit)

    def set_color(self, color: str | QColor) -> None:
        self._color = QColor(color)
        self.update()

    def set_lit(self, lit: bool) -> None:
        self._lit = bool(lit)
        size = self._visual_size()
        if self._lit:
            self.setMinimumSize(size.width() + 12, size.height() + 8)
            self.setMaximumHeight(size.height() + 8)
        else:
            self.setMinimumSize(size.width(), size.height())
            self.setMaximumHeight(size.height())
        self.updateGeometry()
        self.update()

    def uses_ide_lit_pixel_title(self) -> bool:
        return self._lit

    def uses_luminous_pixel_title(self) -> bool:
        return self._scale >= 3 or self._lit

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        origin = QPointF(0, 0)
        if self._lit:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            text_size = _pixel_text_size(self._text, self._scale)
            plate = QRectF(0.0, 0.0, text_size.width() + 12.0, text_size.height() + 8.0)
            wash = QLinearGradient(plate.topLeft(), plate.bottomRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 4))
            wash.setColorAt(0.44, QColor(255, 255, 255, 1))
            wash.setColorAt(1.0, QColor(0, 0, 0, 18))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(plate)
            top = QLinearGradient(QPointF(plate.left() + 2.0, plate.top() + 1.0), QPointF(plate.right() - 2.0, plate.top() + 1.0))
            top.setColorAt(0.0, QColor(255, 255, 255, 0))
            top.setColorAt(0.44, QColor(246, 248, 250, 20))
            top.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(top), 0.34))
            painter.drawLine(QPointF(plate.left() + 2.0, plate.top() + 1.0), QPointF(plate.right() - 2.0, plate.top() + 1.0))
            bottom = QLinearGradient(QPointF(plate.left() + 3.0, plate.bottom() - 1.0), QPointF(plate.right() - 3.0, plate.bottom() - 1.0))
            bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
            bottom.setColorAt(0.50, QColor(255, 255, 255, 8))
            bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(bottom), 0.28))
            painter.drawLine(QPointF(plate.left() + 3.0, plate.bottom() - 1.0), QPointF(plate.right() - 3.0, plate.bottom() - 1.0))
            origin = QPointF(6.0, 4.0)
        if self.uses_luminous_pixel_title():
            _draw_luminous_pixel_text(
                painter,
                origin,
                self._text,
                scale=self._scale,
                color=self._color,
            )
        else:
            _draw_pixel_text(painter, origin, self._text, scale=self._scale, color=self._color)
        painter.end()


class _SourceHeaderSymbol(QFrame):
    """Tiny Codex-style source mark for labels that should read as state, not copy."""

    def __init__(self, *, width: int = 58, color: str | QColor = theme.FG_FAINT, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(width, 18)
        self.setAccessibleName("debrief 入口源符号")
        self.setAccessibleDescription("用极简端口和路径表示 AI 开发记忆汇入复盘主干")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_codex_style_header_symbol(self) -> bool:
        return True

    def uses_minimal_source_mark(self) -> bool:
        return True

    def set_color(self, color: str | QColor) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_micro_source_mark(
            painter,
            QPointF(rect.left() + 1.0, rect.top() + 1.0),
            width=max(18.0, rect.width() - 2.0),
            alpha=max(18, min(74, self._color.alpha() or 38)),
            tone=self._color,
        )
        painter.end()


class _EntrySourceDock(QFrame):
    """Compact icon-only intake mark for the agent selection entry."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(168, 72)
        self.setAccessibleName("debrief 入口小图标组")
        self.setAccessibleDescription("用小型端口、路径和源符号代替大段入口文案")
        self.setStyleSheet("background: transparent; border: none;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(7)
        self._mark = _SourceHeaderSymbol(width=72, color=_with_alpha(theme.FG_FAINT, 54))
        layout.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

    def uses_compact_entry_icon_dock(self) -> bool:
        return True

    def uses_icon_only_entry_header(self) -> bool:
        return True

    def uses_minimal_source_mark(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 3))
        wash.setColorAt(0.44, QColor(214, 232, 238, 1))
        wash.setColorAt(1.0, QColor(0, 0, 0, 14))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)

        _paint_field_brackets(
            painter,
            rect.adjusted(1.0, 1.0, -1.0, -1.0),
            color=QColor(245, 248, 250, 13),
            length=9.0,
            width=0.44,
        )

        y = rect.bottom() - 17.0
        left = rect.left() + 15.0
        right = rect.right() - 15.0
        lane = QLinearGradient(QPointF(left, y), QPointF(right, y))
        lane.setColorAt(0.0, QColor(255, 255, 255, 0))
        lane.setColorAt(0.45, QColor(245, 248, 250, 13))
        lane.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lane), 0.32))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        for index, x in enumerate((left, rect.center().x(), right)):
            active = index == 1
            port = QRectF(x - 4.2, y - 4.2, 8.4, 8.4)
            _paint_source_port(
                painter,
                port,
                active=active,
                engaged=active,
                tone=QColor(245, 248, 250, 58 if active else 30),
            )
        painter.end()


class _EntryCopyBlock(QFrame):
    """Small debrief wordmark and entry description, kept below source-row weight."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(420)
        self.setMaximumWidth(660)
        self.setAccessibleName("debrief 入口说明")
        self.setAccessibleDescription("选择 Agent 前的 debrief 像素字标与复盘说明")
        self.setStyleSheet("background: transparent; border: none;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 1, 0, 0)
        layout.setSpacing(10)

        self._label = _PixelLabel("DEBRIEF", scale=8, color=_with_alpha(theme.FG, 222))
        layout.addWidget(self._label, 0, Qt.AlignmentFlag.AlignLeft)

        self._title = QLabel("把 AI 开发记忆接成\n可复盘知识图谱")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 760; "
            "background: transparent;"
        )
        layout.addWidget(self._title)

        self._body = QLabel("接入 Claude Code、Codex、Cursor 或本地项目，debrief 会把项目细节、知识负债和下一节课串成一条清晰路径。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%; background: transparent;"
        )
        layout.addWidget(self._body)
        layout.addStretch(1)

    def uses_compact_entry_copy(self) -> bool:
        return True

    def uses_restored_entry_label_and_description(self) -> bool:
        return True

    def uses_debrief_pixel_wordmark(self) -> bool:
        return True

    def uses_large_debrief_wordmark(self) -> bool:
        return True


class _Chip(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        border_alpha = {
            "accent": 86,
            "mint": 54,
            "amber": 48,
        }.get(tone, 34)
        color = theme.FG if tone == "accent" else theme.FG_DIM
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: transparent; "
            f"border: none; border-top: 1px solid rgba(255,255,255,{border_alpha}); "
            "border-bottom: 1px solid rgba(174,231,255,8); "
            f"padding: 2px 6px 2px 6px; font-size: 11px; }}"
        )


class _HeroSignalField(QFrame):
    """Minimal source graph for the discovery hero."""

    _SOURCE_NODES = (
        ("codex", 0.30, 0.34, 10.8),
        ("cursor", 0.66, 0.34, 10.8),
        ("local", 0.50, 0.68, 9.8),
    )
    _SOURCE_EDGES = ((0, 2), (1, 2))

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(560, 210)
        self.setMaximumHeight(248)
        self.setAccessibleName("AI 项目记忆源图谱")
        self.setAccessibleDescription("AI agent、IDE 轨迹和本地项目记忆汇入 debrief 可复盘知识图谱")
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        return QSize(640, 226)

    def uses_source_ports(self) -> bool:
        return True

    def uses_grazing_light_field(self) -> bool:
        return True

    def uses_micro_motion_details(self) -> bool:
        return True

    def uses_quiet_hero_signal_field(self) -> bool:
        return True

    def uses_minimal_hero_source_field(self) -> bool:
        return True

    def uses_minimal_hero_node_symbols(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.0035) % (math.pi * 2)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % (math.pi * 2)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        inner = rect.adjusted(14, 11, -14, -13)
        field_wash = QLinearGradient(inner.topLeft(), inner.bottomRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        field_wash.setColorAt(0.42, QColor(255, 255, 255, 0))
        field_wash.setColorAt(1.0, QColor(0, 0, 0, 4))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(inner.adjusted(inner.width() * 0.08, 2, -inner.width() * 0.08, -2))

        grazing_plane = QRectF(
            inner.left() + inner.width() * 0.16,
            inner.top() + inner.height() * 0.09,
            inner.width() * 0.68,
            inner.height() * 0.30,
        )
        grazing_wash = QLinearGradient(
            QPointF(grazing_plane.left(), grazing_plane.top()),
            QPointF(grazing_plane.right(), grazing_plane.bottom()),
        )
        grazing_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        grazing_wash.setColorAt(0.30, QColor(248, 250, 252, 2))
        grazing_wash.setColorAt(0.48, QColor(191, 211, 224, 1))
        grazing_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(grazing_wash))
        painter.drawRect(grazing_plane)

        side_plane = QRectF(
            inner.left() + inner.width() * 0.58,
            inner.top() + inner.height() * 0.12,
            inner.width() * 0.28,
            inner.height() * 0.48,
        )
        side_wash = QLinearGradient(side_plane.topLeft(), side_plane.bottomRight())
        side_wash.setColorAt(0.0, QColor(126, 174, 211, 0))
        side_wash.setColorAt(0.45, QColor(126, 174, 211, 1))
        side_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(side_wash))
        painter.drawRect(side_plane)

        top_edge = QLinearGradient(QPointF(inner.left(), inner.top()), QPointF(inner.right(), inner.top()))
        top_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_edge.setColorAt(0.18, QColor(255, 255, 255, 1))
        top_edge.setColorAt(0.52, QColor(255, 255, 255, 2))
        top_edge.setColorAt(0.86, QColor(174, 231, 255, 1))
        top_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_edge), 0.24))
        painter.drawLine(QPointF(inner.left(), inner.top() + 0.5), QPointF(inner.right(), inner.top() + 0.5))

        bottom_edge = QLinearGradient(QPointF(inner.left(), inner.bottom()), QPointF(inner.right(), inner.bottom()))
        bottom_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_edge.setColorAt(0.30, QColor(255, 255, 255, 1))
        bottom_edge.setColorAt(0.72, QColor(174, 231, 255, 1))
        bottom_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_edge), 0.22))
        painter.drawLine(QPointF(inner.left() + 8, inner.bottom() - 0.5), QPointF(inner.right() - 8, inner.bottom() - 0.5))

        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.24))
        corner = 18.0
        painter.drawLine(QPointF(inner.left(), inner.top() + 8), QPointF(inner.left(), inner.top() + corner))
        painter.drawLine(QPointF(inner.left(), inner.top()), QPointF(inner.left() + corner, inner.top()))
        painter.drawLine(QPointF(inner.right() - corner, inner.top()), QPointF(inner.right(), inner.top()))
        painter.drawLine(QPointF(inner.right(), inner.top() + 8), QPointF(inner.right(), inner.top() + corner))

        nodes: list[tuple[str, QPointF, float, float]] = []
        for index, (source_id, px, py, radius) in enumerate(self._SOURCE_NODES):
            drift = QPointF(
                math.sin(self._phase + index * 0.83) * 0.8,
                math.cos(self._phase * 0.76 + index * 0.61) * 0.6,
            )
            point = QPointF(
                inner.left() + inner.width() * px,
                inner.top() + inner.height() * py,
            ) + drift
            pulse = (1 + math.sin(self._phase + index * 0.8)) / 2
            nodes.append((source_id, point, radius, pulse))

        center = QPointF(inner.center().x(), inner.center().y() + 1.5)
        self._paint_debrief_agent_core(painter, center, min(inner.width() * 0.060, inner.height() * 0.24))

        horizon_y = inner.bottom() - 33
        horizon = QLinearGradient(QPointF(inner.left() + 20, horizon_y), QPointF(inner.right() - 20, horizon_y))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.18, QColor(255, 255, 255, 2))
        horizon.setColorAt(0.54, QColor(255, 255, 255, 7))
        horizon.setColorAt(0.82, QColor(174, 231, 255, 2))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizon), 0.30))
        painter.drawLine(QPointF(inner.left() + 20, horizon_y), QPointF(inner.right() - 20, horizon_y))

        for index, (start, end) in enumerate(self._SOURCE_EDGES):
            a = nodes[start][1]
            b = nodes[end][1]
            edge = QLinearGradient(a, b)
            edge.setColorAt(0.0, QColor(255, 255, 255, 0))
            edge.setColorAt(0.45, QColor(255, 255, 255, 2))
            edge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(edge), 0.24))
            painter.drawLine(a, b)

        for point in [node[1] for node in nodes]:
            bridge = QLinearGradient(point, center)
            bridge.setColorAt(0.0, QColor(255, 255, 255, 0))
            bridge.setColorAt(0.46, QColor(214, 232, 238, 2))
            bridge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(bridge), 0.22))
            painter.drawLine(point, center)

        for idx, (source_id, point, radius, pulse) in enumerate(nodes):
            active = source_id in {"codex", "cursor"}
            node_radius = radius + (pulse * 0.7 if active and not self._reduced_motion else 0)
            self._paint_source_aperture(
                painter,
                source_id,
                point,
                node_radius,
                active=active,
                phase=self._phase + idx * 0.21,
            )
            _paint_micro_source_mark(
                painter,
                QPointF(point.x() - 13.0, point.y() + node_radius + 1.2),
                width=26.0,
                alpha=28 if active else 18,
                tone=theme.FG_FAINT,
            )

        pulse_t = (self._phase / (math.pi * 2)) % 1.0
        line_y = inner.bottom() - 16
        left = inner.left() + 26
        right = inner.right() - 26
        pulse_x = left + (right - left) * pulse_t
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.26))
        painter.drawLine(QPointF(left, line_y), QPointF(right, line_y))
        painter.setPen(Qt.PenStyle.NoPen)
        _paint_signal_pixel(painter, QPointF(pulse_x, line_y), 1.0, QColor(242, 242, 247, 42))

        painter.end()

    def _paint_debrief_agent_core(self, painter: QPainter, center: QPointF, radius: float) -> None:
        pulse = 0.0 if self._reduced_motion else (1 + math.sin(self._phase * 0.9)) / 2
        core_rect = QRectF(center.x() - radius, center.y() - radius * 0.86, radius * 2, radius * 1.72)
        field = core_rect.adjusted(-radius * 1.18, -radius * 0.58, radius * 1.18, radius * 0.58)

        active_alpha = 5 + int(pulse * 2)
        wash = QLinearGradient(field.topLeft(), field.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, active_alpha))
        wash.setColorAt(0.42, QColor(255, 255, 255, 1))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(field)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.42))
        painter.drawRect(field.adjusted(1.0, 1.0, -1.0, -1.0))
        painter.setPen(QPen(QColor(255, 255, 255, 5), 0.32))
        painter.drawLine(QPointF(center.x() - radius * 1.58, center.y()), QPointF(center.x() + radius * 1.58, center.y()))

        _paint_source_port(painter, core_rect, active=True, engaged=True, tone=theme.FG)

        for index, angle in enumerate((0.12, 1.74, 3.34, 4.92)):
            signal_angle = angle + (0 if self._reduced_motion else self._phase * (0.06 + index * 0.012))
            point = QPointF(
                center.x() + math.cos(signal_angle) * radius * 1.16,
                center.y() + math.sin(signal_angle) * radius * 0.47,
            )
            _paint_signal_pixel(painter, point, 1.3, QColor(247, 249, 251, 25 + index * 3))

        _paint_micro_source_mark(
            painter,
            QPointF(center.x() - radius * 0.72, center.y() - 8.0),
            width=radius * 1.44,
            alpha=52,
            tone=theme.FG,
        )

    def _paint_source_aperture(
        self,
        painter: QPainter,
        source_id: str,
        center: QPointF,
        radius: float,
        *,
        active: bool,
        phase: float,
    ) -> None:
        """Draw the entry hero version of the agent source-cell aperture."""
        tone = QColor(
            {
                "local": "#D1D5D8",
                "review": "#E7EAEC",
            }.get(source_id, _agent_accent(source_id))
        )
        intensity = 0.54 if active else 0.28

        aperture = QRectF(
            center.x() - radius * 0.86,
            center.y() - radius * 0.86,
            radius * 1.72,
            radius * 1.72,
        )
        field = QRectF(
            center.x() - radius * 1.32,
            center.y() - radius * 1.08,
            radius * 2.64,
            radius * 2.16,
        )
        if active:
            wash = QLinearGradient(field.topLeft(), field.bottomRight())
            wash.setColorAt(0.0, _with_alpha(tone, int(3 + intensity * 5)))
            wash.setColorAt(0.46, QColor(255, 255, 255, int(1 + intensity * 2)))
            wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(field)

        _paint_source_port(
            painter,
            aperture,
            active=active,
            engaged=active,
            tone=tone,
        )

        inner = QRectF(
            center.x() - radius * 0.46,
            center.y() - radius * 0.46,
            radius * 0.92,
            radius * 0.92,
        )
        painter.setPen(QPen(QColor(255, 255, 255, int(4 + intensity * 9)), 0.30))
        painter.drawRect(inner)
        painter.setPen(QPen(_with_alpha(tone, int(12 + intensity * 34)), 0.38))
        painter.drawLine(QPointF(aperture.left() + 2.0, center.y()), QPointF(inner.left(), center.y()))
        painter.drawLine(QPointF(inner.right(), center.y()), QPointF(aperture.right() - 2.0, center.y()))

        signal_angle = phase * 0.72 - 0.34
        signal_point = QPointF(
            center.x() + math.cos(signal_angle) * radius * 0.66,
            center.y() + math.sin(signal_angle) * radius * 0.66,
        )
        _paint_signal_pixel(painter, signal_point, 1.2, QColor(248, 250, 252, int(28 + intensity * 40)))

        self._paint_source_sigil(painter, source_id, center, radius, phase, intensity)

    def _paint_source_sigil(
        self,
        painter: QPainter,
        source_id: str,
        center: QPointF,
        radius: float,
        phase: float,
        intensity: float,
    ) -> None:
        hot = QColor(246, 248, 250, int(48 + intensity * 74))
        dim = QColor(246, 248, 250, int(20 + intensity * 38))
        ghost = QColor(246, 248, 250, int(8 + intensity * 22))
        scale = radius / 16.0

        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 0.78))

        if source_id == "claude_code":
            nodes = [
                QPointF(
                    center.x() + math.cos(angle) * radius * 0.56,
                    center.y() + math.sin(angle) * radius * 0.42,
                )
                for angle in (-1.10, -0.20, 0.72, 2.18, 3.22)
            ]
            painter.setPen(QPen(ghost, 0.48))
            for index, node in enumerate(nodes):
                painter.drawLine(center, node)
                if index < len(nodes) - 1:
                    painter.drawLine(node, nodes[index + 1])
            painter.setPen(QPen(hot, 0.72))
            painter.drawLine(
                QPointF(center.x() - 2.9 * scale, center.y()),
                QPointF(center.x() + 2.9 * scale, center.y()),
            )
            painter.drawLine(
                QPointF(center.x(), center.y() - 2.7 * scale),
                QPointF(center.x(), center.y() + 2.7 * scale),
            )
            active_node = int((phase % (math.pi * 2)) / (math.pi * 2) * len(nodes)) % len(nodes)
            for index, node in enumerate(nodes):
                painter.setPen(QPen(hot if index == active_node else dim, 0.62))
                node_size = 2.0 if index == active_node else 1.5
                _paint_signal_pixel(painter, node, node_size, hot if index == active_node else dim)
        elif source_id == "codex":
            top = QPointF(center.x(), center.y() - radius * 0.58)
            right = QPointF(center.x() + radius * 0.56, center.y() - radius * 0.06)
            lower_right = QPointF(center.x() + radius * 0.32, center.y() + radius * 0.53)
            lower_left = QPointF(center.x() - radius * 0.32, center.y() + radius * 0.53)
            left = QPointF(center.x() - radius * 0.56, center.y() - radius * 0.06)
            spine = QPointF(center.x(), center.y() + radius * 0.14)
            facet = QPainterPath()
            facet.moveTo(top)
            facet.lineTo(right)
            facet.lineTo(lower_right)
            facet.lineTo(lower_left)
            facet.lineTo(left)
            facet.closeSubpath()
            painter.setPen(QPen(hot, 0.78))
            painter.drawPath(facet)
            painter.setPen(QPen(dim, 0.56))
            painter.drawLine(top, spine)
            painter.drawLine(left, spine)
            painter.drawLine(right, spine)
            painter.drawLine(spine, QPointF(center.x(), center.y() + radius * 0.52))
        elif source_id == "cursor":
            path = QPainterPath()
            path.moveTo(center.x() - radius * 0.50, center.y() - radius * 0.60)
            path.lineTo(center.x() + radius * 0.66, center.y() - radius * 0.04)
            path.lineTo(center.x() + radius * 0.12, center.y() + radius * 0.08)
            path.lineTo(center.x() + radius * 0.34, center.y() + radius * 0.58)
            path.lineTo(center.x() - radius * 0.12, center.y() + radius * 0.42)
            path.closeSubpath()
            painter.setPen(QPen(hot, 0.76))
            painter.drawPath(path)
            painter.setPen(QPen(dim, 0.52))
            painter.drawLine(
                QPointF(center.x() - radius * 0.26, center.y() - radius * 0.20),
                QPointF(center.x() + radius * 0.20, center.y() - radius * 0.06),
            )
            cursor_x = center.x() + radius * 0.58 + math.sin(phase) * 0.5
            painter.setPen(QPen(hot, 0.72))
            painter.drawLine(
                QPointF(cursor_x, center.y() + radius * 0.08),
                QPointF(cursor_x, center.y() + radius * 0.50),
            )
        elif source_id == "local":
            box = QRectF(
                center.x() - radius * 0.52,
                center.y() - radius * 0.40,
                radius * 1.04,
                radius * 0.78,
            )
            painter.setPen(QPen(hot, 0.70))
            painter.drawRect(box)
            painter.setPen(QPen(dim, 0.48))
            painter.drawLine(
                QPointF(box.left() + radius * 0.18, box.center().y()),
                QPointF(box.right() - radius * 0.18, box.center().y()),
            )
            painter.drawLine(
                QPointF(box.center().x(), box.top() + radius * 0.12),
                QPointF(box.center().x(), box.bottom() - radius * 0.12),
            )
            painter.setPen(QPen(ghost, 0.42))
            painter.drawLine(
                QPointF(box.left() + radius * 0.16, box.bottom() + radius * 0.18),
                QPointF(box.right() - radius * 0.16, box.bottom() + radius * 0.18),
            )
        elif source_id == "review":
            wave = QPainterPath()
            wave.moveTo(center.x() - radius * 0.58, center.y() + radius * 0.02)
            wave.cubicTo(
                center.x() - radius * 0.20,
                center.y() - radius * 0.44,
                center.x() + radius * 0.12,
                center.y() + radius * 0.42,
                center.x() + radius * 0.58,
                center.y() - radius * 0.02,
            )
            painter.setPen(QPen(hot, 0.70))
            painter.drawPath(wave)
            painter.setPen(QPen(dim, 0.52))
            for x in (-0.42, 0.0, 0.42):
                point = QPointF(
                    center.x() + radius * x,
                    center.y() + math.sin(phase + x) * radius * 0.18,
                )
                _paint_signal_pixel(painter, point, 1.7, dim)
        else:
            fallback = QRectF(
                center.x() - radius * 0.35,
                center.y() - radius * 0.35,
                radius * 0.70,
                radius * 0.70,
            )
            painter.drawRect(fallback)
            painter.setPen(QPen(dim, 0.56))
            painter.drawLine(
                QPointF(center.x() - radius * 0.56, center.y()),
                QPointF(center.x() + radius * 0.56, center.y()),
            )

        painter.restore()

class _AgentGlyph(QFrame):
    """Weightless source aperture for an AI memory provider."""

    def __init__(self, agent_id: str, parent=None):
        super().__init__(parent)
        self._agent_id = agent_id
        self._active = False
        self._hovered = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(320)
        self._timer.timeout.connect(self._advance_phase)
        self.setFixedSize(_SOURCE_GLYPH_WIDTH, _SOURCE_GLYPH_HEIGHT)
        self.setAccessibleName(f"{agent_id} AI 记忆源节点")
        self.setAccessibleDescription(
            "统一的 debrief 来源画像, 用点阵源栅格、边缘掠光黑场、单光源孔径台、"
            "背光孔径、高对比识别平面、协议签名、协议基因线、微型协议切片和校准线表示 agent 记忆入口"
        )
        self.setToolTip("source portrait")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_source_lattice(self) -> bool:
        return True

    def uses_grazing_light_field(self) -> bool:
        return True

    def uses_source_portrait(self) -> bool:
        return True

    def uses_reference_scale_source_portrait(self) -> bool:
        return True

    def uses_wire_volume_marker(self) -> bool:
        return True

    def uses_protocol_signature(self) -> bool:
        return True

    def uses_high_contrast_identity_plane(self) -> bool:
        return True

    def uses_signature_gene_lanes(self) -> bool:
        return True

    def uses_named_agent_protocol_signature(self) -> bool:
        return _agent_has_named_protocol_signature(self._agent_id)

    def uses_edge_lit_protocol_portrait(self) -> bool:
        return True

    def uses_dimensional_aperture_field(self) -> bool:
        return True

    def uses_protocol_rangefinder(self) -> bool:
        return True

    def uses_protocol_micro_tessellation(self) -> bool:
        return True

    def uses_edge_lit_signature_lens(self) -> bool:
        return True

    def uses_backlit_agent_aperture(self) -> bool:
        return True

    def uses_aperture_stage_lumen(self) -> bool:
        return True

    def uses_single_source_focus_beam(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_protocol_genome_weave(self) -> bool:
        return True

    def uses_source_recognition_plane(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_restrained_source_signature(self) -> bool:
        return True

    def uses_quiet_source_glyph_system(self) -> bool:
        return True

    def uses_premium_protocol_portrait(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = hovered
            self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.0025)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        code = _agent_code(self._agent_id)
        engaged = self._hovered or self.hasFocus()
        lift = engaged or self._active
        intensity = 0.16 if engaged else (0.13 if self._active else 0.075)

        shell = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        port = QRectF(shell.left() + 24.0, shell.top() + 32.0, 122.0, 72.0)
        center = QPointF(port.center().x(), port.center().y() - 0.4)
        label_size = _pixel_text_size(code, scale=1)
        label_x = shell.right() - label_size.width() - 6.0

        phase = self._phase
        if theme.reduce_motion_enabled():
            phase = 0.18

        outer = QRectF(shell.left() + 1.0, shell.top() + 2.0, shell.width() - 2.0, shell.height() - 8.0)
        base_field = QLinearGradient(outer.topLeft(), outer.bottomRight())
        base_field.setColorAt(0.0, QColor(255, 255, 255, 2 if lift else 1))
        base_field.setColorAt(0.40, QColor(255, 255, 255, 0))
        base_field.setColorAt(1.0, QColor(0, 0, 0, 6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(base_field))
        painter.drawRect(outer)
        paint_black_field_lumen(
            painter,
            outer.adjusted(1.0, 1.0, -1.0, -1.0),
            phase + _agent_signature_seed(self._agent_id) / 29.0,
            tone=_agent_accent(self._agent_id),
            intensity=0.018 + intensity * 0.040,
            upper_bias=0.21,
        )
        paint_twinkling_star_specks(
            painter,
            outer.adjusted(7.0, 6.0, -7.0, -8.0),
            phase + _agent_signature_seed(self._agent_id) / 19.0,
            density=1 if engaged else 0,
            tone=_agent_accent(self._agent_id),
            signal_alpha=1 if engaged else 0,
        )

        if engaged:
            self._paint_single_source_focus_beam(painter, port, center, intensity * 0.30, phase)
            self._paint_protocol_rangefinder(painter, port, center, intensity * 0.28, phase)
            self._paint_protocol_micro_tessellation(painter, outer, port, intensity * 0.16, phase)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        border = QColor(255, 255, 255, int(2 + intensity * 8))
        painter.setPen(QPen(border, 0.28))
        corner = 6.0
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        mid_y = center.y()
        main_lane = QLinearGradient(QPointF(port.left() + 8.0, mid_y), QPointF(port.right() - 8.0, mid_y))
        main_lane.setColorAt(0.0, QColor(255, 255, 255, 0))
        main_lane.setColorAt(0.44, QColor(246, 248, 250, int(1 + intensity * 4)))
        main_lane.setColorAt(0.54, _with_alpha(_agent_accent(self._agent_id), int(1 + intensity * 3)))
        main_lane.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(main_lane), 0.26))
        painter.drawLine(QPointF(port.left() + 8.0, mid_y), QPointF(port.right() - 8.0, mid_y))
        for y in (port.top() + 19.0, port.bottom() - 15.0):
            guide = QLinearGradient(QPointF(port.left() + 18.0, y), QPointF(port.right() - 18.0, y))
            guide.setColorAt(0.0, QColor(255, 255, 255, 0))
            guide.setColorAt(0.48, QColor(255, 255, 255, 1 if engaged else 0))
            guide.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(guide), 0.18))
            painter.drawLine(QPointF(port.left() + 18.0, y), QPointF(port.right() - 18.0, y))

        self._paint_backlit_agent_aperture(
            painter,
            shell,
            port,
            center,
            min(0.34, intensity * (0.48 if lift else 0.36)),
            phase,
        )
        if engaged:
            self._paint_protocol_genome_weave(painter, shell, port, min(0.12, intensity * 0.18), phase)

        if engaged:
            paint_rotating_wire_geometry(
                painter,
                QRectF(
                    port.right() - 25.0,
                    port.top() + 8.0,
                    19.0,
                    15.0,
                ),
                phase + _agent_signature_seed(self._agent_id) / 31.0,
                tone=QColor(246, 248, 250),
                alpha=1,
            )
            self._draw_protocol_signature(painter, port, intensity * 0.34, phase)

        family_text = _agent_family_label(self._agent_id)
        _draw_pixel_text(
            painter,
            QPointF(port.left() + 6.0, port.top() + 7.0),
            family_text,
            scale=1,
            color=QColor(247, 249, 251, int((14 if engaged else 8) + intensity * (14 if engaged else 8))),
        )

        if lift:
            sweep_t = phase % 1.0
            sweep_x = port.left() + 5 + (port.width() - 10) * sweep_t
            _paint_signal_pixel(
                painter,
                QPointF(sweep_x, port.center().y()),
                1.0 if engaged else 0.8,
                QColor(248, 250, 252, int((9 if engaged else 4) + intensity * (12 if engaged else 3))),
            )

        painter.save()
        painter.translate(center)
        sigil_scale = 1.16 if engaged else (1.08 if self._active else 1.0)
        painter.scale(sigil_scale, sigil_scale)
        painter.translate(-center)
        self._draw_protocol_sigil(painter, center, min(0.50, intensity))
        painter.restore()
        if engaged:
            self._paint_edge_lit_signature_lens(painter, port, center, intensity * 0.42, phase)

        handoff = QLinearGradient(QPointF(port.right() + 2.0, center.y() - 0.2), QPointF(label_x - 4, center.y() - 0.2))
        handoff.setColorAt(0.0, QColor(255, 255, 255, int(1 + intensity * 5)))
        handoff.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(handoff), 0.34))
        painter.drawLine(QPointF(port.right() + 2.0, center.y() - 0.2), QPointF(label_x - 4, center.y() - 0.2))
        _paint_signal_pixel(
            painter,
            QPointF(label_x - 4, center.y() - 0.2),
            1.0,
            QColor(245, 248, 250, int(5 + intensity * 14)),
        )

        code_box = QRectF(label_x - 5.0, center.y() - label_size.height() / 2 - 6.0, label_size.width() + 10.0, label_size.height() + 12.0)
        if engaged:
            painter.setPen(QPen(QColor(255, 255, 255, int(4 + intensity * 8)), 0.28))
            painter.setBrush(QColor(0, 0, 0, int(5 + intensity * 8)))
            painter.drawRect(code_box)
        _draw_pixel_text(
            painter,
            QPointF(label_x, center.y() - label_size.height() / 2),
            code,
            scale=1,
            color=QColor(247, 249, 251, int(58 + intensity * 42)),
        )

        rail_y = shell.bottom() - 5.0
        rail = QLinearGradient(QPointF(shell.left() + 5, rail_y), QPointF(shell.right() - 7, rail_y))
        rail.setColorAt(0.0, QColor(255, 255, 255, 0))
        rail.setColorAt(0.46, QColor(255, 255, 255, int(1 + intensity * 5)))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.36))
        painter.drawLine(QPointF(shell.left() + 5, rail_y), QPointF(shell.right() - 7, rail_y))
        if self._active:
            pulse = QLinearGradient(QPointF(shell.left() + 5, rail_y), QPointF(shell.right() - 6, rail_y))
            pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
            pulse.setColorAt(0.46, QColor(255, 255, 255, 4 if engaged else 2))
            pulse.setColorAt(0.55, QColor(255, 255, 255, 18 if engaged else 8))
            pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(pulse), 0.42 if engaged else 0.30))
            painter.drawLine(QPointF(shell.left() + 6, rail_y - 0.3), QPointF(shell.right() - 7, rail_y - 0.3))
        painter.end()

    def _paint_single_source_focus_beam(
        self,
        painter: QPainter,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        painter.save()

        band_rect = QRectF(
            port.left() + 13.0,
            center.y() - 16.0,
            port.width() - 26.0,
            32.0,
        )
        band = QLinearGradient(band_rect.topLeft(), band_rect.bottomRight())
        band.setColorAt(0.0, QColor(255, 255, 255, 0))
        band.setColorAt(0.32, QColor(246, 248, 250, int(8 + intensity * 18)))
        band.setColorAt(0.50, _with_alpha(accent, int(10 + intensity * 24)))
        band.setColorAt(0.68, QColor(246, 248, 250, int(5 + intensity * 12)))
        band.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(band))
        painter.drawRect(band_rect)

        field = QRectF(center.x() - 25.0, center.y() - 22.0, 50.0, 44.0)
        plate = QLinearGradient(field.topLeft(), field.bottomRight())
        plate.setColorAt(0.0, QColor(0, 0, 0, int(172 + intensity * 36)))
        plate.setColorAt(0.46, QColor(4, 5, 5, int(218 + intensity * 22)))
        plate.setColorAt(1.0, QColor(0, 0, 0, int(178 + intensity * 40)))
        painter.setBrush(QBrush(plate))
        painter.drawRect(field)

        _paint_field_brackets(
            painter,
            field.adjusted(0.5, 0.5, -0.5, -0.5),
            color=QColor(246, 248, 250, int(34 + intensity * 58)),
            length=8.4,
            width=0.48,
        )

        drift = 0.40 if theme.reduce_motion_enabled() else (phase + seed / 23.0) % 1.0
        scan_x = field.left() + field.width() * drift
        scan = QLinearGradient(QPointF(scan_x, field.top() + 2.0), QPointF(scan_x, field.bottom() - 2.0))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.45, _with_alpha(accent, int(28 + intensity * 54)))
        scan.setColorAt(0.62, QColor(246, 248, 250, int(18 + intensity * 34)))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(scan), 0.54))
        painter.drawLine(QPointF(scan_x, field.top() + 3.0), QPointF(scan_x, field.bottom() - 3.0))

        axis = QLinearGradient(QPointF(port.left() + 8.0, center.y()), QPointF(port.right() - 8.0, center.y()))
        axis.setColorAt(0.0, QColor(255, 255, 255, 0))
        axis.setColorAt(0.36, QColor(246, 248, 250, int(12 + intensity * 24)))
        axis.setColorAt(0.50, _with_alpha(accent, int(16 + intensity * 32)))
        axis.setColorAt(0.64, QColor(246, 248, 250, int(8 + intensity * 18)))
        axis.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(axis), 0.62))
        painter.drawLine(QPointF(port.left() + 8.0, center.y()), QPointF(port.right() - 8.0, center.y()))

        code = _agent_code(self._agent_id)
        code_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(field.center().x() - code_size.width() / 2, field.bottom() - code_size.height() - 5.0),
            code,
            scale=1,
            color=_with_alpha(theme.FG, int(64 + intensity * 70)),
        )
        painter.restore()

    def _paint_high_contrast_identity_plane(
        self,
        painter: QPainter,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        code = _agent_code(self._agent_id)
        family = _agent_family_label(self._agent_id)
        plane = QRectF(center.x() - 47.0, center.y() - 34.0, 94.0, 68.0)
        core = QRectF(center.x() - 31.0, center.y() - 25.0, 62.0, 50.0)

        painter.save()
        base = QLinearGradient(plane.topLeft(), plane.bottomRight())
        base.setColorAt(0.0, QColor(0, 0, 0, int(168 + intensity * 38)))
        base.setColorAt(0.42, QColor(4, 5, 5, int(214 + intensity * 24)))
        base.setColorAt(1.0, QColor(0, 0, 0, int(180 + intensity * 46)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(base))
        painter.drawRect(plane)

        light = QLinearGradient(QPointF(plane.left(), plane.top() + 5.0), QPointF(plane.right(), plane.top() + 5.0))
        light.setColorAt(0.0, QColor(255, 255, 255, 0))
        light.setColorAt(0.34, QColor(246, 248, 250, int(18 + intensity * 38)))
        light.setColorAt(0.54, _with_alpha(accent, int(18 + intensity * 44)))
        light.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(light), 0.72))
        painter.drawLine(QPointF(plane.left() + 6.0, plane.top() + 5.0), QPointF(plane.right() - 6.0, plane.top() + 5.0))

        floor = QLinearGradient(QPointF(plane.left(), plane.bottom() - 5.0), QPointF(plane.right(), plane.bottom() - 5.0))
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.42, _with_alpha(accent, int(10 + intensity * 28)))
        floor.setColorAt(0.68, QColor(246, 248, 250, int(8 + intensity * 22)))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.56))
        painter.drawLine(QPointF(plane.left() + 8.0, plane.bottom() - 5.0), QPointF(plane.right() - 8.0, plane.bottom() - 5.0))

        _paint_field_brackets(
            painter,
            plane.adjusted(1.0, 1.0, -1.0, -1.0),
            color=QColor(246, 248, 250, int(28 + intensity * 52)),
            length=9.4,
            width=0.48,
        )
        _paint_field_brackets(
            painter,
            core,
            color=_with_alpha(accent, int(22 + intensity * 42)),
            length=6.8,
            width=0.42,
        )

        painter.setPen(QPen(QColor(246, 248, 250, int(9 + intensity * 18)), 0.38))
        painter.drawLine(QPointF(port.left() + 8.0, center.y()), QPointF(plane.left(), center.y()))
        painter.drawLine(QPointF(plane.right(), center.y()), QPointF(port.right() - 8.0, center.y()))

        scan_t = 0.38 if theme.reduce_motion_enabled() else (phase + seed / 13.0) % 1.0
        scan_x = core.left() + core.width() * scan_t
        scan = QLinearGradient(QPointF(scan_x, core.top()), QPointF(scan_x, core.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.50, _with_alpha(accent, int(26 + intensity * 54)))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.52))
        painter.drawLine(QPointF(scan_x, core.top() + 2.0), QPointF(scan_x, core.bottom() - 2.0))

        base_bits = sum((index + 1) * ord(char) for index, char in enumerate(f"{profile_for_agent(self._agent_id).id}:{code}"))
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(9):
            x = plane.left() + 11.0 + index * 8.6
            bit = (base_bits >> index) & 0x07
            height = 4.0 + bit * 1.05
            top_y = plane.bottom() - 12.0 - height
            active = index == seed % 9
            painter.setBrush(_with_alpha(accent if active else theme.FG, int(20 + intensity * 30 + active * 34)))
            painter.drawRect(QRectF(x, top_y, 1.2, height))

        _draw_pixel_text(
            painter,
            QPointF(plane.left() + 7.0, plane.top() + 9.0),
            family[:7],
            scale=1,
            color=_with_alpha(theme.FG_FAINT, int(84 + intensity * 50)),
        )
        code_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(plane.right() - code_size.width() - 7.0, plane.bottom() - code_size.height() - 8.0),
            code,
            scale=1,
            color=_with_alpha(theme.FG, int(102 + intensity * 92)),
        )
        painter.restore()

    def _paint_aperture_stage_lumen(
        self,
        painter: QPainter,
        shell: QRectF,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        family = _agent_family(self._agent_id)
        painter.save()

        field = QRectF(port.left() + 7.0, port.top() + 6.0, port.width() - 14.0, port.height() - 12.0)
        beam_y = center.y() + math.sin(phase * math.tau * 0.48 + seed) * 1.6
        rear = QLinearGradient(QPointF(field.left(), beam_y - 20.0), QPointF(field.right(), beam_y + 18.0))
        rear.setColorAt(0.0, QColor(255, 255, 255, 0))
        rear.setColorAt(0.24, QColor(246, 248, 250, int(4 + intensity * 10)))
        rear.setColorAt(0.50, _with_alpha(accent, int(5 + intensity * 16)))
        rear.setColorAt(0.76, QColor(246, 248, 250, int(3 + intensity * 8)))
        rear.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(rear))
        painter.drawRect(field.adjusted(1.0, 11.0, -1.0, -11.0))

        span = min(port.width(), port.height()) * 0.30
        body = QPainterPath()
        if family == "workspace" or self._agent_id == "codex":
            body.moveTo(center.x(), center.y() - span * 0.92)
            body.lineTo(center.x() + span * 0.82, center.y() + span * 0.50)
            body.lineTo(center.x() - span * 0.82, center.y() + span * 0.50)
        elif family == "ide":
            body.moveTo(center.x() - span * 0.82, center.y() - span * 0.78)
            body.lineTo(center.x() + span * 0.92, center.y() - span * 0.10)
            body.lineTo(center.x() + span * 0.22, center.y() + span * 0.08)
            body.lineTo(center.x() + span * 0.58, center.y() + span * 0.82)
            body.lineTo(center.x() - span * 0.20, center.y() + span * 0.58)
        elif family == "terminal":
            body.addRect(QRectF(center.x() - span * 0.82, center.y() - span * 0.52, span * 1.64, span * 1.04))
        elif family == "open":
            body.moveTo(center.x() - span * 0.82, center.y() + span * 0.66)
            body.lineTo(center.x() - span * 0.10, center.y() + span * 0.05)
            body.lineTo(center.x() + span * 0.82, center.y() - span * 0.78)
            body.lineTo(center.x() + span * 0.66, center.y() + span * 0.74)
            body.lineTo(center.x() - span * 0.08, center.y() + span * 0.24)
        else:
            body.moveTo(center.x() - span * 0.82, center.y() - span * 0.10)
            body.cubicTo(
                center.x() - span * 0.66,
                center.y() - span * 0.86,
                center.x() + span * 0.62,
                center.y() - span * 0.78,
                center.x() + span * 0.82,
                center.y() - span * 0.08,
            )
            body.cubicTo(
                center.x() + span * 0.64,
                center.y() + span * 0.86,
                center.x() - span * 0.64,
                center.y() + span * 0.78,
                center.x() - span * 0.82,
                center.y() - span * 0.10,
            )
        body.closeSubpath()

        painter.setBrush(QColor(0, 0, 0, int(138 + intensity * 62)))
        painter.setPen(QPen(QColor(246, 248, 250, int(13 + intensity * 30)), 0.50))
        painter.drawPath(body)

        skin = QLinearGradient(
            QPointF(center.x() - span, center.y() - span * 0.84),
            QPointF(center.x() + span, center.y() + span * 0.34),
        )
        skin.setColorAt(0.0, QColor(255, 255, 255, 0))
        skin.setColorAt(0.44, QColor(246, 248, 250, int(7 + intensity * 18)))
        skin.setColorAt(0.62, _with_alpha(accent, int(5 + intensity * 16)))
        skin.setColorAt(1.0, QColor(255, 255, 255, 0))
        upper_edge = QPainterPath()
        upper_edge.moveTo(center.x() - span * 0.90, center.y() - span * 0.44)
        upper_edge.cubicTo(
            center.x() - span * 0.32,
            center.y() - span * 0.92,
            center.x() + span * 0.36,
            center.y() - span * 0.82,
            center.x() + span * 0.90,
            center.y() - span * 0.24,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(skin), 0.64))
        painter.drawPath(upper_edge)

        floor_y = center.y() + span * 0.82
        floor_span = min(62.0, port.width() * 0.38)
        floor = QLinearGradient(QPointF(center.x() - floor_span, floor_y), QPointF(center.x() + floor_span, floor_y))
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.36, QColor(246, 248, 250, int(9 + intensity * 20)))
        floor.setColorAt(0.52, _with_alpha(accent, int(10 + intensity * 22)))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.70))
        painter.drawLine(QPointF(center.x() - floor_span, floor_y), QPointF(center.x() + floor_span, floor_y))

        painter.setPen(QPen(QColor(246, 248, 250, int(4 + intensity * 11)), 0.36))
        for index, ratio in enumerate((0.18, 0.36, 0.64, 0.82)):
            x = field.left() + field.width() * ratio
            lean = math.sin(phase * math.tau * 0.62 + seed + index) * 1.2
            painter.drawLine(QPointF(x - 9.0, field.bottom() - 7.0), QPointF(center.x() + lean, center.y() + 2.0))

        for index, ratio in enumerate((0.20, 0.41, 0.62, 0.80)):
            t = (phase + ratio + seed * 0.013) % 1.0
            point = QPointF(
                center.x() - floor_span * 0.78 + floor_span * 1.56 * ratio,
                center.y() - 24.0 + 48.0 * t,
            )
            _paint_signal_pixel(
                painter,
                point,
                1.05 + (index % 2) * 0.35,
                _with_alpha(accent if index == seed % 4 else theme.FG, int(18 + intensity * 30)),
            )

        side = QLinearGradient(QPointF(shell.left() + 5.0, center.y()), QPointF(port.left() + 23.0, center.y()))
        side.setColorAt(0.0, QColor(255, 255, 255, 0))
        side.setColorAt(0.72, QColor(246, 248, 250, int(8 + intensity * 18)))
        side.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(side), 0.46))
        painter.drawLine(QPointF(shell.left() + 5.0, center.y()), QPointF(port.left() + 23.0, center.y()))
        painter.restore()

    def _paint_protocol_micro_tessellation(
        self,
        painter: QPainter,
        shell: QRectF,
        port: QRectF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        painter.save()

        field = QRectF(port.left() + 10.0, port.top() + 7.0, port.width() - 20.0, port.height() - 17.0)
        for index, ratio in enumerate((0.12, 0.34, 0.58, 0.81)):
            drift = math.sin(phase * math.tau * 0.53 + seed + index * 0.71) * 2.1
            x = field.left() + field.width() * ratio
            lane = QLinearGradient(QPointF(x - 18.0, field.top() + drift), QPointF(x + 24.0, field.bottom() - drift))
            lane.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane.setColorAt(0.42, _with_alpha(accent, int(7 + intensity * 15)))
            lane.setColorAt(0.60, QColor(246, 248, 250, int(5 + intensity * 12)))
            lane.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lane), 0.42))
            painter.drawLine(QPointF(x - 18.0, field.top() + drift), QPointF(x + 24.0, field.bottom() - drift))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(16):
            x_ratio = ((index * 29 + seed * 7) % 101) / 100
            y_ratio = ((index * 37 + seed * 5) % 89) / 88
            pulse = (1 + math.sin(phase * math.tau + seed * 0.41 + index * 0.62)) / 2
            if pulse < 0.10 and not (self._hovered or self.hasFocus()):
                continue
            point = QPointF(
                field.left() + field.width() * x_ratio,
                field.top() + field.height() * y_ratio,
            )
            _paint_signal_pixel(
                painter,
                point,
                0.9 + (index % 3) * 0.24 + pulse * 0.55,
                _with_alpha(accent if index % 4 == seed % 4 else theme.FG, int(12 + intensity * 20 + pulse * 24)),
            )

        shards = (
            (0.13, 0.22, 0.30, 0.15, 0.23, 0.36),
            (0.49, 0.18, 0.70, 0.28, 0.56, 0.40),
            (0.25, 0.70, 0.44, 0.60, 0.37, 0.83),
        )
        for index, (ax, ay, bx, by, cx, cy) in enumerate(shards):
            pulse = (1 + math.sin(phase * math.tau * 0.76 + seed + index)) / 2
            pane = QPainterPath()
            pane.moveTo(field.left() + field.width() * ax, field.top() + field.height() * ay)
            pane.lineTo(field.left() + field.width() * bx, field.top() + field.height() * by)
            pane.lineTo(field.left() + field.width() * cx, field.top() + field.height() * cy)
            pane.closeSubpath()
            painter.setBrush(_with_alpha(accent, int(2 + intensity * 5 + pulse * 5)))
            painter.setPen(QPen(QColor(246, 248, 250, int(6 + intensity * 10 + pulse * 8)), 0.34))
            painter.drawPath(pane)

        edge_y = shell.top() + 6.0 + (seed % 4) * 2.0
        edge = QLinearGradient(QPointF(shell.left() + 8.0, edge_y), QPointF(shell.right() - 8.0, edge_y))
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.36, _with_alpha(accent, int(5 + intensity * 13)))
        edge.setColorAt(0.64, QColor(246, 248, 250, int(4 + intensity * 8)))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(edge), 0.42))
        painter.drawLine(QPointF(shell.left() + 8.0, edge_y), QPointF(shell.right() - 8.0, edge_y))
        painter.restore()

    def _paint_protocol_genome_weave(
        self,
        painter: QPainter,
        shell: QRectF,
        port: QRectF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        field = QRectF(port.left() + 13.0, port.top() + 12.0, port.width() - 26.0, port.height() - 26.0)
        if field.width() < 48 or field.height() < 36:
            return

        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        samples = 18
        upper = QPainterPath()
        lower = QPainterPath()
        for index in range(samples + 1):
            t = index / samples
            x = field.left() + field.width() * t
            wave = math.sin((t * 2.0 + phase * 0.34 + seed * 0.017) * math.tau)
            taper = 0.45 + 0.55 * math.sin(t * math.pi)
            y_mid = field.center().y() + math.sin(phase * math.tau * 0.18 + seed) * 1.4
            y_a = y_mid + wave * field.height() * 0.22 * taper
            y_b = y_mid - wave * field.height() * 0.22 * taper
            if index == 0:
                upper.moveTo(QPointF(x, y_a))
                lower.moveTo(QPointF(x, y_b))
            else:
                upper.lineTo(QPointF(x, y_a))
                lower.lineTo(QPointF(x, y_b))

        upper_line = QLinearGradient(field.topLeft(), field.topRight())
        upper_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        upper_line.setColorAt(0.32, QColor(246, 248, 250, int(9 + intensity * 20)))
        upper_line.setColorAt(0.58, _with_alpha(accent, int(7 + intensity * 18)))
        upper_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(upper_line), 0.46))
        painter.drawPath(upper)

        lower_line = QLinearGradient(field.bottomLeft(), field.bottomRight())
        lower_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        lower_line.setColorAt(0.38, _with_alpha(accent, int(6 + intensity * 14)))
        lower_line.setColorAt(0.68, QColor(246, 248, 250, int(7 + intensity * 16)))
        lower_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lower_line), 0.42))
        painter.drawPath(lower)

        for index in range(3, samples, 3):
            t = index / samples
            x = field.left() + field.width() * t
            wave = math.sin((t * 2.0 + phase * 0.34 + seed * 0.017) * math.tau)
            taper = 0.45 + 0.55 * math.sin(t * math.pi)
            y_mid = field.center().y() + math.sin(phase * math.tau * 0.18 + seed) * 1.4
            y_a = y_mid + wave * field.height() * 0.22 * taper
            y_b = y_mid - wave * field.height() * 0.22 * taper
            pulse = (1 + math.sin(phase * math.tau + seed + index * 0.51)) / 2
            painter.setPen(QPen(QColor(246, 248, 250, int(6 + intensity * 14 + pulse * 9)), 0.34))
            painter.drawLine(QPointF(x, y_a), QPointF(x, y_b))
            _paint_signal_pixel(
                painter,
                QPointF(x, y_a if index % 2 else y_b),
                1.15 + pulse * 0.35,
                _with_alpha(accent if index % 2 else theme.FG, int(14 + intensity * 24 + pulse * 18)),
            )

        painter.setPen(QPen(QColor(246, 248, 250, int(5 + intensity * 10)), 0.32))
        painter.drawLine(QPointF(shell.left() + 8.0, field.center().y()), QPointF(field.left(), field.center().y()))
        painter.drawLine(QPointF(field.right(), field.center().y()), QPointF(shell.right() - 8.0, field.center().y()))
        painter.restore()

    def _paint_source_recognition_plane(
        self,
        painter: QPainter,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        plane = QRectF(center.x() - 43.0, center.y() - 30.0, 86.0, 60.0)
        inner = QRectF(center.x() - 28.0, center.y() - 22.0, 56.0, 44.0)

        painter.save()
        veil = QLinearGradient(plane.topLeft(), plane.bottomRight())
        veil.setColorAt(0.0, QColor(0, 0, 0, int(42 + intensity * 22)))
        veil.setColorAt(0.48, QColor(8, 10, 11, int(110 + intensity * 36)))
        veil.setColorAt(1.0, QColor(0, 0, 0, int(56 + intensity * 24)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(veil))
        painter.drawRect(plane)

        trace = QLinearGradient(plane.topLeft(), plane.topRight())
        trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        trace.setColorAt(0.26, QColor(246, 248, 250, int(10 + intensity * 20)))
        trace.setColorAt(0.52, _with_alpha(accent, int(12 + intensity * 24)))
        trace.setColorAt(0.78, QColor(246, 248, 250, int(7 + intensity * 15)))
        trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(trace), 0.56))
        painter.drawLine(QPointF(plane.left() + 5.0, plane.top() + 5.0), QPointF(plane.right() - 5.0, plane.top() + 5.0))
        painter.drawLine(QPointF(plane.left() + 8.0, plane.bottom() - 5.0), QPointF(plane.right() - 8.0, plane.bottom() - 5.0))

        _paint_field_brackets(
            painter,
            inner,
            color=QColor(246, 248, 250, int(28 + intensity * 44)),
            length=8.0,
            width=0.48,
        )

        scan_t = 0.42 if theme.reduce_motion_enabled() else (phase + seed / 17.0) % 1.0
        scan_x = inner.left() + inner.width() * scan_t
        scan = QLinearGradient(QPointF(scan_x, inner.top()), QPointF(scan_x, inner.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.46, _with_alpha(accent, int(18 + intensity * 36)))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.52))
        painter.drawLine(QPointF(scan_x, inner.top() + 3.0), QPointF(scan_x, inner.bottom() - 3.0))

        horizon_y = center.y() + math.sin(phase * math.tau * 0.34 + seed) * 1.3
        horizon = QLinearGradient(QPointF(plane.left() + 6.0, horizon_y), QPointF(plane.right() - 6.0, horizon_y))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.44, QColor(246, 248, 250, int(16 + intensity * 30)))
        horizon.setColorAt(0.58, _with_alpha(accent, int(12 + intensity * 26)))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizon), 0.62))
        painter.drawLine(QPointF(plane.left() + 6.0, horizon_y), QPointF(plane.right() - 6.0, horizon_y))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(7):
            value = ((seed + 2) * (index + 3)) % 9
            height = 3.0 + value * 0.92
            x = plane.left() + 12.0 + index * 8.8
            y = plane.bottom() - 13.0 - height
            alpha = int(12 + intensity * 22 + (index == seed % 7) * 28)
            painter.setBrush(_with_alpha(accent if index == seed % 7 else theme.FG, alpha))
            painter.drawRect(QRectF(x, y, 1.15, height))

        code = _agent_code(self._agent_id)
        mark_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(inner.right() - mark_size.width() - 3.0, inner.bottom() - mark_size.height() - 2.0),
            code,
            scale=1,
            color=_with_alpha(theme.FG, int(52 + intensity * 70)),
        )
        painter.restore()

    def _paint_edge_lit_signature_lens(
        self,
        painter: QPainter,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        lens = QRectF(center.x() - 24.0, center.y() - 21.0, 48.0, 42.0)
        guide = QColor(246, 248, 250, int(16 + intensity * 34))
        accent_line = _with_alpha(accent, int(14 + intensity * 32))
        painter.setPen(QPen(guide, 0.46))
        for offset in (0.0, 4.8):
            painter.drawLine(QPointF(lens.left() + offset, lens.top()), QPointF(lens.left() + 9.2 + offset, lens.top()))
            painter.drawLine(QPointF(lens.left(), lens.top() + offset), QPointF(lens.left(), lens.top() + 8.2 + offset))
            painter.drawLine(QPointF(lens.right() - 9.2 - offset, lens.bottom()), QPointF(lens.right() - offset, lens.bottom()))
            painter.drawLine(QPointF(lens.right(), lens.bottom() - 8.2 - offset), QPointF(lens.right(), lens.bottom() - offset))

        pulse = 0.24 if theme.reduce_motion_enabled() else (phase + seed / 23.0) % 1.0
        scan_y = lens.top() + lens.height() * pulse
        scan = QLinearGradient(QPointF(lens.left(), scan_y), QPointF(lens.right(), scan_y))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, accent_line)
        scan.setColorAt(0.66, QColor(246, 248, 250, int(12 + intensity * 26)))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.50))
        painter.drawLine(QPointF(lens.left(), scan_y), QPointF(lens.right(), scan_y))

        painter.setPen(QPen(_with_alpha(accent, int(8 + intensity * 18)), 0.38))
        painter.drawLine(QPointF(port.left() + 7.0, lens.top() + 6.0), QPointF(lens.left(), lens.top() + 6.0))
        painter.drawLine(QPointF(lens.right(), lens.bottom() - 6.0), QPointF(port.right() - 8.0, lens.bottom() - 6.0))
        for index, ratio in enumerate((0.18, 0.38, 0.62, 0.82)):
            x = lens.left() + lens.width() * ratio
            alpha = int(18 + intensity * 28 + (index == seed % 4) * 30)
            _paint_signal_pixel(painter, QPointF(x, lens.top() - 2.4), 1.4, QColor(246, 248, 250, alpha))
            _paint_signal_pixel(painter, QPointF(x, lens.bottom() + 2.4), 1.2, _with_alpha(accent, alpha))
        painter.restore()

    def _paint_dimensional_aperture_field(
        self,
        painter: QPainter,
        shell: QRectF,
        port: QRectF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        painter.save()
        paint_micro_scene_accents(
            painter,
            shell.adjusted(5.0, 5.0, -8.0, -10.0),
            phase + seed / 17.0,
            density=8,
            tone=accent,
            signal_alpha=int(4 + intensity * 6),
            wire_volume=False,
            scan=True,
        )

        edge_plane = QRectF(
            port.left() - 7.0,
            port.top() + port.height() * 0.18,
            port.width() + 13.0,
            port.height() * 0.52,
        )
        grazing = QLinearGradient(edge_plane.topLeft(), edge_plane.topRight())
        grazing.setColorAt(0.0, QColor(255, 255, 255, 0))
        grazing.setColorAt(0.26, QColor(246, 248, 250, int(5 + intensity * 12)))
        grazing.setColorAt(0.50, QColor(accent.red(), accent.green(), accent.blue(), int(4 + intensity * 10)))
        grazing.setColorAt(0.74, QColor(246, 248, 250, int(3 + intensity * 7)))
        grazing.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grazing))
        painter.drawRect(edge_plane)

        horizon_y = port.center().y() + math.sin(phase * math.tau + seed) * 1.5
        horizon = QLinearGradient(QPointF(port.left() + 4.0, horizon_y), QPointF(port.right() - 5.0, horizon_y))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.36, QColor(246, 248, 250, int(16 + intensity * 32)))
        horizon.setColorAt(0.50, QColor(accent.red(), accent.green(), accent.blue(), int(18 + intensity * 30)))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(horizon), 0.82))
        painter.drawLine(QPointF(port.left() + 4.0, horizon_y), QPointF(port.right() - 5.0, horizon_y))

        painter.setPen(QPen(QColor(246, 248, 250, int(5 + intensity * 12)), 0.42))
        left_anchor = QPointF(port.left() + 8.0, port.top() + 9.0)
        right_anchor = QPointF(port.right() - 10.0, port.bottom() - 10.0)
        for index, ratio in enumerate((0.22, 0.44, 0.66, 0.82)):
            y = port.top() + port.height() * ratio
            offset = math.sin(phase * math.tau * 0.68 + index + seed) * 1.8
            painter.drawLine(
                QPointF(left_anchor.x() + index * 3.4, y + offset),
                QPointF(right_anchor.x() - index * 4.0, y - offset * 0.42),
            )

        for index, ratio in enumerate((0.16, 0.40, 0.64, 0.88)):
            pulse = (1 + math.sin(phase * math.tau + seed + index * 0.9)) / 2
            point = QPointF(
                port.left() + port.width() * ratio,
                port.top() + 7.0 + (index % 2) * 9.0,
            )
            _paint_signal_pixel(
                painter,
                point,
                1.4 + pulse * 0.55,
                QColor(246, 248, 250, int(20 + intensity * 38 + pulse * 16)),
            )
        painter.restore()

    def _paint_backlit_agent_aperture(
        self,
        painter: QPainter,
        shell: QRectF,
        port: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        family = _agent_family(self._agent_id)
        painter.save()

        beam_rect = QRectF(
            port.left() + port.width() * 0.08,
            center.y() - port.height() * 0.20,
            port.width() * 0.84,
            port.height() * 0.40,
        )
        beam = QLinearGradient(beam_rect.topLeft(), beam_rect.topRight())
        beam.setColorAt(0.0, QColor(255, 255, 255, 0))
        beam.setColorAt(0.24, QColor(246, 248, 250, int(7 + intensity * 15)))
        beam.setColorAt(0.50, _with_alpha(accent, int(8 + intensity * 18)))
        beam.setColorAt(0.76, QColor(246, 248, 250, int(5 + intensity * 11)))
        beam.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(beam))
        painter.drawRect(beam_rect)

        sweep_y = center.y() + math.sin(phase * math.tau + seed * 0.2) * 2.4
        sweep = QLinearGradient(QPointF(port.left() + 8.0, sweep_y), QPointF(port.right() - 9.0, sweep_y))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.42, QColor(246, 248, 250, int(18 + intensity * 36)))
        sweep.setColorAt(0.52, _with_alpha(accent, int(14 + intensity * 31)))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(sweep), 0.72))
        painter.drawLine(QPointF(port.left() + 8.0, sweep_y), QPointF(port.right() - 9.0, sweep_y))

        span = min(port.width(), port.height()) * 0.36
        mark = QPainterPath()
        if self._agent_id == "codex" or family == "workspace":
            mark.moveTo(center.x(), center.y() - span * 0.78)
            mark.lineTo(center.x() + span * 0.72, center.y() - span * 0.08)
            mark.lineTo(center.x() + span * 0.39, center.y() + span * 0.66)
            mark.lineTo(center.x() - span * 0.39, center.y() + span * 0.66)
            mark.lineTo(center.x() - span * 0.72, center.y() - span * 0.08)
        elif family == "ide":
            tilt = -1 if seed % 2 else 1
            mark.moveTo(center.x() - span * 0.66, center.y() - span * 0.66)
            mark.lineTo(center.x() + span * 0.76, center.y() - span * 0.18 * tilt)
            mark.lineTo(center.x() + span * 0.18, center.y() + span * 0.02)
            mark.lineTo(center.x() + span * 0.52, center.y() + span * 0.68)
            mark.lineTo(center.x() - span * 0.18, center.y() + span * 0.46)
        elif family == "terminal":
            mark.moveTo(center.x() - span * 0.72, center.y() - span * 0.52)
            mark.lineTo(center.x() + span * 0.64, center.y() - span * 0.52)
            mark.lineTo(center.x() + span * 0.64, center.y() + span * 0.50)
            mark.lineTo(center.x() - span * 0.72, center.y() + span * 0.50)
        elif family == "open":
            mark.moveTo(center.x() - span * 0.68, center.y() + span * 0.54)
            mark.lineTo(center.x() - span * 0.08, center.y() - span * 0.05)
            mark.lineTo(center.x() + span * 0.70, center.y() - span * 0.72)
            mark.lineTo(center.x() + span * 0.60, center.y() + span * 0.62)
            mark.lineTo(center.x() - span * 0.08, center.y() + span * 0.18)
        else:
            mark.moveTo(center.x(), center.y() - span * 0.76)
            mark.lineTo(center.x() + span * 0.72, center.y())
            mark.lineTo(center.x(), center.y() + span * 0.72)
            mark.lineTo(center.x() - span * 0.72, center.y())
        mark.closeSubpath()

        painter.setPen(QPen(QColor(246, 248, 250, int(30 + intensity * 58)), 0.54))
        painter.setBrush(QColor(0, 0, 0, int(126 + intensity * 54)))
        painter.drawPath(mark)

        upper = QLinearGradient(
            QPointF(center.x() - span, center.y() - span * 0.70),
            QPointF(center.x() + span, center.y() + span * 0.10),
        )
        upper.setColorAt(0.0, QColor(255, 255, 255, 0))
        upper.setColorAt(0.56, QColor(246, 248, 250, int(7 + intensity * 18)))
        upper.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(upper), 0.54))
        painter.drawLine(
            QPointF(center.x() - span * 0.72, center.y() - span * 0.44),
            QPointF(center.x() + span * 0.70, center.y() + span * 0.34),
        )

        for index, offset in enumerate((-0.52, 0.0, 0.52)):
            point = QPointF(center.x() + span * offset, center.y() + span * 0.86)
            pulse = (1 + math.sin(phase * math.tau + seed + index * 0.74)) / 2
            _paint_signal_pixel(
                painter,
                point,
                1.2 + pulse * 0.5,
                _with_alpha(accent if index == seed % 3 else theme.FG, int(24 + intensity * 34 + pulse * 22)),
            )

        painter.setPen(QPen(QColor(246, 248, 250, int(8 + intensity * 16)), 0.38))
        painter.drawLine(QPointF(shell.left() + 10.0, center.y() - 18.0), QPointF(center.x() - span * 0.80, center.y() - 4.0))
        painter.drawLine(QPointF(center.x() + span * 0.82, center.y() + 4.0), QPointF(shell.right() - 10.0, center.y() + 18.0))
        painter.restore()

    def _paint_protocol_rangefinder(
        self,
        painter: QPainter,
        rect: QRectF,
        center: QPointF,
        intensity: float,
        phase: float,
    ) -> None:
        accent = QColor(_agent_accent(self._agent_id))
        seed = _agent_signature_seed(self._agent_id)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        frame = rect.adjusted(10.0, 8.0, -10.0, -8.0)
        drift = math.sin(phase * math.tau + seed * 0.31)
        scan_x = frame.left() + frame.width() * ((phase + seed / 19.0) % 1.0)
        scan_y = center.y() + drift * 4.2

        vertical = QLinearGradient(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))
        vertical.setColorAt(0.0, QColor(255, 255, 255, 0))
        vertical.setColorAt(0.46, _with_alpha(accent, int(10 + intensity * 24)))
        vertical.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(vertical), 0.46))
        painter.drawLine(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))

        horizontal = QLinearGradient(QPointF(frame.left(), scan_y), QPointF(frame.right(), scan_y))
        horizontal.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizontal.setColorAt(0.38, QColor(246, 248, 250, int(12 + intensity * 22)))
        horizontal.setColorAt(0.62, _with_alpha(accent, int(8 + intensity * 20)))
        horizontal.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizontal), 0.50))
        painter.drawLine(QPointF(frame.left(), scan_y), QPointF(frame.right(), scan_y))

        tick_alpha = int(22 + intensity * 48)
        painter.setPen(QPen(QColor(246, 248, 250, tick_alpha), 0.42))
        for ratio in (0.20, 0.38, 0.62, 0.80):
            x = frame.left() + frame.width() * ratio
            painter.drawLine(QPointF(x, center.y() - 3.4), QPointF(x, center.y() + 3.4))
        for ratio in (0.27, 0.50, 0.73):
            y = frame.top() + frame.height() * ratio
            painter.drawLine(QPointF(center.x() - 3.4, y), QPointF(center.x() + 3.4, y))

        painter.setPen(QPen(_with_alpha(accent, int(12 + intensity * 24)), 0.40))
        painter.drawLine(frame.topLeft(), QPointF(center.x() - 8.0, center.y() - 5.2))
        painter.drawLine(frame.bottomRight(), QPointF(center.x() + 8.0, center.y() + 5.2))

        painter.setPen(Qt.PenStyle.NoPen)
        for index, ratio in enumerate((0.14, 0.33, 0.58, 0.86)):
            wave = (1 + math.sin(phase * math.tau + seed + index * 0.73)) / 2
            point = QPointF(
                frame.left() + frame.width() * ratio,
                frame.bottom() - 4.0 - (index % 2) * 6.2,
            )
            _paint_signal_pixel(
                painter,
                point,
                1.15 + wave * 0.7,
                _with_alpha(accent, int(18 + intensity * 42 + wave * 20)),
            )
        painter.restore()

    def _paint_source_lattice(self, painter: QPainter, rect: QRectF, intensity: float, phase: float) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        base_alpha = int(7 + intensity * 15)
        for col in range(5):
            for row in range(3):
                x = rect.left() + 9.0 + col * 13.2
                y = rect.top() + 8.0 + row * 12.8
                shimmer = (1 + math.sin(phase * math.tau + col * 0.8 + row * 1.3)) / 2
                alpha = base_alpha + int(shimmer * (10 if self._hovered or self.hasFocus() else 4))
                _paint_signal_pixel(painter, QPointF(x, y), 1.45, QColor(246, 248, 250, alpha))
        gate_x = rect.right() - 8.2
        painter.setPen(QPen(QColor(246, 248, 250, int(12 + intensity * 28)), 0.5))
        painter.drawLine(QPointF(gate_x, rect.top() + 6.0), QPointF(gate_x, rect.bottom() - 6.0))
        painter.drawLine(QPointF(gate_x - 3.2, rect.center().y()), QPointF(gate_x + 3.2, rect.center().y()))
        painter.restore()

    def _draw_protocol_sigil(self, painter: QPainter, center: QPointF, intensity: float) -> None:
        """Draw a compact monochrome protocol mark for the source provider."""
        hot = QColor(246, 248, 250, int(146 + intensity * 92))
        dim = QColor(246, 248, 250, int(72 + intensity * 58))
        ghost = QColor(246, 248, 250, int(30 + intensity * 34))
        phase = 0.22 if theme.reduce_motion_enabled() else self._phase
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 1.0))
        self._draw_debrief_aperture_core(painter, center, intensity)

        if self._agent_id == "claude_code":
            nodes = [
                QPointF(center.x() + math.cos(angle) * 10.9, center.y() + math.sin(angle) * 8.1)
                for angle in (-1.10, -0.20, 0.72, 2.18, 3.22)
            ]
            weave = QPainterPath()
            weave.moveTo(nodes[4])
            weave.cubicTo(
                center.x() - 7.6,
                center.y() - 7.8,
                center.x() + 4.1,
                center.y() - 8.1,
                nodes[0].x(),
                nodes[0].y(),
            )
            weave.cubicTo(
                center.x() + 12.2,
                center.y() - 4.4,
                center.x() + 8.2,
                center.y() + 7.4,
                nodes[2].x(),
                nodes[2].y(),
            )
            painter.setPen(QPen(ghost, 0.62))
            painter.drawPath(weave)
            painter.setPen(QPen(dim, 0.62))
            for index, node in enumerate(nodes):
                painter.drawLine(center, node)
                if index < len(nodes) - 1:
                    painter.drawLine(node, nodes[index + 1])
            painter.setPen(QPen(hot, 0.9))
            painter.drawLine(QPointF(center.x() - 3.3, center.y()), QPointF(center.x() + 3.3, center.y()))
            painter.drawLine(QPointF(center.x(), center.y() - 3.1), QPointF(center.x(), center.y() + 3.1))
            _paint_signal_pixel(painter, center, 3.0, hot)
            active_node = int(phase * len(nodes)) % len(nodes)
            for index, node in enumerate(nodes):
                _paint_signal_pixel(
                    painter,
                    node,
                    2.6 if index == active_node else 1.9,
                    hot if index == active_node else dim,
                )
        elif self._agent_id == "codex":
            top = QPointF(center.x(), center.y() - 11.8)
            right = QPointF(center.x() + 11.2, center.y() - 1.2)
            lower_right = QPointF(center.x() + 6.4, center.y() + 10.8)
            lower_left = QPointF(center.x() - 6.4, center.y() + 10.8)
            left = QPointF(center.x() - 11.2, center.y() - 1.2)
            spine = QPointF(center.x(), center.y() + 3.0)
            facet = QPainterPath()
            facet.moveTo(top)
            facet.lineTo(right)
            facet.lineTo(lower_right)
            facet.lineTo(lower_left)
            facet.lineTo(left)
            facet.closeSubpath()
            painter.setPen(QPen(hot, 0.95))
            painter.drawPath(facet)
            painter.setPen(QPen(dim, 0.75))
            painter.drawLine(top, spine)
            painter.drawLine(left, spine)
            painter.drawLine(right, spine)
            painter.drawLine(spine, QPointF(center.x(), center.y() + 10.4))
            painter.setPen(QPen(ghost, 0.56))
            painter.drawLine(QPointF(center.x() - 5.8, center.y() - 6.2), QPointF(center.x() + 5.8, center.y() - 6.2))
            painter.drawLine(QPointF(center.x() - 8.0, center.y() + 3.2), QPointF(center.x() + 8.0, center.y() + 3.2))
            painter.setPen(QPen(hot, 0.82))
            painter.drawLine(QPointF(center.x() - 3.6, center.y() - 0.7), QPointF(center.x() - 0.8, center.y() + 2.1))
            painter.drawLine(QPointF(center.x() - 0.8, center.y() + 2.1), QPointF(center.x() - 3.6, center.y() + 4.9))
            painter.drawLine(QPointF(center.x() + 1.8, center.y() + 4.8), QPointF(center.x() + 5.0, center.y() - 0.8))
        elif self._agent_id == "cursor":
            path = QPainterPath()
            path.moveTo(center.x() - 10.0, center.y() - 11.8)
            path.lineTo(center.x() + 12.6, center.y() - 0.7)
            path.lineTo(center.x() + 1.8, center.y() + 1.5)
            path.lineTo(center.x() + 6.2, center.y() + 12.0)
            path.lineTo(center.x() - 2.2, center.y() + 8.4)
            path.lineTo(center.x() - 10.0, center.y() - 11.8)
            painter.drawPath(path)
            painter.setPen(QPen(dim, 0.8))
            painter.drawLine(QPointF(center.x() + 0.4, center.y() + 3.4), QPointF(center.x() + 10.6, center.y() + 12.8))
            painter.drawLine(QPointF(center.x() - 6.0, center.y() - 4.4), QPointF(center.x() + 3.8, center.y() - 1.4))
            prompt = QPainterPath()
            prompt.moveTo(center.x() - 13.2, center.y() + 9.2)
            prompt.cubicTo(
                center.x() - 6.0,
                center.y() + 5.8,
                center.x() + 1.2,
                center.y() + 8.8,
                center.x() + 9.8,
                center.y() + 5.4,
            )
            painter.setPen(QPen(ghost, 0.58))
            painter.drawPath(prompt)
            cursor_x = center.x() + 11.6 + math.sin(phase * math.tau) * 0.8
            painter.setPen(QPen(hot, 0.9))
            painter.drawLine(QPointF(cursor_x, center.y() + 1.8), QPointF(cursor_x, center.y() + 9.6))
        elif self._agent_id == "vscode":
            painter.drawLine(QPointF(center.x() - 11.7, center.y()), QPointF(center.x() - 2.9, center.y() - 9.5))
            painter.drawLine(QPointF(center.x() - 11.7, center.y()), QPointF(center.x() - 2.9, center.y() + 9.5))
            painter.drawLine(QPointF(center.x() - 2.9, center.y() - 9.5), QPointF(center.x() + 10.8, center.y() - 4.9))
            painter.drawLine(QPointF(center.x() - 2.9, center.y() + 9.5), QPointF(center.x() + 10.8, center.y() + 4.9))
            painter.drawLine(QPointF(center.x() + 10.8, center.y() - 4.9), QPointF(center.x() + 10.8, center.y() + 4.9))
            painter.setPen(QPen(dim, 0.75))
            painter.drawLine(QPointF(center.x() - 2.9, center.y() - 9.5), QPointF(center.x() - 2.9, center.y() + 9.5))
        elif self._agent_id == "hermes":
            spine = QPainterPath()
            spine.moveTo(center.x() - 10.8, center.y() - 2.0)
            spine.cubicTo(
                center.x() - 5.8,
                center.y() - 11.0,
                center.x() + 4.6,
                center.y() + 9.8,
                center.x() + 10.8,
                center.y() + 1.8,
            )
            painter.drawPath(spine)
            painter.setPen(QPen(dim, 0.75))
            painter.drawLine(QPointF(center.x() - 12.4, center.y() - 7.8), QPointF(center.x() + 11.6, center.y() - 7.8))
            painter.drawLine(QPointF(center.x() - 11.6, center.y() + 7.8), QPointF(center.x() + 12.4, center.y() + 7.8))
            painter.drawLine(QPointF(center.x() - 9.4, center.y() - 7.8), QPointF(center.x() - 5.8, center.y() - 2.0))
            painter.drawLine(QPointF(center.x() + 8.7, center.y() + 7.8), QPointF(center.x() + 5.2, center.y() + 2.0))
            painter.setPen(QPen(hot, 0.9))
            for point in (
                QPointF(center.x() - 12.4, center.y() - 7.8),
                QPointF(center.x() + 11.6, center.y() - 7.8),
                QPointF(center.x() - 11.6, center.y() + 7.8),
                QPointF(center.x() + 12.4, center.y() + 7.8),
            ):
                _paint_signal_pixel(painter, point, 2.2, hot)
        elif self._draw_named_protocol_signature(painter, center, hot, dim, ghost, phase):
            pass
        else:
            self._draw_family_signature(
                painter,
                center,
                _agent_family(self._agent_id),
                _agent_signature_seed(self._agent_id),
                hot,
                dim,
                ghost,
                phase,
            )
        painter.restore()

    def _draw_named_protocol_signature(
        self,
        painter: QPainter,
        center: QPointF,
        hot: QColor,
        dim: QColor,
        ghost: QColor,
        phase: float,
    ) -> bool:
        agent_id = profile_for_agent(self._agent_id).id
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if agent_id == "qoder":
            frame = QPainterPath()
            frame.moveTo(center.x() - 10.8, center.y() - 8.8)
            frame.lineTo(center.x() + 7.2, center.y() - 8.8)
            frame.lineTo(center.x() + 11.2, center.y() - 4.6)
            frame.lineTo(center.x() + 11.2, center.y() + 5.6)
            frame.lineTo(center.x() + 6.2, center.y() + 10.4)
            frame.lineTo(center.x() - 10.8, center.y() + 10.4)
            frame.closeSubpath()
            painter.setPen(QPen(hot, 0.92))
            painter.drawPath(frame)
            painter.setPen(QPen(dim, 0.68))
            painter.drawLine(QPointF(center.x() - 6.8, center.y() - 3.2), QPointF(center.x() + 5.8, center.y() - 3.2))
            painter.drawLine(QPointF(center.x() - 6.8, center.y() + 2.6), QPointF(center.x() + 2.2, center.y() + 2.6))
            tail_x = center.x() + 6.0 + math.sin(phase * math.tau) * 0.8
            painter.setPen(QPen(hot, 0.82))
            painter.drawLine(QPointF(tail_x - 2.6, center.y() + 6.2), QPointF(tail_x + 5.2, center.y() + 12.0))
            _paint_signal_pixel(painter, QPointF(center.x() + 7.2, center.y() - 8.8), 2.0, hot)
            _paint_signal_pixel(painter, QPointF(center.x() - 10.8, center.y() + 10.4), 1.8, dim)
            return True

        if agent_id == "zcode":
            painter.setPen(QPen(hot, 0.92))
            painter.drawLine(QPointF(center.x() - 12.2, center.y() - 9.2), QPointF(center.x() + 8.4, center.y() - 9.2))
            painter.drawLine(QPointF(center.x() + 8.4, center.y() - 9.2), QPointF(center.x() - 7.2, center.y() + 8.8))
            painter.drawLine(QPointF(center.x() - 7.2, center.y() + 8.8), QPointF(center.x() + 12.2, center.y() + 8.8))
            painter.setPen(QPen(dim, 0.66))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() - 2.6), QPointF(center.x() - 5.6, center.y() - 2.6))
            painter.drawLine(QPointF(center.x() + 5.4, center.y() + 2.2), QPointF(center.x() + 12.0, center.y() + 2.2))
            scan_y = center.y() - 6.0 + (0.5 + 0.5 * math.sin(phase * math.tau)) * 12.0
            _paint_signal_pixel(painter, QPointF(center.x() + 1.4, scan_y), 2.0, hot)
            return True

        if agent_id == "openclaw":
            trunk = QPointF(center.x() - 11.6, center.y() + 8.8)
            hub = QPointF(center.x() - 2.0, center.y() - 0.4)
            tips = (
                QPointF(center.x() + 10.4, center.y() - 10.0),
                QPointF(center.x() + 12.0, center.y() - 0.2),
                QPointF(center.x() + 8.4, center.y() + 10.2),
            )
            painter.setPen(QPen(hot, 0.88))
            painter.drawLine(trunk, hub)
            painter.setPen(QPen(dim, 0.64))
            for index, tip in enumerate(tips):
                painter.drawLine(hub, tip)
                active = index == int((phase % 1.0) * len(tips))
                _paint_signal_pixel(painter, tip, 2.3 if active else 1.8, hot if active else dim)
            painter.setPen(QPen(ghost, 0.52))
            painter.drawLine(QPointF(center.x() - 12.2, center.y() - 8.6), QPointF(center.x() + 6.8, center.y() - 8.6))
            _paint_signal_pixel(painter, trunk, 2.1, hot)
            return True

        if agent_id == "trae":
            apex = QPointF(center.x(), center.y() - 11.2)
            left = QPointF(center.x() - 12.2, center.y() + 10.4)
            right = QPointF(center.x() + 12.2, center.y() + 10.4)
            mid = QPointF(center.x(), center.y() + 1.4)
            painter.setPen(QPen(hot, 0.88))
            painter.drawLine(left, apex)
            painter.drawLine(apex, right)
            painter.drawLine(QPointF(center.x() - 5.7, center.y() + 0.8), QPointF(center.x() + 5.7, center.y() + 0.8))
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(left, mid)
            painter.drawLine(right, mid)
            runner = QPointF(
                center.x() - 9.0 + 18.0 * ((phase * 0.7) % 1.0),
                center.y() + 6.5,
            )
            _paint_signal_pixel(painter, runner, 2.0, hot)
            return True

        if agent_id == "windsurf":
            wave = QPainterPath()
            wave.moveTo(center.x() - 12.4, center.y() + 3.8)
            wave.cubicTo(center.x() - 6.6, center.y() - 8.8, center.x() - 0.8, center.y() + 8.8, center.x() + 5.4, center.y() - 2.6)
            wave.cubicTo(center.x() + 8.0, center.y() - 7.0, center.x() + 10.6, center.y() - 4.4, center.x() + 12.4, center.y() - 1.0)
            painter.setPen(QPen(hot, 0.88))
            painter.drawPath(wave)
            painter.setPen(QPen(dim, 0.60))
            painter.drawLine(QPointF(center.x() - 10.6, center.y() + 9.0), QPointF(center.x() + 11.4, center.y() + 9.0))
            _paint_signal_pixel(
                painter,
                QPointF(center.x() - 7.8 + 16.0 * ((phase * 0.62) % 1.0), center.y() - 1.2),
                1.9,
                hot,
            )
            return True

        if agent_id in {"zed", "augment", "void", "pearai", "kiro", "antigravity"}:
            seed = _agent_signature_seed(agent_id)
            tilt = -1 if seed % 2 else 1
            blade = QPainterPath()
            blade.moveTo(center.x() - 12.0, center.y() - 10.2)
            blade.lineTo(center.x() + 11.0, center.y() - 3.2 * tilt)
            blade.lineTo(center.x() + 2.8, center.y() + 1.2)
            blade.lineTo(center.x() + 8.4, center.y() + 10.8)
            blade.lineTo(center.x() - 2.4, center.y() + 7.6)
            blade.closeSubpath()
            painter.setPen(QPen(hot, 0.88))
            painter.drawPath(blade)
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(center.x() - 7.2, center.y() - 4.6), QPointF(center.x() + 4.8, center.y() - 1.0))
            painter.drawLine(QPointF(center.x() - 4.0, center.y() + 3.8), QPointF(center.x() + 7.2, center.y() + 6.6))
            lane_x = center.x() + 8.4 + math.sin(phase * math.tau + seed) * 0.9
            painter.setPen(QPen(hot, 0.74))
            painter.drawLine(QPointF(lane_x, center.y() - 0.6), QPointF(lane_x, center.y() + 9.6))
            _paint_signal_pixel(painter, QPointF(center.x() + 11.0, center.y() - 3.2 * tilt), 1.9, hot)
            _paint_signal_pixel(painter, QPointF(center.x() - 2.4, center.y() + 7.6), 1.7, dim)
            return True

        if agent_id in {"aider", "opencode", "gemini_cli", "crush", "amp", "amazon_q", "codebuff"}:
            seed = _agent_signature_seed(agent_id)
            painter.setPen(QPen(hot, 0.92))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() - 7.0), QPointF(center.x() - 5.0, center.y()))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() + 7.0), QPointF(center.x() - 5.0, center.y()))
            painter.setPen(QPen(dim, 0.68))
            widths = (17.2, 12.4, 20.0)
            for index, width in enumerate(widths):
                y = center.y() - 6.8 + index * 6.9
                end = center.x() - 0.4 + width - (seed % (index + 2))
                painter.drawLine(QPointF(center.x() - 0.4, y), QPointF(end, y))
                if index == seed % 3:
                    _paint_signal_pixel(painter, QPointF(end + 2.2, y), 1.9, hot)
            cursor_x = center.x() + 1.5 + 16.0 * ((phase + seed * 0.031) % 1.0)
            painter.setPen(QPen(hot, 0.72))
            painter.drawLine(QPointF(cursor_x, center.y() + 9.8), QPointF(cursor_x + 5.8, center.y() + 9.8))
            return True

        if agent_id in {"cline", "roo_code", "devin", "jules", "replit_agent", "junie", "factory_droid"}:
            seed = _agent_signature_seed(agent_id)
            spine = QPainterPath()
            spine.moveTo(center.x() - 11.4, center.y() + 5.4)
            spine.cubicTo(center.x() - 6.0, center.y() - 10.8, center.x() + 6.6, center.y() + 10.8, center.x() + 11.6, center.y() - 5.4)
            painter.setPen(QPen(hot, 0.88))
            painter.drawPath(spine)
            painter.setPen(QPen(dim, 0.60))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() - 6.2), QPointF(center.x() + 12.0, center.y() - 6.2))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() + 6.2), QPointF(center.x() + 12.0, center.y() + 6.2))
            painter.drawLine(QPointF(center.x() - 2.0, center.y() - 11.4), QPointF(center.x() - 2.0, center.y() + 11.4))
            for index, x in enumerate((-8.2, 0.0, 8.2)):
                y = center.y() + math.sin(phase * math.tau + seed + index) * 1.1
                _paint_signal_pixel(painter, QPointF(center.x() + x, y), 2.1 if index == seed % 3 else 1.7, hot if index == seed % 3 else dim)
            return True

        if agent_id in {"github_copilot", "tabnine", "sourcegraph_cody", "tabby", "supermaven", "blackbox"}:
            seed = _agent_signature_seed(agent_id)
            painter.setPen(QPen(hot, 0.82))
            for index, y in enumerate((-8.0, -1.0, 6.0)):
                start = QPointF(center.x() - 11.4, center.y() + y)
                end = QPointF(center.x() + 10.8 - index * 2.4, center.y() + y)
                painter.drawLine(start, end)
                _paint_signal_pixel(painter, QPointF(end.x() + 2.2, end.y()), 1.8, hot if index == seed % 3 else dim)
            painter.setPen(QPen(ghost, 0.52))
            painter.drawLine(QPointF(center.x() - 6.2, center.y() - 11.2), QPointF(center.x() - 6.2, center.y() + 10.4))
            painter.drawLine(QPointF(center.x() + 4.8, center.y() - 10.4), QPointF(center.x() + 4.8, center.y() + 9.4))
            return True

        if agent_id == "continue":
            slot = QRectF(center.x() - 9.8, center.y() - 8.2, 19.6, 16.4)
            painter.setPen(QPen(hot, 0.84))
            painter.drawRect(slot)
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(slot.left() - 4.2, center.y()), QPointF(slot.left(), center.y()))
            painter.drawLine(QPointF(slot.right(), center.y()), QPointF(slot.right() + 4.2, center.y()))
            painter.drawLine(QPointF(center.x() - 3.8, slot.top() - 4.0), QPointF(center.x() - 3.8, slot.top()))
            painter.drawLine(QPointF(center.x() + 3.8, slot.bottom()), QPointF(center.x() + 3.8, slot.bottom() + 4.0))
            packet_x = slot.left() + slot.width() * ((phase * 0.7) % 1.0)
            _paint_signal_pixel(painter, QPointF(packet_x, center.y()), 1.8, hot)
            return True

        if agent_id == "openhands":
            trunk = QPointF(center.x() - 11.0, center.y() + 8.8)
            hub = QPointF(center.x() - 2.2, center.y() - 0.2)
            painter.setPen(QPen(hot, 0.86))
            painter.drawLine(trunk, hub)
            painter.setPen(QPen(dim, 0.62))
            for index, point in enumerate((
                QPointF(center.x() + 10.2, center.y() - 9.0),
                QPointF(center.x() + 11.6, center.y() + 0.8),
                QPointF(center.x() + 6.4, center.y() + 10.8),
                QPointF(center.x() - 7.4, center.y() - 8.6),
            )):
                painter.drawLine(hub, point)
                _paint_signal_pixel(painter, point, 1.9 if index != 3 else 1.5, hot if index == 0 else dim)
            _paint_signal_pixel(painter, trunk, 2.0, hot)
            return True

        if agent_id in {"bolt", "lovable", "v0"}:
            seed = _agent_signature_seed(agent_id)
            painter.setPen(QPen(hot, 0.88))
            path = QPainterPath()
            path.moveTo(center.x() - 11.4, center.y() + 8.4)
            path.lineTo(center.x() - 3.6, center.y() - 8.6)
            path.lineTo(center.x() + 1.6, center.y() + 0.6)
            path.lineTo(center.x() + 11.4, center.y() - 7.4)
            painter.drawPath(path)
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() - 10.0), QPointF(center.x() + 12.0, center.y() - 10.0))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() + 10.0), QPointF(center.x() + 12.0, center.y() + 10.0))
            pulse = QPointF(
                center.x() - 8.0 + 16.0 * ((phase + seed * 0.017) % 1.0),
                center.y() + 4.8,
            )
            _paint_signal_pixel(painter, pulse, 1.9, hot)
            return True

        return False

    def _draw_family_signature(
        self,
        painter: QPainter,
        center: QPointF,
        family: str,
        seed: int,
        hot: QColor,
        dim: QColor,
        ghost: QColor,
        phase: float,
    ) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if family == "ide":
            tilt = -1 if seed % 2 else 1
            blade = QPainterPath()
            blade.moveTo(center.x() - 12.0, center.y() - 10.6)
            blade.lineTo(center.x() + 11.8, center.y() - 2.4 * tilt)
            blade.lineTo(center.x() + 3.0, center.y() + 1.6)
            blade.lineTo(center.x() + 7.8, center.y() + 11.6)
            blade.lineTo(center.x() - 1.7, center.y() + 7.2)
            blade.closeSubpath()
            painter.setPen(QPen(hot, 0.92))
            painter.drawPath(blade)
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(center.x() - 6.6, center.y() - 4.0), QPointF(center.x() + 4.8, center.y() - 1.0))
            cursor_x = center.x() + 10.2 + math.sin(phase * math.tau + seed) * 0.7
            painter.drawLine(QPointF(cursor_x, center.y() + 2.0), QPointF(cursor_x, center.y() + 10.2))
        elif family == "terminal":
            painter.setPen(QPen(hot, 0.95))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() - 7.0), QPointF(center.x() - 5.0, center.y()))
            painter.drawLine(QPointF(center.x() - 12.0, center.y() + 7.0), QPointF(center.x() - 5.0, center.y()))
            painter.setPen(QPen(dim, 0.78))
            painter.drawLine(QPointF(center.x() - 1.6, center.y() + 7.2), QPointF(center.x() + 10.8, center.y() + 7.2))
            painter.drawLine(QPointF(center.x() - 1.6, center.y() - 0.2), QPointF(center.x() + 5.8, center.y() - 0.2))
            _paint_signal_pixel(painter, QPointF(center.x() + 12.4, center.y() + 7.2), 2.1, hot)
        elif family == "open":
            painter.setPen(QPen(hot, 0.88))
            trunk = QPointF(center.x() - 11.2, center.y() + 7.8)
            fork = QPointF(center.x() - 1.6, center.y() - 0.4)
            painter.drawLine(trunk, fork)
            for point in (
                QPointF(center.x() + 10.6, center.y() - 9.4),
                QPointF(center.x() + 12.0, center.y() + 1.2),
                QPointF(center.x() + 5.8, center.y() + 11.0),
            ):
                painter.drawLine(fork, point)
                _paint_signal_pixel(painter, point, 2.0 + (seed % 3) * 0.2, dim)
            _paint_signal_pixel(painter, trunk, 2.2, hot)
        elif family in {"agent", "generic"}:
            spine = QPainterPath()
            spine.moveTo(center.x() - 11.6, center.y() + 5.4)
            spine.cubicTo(center.x() - 6.0, center.y() - 10.6, center.x() + 6.8, center.y() + 11.0, center.x() + 11.8, center.y() - 5.4)
            painter.setPen(QPen(hot, 0.88))
            painter.drawPath(spine)
            painter.setPen(QPen(dim, 0.60))
            painter.drawLine(QPointF(center.x() - 11.6, center.y() - 5.8), QPointF(center.x() + 11.6, center.y() - 5.8))
            painter.drawLine(QPointF(center.x() - 11.6, center.y() + 5.8), QPointF(center.x() + 11.6, center.y() + 5.8))
            for index, x in enumerate((-8.4, 0.0, 8.4)):
                offset = math.sin(phase * math.tau + seed + index) * 1.0
                _paint_signal_pixel(painter, QPointF(center.x() + x, center.y() + offset), 1.9, hot if index == seed % 3 else dim)
        elif family == "assistant":
            painter.setPen(QPen(hot, 0.86))
            for index, y in enumerate((-8.2, -1.0, 6.2)):
                start = QPointF(center.x() - 11.2, center.y() + y)
                end = QPointF(center.x() + 10.8 - index * 2.2, center.y() + y)
                painter.drawLine(start, end)
                _paint_signal_pixel(painter, QPointF(end.x() + 2.2, end.y()), 1.8, hot if index == seed % 3 else dim)
            painter.setPen(QPen(ghost, 0.52))
            painter.drawLine(QPointF(center.x() - 6.4, center.y() - 11.2), QPointF(center.x() - 6.4, center.y() + 10.4))
        elif family == "extension":
            painter.setPen(QPen(hot, 0.86))
            slot = QRectF(center.x() - 9.8, center.y() - 8.2, 19.6, 16.4)
            painter.drawRect(slot)
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(slot.left() - 4.2, center.y()), QPointF(slot.left(), center.y()))
            painter.drawLine(QPointF(slot.right(), center.y()), QPointF(slot.right() + 4.2, center.y()))
            painter.drawLine(QPointF(center.x() - 3.8, slot.top() - 4.0), QPointF(center.x() - 3.8, slot.top()))
            painter.drawLine(QPointF(center.x() + 3.8, slot.bottom()), QPointF(center.x() + 3.8, slot.bottom() + 4.0))
        elif family == "web":
            painter.setPen(QPen(hot, 0.86))
            painter.drawLine(QPointF(center.x() - 11.4, center.y() + 7.4), QPointF(center.x() - 3.8, center.y() - 7.8))
            painter.drawLine(QPointF(center.x() - 3.8, center.y() - 7.8), QPointF(center.x() + 1.8, center.y() + 0.8))
            painter.drawLine(QPointF(center.x() + 1.8, center.y() + 0.8), QPointF(center.x() + 11.4, center.y() - 6.8))
            painter.setPen(QPen(dim, 0.62))
            painter.drawLine(QPointF(center.x() - 11.4, center.y() - 10.0), QPointF(center.x() + 11.4, center.y() - 10.0))
            painter.drawLine(QPointF(center.x() - 11.4, center.y() + 10.0), QPointF(center.x() + 11.4, center.y() + 10.0))
        else:
            fallback = QRectF(center.x() - 7.0, center.y() - 7.0, 14.0, 14.0)
            painter.setPen(QPen(hot, 0.82))
            painter.drawRect(fallback)
            painter.setPen(QPen(dim, 0.70))
            painter.drawLine(QPointF(center.x() - 11, center.y()), QPointF(center.x() + 11, center.y()))
            painter.drawLine(QPointF(center.x(), center.y() - 11), QPointF(center.x(), center.y() + 11))

    def _draw_protocol_signature(self, painter: QPainter, rect: QRectF, intensity: float, phase: float) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        seed = _agent_signature_seed(self._agent_id)
        family = _agent_family(self._agent_id)
        code = _agent_code(self._agent_id)
        base = sum((index + 3) * ord(char) for index, char in enumerate(f"{family}:{code}:{seed}"))
        left = rect.right() - 38.0
        bottom = rect.bottom() - 11.0
        hot = QColor(246, 248, 250, int(30 + intensity * 62))
        dim = QColor(246, 248, 250, int(12 + intensity * 26))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(7):
            bit = (base >> index) & 0x07
            height = 2.0 + bit * 1.35
            shimmer = 0.0 if theme.reduce_motion_enabled() else math.sin(phase * math.tau + seed + index * 0.7)
            x = left + index * 4.6
            y = bottom - height + shimmer * 0.55
            painter.setBrush(hot if index == seed % 7 else dim)
            painter.drawRect(QRectF(x, y, 1.3, height))

        lane_y = rect.top() + 7.5 + (seed % 5) * 2.6
        painter.setPen(QPen(QColor(246, 248, 250, int(10 + intensity * 18)), 0.42))
        painter.drawLine(QPointF(rect.right() - 44.0, lane_y), QPointF(rect.right() - 11.0, lane_y))
        packet_t = 0.24 if theme.reduce_motion_enabled() else (phase + seed * 0.041) % 1.0
        packet_x = rect.right() - 44.0 + 33.0 * packet_t
        _paint_signal_pixel(painter, QPointF(packet_x, lane_y), 1.55, hot)
        painter.restore()

    def _draw_debrief_aperture_core(self, painter: QPainter, center: QPointF, intensity: float) -> None:
        """Shared Debrief source core behind every provider-specific sigil."""
        painter.save()
        outer = QRectF(center.x() - 15.0, center.y() - 14.0, 30.0, 28.0)
        inner = QRectF(center.x() - 8.4, center.y() - 7.4, 16.8, 14.8)
        trace = QColor(246, 248, 250, int(24 + intensity * 34))
        field = QColor(246, 248, 250, int(6 + intensity * 10))
        hot = QColor(246, 248, 250, int(44 + intensity * 54))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(field)
        painter.drawRect(outer.adjusted(4.0, 3.5, -4.0, -3.5))

        painter.setBrush(QColor(246, 248, 250, int(8 + intensity * 20)))
        left_plate = QPainterPath(QPointF(center.x() - 14.2, center.y() - 10.8))
        left_plate.lineTo(QPointF(center.x() - 8.0, center.y() - 2.0))
        left_plate.lineTo(QPointF(center.x() - 12.6, center.y() + 8.2))
        left_plate.lineTo(QPointF(center.x() - 5.4, center.y() + 3.0))
        painter.drawPath(left_plate)
        right_plate = QPainterPath(QPointF(center.x() + 14.2, center.y() - 10.8))
        right_plate.lineTo(QPointF(center.x() + 8.0, center.y() - 2.0))
        right_plate.lineTo(QPointF(center.x() + 12.6, center.y() + 8.2))
        right_plate.lineTo(QPointF(center.x() + 5.4, center.y() + 3.0))
        painter.drawPath(right_plate)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(trace, 0.62))
        painter.drawRect(inner)
        painter.drawLine(QPointF(outer.left(), center.y()), QPointF(inner.left(), center.y()))
        painter.drawLine(QPointF(inner.right(), center.y()), QPointF(outer.right(), center.y()))
        painter.drawLine(QPointF(center.x(), outer.top()), QPointF(center.x(), inner.top()))
        painter.drawLine(QPointF(center.x(), inner.bottom()), QPointF(center.x(), outer.bottom()))
        _paint_field_brackets(
            painter,
            outer,
            color=QColor(246, 248, 250, int(22 + intensity * 34)),
            length=5.8,
            width=0.52,
        )
        _paint_signal_pixel(painter, QPointF(center.x(), center.y()), 2.0, hot)
        painter.restore()


class _ProjectMemoryRouteStrip(QFrame):
    """Static memory-index rail for a project route."""

    def __init__(self, cues: list[str], tech: list[str], order: list[str], *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._cues = list(cues)
        self._tech = list(tech)
        self._order = list(order)
        self._compact = compact
        self.setMinimumHeight(40 if compact else 50)
        self.setMaximumHeight(44 if compact else 54)
        self.setAccessibleName("项目记忆路线索引")
        self.setAccessibleDescription(self._description())
        self.setStyleSheet("background: transparent; border: none;")

    def _description(self) -> str:
        route = " -> ".join(self._order[:3]) if self._order else "等待修复路线"
        cues = " / ".join(self._cues[:4]) if self._cues else "暂无线索"
        tech = " / ".join(self._tech[:4]) if self._tech else "未知技术"
        return f"记忆点: {cues}; 技术: {tech}; 建议路线: {route}"

    def uses_source_ports(self) -> bool:
        return True

    def uses_minimal_route_symbols(self) -> bool:
        return True

    def _signature(self) -> str:
        parts = []
        if self._cues:
            parts.append(_clip_line(self._cues[0], 18))
        if self._tech:
            parts.append(_clip_line(self._tech[0], 14))
        if self._order:
            parts.append(_clip_line(self._order[0], 12))
        return " / ".join(parts)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _paint_micro_source_mark(
            painter,
            QPointF(rect.left() + 2, rect.top()),
            width=34.0 if self._compact else 42.0,
            alpha=24 if self._compact else 34,
            tone=theme.FG_FAINT,
        )
        metric = f"{len(self._cues):02d}/{len(self._tech):02d}"
        metric_size = _pixel_text_size(metric, scale=1)
        _paint_micro_source_mark(
            painter,
            QPointF(rect.right() - metric_size.width() - 46, rect.top()),
            width=30.0,
            alpha=18 if self._compact else 26,
            tone=theme.FG_FAINT,
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - metric_size.width() - 2, rect.top() + 2),
            metric,
            scale=1,
            color=_with_alpha(theme.FG_FAINT, 50 if self._compact else 82),
        )
        signature = self._signature()
        if signature:
            signature_rect = QRectF(
                rect.left() + 112,
                rect.top(),
                rect.width() - metric_size.width() - 132,
                13,
            )
            if signature_rect.width() > 82:
                signature_font = QFont()
                signature_font.setPointSize(8)
                signature_font.setFamily("Menlo")
                painter.setFont(signature_font)
                painter.setPen(_with_alpha(theme.FG_DIM, 92 if self._compact else 136))
                painter.drawText(
                    signature_rect,
                    Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter,
                    _clip_line(signature, 44 if not self._compact else 34),
                )

        labels = ("文件", "线索", "修复", "课程")
        y = rect.center().y() + (1 if self._compact else 0)
        left = rect.left() + 24
        right = rect.right() - 24
        points = [
            QPointF(left + (right - left) * idx / (len(labels) - 1), y)
            for idx in range(len(labels))
        ]

        for idx in range(len(points) - 1):
            start = points[idx]
            end = points[idx + 1]
            painter.setPen(QPen(QColor(255, 255, 255, 8 if idx in (1, 2) else 4), 0.42))
            painter.drawLine(start, end)

        for idx, point in enumerate(points):
            active = idx in (1, 2)
            size = 9.8 if active else 8.0
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active,
                tone=QColor(246, 248, 250, 50 if active else 24),
            )

        font = QFont()
        font.setPointSize(9)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QPen(_with_alpha(theme.FG_DIM, 124 if not self._compact else 88)))
        for idx, label in enumerate(labels):
            label_y = rect.bottom() - 13
            if not self._compact:
                _paint_micro_source_mark(
                    painter,
                    QPointF(points[idx].x() - 13.0, rect.bottom() - 25.0),
                    width=26.0,
                    alpha=24 if idx in (1, 2) else 16,
                    tone=theme.FG_FAINT,
                )
                label_y = rect.bottom() - 11
            painter.drawText(
                QRectF(points[idx].x() - 28, label_y, 56, 11),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _ProjectEvidenceGlyph(QFrame):
    """Tiny code-evidence aperture for a project memory row."""

    def __init__(self, cue_count: int, tech_count: int, *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._cue_count = max(0, int(cue_count or 0))
        self._tech_count = max(0, int(tech_count or 0))
        self._compact = compact
        self._hovered = False
        self.setFixedSize(44 if compact else 50, 40 if compact else 46)
        self.setAccessibleName("项目代码证据节点")
        self.setAccessibleDescription(f"{self._cue_count} 个记忆线索; {self._tech_count} 个技术标记")
        self.setStyleSheet("background: transparent; border: none;")

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = hovered
            self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._hovered

        chip = rect.adjusted(3.0, 3.0, -3.0, -3.0)
        cut = 6.0 if self._compact else 7.0
        hull = QPainterPath()
        hull.moveTo(chip.left() + cut, chip.top())
        hull.lineTo(chip.right() - cut * 0.55, chip.top())
        hull.lineTo(chip.right(), chip.top() + cut * 0.55)
        hull.lineTo(chip.right(), chip.bottom() - cut)
        hull.lineTo(chip.right() - cut, chip.bottom())
        hull.lineTo(chip.left() + cut * 0.55, chip.bottom())
        hull.lineTo(chip.left(), chip.bottom() - cut * 0.55)
        hull.lineTo(chip.left(), chip.top() + cut)
        hull.closeSubpath()
        fill = QLinearGradient(chip.topLeft(), chip.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, 17 if active else 10))
        fill.setColorAt(0.46, QColor(255, 255, 255, 7 if active else 4))
        fill.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(QColor(255, 255, 255, 86 if active else 46), 0.72))
        painter.drawPath(hull)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 28 if active else 16), 0.62))
        notch = 4.5
        painter.drawLine(QPointF(rect.left(), rect.top() + notch), QPointF(rect.left(), rect.top()))
        painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left() + notch, rect.top()))
        painter.drawLine(QPointF(rect.right() - notch, rect.bottom()), QPointF(rect.right(), rect.bottom()))
        painter.drawLine(QPointF(rect.right(), rect.bottom()), QPointF(rect.right(), rect.bottom() - notch))

        center = chip.center()
        left_bus = chip.left() + 6.0
        right_bus = chip.right() - 6.0
        top_bus = chip.top() + 8.0
        mid_bus = center.y() + (0.5 if self._compact else 1.0)
        low_bus = chip.bottom() - 8.0
        trace_alpha = 46 if active else 28
        painter.setPen(QPen(QColor(246, 248, 250, trace_alpha), 0.64))
        painter.drawLine(QPointF(left_bus, top_bus), QPointF(right_bus - 4.0, top_bus))
        painter.drawLine(QPointF(left_bus + 5.0, mid_bus), QPointF(right_bus, mid_bus))
        painter.drawLine(QPointF(left_bus + 2.0, low_bus), QPointF(right_bus - 9.0, low_bus))
        painter.drawLine(QPointF(center.x() - 1.0, top_bus - 1.5), QPointF(center.x() - 1.0, low_bus + 1.5))

        for x_index in range(3):
            for y_index in range(2):
                if (x_index * 2 + y_index + self._cue_count) % 4 == 0 and not active:
                    continue
                pixel = QRectF(chip.left() + 6 + x_index * 4.8, chip.top() + 11 + y_index * 6.5, 1.35, 1.35)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(238, 242, 244, 58 + x_index * 8 + (20 if active else 0)))
                painter.drawRect(pixel)

        signal = min(6, self._cue_count + self._tech_count)
        path = QPainterPath()
        path.moveTo(QPointF(chip.left() + 8.0, chip.bottom() - 9.0))
        path.cubicTo(
            chip.left() + chip.width() * 0.34,
            chip.top() + 6.0 + signal * 0.35,
            chip.left() + chip.width() * 0.62,
            chip.bottom() - 4.0 - signal * 0.42,
            chip.right() - 7.5,
            chip.top() + 11.0,
        )
        painter.setPen(QPen(QColor(248, 250, 252, 122 if active else 82), 0.92))
        painter.drawPath(path)

        for index in range(3):
            t = (index + 1) / 4
            point = QPointF(
                chip.left() + 8.0 + (chip.width() - 15.5) * t,
                center.y() + math.sin(t * math.pi + signal * 0.58) * 5.2,
            )
            radius = 1.55 if index == 1 else 1.16
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 130 if active and index == 1 else 82))
            painter.drawRect(QRectF(point.x() - radius, point.y() - radius, radius * 2.0, radius * 2.0))

        code = f"{self._cue_count:02d}"
        _draw_pixel_text(
            painter,
            QPointF(chip.right() - _pixel_text_size(code, scale=1).width() - 3.5, chip.top() + 4.5),
            code,
            scale=1,
            color=QColor(247, 249, 251, 164 if active else 108),
        )
        painter.end()


def _course_entry_copy(learning_state: dict | None) -> tuple[str, str, str]:
    state = dict(learning_state or {})
    return (
        str(state.get("action_label") or "生成课程"),
        str(state.get("status_label") or "尚未生成"),
        str(state.get("detail") or "选择后读取项目证据并生成项目课程"),
    )


class _ProjectRouteGate(QToolButton):
    """Small quiet command gate for opening a project replay route."""

    def __init__(
        self,
        project_title: str,
        learning_state: dict | None = None,
        parent=None,
        *,
        project_path: str = "",
    ):
        super().__init__(parent)
        self._display_text, _status, detail = _course_entry_copy(learning_state)
        self.setProperty(
            "debriefProjectPath",
            str(Path(project_path).expanduser().resolve()) if project_path else "",
        )
        self.setFixedSize(126, 40)
        self.setText(self._display_text)
        self.setAccessibleName(f"{self._display_text}: {project_title}")
        self.setAccessibleDescription(f"{detail}; 打开 {project_title} 的课程学习状态")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        _paint_memory_route_field(
            painter,
            rect,
            active=False,
            fill_alpha=12,
            edge_alpha=3,
            surface_alpha=26,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.42))
        painter.drawLine(QPointF(rect.left() + 2, rect.top() + 7), QPointF(rect.left() + 2, rect.bottom() - 7))
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
        painter.drawLine(QPointF(rect.left() + 9, rect.top() + 3.0), QPointF(rect.left() + 42, rect.top() + 3.0))
        painter.drawLine(QPointF(rect.left() + 9, rect.bottom() - 3.0), QPointF(rect.right() - 22, rect.bottom() - 3.0))
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_with_alpha(theme.FG, 190))
        painter.drawText(
            rect.adjusted(8, 0, -24, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._display_text,
        )

        arrow_y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 26), 0.44))
        painter.drawLine(QPointF(rect.right() - 13, arrow_y - 3.5), QPointF(rect.right() - 8, arrow_y))
        painter.drawLine(QPointF(rect.right() - 13, arrow_y + 3.5), QPointF(rect.right() - 8, arrow_y))
        _paint_source_port(
            painter,
            QRectF(rect.right() - 13.0, arrow_y - 4.5, 9.0, 9.0),
            active=True,
            engaged=False,
            tone=QColor(245, 248, 250, 34),
        )
        painter.end()


class ProjectMemoryRoute(QFrame):
    """A review-ready project memory route rendered inside the list widget."""
    clicked = Signal()

    def __init__(
        self,
        project: AgentProject,
        index: dict,
        *,
        compact_row: bool = False,
        learning_state: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._compact_row = compact_row
        self._hovered = False
        self._phase = 0.18
        self._timer = QTimer(self)
        self._timer.setInterval(96)
        self._timer.timeout.connect(self._advance_activity)
        self._evidence_glyph: _ProjectEvidenceGlyph | None = None
        self.setObjectName("ProjectMemoryRoute")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QFrame#ProjectMemoryRoute { background: transparent; border: none; }")
        self.setMinimumHeight(140 if compact_row else 184)
        root = QVBoxLayout(self)
        root.setContentsMargins(16 if compact_row else 18, 12 if compact_row else 13, 16 if compact_row else 18, 12 if compact_row else 10)
        root.setSpacing(7 if compact_row else 8)

        title = str(index.get("title") or project.name)
        tagline = str(index.get("tagline") or "")
        detail = str(index.get("detail") or "")
        cues = [str(x) for x in (index.get("cues") or []) if x][:4]
        tech = [str(x) for x in (index.get("tech") or []) if x][:5]
        debt_signal_count = max(1, min(9, len(cues) + len(tech)))
        debt_scores = score_from_project_index(index)
        order = repair_order(debt_scores, limit=3)
        _action_label, learning_label, learning_detail = _course_entry_copy(learning_state)
        if detail:
            self.setToolTip(detail)
        self.setAccessibleName(f"项目记忆路线: {title}")
        self.setAccessibleDescription(
            "; ".join(
                part for part in [
                    tagline,
                    detail,
                    f"最近 {_short_date(project.last_active)}",
                    f"记忆点 {' / '.join(cues) if cues else '暂无'}",
                    f"技术 {' / '.join(tech) if tech else '未知'}",
                    f"建议路线 {' -> '.join(order) if order else '先修路径'}",
                    f"课程状态 {learning_label}; {learning_detail}",
                ] if part
            )
        )

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(10)
        self._evidence_glyph = _ProjectEvidenceGlyph(len(cues), len(tech), compact=compact_row)
        head.addWidget(self._evidence_glyph, 0, Qt.AlignmentFlag.AlignTop)

        name = QLabel(title)
        name.setWordWrap(True)
        name.setStyleSheet(f"color: {theme.FG}; font-size: 15px; font-weight: 650; background: transparent;")
        head.addWidget(name, 1)
        date = _Chip(_short_date(project.last_active), tone="neutral")
        head.addWidget(date)
        phase = str((learning_state or {}).get("phase") or "new")
        tone = (
            "mint"
            if phase == "completed"
            else "amber"
            if phase in {"active", "waiting_model", "review_due", "prompt_upgrade"}
            else "neutral"
        )
        self._learning_chip = _Chip(learning_label, tone=tone)
        head.addWidget(self._learning_chip)
        self._route_gate = _ProjectRouteGate(
            title,
            learning_state,
            project_path=project.path,
        )
        self._route_gate.clicked.connect(self.clicked)
        head.addWidget(self._route_gate, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        if tagline:
            summary = QLabel(_clip_line(tagline, 92) if compact_row else tagline)
            summary.setWordWrap(not compact_row)
            summary.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px; background: transparent;")
            root.addWidget(summary)
        if detail and not compact_row:
            detail_label = QLabel(_clip_line(detail, 112))
            detail_label.setWordWrap(True)
            detail_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
            root.addWidget(detail_label)
        if compact_row:
            meta_parts = []
            if tech:
                meta_parts.append("技术 " + " / ".join(tech[:3]))
            if cues:
                meta_parts.append("入口 " + " / ".join(cues[:3]))
            if meta_parts:
                meta = QLabel(_clip_line(" · ".join(meta_parts), 112))
                meta.setWordWrap(False)
                meta.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px; background: transparent;")
                root.addWidget(meta)

        if not compact_row:
            chips = QHBoxLayout()
            chips.setContentsMargins(0, 0, 0, 0)
            chips.setSpacing(6)
            chips.addWidget(_Chip(f"线索 {debt_signal_count}", tone="amber"))
            for cue in cues[:2]:
                chips.addWidget(_Chip(_clip_line(cue, 16), tone="neutral"))
            for item in tech[:3]:
                chips.addWidget(_Chip(_clip_line(item, 16), tone="mint"))
            chips.addStretch(1)
            root.addLayout(chips)

        root.addWidget(_ProjectMemoryRouteStrip(cues, tech, order, compact=compact_row))

    def uses_source_ports(self) -> bool:
        return True

    def uses_quiet_project_route_runway(self) -> bool:
        return True

    def set_activity_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def _advance_activity(self) -> None:
        self.set_activity_phase(self._phase + 0.024)

    def _sync_timer(self) -> None:
        if theme.reduce_motion_enabled() or not (self._hovered or self.hasFocus()):
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = True
        if self._evidence_glyph:
            self._evidence_glyph.set_hovered(True)
        self._sync_timer()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = False
        if self._evidence_glyph:
            self._evidence_glyph.set_hovered(False)
        self._sync_timer()
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event):  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self._sync_timer()
        self.update()

    def focusOutEvent(self, event):  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self._sync_timer()
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        engaged = self._hovered or self.hasFocus()
        _paint_memory_route_field(
            painter,
            rect,
            active=engaged,
            fill_alpha=34 if engaged else 18,
            edge_alpha=5 if engaged else 2,
            surface_alpha=88 if engaged else 54,
        )
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.30, QColor(214, 222, 230, 2 if engaged else 1))
        wash.setColorAt(0.68, QColor(214, 222, 230, 1 if engaged else 0))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        if self._hovered:
            focus = QLinearGradient(
                QPointF(rect.right() - 240, rect.top() + 18),
                QPointF(rect.right() - 34, rect.bottom() - 18),
            )
            focus.setColorAt(0.0, QColor(210, 218, 226, 7))
            focus.setColorAt(0.54, QColor(210, 218, 226, 2))
            focus.setColorAt(1.0, QColor(210, 218, 226, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(focus))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        painter.setPen(QPen(QColor(255, 255, 255, 3 if engaged else 1), 0.34))
        painter.drawLine(QPointF(rect.left() + 16, rect.bottom() - 50), QPointF(rect.right() - 16, rect.bottom() - 50))
        painter.drawLine(QPointF(rect.left() + 17, rect.top() + 1.2), QPointF(rect.left() + 88, rect.top() + 1.2))
        painter.drawLine(QPointF(rect.right() - 116, rect.bottom() - 1.2), QPointF(rect.right() - 18, rect.bottom() - 1.2))
        if engaged:
            lane_left = rect.left() + 24
            lane_right = rect.right() - 24
            pulse_x = lane_left + (lane_right - lane_left) * self._phase
            lane_y = rect.bottom() - 49.5
            trail = QLinearGradient(QPointF(max(lane_left, pulse_x - 86), lane_y), QPointF(pulse_x, lane_y))
            trail.setColorAt(0.0, QColor(255, 255, 255, 0))
            trail.setColorAt(0.68, QColor(247, 249, 251, 25))
            trail.setColorAt(1.0, QColor(247, 249, 251, 78))
            painter.setPen(QPen(QBrush(trail), 0.92))
            painter.drawLine(QPointF(max(lane_left, pulse_x - 86), lane_y), QPointF(pulse_x, lane_y))
            _paint_signal_pixel(painter, QPointF(pulse_x, lane_y), 2.5, QColor(247, 249, 251, 96))

        painter.end()
        super().paintEvent(event)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):  # noqa: N802 - Qt override
        if (
            ev.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(ev.position().toPoint())
        ):
            self.clicked.emit()
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS:
            self.clicked.emit()
            ev.accept()
            return
        super().keyPressEvent(ev)


_ProjectMemoryIndexStrip = _ProjectMemoryRouteStrip
_ProjectReplayGate = _ProjectRouteGate
ProjectCard = ProjectMemoryRoute


class _ProjectMemoryList(QWidget):
    """Native project rows that remain visible to macOS accessibility."""

    project_activated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ProjectMemoryArchive")
        self.setAccessibleName("其他项目记忆")
        self.setAccessibleDescription("当前 Agent 的其他可复盘项目")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QWidget#ProjectMemoryArchive { background: transparent; border: none; }"
        )
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(2, 2, 2, 2)
        self._layout.setSpacing(8)
        self._routes: list[ProjectMemoryRoute] = []

    def clear(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._routes.clear()
        self.setFixedHeight(0)

    def add_route(self, route: ProjectMemoryRoute, project_path: str) -> None:
        route.clicked.connect(
            lambda path=project_path: self.project_activated.emit(path)
        )
        self._layout.addWidget(route)
        self._routes.append(route)

    def route(self, index: int) -> ProjectMemoryRoute:
        return self._routes[index]

    def count(self) -> int:
        return len(self._routes)


class _ProjectArchiveHeader(QFrame):
    """Weightless header for the selected agent's remaining project memories."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._agent_name = ""
        self._count = 0
        self.setMinimumHeight(28)
        self.setMaximumHeight(32)
        self.setAccessibleName("项目记忆归档标题")
        self.setStyleSheet("background: transparent; border: none;")
        self._sync_accessibility()

    def set_context(self, agent_name: str, count: int) -> None:
        self._agent_name = str(agent_name or "")
        self._count = max(0, int(count or 0))
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        label = self._agent_name or "当前来源"
        self.setAccessibleDescription(f"{label} 的其他复盘线索: {self._count} 个项目")

    def uses_minimal_archive_symbols(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)

        _paint_micro_source_mark(
            painter,
            QPointF(rect.left() + 10, rect.top() + 5),
            width=48.0,
            alpha=34,
            tone=theme.FG_FAINT,
        )

        label = f"{self._agent_name or '当前来源'} / {self._count:02d} 条复盘线索"
        label_font = QFont()
        label_font.setPointSize(11)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(_with_alpha(theme.FG, 206))
        painter.drawText(
            QRectF(rect.left() + 86, rect.top() + 1, min(360, rect.width() * 0.42), rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )

        line_left = rect.left() + 86 + min(360, rect.width() * 0.42) + 18
        line_right = rect.right() - 16
        if line_right > line_left + 20:
            rail = QLinearGradient(QPointF(line_left, rect.center().y()), QPointF(line_right, rect.center().y()))
            rail.setColorAt(0.0, QColor(255, 255, 255, 14))
            rail.setColorAt(0.52, QColor(255, 255, 255, 5))
            rail.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(rail), 0.58))
            painter.drawLine(QPointF(line_left, rect.center().y()), QPointF(line_right, rect.center().y()))
            for idx in range(3):
                x = line_left + (line_right - line_left) * idx / 2
                _paint_signal_pixel(
                    painter,
                    QPointF(x, rect.center().y()),
                    2.4,
                    QColor(246, 248, 250, 42 if idx == 0 else 24),
                )
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.46))
        painter.drawLine(QPointF(rect.left() + 8, rect.bottom() - 1), QPointF(rect.right() - 8, rect.bottom() - 1))
        painter.end()


class _DiagnosisReadinessRail(QFrame):
    """Static readiness path for the selected project diagnosis."""

    def __init__(self, order: list[str], parent=None):
        super().__init__(parent)
        self._order = list(order)
        self.setMinimumHeight(20)
        self.setMaximumHeight(24)
        route = " -> ".join(self._order[:3]) if self._order else "先修路径"
        self.setAccessibleName("复盘路线准备源场")
        self.setAccessibleDescription(f"项目索引 -> 知识缺口 -> 课程入口; 建议路线: {route}")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_codex_style_header_symbols(self) -> bool:
        return True

    def uses_open_readiness_signal(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        left = rect.left() + 9
        right = rect.right() - 9
        y = rect.center().y()
        signal = QLinearGradient(QPointF(left, y), QPointF(right, y))
        signal.setColorAt(0.0, QColor(255, 255, 255, 4))
        signal.setColorAt(0.72, QColor(174, 231, 255, 26))
        signal.setColorAt(1.0, QColor(174, 231, 255, 72))
        painter.setPen(QPen(QBrush(signal), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        _paint_signal_pixel(painter, QPointF(right, y), 3.0, QColor(174, 231, 255, 126))
        painter.end()


class _DiagnosisActionGate(QToolButton):
    """Thin command gate that keeps the diagnosis CTA source-light."""

    def __init__(
        self,
        project_title: str,
        learning_state: dict | None = None,
        parent=None,
        *,
        project_path: str = "",
    ):
        super().__init__(parent)
        self._display_text, _status, detail = _course_entry_copy(learning_state)
        self.setProperty(
            "debriefProjectPath",
            str(Path(project_path).expanduser().resolve()) if project_path else "",
        )
        self.setMinimumSize(154, 44)
        self.setMaximumHeight(46)
        self.setText(self._display_text)
        self.setAccessibleName(f"{self._display_text}: {project_title}")
        self.setAccessibleDescription(f"{detail}; 打开 {project_title} 的课程学习状态")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_command(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.48))
        painter.drawLine(QPointF(rect.left() + 9, rect.bottom() - 3.0), QPointF(rect.right() - 25, rect.bottom() - 3.0))
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(_with_alpha(theme.FG, 194))
        painter.drawText(
            rect.adjusted(9, 0, -24, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._display_text,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 30), 0.42))
        arrow_y = rect.center().y()
        painter.drawLine(QPointF(rect.right() - 18, arrow_y - 4.0), QPointF(rect.right() - 12, arrow_y))
        painter.drawLine(QPointF(rect.right() - 18, arrow_y + 4.0), QPointF(rect.right() - 12, arrow_y))
        _paint_signal_pixel(painter, QPointF(rect.right() - 8, arrow_y), 1.4, QColor(255, 255, 255, 34))
        painter.end()


class _DiagnosisReadinessDock(QFrame):
    """Source action dock for entering the next project diagnosis."""

    clicked = Signal()

    def __init__(
        self,
        project: AgentProject,
        project_title: str,
        order: list[str],
        learning_state: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        _action_label, learning_label, learning_detail = _course_entry_copy(learning_state)
        self.setObjectName("DiagnosisReadinessDock")
        self.setMinimumWidth(178)
        self.setAccessibleName("复盘路线准备舱")
        self.setAccessibleDescription(
            f"{learning_label}; {learning_detail}; 预计修复 {max(1, len(order))} 类知识缺口; "
            f"最近 {_short_date(project.last_active)}"
        )
        self.setStyleSheet("QFrame#DiagnosisReadinessDock { background: transparent; border: none; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(6)
        layout.addStretch(1)

        status = QLabel(learning_label)
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status.setStyleSheet(
            f"color: {theme.FG}; font-size: 10px; font-weight: 680; background: transparent;"
        )
        layout.addWidget(status)

        self._rail = _DiagnosisReadinessRail(order)
        layout.addWidget(self._rail)

        impact = QLabel(learning_detail)
        impact.setAlignment(Qt.AlignmentFlag.AlignCenter)
        impact.setWordWrap(True)
        impact.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 10px; background: transparent;")
        layout.addWidget(impact)

        self._action = _DiagnosisActionGate(
            project_title,
            learning_state,
            project_path=project.path,
        )
        self._action.clicked.connect(lambda _checked=False: self.clicked.emit())
        layout.addWidget(self._action)

        hint = QLabel(_short_date(project.last_active))
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px; background: transparent;")
        layout.addWidget(hint)
        layout.addStretch(1)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        side = QLinearGradient(QPointF(rect.left(), rect.top() + 12), QPointF(rect.left(), rect.bottom() - 12))
        side.setColorAt(0.0, QColor(255, 255, 255, 0))
        side.setColorAt(0.48, QColor(255, 255, 255, 5))
        side.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(side), 0.36))
        painter.drawLine(QPointF(rect.left(), rect.top() + 12), QPointF(rect.left(), rect.bottom() - 12))
        painter.end()
        super().paintEvent(event)


class _SelectedProjectMemoryIndexBand(QFrame):
    """Expose the selected project's existing memory index as a quiet full-width band."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ProjectMemoryIndexStrip")
        self.setMinimumHeight(164)
        self.setMaximumHeight(188)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("QFrame#ProjectMemoryIndexStrip { background: transparent; border: none; }")
        self.setAccessibleName("项目记忆索引")

        root = QHBoxLayout(self)
        root.setContentsMargins(22, 17, 22, 17)
        root.setSpacing(34)

        summary = QVBoxLayout()
        summary.setContentsMargins(0, 0, 0, 0)
        summary.setSpacing(7)
        eyebrow = _PixelLabel("PROJECT MEMORY", scale=1, color=_with_alpha(theme.FG_DIM, 118))
        eyebrow.set_lit(True)
        summary.addWidget(eyebrow)
        self._detail = QLabel()
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 560; background: transparent;"
        )
        summary.addWidget(self._detail)
        self._path = QLabel()
        self._path.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; font-family: {theme.FONT_MONO}; "
            "background: transparent;"
        )
        summary.addWidget(self._path)
        root.addLayout(summary, 6)

        self._cues, self._cues_value = self._make_column("MEMORY CUES")
        root.addWidget(self._cues, 3)
        self._stack, self._stack_value = self._make_column("STACK")
        root.addWidget(self._stack, 2)
        self.hide()

    def _make_column(self, title: str) -> tuple[QFrame, QLabel]:
        column = QFrame()
        column.setStyleSheet("background: transparent; border: none;")
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        label = QLabel(title)
        label.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 700; "
            f"font-family: {theme.FONT_MONO}; background: transparent;"
        )
        value = QLabel()
        value.setObjectName("ProjectMemoryIndexValue")
        value.setWordWrap(True)
        value.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        value.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; line-height: 1.5; background: transparent;"
        )
        layout.addWidget(label)
        layout.addWidget(value, 1)
        return column, value

    def set_project(self, project: AgentProject | None, index: dict | None) -> None:
        if project is None or not index:
            self.hide()
            return
        detail = str(index.get("detail") or index.get("tagline") or "项目代码与 Agent 轨迹已建立记忆索引。")
        cues = [str(item) for item in (index.get("cues") or []) if str(item).strip()][:3]
        tech = [str(item) for item in (index.get("tech") or []) if str(item).strip()][:5]
        self._detail.setText(_clip_line(detail, 132))
        self._path.setText(_clip_line(project.path, 82))
        self._cues_value.setText(
            "\n".join(f"{idx + 1:02d}  {cue}" for idx, cue in enumerate(cues)) or "本地代码结构"
        )
        self._stack_value.setText("  /  ".join(tech) or "待识别")
        self.setAccessibleDescription(
            f"{detail}; 记忆线索 {', '.join(cues) if cues else '本地代码结构'}; "
            f"技术栈 {', '.join(tech) if tech else '待识别'}"
        )
        self.show()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 3))
        wash.setColorAt(0.46, QColor(214, 232, 238, 1))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)
        for y in (rect.top(), rect.bottom()):
            edge = QLinearGradient(QPointF(rect.left(), y), QPointF(rect.right(), y))
            edge.setColorAt(0.0, QColor(255, 255, 255, 12))
            edge.setColorAt(0.58, QColor(214, 232, 238, 6))
            edge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(edge), 0.36))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        signal_y = rect.bottom() - 13
        signal_x = rect.left() + rect.width() * 0.52
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.32))
        painter.drawLine(QPointF(signal_x, signal_y), QPointF(rect.right() - 22, signal_y))
        for step in (0.0, 0.5, 1.0):
            _paint_signal_pixel(
                painter,
                QPointF(signal_x + (rect.right() - 22 - signal_x) * step, signal_y),
                1.8 if step == 0.5 else 1.2,
                QColor(214, 232, 238, 34 if step == 0.5 else 20),
            )
        painter.end()


class _DiagnosisLearningField(QFrame):
    """Codex/Cursor-style source field for the selected project's first diagnosis."""

    def __init__(self, scores: dict[str, int], order: list[str], parent=None):
        super().__init__(parent)
        self._scores = {key: max(0, min(5, int(value or 0))) for key, value in (scores or {}).items()}
        self._order = list(order)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(112)
        self._timer.timeout.connect(self._advance)
        route = " -> ".join(self._order[:3]) if self._order else "先修路径"
        self.setMinimumHeight(188)
        self.setAccessibleName("复盘学习源场核心")
        self.setAccessibleDescription(f"项目索引、概念缺口和课程入口的 agent 任务中枢; 建议路线: {route}")
        self.setToolTip("复盘任务源场: 路径 / 概念 / 测试 / 架构 / 依赖")
        self.setStyleSheet("background: transparent; border: none;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(430, 202)

    def uses_source_ports(self) -> bool:
        return False

    def uses_minimal_diagnosis_symbols(self) -> bool:
        return True

    def uses_codex_style_diagnosis_symbols(self) -> bool:
        return True

    def uses_open_diagnosis_route(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if self._reduced_motion:
            return
        self.set_animation_phase(self._phase + 0.018)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % (math.pi * 2)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 3, -1, -3)

        _paint_micro_source_mark(
            painter,
            QPointF(rect.left() + 14, rect.top() + 3),
            width=44.0,
            alpha=32,
            tone=theme.FG_FAINT,
        )
        vector = f"{sum(self._scores.values()):02d}/25"
        vector_size = _pixel_text_size(vector, scale=1)
        _paint_micro_source_mark(
            painter,
            QPointF(rect.right() - vector_size.width() - 62, rect.top() + 3),
            width=38.0,
            alpha=22,
            tone=theme.FG_FAINT,
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - vector_size.width() - 14, rect.top() + 5),
            vector,
            scale=1,
            color=_with_alpha(theme.FG_FAINT, 66),
        )

        field_rect = rect.adjusted(28, 30, -28, -28)
        self._paint_diagnosis_route(painter, field_rect)
        self._paint_route_receipt(painter, rect)

        painter.end()

    def _paint_diagnosis_route(self, painter: QPainter, rect: QRectF) -> None:
        total = sum(self._scores.values())
        signal_strength = max(0.08, min(1.0, total / 25))
        left = rect.left() + 10
        right = rect.right() - 10
        route_y = rect.center().y() - 4
        axis_scores = [self._scores.get(key, 0) for key, _label in _DIAGNOSIS_AXES]
        axis_x = [
            left + (right - left) * index / max(1, len(_DIAGNOSIS_AXES) - 1)
            for index in range(len(_DIAGNOSIS_AXES))
        ]

        track = QLinearGradient(QPointF(left, route_y), QPointF(right, route_y))
        track.setColorAt(0.0, QColor(255, 255, 255, 8))
        track.setColorAt(0.5, QColor(255, 255, 255, 18))
        track.setColorAt(1.0, QColor(255, 255, 255, 7))
        painter.setPen(QPen(QBrush(track), 0.62))
        painter.drawLine(QPointF(left, route_y), QPointF(right, route_y))

        for index in range(len(axis_x) - 1):
            segment_strength = (axis_scores[index] + axis_scores[index + 1]) / 10
            alpha = int(24 + segment_strength * 72)
            painter.setPen(QPen(QColor(174, 231, 255, alpha), 0.92))
            painter.drawLine(QPointF(axis_x[index], route_y), QPointF(axis_x[index + 1], route_y))

        pulse_t = 1.0 if self._reduced_motion else (self._phase / (math.pi * 2)) % 1.0
        pulse_x = left + (right - left) * pulse_t
        _paint_signal_pixel(
            painter,
            QPointF(pulse_x, route_y),
            2.8,
            QColor(174, 231, 255, int(48 + signal_strength * 92)),
        )

        label_font = QFont()
        label_font.setPointSize(9)
        for index, (key, label) in enumerate(_DIAGNOSIS_AXES):
            score = self._scores.get(key, 0)
            x = axis_x[index]
            point = QPointF(x, route_y)
            active = score >= 3
            tone = QColor(174, 231, 255, 126) if active else QColor(255, 255, 255, 58)
            painter.setPen(QPen(tone, 0.62))
            painter.drawLine(QPointF(x, route_y - 4), QPointF(x, route_y + 4))
            _paint_signal_pixel(painter, point, 3.2 if active else 2.4, tone)

            label_rect = QRectF(x - 36, route_y + 11, 72, 14)
            score_rect = QRectF(x - 36, route_y - 25, 72, 13)
            painter.setFont(label_font)
            painter.setPen(_with_alpha(theme.FG if score >= 4 else theme.FG_DIM, 154 if score >= 4 else 112))
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
            painter.setPen(_with_alpha(theme.FG_FAINT, 102))
            painter.drawText(score_rect, Qt.AlignmentFlag.AlignCenter, f"{score}/5")

    def _paint_route_receipt(self, painter: QPainter, rect: QRectF) -> None:
        if not self._order:
            return
        route = " / ".join(self._order[:3])
        route_rect = QRectF(rect.left() + 14, rect.bottom() - 24, rect.width() - 28, 15)
        route_font = QFont()
        route_font.setPointSize(9)
        painter.setFont(route_font)
        painter.setPen(_with_alpha(theme.FG_FAINT, 132))
        painter.drawText(route_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter, route)


class DiagnosisPanel(QFrame):
    """The selected agent's recommended next review."""
    clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_path = ""
        self.setObjectName("DiagnosisPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QFrame#DiagnosisPanel { background: transparent; border: none; }"
        )
        self.setMinimumHeight(248)
        self.setMaximumHeight(276)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._root = QHBoxLayout(self)
        self._root.setContentsMargins(22, 18, 20, 18)
        self._root.setSpacing(20)
        self.hide()

    def uses_quiet_diagnosis_runway(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        base = QColor(theme.BG_PANEL)
        base.setAlpha(132)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawRect(rect)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 5), 0.40))
        painter.drawRect(rect)
        field = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.34, rect.top() + 18),
            QPointF(rect.right() - 26, rect.bottom() - 18),
        )
        field.setColorAt(0.0, QColor(210, 218, 226, 3))
        field.setColorAt(0.46, QColor(210, 218, 226, 1))
        field.setColorAt(1.0, QColor(210, 218, 226, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        painter.setPen(QPen(QColor(255, 255, 255, 1), 0.30))
        left_split = rect.left() + rect.width() * 0.28
        right_split = rect.right() - 150
        painter.drawLine(QPointF(left_split, rect.top() + 24), QPointF(left_split, rect.bottom() - 24))
        painter.drawLine(QPointF(right_split, rect.top() + 24), QPointF(right_split, rect.bottom() - 24))
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
        painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.left() + rect.width() * 0.28, rect.top() + 1.2))
        painter.drawLine(QPointF(rect.right() - rect.width() * 0.22, rect.bottom() - 1.2), QPointF(rect.right() - 18, rect.bottom() - 1.2))

        painter.end()

    def set_project(
        self,
        project: AgentProject | None,
        index: dict | None,
        learning_state: dict | None = None,
    ) -> None:
        while self._root.count():
            self._dispose_layout_item(self._root.takeAt(0))
        self._project_path = project.path if project else ""
        if not project or not index:
            self.hide()
            return
        self.show()
        project_title = str(index.get("title") or project.name)
        self.setAccessibleName(f"下一条复盘路线: {project_title}")
        scores = score_from_project_index(index)
        order = repair_order(scores, limit=3)
        self.setAccessibleDescription(
            f"{index.get('tagline') or '从这个项目开始修复知识负债'}; "
            f"建议路线 {' -> '.join(order) if order else '先修路径'}; "
            f"课程状态 {_course_entry_copy(learning_state)[1]}; {_course_entry_copy(learning_state)[2]}"
        )

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(7)
        eyebrow = QLabel("下一条复盘路线")
        eyebrow.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 10px; font-weight: 700; "
            f"background: transparent;"
        )
        copy.addWidget(eyebrow)
        title = QLabel(str(index.get("title") or project.name))
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 660; "
            f"background: transparent;"
        )
        copy.addWidget(title)
        summary = QLabel(str(index.get("tagline") or "从这个项目开始修复知识负债。"))
        summary.setWordWrap(True)
        summary.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        copy.addWidget(summary)
        route = QLabel("建议路线: " + ("  →  ".join(order) if order else "先修路径"))
        route.setWordWrap(True)
        route.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 11px; font-weight: 520; "
            f"background: transparent;"
        )
        copy.addWidget(route)
        copy.addStretch(1)
        self._root.addLayout(copy, 3)

        self._root.addWidget(_DiagnosisLearningField(scores, order), 7)

        dock = _DiagnosisReadinessDock(project, project_title, order, learning_state)
        dock.clicked.connect(lambda path=project.path: self.clicked.emit(path))
        self._root.addWidget(dock, 2)

    def _dispose_layout_item(self, item) -> None:
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
            return
        layout = item.layout()
        if layout is None:
            return
        while layout.count():
            self._dispose_layout_item(layout.takeAt(0))
        layout.setParent(None)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self._project_path:
            self.clicked.emit(self._project_path)
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS and self._project_path:
            self.clicked.emit(self._project_path)
            ev.accept()
            return
        super().keyPressEvent(ev)


class _MemoryIntakeTrace(QFrame):
    """Small spatial signal for empty agent memory intake."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(260, 88)
        self.setMaximumHeight(98)
        self.setAccessibleName("项目记忆接入源场")
        self.setToolTip("agent 记忆、本地索引和复盘路径的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(300, 94)

    def uses_source_ports(self) -> bool:
        return False

    def uses_minimal_intake_symbols(self) -> bool:
        return True

    def uses_open_signal_nodes(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.046) % (math.pi * 2)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % (math.pi * 2)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        _paint_micro_source_mark(
            painter,
            QPointF(rect.left() + 2, rect.top()),
            width=42.0,
            alpha=42,
            tone=theme.FG_FAINT,
        )
        _paint_micro_source_mark(
            painter,
            QPointF(rect.right() - 44.0, rect.top()),
            width=42.0,
            alpha=32,
            tone=theme.FG_FAINT,
        )

        signal_rect = rect.adjusted(10, 16, -10, -5)
        center_y = signal_rect.center().y() - 1
        nodes = [
            ("agent", "记忆", QPointF(signal_rect.left() + signal_rect.width() * 0.17, center_y)),
            ("index", "索引", QPointF(signal_rect.center().x(), center_y + 3)),
            ("repair", "复盘", QPointF(signal_rect.right() - signal_rect.width() * 0.17, center_y)),
        ]
        start = nodes[0][2]
        end = nodes[-1][2]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.72))
        painter.drawLine(start, end)

        upper = QPainterPath()
        lower = QPainterPath()
        rung_points: list[tuple[QPointF, QPointF, float]] = []
        samples = 34
        for index in range(samples + 1):
            t = index / samples
            x = start.x() + (end.x() - start.x()) * t
            wave = math.sin(t * math.pi * 3.2 + self._phase)
            taper = math.sin(math.pi * t)
            amp = rect.height() * 0.14 * (0.55 + taper * 0.45)
            y_a = center_y + wave * amp
            y_b = center_y - wave * amp
            point_a = QPointF(x, y_a)
            point_b = QPointF(x, y_b)
            rung_points.append((point_a, point_b, taper))
            if index == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setPen(QPen(QColor(255, 255, 255, 38), 0.86))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.86))
        painter.drawPath(lower)
        for index, (point_a, point_b, taper) in enumerate(rung_points[3:-3:5], start=3):
            shimmer = (1 + math.sin(self._phase + index * 0.34)) / 2
            painter.setPen(QPen(QColor(255, 255, 255, int(10 + taper * 16 + shimmer * 8)), 0.62))
            painter.drawLine(point_a, point_b)

        pulse_t = (self._phase / (math.pi * 2)) % 1.0
        pulse_x = start.x() + (end.x() - start.x()) * pulse_t
        pulse_y = center_y + math.sin(pulse_t * math.pi * 3.2 + self._phase) * rect.height() * 0.09
        pulse = QPointF(pulse_x, pulse_y)
        trail = QPointF(max(start.x(), pulse_x - rect.width() * 0.12), pulse_y)
        painter.setPen(QPen(QColor(157, 224, 255, 54), 0.82))
        painter.drawLine(trail, pulse)
        _paint_signal_pixel(painter, pulse, 3.2, QColor(174, 231, 255, 126))

        for idx, (_key, label, point) in enumerate(nodes):
            active = idx == 1
            tone = QColor(174, 231, 255, 154) if active else QColor(255, 255, 255, 62)
            painter.setPen(QPen(tone, 0.7))
            painter.drawLine(QPointF(point.x() - 4.0, point.y()), QPointF(point.x() + 4.0, point.y()))
            _paint_signal_pixel(painter, point, 3.0 if active else 2.2, tone)
            painter.setPen(QPen(QColor(theme.FG_DIM if not active else theme.FG)))
            painter.drawText(
                QRectF(point.x() - 24, signal_rect.bottom() - 14, 48, 13),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        painter.end()


class EmptyMemoryPanel(QFrame):
    """Designed empty state for agent discovery before any project is available."""

    browse_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("EmptyMemoryPanel")
        self.setMinimumHeight(252)
        self.setMaximumHeight(286)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("项目记忆空状态")
        self.setAccessibleDescription(
            "等待项目接入; 拖入项目文件夹后建立本地索引, 形成知识负债图谱与复盘路线"
        )
        self.setStyleSheet(
            "QFrame#EmptyMemoryPanel { background: transparent; border: none; }"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(28)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(10)
        eyebrow = _SourceHeaderSymbol(width=58, color=_with_alpha(theme.FG_FAINT, 48))
        copy.addWidget(eyebrow)

        self._title = QLabel("把 AI 开发痕迹变成可复盘路线")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"background: transparent; color: {theme.FG}; "
            f"font-size: 23px; font-weight: 770;"
        )
        copy.addWidget(self._title)

        self._body = QLabel("拖入一个项目文件夹，debrief 会把本地代码与 agent 记忆整理成可追溯的复盘路线。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 13px; line-height: 150%;")
        copy.addWidget(self._body)

        self._browse = QToolButton()
        self._browse.setObjectName("ProjectFolderBrowseButton")
        self._browse.setText("选择项目文件夹  →")
        self._browse.setToolTip("从 Finder 选择一个要复盘的本地项目")
        self._browse.setAccessibleName("选择项目文件夹")
        self._browse.setAccessibleDescription("打开文件夹选择器，把本地项目接入 debrief")
        self._browse.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browse.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._browse.setMinimumSize(156, 34)
        self._browse.setStyleSheet(
            f"QToolButton#ProjectFolderBrowseButton {{ color: {theme.FG}; background: transparent; "
            f"border: none; border-bottom: 1px solid {theme.FG_FAINT}; padding: 4px 2px; "
            f"font-size: 12px; font-weight: 680; text-align: left; }}"
            f"QToolButton#ProjectFolderBrowseButton:hover, "
            f"QToolButton#ProjectFolderBrowseButton:focus {{ color: {theme.ACCENT}; "
            f"border-bottom-color: {theme.FOCUS_RING}; }}"
        )
        self._browse.clicked.connect(self.browse_requested.emit)
        copy.addWidget(self._browse, 0, Qt.AlignmentFlag.AlignLeft)

        chips = QHBoxLayout()
        chips.setContentsMargins(0, 2, 0, 0)
        chips.setSpacing(6)
        for text, tone in (
            ("本地索引", "mint"),
            ("知识负债", "neutral"),
            ("复盘路线", "amber"),
        ):
            chips.addWidget(_Chip(text, tone=tone))
        chips.addStretch(1)
        copy.addLayout(chips)
        copy.addStretch(1)

        self._detail = QLabel("等待 Claude Code / Codex / Cursor 记忆，或直接拖入本地项目。")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        copy.addWidget(self._detail)
        root.addLayout(copy, 3)

        rail = QVBoxLayout()
        rail.setContentsMargins(0, 0, 0, 0)
        rail.setSpacing(0)
        rail.addStretch(1)
        self._memory_trace = _MemoryIntakeTrace()
        rail.addWidget(self._memory_trace)
        rail.addStretch(1)
        root.addLayout(rail, 2)

    def set_message(self, title: str, body: str, detail: str) -> None:
        self._title.setText(title)
        self._body.setText(body)
        self._detail.setText(detail)
        self.setAccessibleDescription(f"{title}; {body}; {detail}")

    def uses_unframed_intake_field(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(2, 4, 4, 218))
        painter.drawRect(rect)

        top_scan = QLinearGradient(rect.topLeft(), rect.topRight())
        top_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_scan.setColorAt(0.08, QColor(255, 255, 255, 10))
        top_scan.setColorAt(0.58, QColor(174, 231, 255, 7))
        top_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_scan), 0.52))
        painter.drawLine(QPointF(rect.left() + 22, rect.top() + 1), QPointF(rect.right() - 22, rect.top() + 1))

        lower_scan = QLinearGradient(rect.topLeft(), rect.topRight())
        lower_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        lower_scan.setColorAt(0.42, QColor(255, 255, 255, 6))
        lower_scan.setColorAt(0.82, QColor(255, 255, 255, 3))
        lower_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lower_scan), 0.48))
        painter.drawLine(QPointF(rect.left() + 22, rect.bottom() - 1), QPointF(rect.right() - 22, rect.bottom() - 1))
        painter.end()


class _AgentSourceRail(QFrame):
    """Static provenance rail for agent source cells."""

    def __init__(self, project_count: int, *, active: bool = False, parent=None):
        super().__init__(parent)
        self._project_count = max(0, int(project_count or 0))
        self._active = active
        self._hovered = False
        self.setMinimumHeight(24)
        self.setMaximumHeight(27)
        self.setAccessibleName("AI 来源项目索引线")
        self._sync_accessibility()
        self.setStyleSheet("background: transparent; border: none;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._sync_accessibility()
            self.update()

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = hovered
            self.update()

    def uses_source_ports(self) -> bool:
        return True

    def _sync_accessibility(self) -> None:
        status = "已选中" if self._active else "可选择"
        self.setAccessibleDescription(f"{status}; agent 记忆 -> 项目索引 -> 复盘入口; {self._project_count} 个项目")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.0, -0.5, -3.0)
        if rect.width() <= 4:
            painter.end()
            return

        left = rect.left() + 11
        right = rect.right() - 11
        center_y = rect.center().y() - 1

        points = [
            QPointF(left, center_y),
            QPointF(left + (right - left) * 0.50, center_y + 1.2),
            QPointF(right, center_y),
        ]
        engaged = self._hovered or self.hasFocus()
        track_alpha = 22 if engaged else 12 if self._active else 6
        painter.setPen(QPen(QColor(255, 255, 255, track_alpha), 0.72))
        painter.drawLine(points[0], points[-1])
        if self._active:
            painter.setPen(QPen(QColor(255, 255, 255, 42 if engaged else 20), 0.82))
            painter.drawLine(points[0], points[1])
        for idx, point in enumerate(points):
            size = 8.0 if (engaged and self._active and idx == 1) else 5.8
            alpha = 94 if (idx == 1 and self._active and engaged) else 48 if (idx == 1 and self._active) else 30
            if idx == 2 and self._project_count == 0:
                alpha = 20 if not engaged else 32
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=idx == 1 and self._active,
                engaged=idx == 1 and self._active and engaged,
                tone=QColor(236, 240, 242, alpha),
            )
        painter.end()


class _AgentProjectCountRing(QFrame):
    """Oura-like micro progress ring for an agent's project-memory count."""

    def __init__(self, project_count: int, parent=None):
        super().__init__(parent)
        self._project_count = max(0, int(project_count or 0))
        self._active = False
        self._hovered = False
        self.setFixedSize(50, 50)
        self.setAccessibleName("Agent 项目记忆环")
        self._sync_accessibility()
        self.setToolTip(f"{self._project_count} 个可复盘项目")
        self.setStyleSheet("background: transparent; border: none;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._sync_accessibility()
            self.update()

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = hovered
            self.update()

    def uses_source_ports(self) -> bool:
        return True

    def _sync_accessibility(self) -> None:
        state = "当前来源" if self._active else "可选来源"
        self.setAccessibleDescription(f"{state}; {self._project_count} 个可复盘项目")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(3.0, 3.0, -3.0, -3.0)
        center = rect.center()
        engaged = self._hovered or self.hasFocus()
        lift = self._active or engaged
        progress = min(1.0, self._project_count / 6.0) if self._project_count else 0.0

        _paint_source_port(
            painter,
            rect,
            active=lift,
            engaged=engaged,
            tone=QColor(246, 248, 250, 96 if engaged else 72 if self._active else 48),
        )

        if progress:
            span = rect.width() - 12.0
            top_y = rect.top() + 6.0
            bottom_y = rect.bottom() - 6.0
            edge_alpha = 116 if engaged else 82 if self._active else 54
            painter.setPen(QPen(QColor(246, 248, 250, edge_alpha), 1.0))
            painter.drawLine(
                QPointF(rect.left() + 6.0, bottom_y),
                QPointF(rect.left() + 6.0 + span * min(progress, 0.5) * 2, bottom_y),
            )
            if progress > 0.5:
                painter.drawLine(
                    QPointF(rect.right() - 6.0, bottom_y),
                    QPointF(rect.right() - 6.0, bottom_y - (bottom_y - top_y) * (progress - 0.5) * 2),
                )
        if self._active:
            painter.setPen(QPen(QColor(255, 255, 255, 34 if engaged else 20), 0.66))
            painter.drawLine(QPointF(rect.left() - 1.0, rect.top() + 8.0), QPointF(rect.left() - 1.0, rect.bottom() - 8.0))
            painter.drawLine(QPointF(rect.right() + 1.0, rect.top() + 8.0), QPointF(rect.right() + 1.0, rect.bottom() - 8.0))

        text = f"{self._project_count:02d}"
        text_size = _pixel_text_size(text, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(center.x() - text_size.width() / 2, center.y() - text_size.height() / 2),
            text,
            scale=1,
            color=QColor(247, 249, 251, 178 if engaged else 132 if self._active else 104),
        )

        for angle in (math.radians(34), math.radians(156), math.radians(278)):
            point = QPointF(center.x() + math.cos(angle) * rect.width() * 0.39, center.y() + math.sin(angle) * rect.height() * 0.39)
            _paint_signal_pixel(painter, point, 1.8, QColor(255, 255, 255, 58 if engaged else 38 if self._active else 24))
        painter.end()


class _AgentBrandAvatar(QFrame):
    """Small brand-coded source avatar shown next to the agent name."""

    def __init__(self, agent_id: str, name: str, icon_path: Path | None = None, parent=None):
        super().__init__(parent)
        self._agent_id = profile_for_agent(agent_id, name).id
        self._name = name or profile_for_agent(agent_id, name).name
        self._active = False
        self._hovered = False
        self._official_icon_path = Path(icon_path) if icon_path and Path(icon_path).is_file() else None
        self._official_pixmap = QPixmap(str(self._official_icon_path)) if self._official_icon_path else QPixmap()
        self._resolved_icon_is_fallback = bool(
            self._official_icon_path and self._official_icon_path.name.endswith("-fallback.png")
        )
        self.setFixedSize(34, 34)
        self.setAccessibleName(f"{self._name} Agent 头像标记")
        self.setAccessibleDescription("用于快速识别 AI agent 的小型品牌头像, 与 Agent 名称并列显示")
        self.setToolTip(self._name)
        self.setStyleSheet("background: transparent; border: none;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = bool(active)
            self.update()

    def set_hovered(self, hovered: bool) -> None:
        if self._hovered != hovered:
            self._hovered = bool(hovered)
            self.update()

    def uses_agent_brand_avatar(self) -> bool:
        return True

    def uses_recognizable_agent_avatar(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_direct_official_icon_asset(self) -> bool:
        return bool(
            self._official_icon_path
            and not self._resolved_icon_is_fallback
            and not self._official_pixmap.isNull()
        )

    def uses_claude_pixel_robot_avatar(self) -> bool:
        return self._agent_id == "claude_code"

    def uses_claude_official_pixel_robot_avatar(self) -> bool:
        return self._agent_id == "claude_code" and self.uses_direct_official_icon_asset()

    def uses_claude_pixel_robot_details(self) -> bool:
        return self._agent_id == "claude_code"

    def uses_codex_terminal_bubble_avatar(self) -> bool:
        return self._agent_id == "codex"

    def uses_hermes_official_short_hair_headband_icon(self) -> bool:
        return self._agent_id == "hermes" and self.uses_direct_official_icon_asset()

    def uses_hermes_short_hair_headband_details(self) -> bool:
        return self._agent_id == "hermes"

    def uses_family_agent_avatar(self) -> bool:
        return False

    def uses_pixel_name_fallback_avatar(self) -> bool:
        return not self.uses_direct_official_icon_asset()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        accent_hex, light_hex, dark_hex = _agent_avatar_palette(self._agent_id)
        accent = QColor(accent_hex)
        light = QColor(light_hex)
        dark = QColor(dark_hex)
        lift = self._active or self._hovered

        if not self._official_pixmap.isNull():
            self._paint_official_icon_asset(painter, rect)
            painter.end()
            return
        if self._agent_id == "claude_code":
            self._paint_robot_avatar(painter, rect, accent, light, dark)
            painter.end()
            return
        if self._agent_id == "codex":
            self._paint_codex_tile(painter, rect, accent, light, lift)
            painter.end()
            return
        if self.uses_pixel_name_fallback_avatar():
            self._paint_pixel_name_avatar(painter, rect, accent, light, dark, lift)
            painter.end()
            return
        painter.end()

    def _paint_official_icon_asset(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._agent_id == "claude_code":
            target = rect.adjusted(0.0, 2.0, 0.0, -2.0)
        else:
            target = rect.adjusted(2.0, 2.0, -2.0, -2.0)
        painter.drawPixmap(target, self._official_pixmap, QRectF(self._official_pixmap.rect()))

    def _paint_robot_avatar(self, painter: QPainter, rect: QRectF, accent: QColor, light: QColor, dark: QColor) -> None:
        orange = QColor("#D77858")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setBrush(orange)
        cell = 2.0
        origin = QPointF(rect.left() + 4.0, rect.top() + 6.0)
        shape = (
            "001111111100",
            "001111111100",
            "111111111111",
            "111111111111",
            "001111111100",
            "001111111100",
            "001100110011",
            "001100110011",
        )
        for row, bits in enumerate(shape):
            for col, bit in enumerate(bits):
                if bit == "1":
                    painter.drawRect(
                        QRectF(
                            origin.x() + col * cell,
                            origin.y() + row * cell,
                            cell,
                            cell,
                        )
                    )
        eye = QColor(10, 11, 12)
        painter.setBrush(eye)
        painter.drawRect(QRectF(origin.x() + 3.0 * cell, origin.y() + 2.0 * cell, cell * 1.5, cell * 1.5))
        painter.drawRect(QRectF(origin.x() + 8.0 * cell, origin.y() + 2.0 * cell, cell * 1.5, cell * 1.5))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    def _paint_codex_tile(self, painter: QPainter, rect: QRectF, accent: QColor, light: QColor, lift: bool) -> None:
        tile = rect.adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(246, 248, 250, 248))
        tile_path = QPainterPath()
        radius = 7.0
        tile_path.moveTo(tile.left() + radius, tile.top())
        tile_path.lineTo(tile.right() - radius, tile.top())
        tile_path.cubicTo(tile.right() - 2.0, tile.top(), tile.right(), tile.top() + 2.0, tile.right(), tile.top() + radius)
        tile_path.lineTo(tile.right(), tile.bottom() - radius)
        tile_path.cubicTo(tile.right(), tile.bottom() - 2.0, tile.right() - 2.0, tile.bottom(), tile.right() - radius, tile.bottom())
        tile_path.lineTo(tile.left() + radius, tile.bottom())
        tile_path.cubicTo(tile.left() + 2.0, tile.bottom(), tile.left(), tile.bottom() - 2.0, tile.left(), tile.bottom() - radius)
        tile_path.lineTo(tile.left(), tile.top() + radius)
        tile_path.cubicTo(tile.left(), tile.top() + 2.0, tile.left() + 2.0, tile.top(), tile.left() + radius, tile.top())
        painter.drawPath(tile_path)
        painter.setBrush(QColor(0, 0, 0, 18 if lift else 10))
        painter.drawRect(tile.adjusted(6.0, tile.height() - 4.0, -6.0, -2.0))

        bubble = QRectF(tile.left() + 5.0, tile.top() + 7.0, tile.width() - 10.0, tile.height() - 13.0)
        bubble_fill = QLinearGradient(bubble.topLeft(), bubble.bottomRight())
        bubble_fill.setColorAt(0.0, QColor(170, 134, 255, 236))
        bubble_fill.setColorAt(0.42, QColor(81, 113, 255, 238))
        bubble_fill.setColorAt(1.0, QColor(57, 158, 255, 232))
        painter.setBrush(QBrush(bubble_fill))
        bubble_path = QPainterPath()
        bubble_path.moveTo(bubble.left() + 6.0, bubble.top())
        bubble_path.lineTo(bubble.right() - 6.0, bubble.top())
        bubble_path.cubicTo(bubble.right() - 2.0, bubble.top(), bubble.right(), bubble.top() + 2.0, bubble.right(), bubble.top() + 6.0)
        bubble_path.lineTo(bubble.right(), bubble.bottom() - 6.0)
        bubble_path.cubicTo(bubble.right(), bubble.bottom() - 2.0, bubble.right() - 2.0, bubble.bottom(), bubble.right() - 6.0, bubble.bottom())
        bubble_path.lineTo(bubble.left() + 6.0, bubble.bottom())
        bubble_path.cubicTo(bubble.left() + 2.0, bubble.bottom(), bubble.left(), bubble.bottom() - 2.0, bubble.left(), bubble.bottom() - 6.0)
        bubble_path.lineTo(bubble.left(), bubble.top() + 6.0)
        bubble_path.cubicTo(bubble.left(), bubble.top() + 2.0, bubble.left() + 2.0, bubble.top(), bubble.left() + 6.0, bubble.top())
        painter.drawPath(bubble_path)
        painter.setBrush(QColor(255, 255, 255, 34))
        painter.drawRect(QRectF(bubble.left() + 4.0, bubble.top() + 2.0, bubble.width() - 8.0, 2.0))
        painter.setPen(QPen(QColor(255, 255, 255, 224), 1.45))
        y = bubble.center().y() + 1.0
        painter.drawLine(QPointF(bubble.left() + 7.0, y - 4.0), QPointF(bubble.left() + 11.5, y))
        painter.drawLine(QPointF(bubble.left() + 7.0, y + 4.0), QPointF(bubble.left() + 11.5, y))
        painter.drawLine(QPointF(bubble.left() + 15.0, y + 4.0), QPointF(bubble.left() + 22.0, y + 4.0))

    def _paint_pixel_name_avatar(
        self,
        painter: QPainter,
        rect: QRectF,
        accent: QColor,
        light: QColor,
        dark: QColor,
        lift: bool,
    ) -> None:
        shell = rect.adjusted(1.0, 1.0, -1.0, -1.0)
        plate = QLinearGradient(shell.topLeft(), shell.bottomRight())
        plate.setColorAt(0.0, _with_alpha(accent, 22 if lift else 12))
        plate.setColorAt(0.48, QColor(5, 6, 7, 214 if lift else 186))
        plate.setColorAt(1.0, _with_alpha(dark, 58 if lift else 34))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(plate))
        painter.drawRect(shell)

        edge = QLinearGradient(shell.topLeft(), shell.bottomRight())
        edge.setColorAt(0.0, _with_alpha(light, 96 if lift else 60))
        edge.setColorAt(0.52, _with_alpha(accent, 52 if lift else 28))
        edge.setColorAt(1.0, _with_alpha(theme.FG_FAINT, 32 if lift else 18))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(edge), 0.62 if lift else 0.48))
        painter.drawRect(shell)

        code = _agent_code(self._agent_id)
        scale = 1
        text_size = _pixel_text_size(code, scale=scale)
        origin = QPointF(
            shell.center().x() - text_size.width() / 2,
            shell.center().y() - text_size.height() / 2,
        )
        _draw_pixel_text(
            painter,
            origin,
            code,
            scale=scale,
            color=_with_alpha(theme.FG, 228 if lift else 196),
        )

        top = QLinearGradient(QPointF(shell.left() + 3.0, shell.top() + 4.0), QPointF(shell.right() - 3.0, shell.top() + 4.0))
        top.setColorAt(0.0, QColor(255, 255, 255, 0))
        top.setColorAt(0.50, QColor(246, 248, 250, 28 if lift else 14))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top), 0.30))
        painter.drawLine(QPointF(shell.left() + 3.0, shell.top() + 4.0), QPointF(shell.right() - 3.0, shell.top() + 4.0))

class AgentSourceCell(QToolButton):
    """Single agent source cell with default, active, and hover states."""
    agent_activated = Signal(str)

    def __init__(self, agent: AgentInfo, parent=None):
        super().__init__(parent)
        self._agent_id = agent.id
        self._agent = agent
        self._active = False
        self._hovered = False
        self._phase = 0.0
        self._memory_queue = _agent_memory_queue(agent.projects)
        self._glyph: _AgentGlyph | None = None
        self._brand_avatar: _AgentBrandAvatar | None = None
        self._source_rail: _AgentSourceRail | None = None
        self._count_ring: _AgentProjectCountRing | None = None
        self._route_label: _SourceHeaderSymbol | None = None
        self.setMinimumSize(0, _SOURCE_CELL_HEIGHT)
        self.setMaximumHeight(_SOURCE_CELL_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("QToolButton { background: transparent; border: none; }")
        self.setAccessibleName(f"AI 来源: {agent.name}")
        queue_summary = " / ".join(row["name"] for row in self._memory_queue[:3])
        self.setAccessibleDescription(
            f"{_agent_blurb(agent)}; 来源交接平面; {agent.project_count} 个项目; "
            f"{_latest_active(agent.projects)}; 记忆队列 {queue_summary}"
        )
        self._build(agent)
        self.clicked.connect(self._emit_agent_activated)
        self._refresh_style()

    def sizeHint(self) -> QSize:
        return QSize(_SOURCE_CELL_WIDTH, _SOURCE_CELL_HEIGHT)

    def _build(self, agent: AgentInfo) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(34, 18, 34, 16)
        v.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(18)

        name_box = QVBoxLayout()
        name_box.setContentsMargins(0, 0, 0, 0)
        name_box.setSpacing(5)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(10)
        self._brand_avatar = _AgentBrandAvatar(agent.id, agent.name, agent.icon_path)
        title_row.addWidget(self._brand_avatar, 0, Qt.AlignmentFlag.AlignVCenter)
        name = _PixelLabel(agent.name.upper(), scale=2, color=_with_alpha(theme.FG, 232))
        name.set_lit(True)
        name.setToolTip(agent.name)
        title_row.addWidget(name, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        name_box.addLayout(title_row)
        blurb = QLabel(_agent_blurb(agent))
        blurb.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; letter-spacing: 0px; background: transparent;")
        name_box.addWidget(blurb)
        source_meta = QLabel(f"{_agent_family_label(agent.id)} / {_agent_code(agent.id)} / {_latest_active(agent.projects)}")
        source_meta.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-family: {theme.FONT_MONO}; "
            "letter-spacing: 1px; background: transparent;"
        )
        name_box.addWidget(source_meta)
        top.addLayout(name_box, 1)

        self._count_ring = _AgentProjectCountRing(agent.project_count)
        top.addWidget(self._count_ring, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)

        self._source_rail = _AgentSourceRail(agent.project_count, active=self._active)
        v.addWidget(self._source_rail)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(8)
        latest = QLabel(_latest_active(agent.projects))
        latest.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        meta.addWidget(latest)
        meta.addStretch(1)
        self._route_label = _SourceHeaderSymbol(width=46, color=_with_alpha(theme.FG_FAINT, 52))
        meta.addWidget(self._route_label)
        v.addLayout(meta)
        v.addStretch(1)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            if self._glyph:
                self._glyph.set_active(active)
            if self._brand_avatar:
                self._brand_avatar.set_active(active)
            if self._source_rail:
                self._source_rail.set_active(active)
            if self._count_ring:
                self._count_ring.set_active(active)
            self._refresh_style()

    def uses_expanded_source_tile(self) -> bool:
        return True

    def uses_single_column_source_runway(self) -> bool:
        return True

    def uses_compact_brand_icon_source_rows(self) -> bool:
        return True

    def uses_no_left_source_portrait_block(self) -> bool:
        return True

    def uses_three_row_memory_queue(self) -> bool:
        return True

    def uses_live_memory_queue(self) -> bool:
        return True

    def uses_contextual_detail_reveal(self) -> bool:
        return True

    def uses_quiet_source_row_system(self) -> bool:
        return True

    def uses_source_handoff_plane(self) -> bool:
        return True

    def uses_shared_dynamic_accents(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_single_source_focus_beam(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_reference_scale_command_slabs(self) -> bool:
        return True

    def uses_readable_graphite_source_slabs(self) -> bool:
        return True

    def uses_premium_source_command_rows(self) -> bool:
        return True

    def uses_command_scale_source_rows(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return self._glyph.uses_cursor_scale_micro_symbols() if self._glyph else True

    def uses_cursor_graphite_source_rows(self) -> bool:
        return True

    def uses_reduced_source_row_noise(self) -> bool:
        return True

    def uses_agent_brand_avatars(self) -> bool:
        return True

    def memory_queue_snapshot(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._memory_queue]

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % (math.pi * 2)
        self.update()

    def _refresh_style(self) -> None:
        self.update()

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = True
        if self._glyph:
            self._glyph.set_hovered(True)
        if self._brand_avatar:
            self._brand_avatar.set_hovered(True)
        if self._source_rail:
            self._source_rail.set_hovered(True)
        if self._count_ring:
            self._count_ring.set_hovered(True)
        if self._route_label:
            self._route_label.set_color(_with_alpha(theme.FG_FAINT, 82))
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hovered = False
        if self._glyph:
            self._glyph.set_hovered(False)
        if self._brand_avatar:
            self._brand_avatar.set_hovered(False)
        if self._source_rail:
            self._source_rail.set_hovered(False)
        if self._count_ring:
            self._count_ring.set_hovered(False)
        if self._route_label:
            self._route_label.set_color(_with_alpha(theme.FG_FAINT, 52))
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor(_agent_accent(self._agent_id))
        engaged = self._hovered or self.hasFocus()
        selected = self._active
        lift = selected or engaged
        detail = engaged

        painter.setPen(Qt.PenStyle.NoPen)
        base = QColor(20, 21, 21) if lift else QColor(13, 14, 14)
        base.setAlpha(206 if lift else 178)
        painter.setBrush(base)
        painter.drawRect(rect)

        depth = QLinearGradient(rect.topLeft(), rect.bottomRight())
        depth.setColorAt(0.0, QColor(255, 255, 255, 3 if lift else 2))
        depth.setColorAt(0.24, QColor(255, 255, 255, 0))
        depth.setColorAt(0.70, QColor(0, 0, 0, 6 if lift else 4))
        depth.setColorAt(1.0, QColor(0, 0, 0, 24 if lift else 18))
        painter.setBrush(QBrush(depth))
        painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))
        field_phase = 0.18 if theme.reduce_motion_enabled() else (
            self._phase / math.tau + _agent_signature_seed(self._agent_id) / 23.0
        )
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            field_phase,
            tone=accent,
            intensity=0.065 if detail else 0.045 if selected else 0.022,
            upper_bias=0.24,
        )

        wash = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.06, rect.top() + rect.height() * 0.12),
            QPointF(rect.right() - rect.width() * 0.12, rect.top() + rect.height() * 0.52),
        )
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.25, QColor(246, 248, 250, 1 if detail else 0))
        wash.setColorAt(0.47, _with_alpha(accent, 2 if detail else 1 if selected else 0))
        wash.setColorAt(0.70, QColor(246, 248, 250, 1 if detail or selected else 0))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        upper_band = QRectF(rect.left() + 28, rect.top() + 18, rect.width() - 60, rect.height() * 0.33)
        band = QLinearGradient(upper_band.topLeft(), upper_band.topRight())
        band.setColorAt(0.0, QColor(255, 255, 255, 0))
        band.setColorAt(0.34, QColor(248, 250, 252, 1 if detail else 0))
        band.setColorAt(0.62, _with_alpha(accent, 1 if detail else 0))
        band.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(band))
        painter.drawRect(upper_band)

        command_column = QRectF(rect.left() + 20, rect.top() + 22, _SOURCE_ICON_COLUMN_WIDTH, rect.height() - 66)
        column_wash = QLinearGradient(command_column.topLeft(), command_column.bottomRight())
        column_wash.setColorAt(0.0, QColor(255, 255, 255, 1 if detail else 0))
        column_wash.setColorAt(0.48, _with_alpha(accent, 1 if detail else 0))
        column_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(column_wash))
        painter.drawRect(command_column)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 2 if detail else 0), 0.22))
        painter.drawLine(QPointF(command_column.right(), command_column.top() + 8), QPointF(command_column.right(), command_column.bottom() - 8))
        self._paint_source_handoff_plane(painter, rect, accent, lift=detail, field_phase=field_phase)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        grain_shift = 5 if lift else 0
        painter.setPen(Qt.PenStyle.NoPen)
        if detail:
            for gy in range(int(rect.top()) + 10, int(rect.bottom()) - 8, 18):
                for gx in range(int(rect.left()) + 10, int(rect.right()) - 8, 38):
                    checksum = (gx * 11 + gy * 17 + grain_shift) % 67
                    if checksum in {0, 9}:
                        painter.setBrush(QColor(255, 255, 255, 1))
                        painter.drawRect(QRectF(gx, gy, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        paint_twinkling_star_specks(
            painter,
            rect.adjusted(30.0, 18.0, -26.0, -28.0),
            field_phase,
            density=2 if detail else 0,
            tone=accent,
            signal_alpha=2 if detail else 0,
        )
        if detail:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 142.0, rect.top() + 76.0, 40.0, 32.0),
                field_phase + 0.37,
                tone=QColor(246, 248, 250),
                alpha=1,
            )

        if detail:
            local_wash = QLinearGradient(
                QPointF(rect.left() + 8, rect.top() + 12),
                QPointF(rect.left() + 190, rect.top() + 82),
            )
            local_wash.setColorAt(0.0, _with_alpha(accent, 3 if self._active else 1))
            local_wash.setColorAt(0.52, QColor(229, 233, 236, 2 if self._active else 1))
            local_wash.setColorAt(1.0, QColor(229, 233, 236, 0))
            painter.setBrush(QBrush(local_wash))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 3 if lift else 1))
        rim.setColorAt(0.45, QColor(255, 255, 255, 1 if lift else 0))
        rim.setColorAt(1.0, QColor(255, 255, 255, 3 if lift else 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rim), 0.30))
        painter.drawRect(rect)

        id_alpha = 54 if detail else 0
        if id_alpha:
            _paint_micro_source_mark(
                painter,
                QPointF(rect.left() + 17, rect.top() + 12),
                width=34.0,
                alpha=id_alpha,
                tone=theme.FG_FAINT,
            )
        count_text = f"{self._agent.project_count:02d}"
        count_size = _pixel_text_size(count_text, scale=1)
        count_alpha = 56 if detail else 0
        if count_alpha:
            _draw_pixel_text(
                painter,
                QPointF(rect.right() - 17 - count_size.width(), rect.top() + 13),
                count_text,
                scale=1,
                color=_with_alpha(accent, count_alpha),
            )

        center_line_y = rect.center().y() + 30
        if detail:
            center_line = QLinearGradient(
                QPointF(rect.left() + 32, center_line_y),
                QPointF(rect.right() - 32, center_line_y),
            )
            center_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            center_line.setColorAt(0.34, QColor(255, 255, 255, 2 if detail else 1))
            center_line.setColorAt(0.72, _with_alpha(accent, 3 if detail else 1))
            center_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(center_line), 0.46))
            painter.drawLine(
                QPointF(rect.left() + 24, center_line_y),
                QPointF(rect.right() - 24, center_line_y),
            )
            if detail:
                for offset in (0.24, 0.52, 0.80):
                    mark_x = rect.left() + rect.width() * offset
                    painter.setPen(QPen(QColor(255, 255, 255, 6), 0.28))
                    painter.drawLine(QPointF(mark_x, center_line_y - 4.0), QPointF(mark_x, center_line_y + 4.0))

        if detail:
            self._paint_memory_queue_readout(painter, rect, accent, lift=detail)

        _paint_source_scan_spine(
            painter,
            rect,
            signal_alpha=4 if detail else 2 if selected else 1,
            tone=accent,
        )
        painter.setPen(QPen(QColor(255, 255, 255, 2 if lift else 0), 0.22))
        painter.drawLine(QPointF(rect.left() + 15, rect.top() + 1.2), QPointF(rect.left() + 76, rect.top() + 1.2))
        painter.drawLine(QPointF(rect.right() - 80, rect.bottom() - 1.2), QPointF(rect.right() - 15, rect.bottom() - 1.2))

        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        if self._active:
            active = _with_alpha(accent, 18 if detail else 10)
            painter.setPen(QPen(active, 0.42))
            painter.drawLine(QPointF(rect.left() + 14, rect.bottom() - 1.2), QPointF(rect.right() - 14, rect.bottom() - 1.2))

        painter.end()
        super().paintEvent(event)

    def _paint_source_handoff_plane(
        self,
        painter: QPainter,
        rect: QRectF,
        accent: QColor,
        *,
        lift: bool,
        field_phase: float,
    ) -> None:
        plane = QRectF(
            rect.left() + _SOURCE_ROW_ROUTE_LEFT,
            rect.top() + 92.0,
            rect.width() - _SOURCE_ROW_ROUTE_LEFT - 44.0,
            38.0,
        )
        if plane.width() < 190:
            return

        painter.save()
        if not lift:
            painter.restore()
            return

        wash = QLinearGradient(plane.topLeft(), plane.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 2 if lift else 1))
        wash.setColorAt(0.45, _with_alpha(accent, 3 if lift else 1))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(plane)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        guide = QLinearGradient(QPointF(plane.left(), plane.center().y()), QPointF(plane.right(), plane.center().y()))
        guide.setColorAt(0.0, QColor(255, 255, 255, 0))
        guide.setColorAt(0.24, QColor(246, 248, 250, 6 if lift else 3))
        guide.setColorAt(0.58, _with_alpha(accent, 8 if lift else 4))
        guide.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(guide), 0.36))
        painter.drawLine(QPointF(plane.left() + 4.0, plane.center().y()), QPointF(plane.right() - 4.0, plane.center().y()))

        _paint_field_brackets(
            painter,
            plane.adjusted(0.5, 0.5, -0.5, -0.5),
            color=QColor(246, 248, 250, 10 if lift else 6),
            length=8.0,
            width=0.34,
        )

        family = _agent_family_label(self._agent_id)
        status = f"{self._agent.project_count:02d}" if self._agent.project_count else "00"
        _paint_micro_source_mark(
            painter,
            QPointF(plane.left() + 8.0, plane.top() + 5.0),
            width=34.0,
            alpha=28 if lift else 18,
            tone=theme.FG_FAINT,
        )
        _draw_pixel_text(
            painter,
            QPointF(plane.left() + 8.0, plane.bottom() - 13.0),
            family[:7],
            scale=1,
            color=_with_alpha(accent, 68 if lift else 48),
        )

        route_text = f"{self._agent.project_count:02d}"
        route_size = _pixel_text_size(route_text, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(plane.right() - route_size.width() - 8.0, plane.top() + 7.0),
            route_text,
            scale=1,
            color=_with_alpha(theme.FG, 66 if lift else 46),
        )
        status_size = _pixel_text_size(status, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(plane.right() - status_size.width() - 8.0, plane.bottom() - 14.0),
            status,
            scale=1,
            color=_with_alpha(accent if self._agent.project_count else theme.FG_DIM, 70 if lift else 46),
        )

        left_anchor = QPointF(rect.left() + _SOURCE_ICON_COLUMN_WIDTH + 42.0, plane.center().y())
        bridge = QLinearGradient(left_anchor, QPointF(plane.left(), plane.center().y()))
        bridge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bridge.setColorAt(0.72, QColor(246, 248, 250, 7 if lift else 3))
        bridge.setColorAt(1.0, _with_alpha(accent, 9 if lift else 4))
        painter.setPen(QPen(QBrush(bridge), 0.32))
        painter.drawLine(left_anchor, QPointF(plane.left(), plane.center().y()))

        for index, ratio in enumerate((0.22, 0.50, 0.78)):
            x = plane.left() + plane.width() * ratio
            pulse = (1 + math.sin(field_phase * math.tau + index * 0.73 + _agent_signature_seed(self._agent_id))) / 2
            painter.setPen(QPen(QColor(246, 248, 250, int(7 + pulse * (12 if lift else 6))), 0.32))
            painter.drawLine(QPointF(x, plane.center().y() - 5.2), QPointF(x, plane.center().y() + 5.2))
            _paint_signal_pixel(
                painter,
                QPointF(x, plane.center().y()),
                1.3 + pulse * 0.5,
                _with_alpha(accent if index == 1 else theme.FG, int(14 + pulse * (26 if lift else 14))),
            )

        sweep_t = 0.33 if theme.reduce_motion_enabled() else (field_phase * 0.72 + 0.17) % 1.0
        sweep_x = plane.left() + plane.width() * sweep_t
        sweep = QLinearGradient(QPointF(sweep_x - 34.0, plane.top() + 3.0), QPointF(sweep_x + 18.0, plane.bottom() - 3.0))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.58, _with_alpha(accent, 11 if lift else 5))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 0.28))
        painter.drawLine(QPointF(sweep_x - 34.0, plane.top() + 3.0), QPointF(sweep_x + 18.0, plane.bottom() - 3.0))
        painter.restore()

    def _paint_memory_queue_readout(
        self,
        painter: QPainter,
        rect: QRectF,
        accent: QColor,
        *,
        lift: bool,
    ) -> None:
        queue_rect = QRectF(rect.right() - 258.0, rect.bottom() - 88.0, 222.0, 58.0)
        if queue_rect.left() < rect.left() + _SOURCE_ROW_ROUTE_LEFT + 118.0:
            return

        painter.save()
        panel = QLinearGradient(queue_rect.topLeft(), queue_rect.bottomRight())
        panel.setColorAt(0.0, QColor(255, 255, 255, 3 if lift else 1))
        panel.setColorAt(0.42, _with_alpha(accent, 3 if lift else 1))
        panel.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(panel))
        painter.drawRect(queue_rect)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12 if lift else 6), 0.40))
        _paint_field_brackets(
            painter,
            queue_rect.adjusted(0.5, 0.5, -0.5, -0.5),
            color=QColor(246, 248, 250, 20 if lift else 10),
            length=7.0,
            width=0.36,
        )

        _draw_pixel_text(
            painter,
            QPointF(queue_rect.left() + 6.0, queue_rect.top() + 5.0),
            "QUEUE",
            scale=1,
            color=_with_alpha(theme.FG_FAINT, 90 if lift else 64),
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(queue_rect.right() - 36.0, queue_rect.top() + 7.0, 23.0, 18.0),
            (_agent_signature_seed(self._agent_id) / 17.0)
            + (0.0 if theme.reduce_motion_enabled() else self._phase / math.tau),
            tone=accent,
            alpha=6 if lift else 3,
        )

        mono = theme.FONT_MONO.split(",")[0].strip(' "')
        font = QFont()
        font.setFamily(mono)
        font.setPointSize(8)
        painter.setFont(font)
        for index, row in enumerate(self._memory_queue[:3]):
            y = queue_rect.top() + 21.0 + index * 11.6
            hot = row["state"] == "READY"
            point_alpha = 74 if hot and lift else 52 if hot else 30
            _paint_signal_pixel(
                painter,
                QPointF(queue_rect.left() + 8.0, y + 4.0),
                1.8 if hot else 1.3,
                _with_alpha(accent if hot else theme.FG_DIM, point_alpha),
            )
            painter.setPen(QColor(theme.FG if hot and lift else theme.FG_DIM))
            painter.drawText(
                QRectF(queue_rect.left() + 16.0, y - 2.0, 128.0, 11.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                row["name"],
            )
            painter.setPen(QColor(theme.FG_FAINT))
            painter.drawText(
                QRectF(queue_rect.right() - 62.0, y - 2.0, 55.0, 11.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                row["date"],
            )
        painter.restore()

    def _emit_agent_activated(self, _checked: bool = False) -> None:
        self.agent_activated.emit(self._agent_id)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS:
            self.click()
            ev.accept()
            return
        super().keyPressEvent(ev)


class _ResumeCourseBand(QFrame):
    """One quiet, local-only route back into the last persisted course."""

    activated = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_path = ""
        self._lesson_id = ""
        self.setObjectName("ResumeCourseBand")
        self.setAccessibleName("继续上次课程")
        self.setMinimumHeight(92)
        self.setMaximumHeight(108)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#ResumeCourseBand {"
            " background: rgba(183,170,132,5);"
            " border: none;"
            " border-top: 1px solid rgba(183,170,132,30);"
            " border-bottom: 1px solid rgba(166,170,163,20);"
            "}"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 16, 14)
        layout.setSpacing(16)

        marker = QFrame()
        marker.setObjectName("ResumeCourseMarker")
        marker.setFixedWidth(2)
        marker.setStyleSheet(
            "QFrame#ResumeCourseMarker {"
            " background: rgba(183,170,132,112); border: none;"
            "}"
        )
        layout.addWidget(marker)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(4)
        self._eyebrow = _PixelLabel(
            "CONTINUE",
            scale=1,
            color=_with_alpha(theme.ACCENT_AMBER, 188),
        )
        copy.addWidget(self._eyebrow)
        self._title = QLabel()
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 17px; font-weight: 700;"
            " background: transparent; border: none;"
        )
        self._title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        copy.addWidget(self._title)
        self._detail = QLabel()
        self._detail.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px;"
            " background: transparent; border: none;"
        )
        self._detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        copy.addWidget(self._detail)
        layout.addLayout(copy, 1)

        self._state = QLabel()
        self._state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._state.setStyleSheet(
            f"color: {theme.ACCENT_AMBER}; font-size: 11px;"
            " background: transparent; border: none;"
        )
        layout.addWidget(self._state)

        self._button = QToolButton()
        self._button.setObjectName("ResumeCourseButton")
        self._button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._button.setFixedSize(154, 42)
        self._button.setStyleSheet(
            f"QToolButton#ResumeCourseButton {{ color: {theme.FG};"
            " background: rgba(255,255,255,3);"
            " border: 1px solid rgba(183,170,132,62);"
            " font-size: 13px; font-weight: 700; padding: 0 12px; }"
            "QToolButton#ResumeCourseButton:hover,"
            " QToolButton#ResumeCourseButton:focus {"
            " background: rgba(183,170,132,12);"
            " border-color: rgba(183,170,132,118); }"
            "QToolButton#ResumeCourseButton:pressed {"
            " background: rgba(183,170,132,18); }"
        )
        self._button.clicked.connect(self._activate)
        layout.addWidget(self._button)
        self.hide()

    def set_resume(self, payload: dict | None) -> None:
        data = dict(payload or {})
        path = str(data.get("path") or "").strip()
        if not path:
            self._project_path = ""
            self._lesson_id = ""
            self.hide()
            return
        self._project_path = path
        self._lesson_id = str(data.get("lesson_id") or "").strip()
        title = str(data.get("title") or Path(path).name or "上次项目")
        action = str(data.get("action_label") or "继续课程")
        status = str(data.get("status_label") or "课程已就绪")
        detail = str(data.get("detail") or "恢复本地课程进度")
        self._title.setText(f"继续 {title}")
        self._title.setToolTip(path)
        self._detail.setText(_clip_line(detail, 72))
        self._state.setText(status)
        self._button.setText(f"{action}  →")
        self._button.setAccessibleName(f"{action}: {title}")
        self._button.setAccessibleDescription(
            (
                f"直接恢复 {title} 的当前关卡"
                if self._lesson_id
                else f"恢复 {title} 的本地课程与学习进度"
            )
        )
        self.setAccessibleDescription(
            f"{title}; {status}; {detail}; {action}"
        )
        self.show()

    def _activate(self) -> None:
        if self._project_path:
            self.activated.emit(self._project_path, self._lesson_id)


class AgentDiscoveryView(QWidget):
    """空状态总页面."""
    agent_opened = Signal(str, str)  # (agent id, display name)
    project_selected = Signal(str)  # 项目文件夹路径
    resume_requested = Signal(str, str)  # (项目文件夹路径, 当前关卡 id)
    project_browse_requested = Signal()
    session_unavailable = Signal(str, str)  # (agent_name, message) — 暂不可导入的 session 提示

    def __init__(self, parent=None):
        super().__init__(parent)
        self._agents: dict[str, AgentInfo] = {}
        self._source_cells: dict[str, AgentSourceCell] = {}
        self._source_columns = 1
        self._active_id: str | None = None
        self._project_indexes: dict[str, dict] = {}  # path -> 记忆索引
        self._project_learning_states: dict[str, dict] = {}
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setObjectName("AgentDiscoveryAmbientTimer")
        self._timer.setInterval(800)
        self._timer.timeout.connect(self._advance_background)
        self.setStyleSheet("AgentDiscoveryView { background: transparent; }")
        self._build()
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._sync_motion)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        self._sync_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_background(self) -> None:
        if not self._motion_active():
            self._sync_motion()
            return
        # Keep the original drift speed while avoiding a full-page repaint.
        self._phase = (self._phase + 0.0168) % (math.pi * 2)
        for cell in self._source_cells.values():
            if not cell.visibleRegion().isEmpty():
                cell.set_animation_phase(self._phase)
        if self._overview_drop_signal.isVisible():
            self._overview_drop_signal.set_animation_phase(
                (self._phase * 7.2) % 1.0
            )

    def ambient_refresh_interval_ms(self) -> int:
        return self._timer.interval()

    def _application_is_active(self) -> bool:
        if os.environ.get("DEBRIEF_RUNTIME_BUDGET_ACTIVE") == "1":
            return True
        app = QApplication.instance()
        return app is None or app.applicationState() == Qt.ApplicationState.ApplicationActive

    def _motion_active(self) -> bool:
        return (
            self.isVisible()
            and bool(self._agents)
            and self.is_showing_overview()
            and not theme.reduce_motion_enabled()
            and self._application_is_active()
        )

    def _sync_motion(self, *_args) -> None:
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._motion_active():
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def uses_agentic_black_field(self) -> bool:
        return True

    def uses_graphite_agent_canvas(self) -> bool:
        return True

    def uses_single_column_source_runway(self) -> bool:
        return self._source_columns == 1

    def uses_micro_motion_details(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_quiet_hero_stage(self) -> bool:
        return True

    def uses_reference_scale_command_slabs(self) -> bool:
        return True

    def uses_calm_premium_motion(self) -> bool:
        return True

    def uses_minimal_entry_header_symbol(self) -> bool:
        return False

    def uses_compact_entry_icon_dock(self) -> bool:
        return False

    def uses_icon_only_entry_header(self) -> bool:
        return False

    def uses_compact_entry_copy(self) -> bool:
        return True

    def uses_restored_entry_label_and_description(self) -> bool:
        return True

    def uses_single_wordmark_entry(self) -> bool:
        return True

    def uses_restrained_entry_whitespace(self) -> bool:
        return True

    def uses_ide_code_backdrop(self) -> bool:
        return True

    def uses_background_code_context(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG))

        content = rect.adjusted(34, 22, -34, -22)
        self._paint_agentic_black_field(painter, content)
        self._paint_restrained_code_texture(painter, content)
        self._paint_entry_copy_scrim(painter, content)

        painter.end()
        super().paintEvent(event)

    def _paint_entry_copy_scrim(self, painter: QPainter, content: QRectF) -> None:
        scrim = QRectF(
            content.left(),
            content.top(),
            min(content.width() * 0.47, 690.0),
            min(content.height() * 0.34, 330.0),
        )
        horizontal = QLinearGradient(scrim.topLeft(), scrim.topRight())
        horizontal.setColorAt(0.0, QColor(0, 0, 0, 218))
        horizontal.setColorAt(0.58, QColor(0, 0, 0, 168))
        horizontal.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(horizontal))
        painter.drawRect(scrim)

        vertical = QLinearGradient(scrim.topLeft(), scrim.bottomLeft())
        vertical.setColorAt(0.0, QColor(0, 0, 0, 110))
        vertical.setColorAt(0.68, QColor(0, 0, 0, 74))
        vertical.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(vertical))
        painter.drawRect(scrim)

    def _paint_restrained_code_texture(self, painter: QPainter, content: QRectF) -> None:
        """Paint a quiet IDE-like code backdrop without competing with the wordmark."""
        if content.width() < 360 or content.height() < 240:
            return

        painter.save()
        phase = 0.0 if self._reduced_motion else self._phase
        font = QFont()
        font.setFamilies(list(theme.FONT_MONO_FAMILIES))
        font.setPointSize(14)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        line_h = 27.0
        left = content.left() + 56.0
        top = content.top() + 35.0 + (0.0 if self._reduced_motion else math.sin(phase * 0.24) * 2.0)
        code_lines: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
            ("01", (("async ", "kw"), ("def build_debrief_route", "fn"), ("(agent, project):", "fg"))),
            ("02", (("    trace = ", "fg"), ("await ", "kw"), ("agent.read_history", "fn"), ("(project.path)", "fg"))),
            ("03", (("    memory = ", "fg"), ("KnowledgeGraph", "type"), (".from_trace(trace)", "fg"))),
            ("04", (("    gaps = memory.find", "fg"), ("(kind=", "fg"), ("\"knowledge_debt\"", "str"), (")", "fg"))),
            ("05", (("    lesson = ", "fg"), ("ModelRouter", "type"), (".plan_next_step(memory, gaps)", "fg"))),
            ("06", (("    queue.push", "fn"), ("({", "fg"), ("\"source\"", "str"), (": agent.name, ", "fg"), ("\"review\"", "str"), (": lesson})", "fg"))),
            ("07", (("    return ", "kw"), ("ReviewRoute", "type"), ("(memory=memory, next_lesson=lesson)", "fg"))),
            ("08", (("# developer sees the path, not another black box", "comment"),)),
            ("09", (("route = ", "fg"), ("await ", "kw"), ("build_debrief_route", "fn"), ("(claude_code, local_repo)", "fg"))),
            ("10", (("ui.mount", "fn"), ("(route, mode=", "fg"), ("\"teaching_review\"", "str"), (")", "fg"))),
        )
        palette = {
            "fg": QColor(230, 236, 238, 72),
            "kw": QColor(255, 126, 126, 82),
            "fn": QColor(178, 125, 255, 86),
            "type": QColor(128, 224, 131, 86),
            "str": QColor(146, 229, 134, 82),
            "comment": QColor(198, 204, 206, 52),
            "line": QColor(184, 190, 194, 46),
        }
        band_alpha = 22
        band = QLinearGradient(QPointF(content.left(), top + line_h * 2.28), QPointF(content.right(), top + line_h * 2.28))
        band.setColorAt(0.0, QColor(40, 88, 58, 0))
        band.setColorAt(0.20, QColor(40, 88, 58, band_alpha))
        band.setColorAt(0.68, QColor(40, 88, 58, band_alpha + 4))
        band.setColorAt(1.0, QColor(40, 88, 58, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(band))
        painter.drawRect(QRectF(content.left(), top + line_h * 2.02, content.width(), line_h * 1.10))

        warn = QLinearGradient(QPointF(content.left(), top + line_h * 3.28), QPointF(content.right(), top + line_h * 3.28))
        warn.setColorAt(0.0, QColor(92, 48, 42, 0))
        warn.setColorAt(0.20, QColor(92, 48, 42, 18))
        warn.setColorAt(0.68, QColor(92, 48, 42, 20))
        warn.setColorAt(1.0, QColor(92, 48, 42, 0))
        painter.setBrush(QBrush(warn))
        painter.drawRect(QRectF(content.left(), top + line_h * 3.02, content.width(), line_h * 1.10))

        for index, (line_no, segments) in enumerate(code_lines):
            y = top + index * line_h
            if y > content.bottom() - 74:
                break
            painter.setPen(QPen(palette["line"], 0.2))
            painter.drawText(QPointF(left - 38.0, y), line_no)
            x = left
            for text, role in segments:
                painter.setPen(QPen(palette[role], 0.2))
                painter.drawText(QPointF(x, y), text)
                x += metrics.horizontalAdvance(text)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        guide_y = top + line_h * 10.25
        guide = QLinearGradient(QPointF(content.left() + 48.0, guide_y), QPointF(content.right() - 48.0, guide_y))
        guide.setColorAt(0.0, QColor(255, 255, 255, 0))
        guide.setColorAt(0.42, QColor(255, 255, 255, 8))
        guide.setColorAt(0.68, QColor(214, 232, 238, 5))
        guide.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(guide), 0.32))
        painter.drawLine(QPointF(content.left() + 48.0, guide_y), QPointF(content.right() - 48.0, guide_y))
        painter.restore()

    def _paint_agentic_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(20, 21, 20, 238))
        base.setColorAt(0.36, QColor(10, 11, 11, 248))
        base.setColorAt(1.0, QColor(3, 4, 5, 255))
        painter.fillRect(content, QBrush(base))
        phase = 0.0 if self._reduced_motion else (self._phase / math.tau)
        paint_black_field_lumen(
            painter,
            content.adjusted(8.0, 5.0, -8.0, -10.0),
            phase + 0.17,
            tone="#D6E8EE",
            intensity=0.26,
            upper_bias=0.17,
        )

        grazing = QLinearGradient(
            QPointF(content.left() + content.width() * 0.08, content.top() + content.height() * 0.06),
            QPointF(content.left() + content.width() * 0.88, content.top() + content.height() * 0.28),
        )
        grazing.setColorAt(0.0, QColor(255, 255, 255, 0))
        grazing.setColorAt(0.36, QColor(246, 248, 250, 2))
        grazing.setColorAt(0.54, QColor(214, 232, 238, 1))
        grazing.setColorAt(1.0, QColor(255, 255, 255, 0))
        grazing_plane = QRectF(
            content.left() + content.width() * 0.06,
            content.top() + content.height() * 0.06,
            content.width() * 0.82,
            content.height() * 0.24,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grazing))
        painter.drawRect(grazing_plane)

        side_light = QLinearGradient(
            QPointF(content.right() - content.width() * 0.34, content.top() + content.height() * 0.16),
            QPointF(content.right() - content.width() * 0.10, content.top() + content.height() * 0.48),
        )
        side_light.setColorAt(0.0, QColor(255, 255, 255, 0))
        side_light.setColorAt(0.60, QColor(246, 248, 250, 1))
        side_light.setColorAt(0.78, QColor(214, 232, 238, 0))
        side_light.setColorAt(1.0, QColor(255, 255, 255, 0))
        blade = QPainterPath()
        blade.moveTo(content.right() - content.width() * 0.34, content.top() + content.height() * 0.10)
        blade.lineTo(content.right() - content.width() * 0.06, content.top() + content.height() * 0.02)
        blade.lineTo(content.right() - content.width() * 0.03, content.top() + content.height() * 0.54)
        blade.lineTo(content.right() - content.width() * 0.22, content.top() + content.height() * 0.43)
        blade.closeSubpath()
        painter.setBrush(QBrush(side_light))
        painter.drawPath(blade)

        lower_falloff = QLinearGradient(QPointF(content.center().x(), content.top()), QPointF(content.center().x(), content.bottom()))
        lower_falloff.setColorAt(0.0, QColor(0, 0, 0, 0))
        lower_falloff.setColorAt(0.44, QColor(0, 0, 0, 54))
        lower_falloff.setColorAt(1.0, QColor(0, 0, 0, 174))
        painter.setBrush(QBrush(lower_falloff))
        painter.drawRect(content)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        horizon_y = content.top() + content.height() * 0.29
        horizon = QLinearGradient(QPointF(content.left() + 42, horizon_y), QPointF(content.right() - 42, horizon_y))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.36, QColor(255, 255, 255, 2))
        horizon.setColorAt(0.62, QColor(214, 232, 238, 2))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizon), 0.32))
        painter.drawLine(QPointF(content.left() + 42, horizon_y), QPointF(content.right() - 42, horizon_y))

        for index in range(4):
            t = index / 3
            y = content.top() + content.height() * (0.11 + t * 0.14)
            line = QLinearGradient(QPointF(content.left() + 54, y), QPointF(content.right() - 54, y + 19))
            line.setColorAt(0.0, QColor(255, 255, 255, 0))
            line.setColorAt(0.46, QColor(255, 255, 255, 1 if index == 0 else 0))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.20))
            painter.drawLine(QPointF(content.left() + 54, y), QPointF(content.right() - 54, y + 19))

        grain_phase = int((self._phase / (math.pi * 2)) * 97)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(content.top()) + 4, int(content.bottom()) - 4, 19):
            for x in range(int(content.left()) + 4, int(content.right()) - 4, 23):
                checksum = (x * 17 + y * 29 + grain_phase * 7) % 127
                if checksum in {0, 41}:
                    alpha = 1 + (checksum % 2)
                    painter.setBrush(QColor(255, 255, 255, alpha))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(62, 30, 62, 28)
        root.setSpacing(0)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._scene_stack = QStackedWidget()
        self._scene_stack.setObjectName("AgentMemorySceneStack")
        self._scene_stack.setStyleSheet(
            "QStackedWidget#AgentMemorySceneStack { background: transparent; border: none; }"
        )
        root.addWidget(self._scene_stack)

        self._overview_scene = QWidget()
        self._overview_scene.setObjectName("AgentMemoryOverviewScene")
        overview = QVBoxLayout(self._overview_scene)
        overview.setContentsMargins(0, 0, 0, 0)
        overview.setSpacing(34)
        overview.setAlignment(Qt.AlignmentFlag.AlignTop)

        hero = QHBoxLayout()
        hero.setContentsMargins(4, 2, 4, 0)
        hero.setSpacing(0)

        self._entry_icon_dock = None
        self._entry_source_mark = None
        self._hero_signal = None
        self._entry_copy = _EntryCopyBlock()
        hero.addWidget(self._entry_copy, 0, Qt.AlignmentFlag.AlignTop)
        hero.addStretch(1)
        overview.addLayout(hero)
        overview.addSpacing(26)

        self._resume_course = _ResumeCourseBand()
        self._resume_course.activated.connect(self.resume_requested.emit)
        overview.addWidget(self._resume_course)
        overview.addSpacing(12)

        self._source_scroller = QScrollArea()
        self._source_scroller.setObjectName("AgentSourceScroller")
        self._source_scroller.setAccessibleName("AI 来源记忆跑道")
        self._source_scroller.setAccessibleDescription("来源选项以宽松 source command row 呈现，可上下滚动浏览")
        self._source_scroller.setWidgetResizable(True)
        self._source_scroller.setFrameShape(QFrame.Shape.NoFrame)
        self._source_scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._source_scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._source_scroller.setMinimumHeight(390)
        self._source_scroller.setMaximumHeight(468)
        self._source_scroller.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._source_scroller.setStyleSheet(
            "QScrollArea#AgentSourceScroller { background: transparent; border: none; }"
            "QScrollArea#AgentSourceScroller > QWidget > QWidget { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 3px; margin: 22px 0 22px 0; }"
            "QScrollBar::handle:vertical { background: rgba(214,232,238,10); min-height: 52px; }"
            "QScrollBar::handle:vertical:hover { background: rgba(245,248,250,26); }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
        )
        self._source_cells_surface = QFrame()
        self._source_cells_surface.setObjectName("AgentSourceTileSurface")
        self._source_cells_surface.setStyleSheet("QFrame#AgentSourceTileSurface { background: transparent; border: none; }")
        self._source_cells_surface.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Preferred,
        )
        self._source_cells_grid = QGridLayout(self._source_cells_surface)
        self._source_cells_grid.setSpacing(14)
        self._source_cells_grid.setContentsMargins(0, 6, 0, 24)
        self._source_cells_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._source_scroller.setWidget(self._source_cells_surface)
        overview.addWidget(self._source_scroller)

        self._overview_drop_signal = ProjectIntakeSignal(
            compact=True,
            active=True,
            auto_animate=False,
        )
        overview.addWidget(self._overview_drop_signal)
        overview.addStretch(1)
        self._scene_stack.addWidget(self._overview_scene)

        self._detail_scene = QWidget()
        self._detail_scene.setObjectName("AgentMemoryDetailScene")
        detail = QVBoxLayout(self._detail_scene)
        detail.setContentsMargins(0, 0, 0, 0)
        detail.setSpacing(28)
        detail.setAlignment(Qt.AlignmentFlag.AlignTop)

        detail_header = QHBoxLayout()
        detail_header.setContentsMargins(0, 0, 0, 2)
        detail_header.setSpacing(14)
        self._detail_back = QToolButton()
        self._detail_back.setObjectName("AgentMemoryBackButton")
        self._detail_back.setText("←  返回")
        self._detail_back.setToolTip("返回全部 Agent")
        self._detail_back.setAccessibleName("返回全部 Agent")
        self._detail_back.setAccessibleDescription("返回 Agent 记忆来源列表")
        self._detail_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self._detail_back.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._detail_back.setFixedSize(76, 36)
        self._detail_back.setStyleSheet(
            f"QToolButton#AgentMemoryBackButton {{ color: {theme.FG_DIM}; background: transparent; "
            f"border: none; border-bottom: 1px solid {theme.FG_FAINT}; font-size: 12px; "
            f"font-weight: 650; padding: 0 4px; }}"
            f"QToolButton#AgentMemoryBackButton:hover, QToolButton#AgentMemoryBackButton:focus {{ "
            f"color: {theme.FG}; background: transparent; border-bottom-color: {theme.FOCUS_RING}; }}"
        )
        self._detail_back.clicked.connect(self.show_overview)
        detail_header.addWidget(self._detail_back, 0, Qt.AlignmentFlag.AlignTop)
        detail_copy = QVBoxLayout()
        detail_copy.setContentsMargins(0, 0, 0, 0)
        detail_copy.setSpacing(4)
        self._detail_title = _PixelLabel("AGENT MEMORY", scale=2, color=_with_alpha(theme.FG, 232))
        self._detail_title.set_lit(True)
        detail_copy.addWidget(self._detail_title)
        self._detail_subtitle = QLabel("项目记忆 / 复盘路线")
        self._detail_subtitle.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;"
        )
        detail_copy.addWidget(self._detail_subtitle)
        detail_header.addLayout(detail_copy, 1)
        detail.addLayout(detail_header)

        self._diagnosis = DiagnosisPanel()
        self._diagnosis.clicked.connect(self.project_selected.emit)
        detail.addWidget(self._diagnosis)

        self._memory_index = _SelectedProjectMemoryIndexBand()
        detail.addWidget(self._memory_index)

        self._empty_state = EmptyMemoryPanel()
        self._empty_state.browse_requested.connect(self.project_browse_requested.emit)
        detail.addWidget(self._empty_state)

        # Project archive header for secondary memories.
        self._section_label = _ProjectArchiveHeader()
        detail.addWidget(self._section_label)
        self._section_label.hide()

        # 项目归档跟随外层页面滚动，避免嵌套小滚动区吞掉原生按钮语义。
        self._project_list = _ProjectMemoryList()
        self._project_list.project_activated.connect(self._on_project_activated)
        detail.addWidget(self._project_list)
        self._project_list.hide()

        detail.addStretch(1)

        self._scene_stack.addWidget(self._detail_scene)
        self._scene_stack.setCurrentWidget(self._overview_scene)

    # ---------- 数据 ----------

    def set_agents(
        self,
        agents: list[AgentInfo],
        *,
        project_indexes: dict[str, dict] | None = None,
        project_learning_states: dict[str, dict] | None = None,
    ) -> None:
        self._agents = {a.id: a for a in agents}
        self._detail_back.setVisible(bool(agents))
        self._project_indexes = dict(project_indexes or {})
        self._project_learning_states = dict(project_learning_states or {})
        self._indexes_prepared_off_thread = project_indexes is not None
        if project_indexes is None:
            # Direct/test callers keep the fallback. MainWindow supplies the
            # indexes prepared by AgentScanWorker.
            self._project_indexes.update(
                project_namer.prepare_local_project_indexes(
                    [p.path for a in agents for p in a.projects]
                )
            )
        while self._source_cells_grid.count():
            item = self._source_cells_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._source_cells.clear()
        for index, a in enumerate(agents):
            cell = AgentSourceCell(a)
            cell.agent_activated.connect(self.open_agent)
            self._source_cells_grid.addWidget(cell, index, 0)
            self._source_cells[a.id] = cell
        # 自动选第 1 张有项目的
        first_with = next((a for a in agents if a.project_count > 0), None)
        if first_with:
            self._select_agent(first_with.id)
            self.show_overview()
        elif agents:
            self._select_agent(agents[0].id)
            self.show_overview()
        else:
            self._diagnosis.hide()
            self._memory_index.hide()
            self._section_label.hide()
            self._project_list.hide()
            self._empty_state.set_message(
                "把 AI 开发痕迹接入可复盘路线",
                "可以直接拖入一个项目文件夹；等 AI agent 或编辑器记录出现后，这里会自动整理复盘入口。",
                "本机扫描完成 · 等待项目记忆或本地文件夹",
            )
            self._empty_state.show()
            self._detail_title.set_text("AGENT MEMORY")
            self._detail_subtitle.setText("等待可复盘的本地开发记忆")
            self._scene_stack.setCurrentWidget(self._detail_scene)
        self._sync_motion()
        schedule_owned_callback(self, 0, self.reset_overview_scroll)

    def show_scan_failure(self) -> None:
        """Distinguish an unreadable scan from a valid zero-project result."""
        self.set_agents([], project_indexes={})
        self._empty_state.set_message(
            "项目记忆扫描未完成",
            "本机 Agent 配置或开发记录暂时无法读取。你仍可直接选择项目文件夹；返回此页时 debrief 会再次扫描。",
            "扫描失败 · 没有把读取错误当成 0 个项目",
        )
        self._detail_title.set_text("SCAN INTERRUPTED")
        self._detail_subtitle.setText("本地项目记忆尚未完成读取")

    def is_showing_overview(self) -> bool:
        return self._scene_stack.currentWidget() is self._overview_scene

    def set_project_learning_states(self, states: dict[str, dict]) -> None:
        """Refresh local course progress without rebuilding Agent project cards."""
        self._project_learning_states = dict(states)
        if self._active_id and self._active_id in self._agents:
            self._select_agent(self._active_id)

    def set_resume_course(self, payload: dict | None) -> None:
        self._resume_course.set_resume(payload)

    def reset_overview_scroll(self) -> None:
        if self.is_showing_overview():
            self._source_scroller.verticalScrollBar().setValue(0)

    def show_overview(self) -> None:
        self._scene_stack.setCurrentWidget(self._overview_scene)
        self._sync_motion()

    def open_agent(self, agent_id: str) -> None:
        if not self.restore_agent_detail(agent_id):
            return
        agent = self._agents[agent_id]
        self.agent_opened.emit(agent.id, agent.name)

    def restore_agent_detail(self, agent_id: str) -> bool:
        """Restore a refreshed detail scene without replaying user actions."""
        if not self._select_agent(agent_id):
            return False
        agent = self._agents[agent_id]
        self._detail_title.set_text(agent.name.upper())
        self._detail_subtitle.setText(
            f"{_agent_blurb(agent)} · {agent.project_count} 条项目记忆"
        )
        self._scene_stack.setCurrentWidget(self._detail_scene)
        self._sync_motion()
        return True

    def _on_source_cell_clicked(self, agent_id: str) -> None:
        """Compatibility hook for callers that only need to refresh selection."""
        self._select_agent(agent_id)

    def _select_agent(self, agent_id: str) -> bool:
        if agent_id not in self._agents:
            return False
        self._active_id = agent_id
        for aid, cell in self._source_cells.items():
            cell.set_active(aid == agent_id)
        a = self._agents[agent_id]
        first_project = a.projects[0] if a.projects else None
        self._diagnosis.set_project(
            first_project,
            self._index_for(first_project) if first_project else None,
            self._learning_state_for(first_project),
        )
        if first_project:
            self._memory_index.set_project(first_project, self._index_for(first_project))
            self._empty_state.hide()
        else:
            self._diagnosis.hide()
            self._memory_index.hide()
            self._empty_state.set_message(
                f"未发现 {a.name} 项目记忆",
                self._empty_message(a),
                (
                    "本机发现开发记录 · 0 个可关联项目 · 可重新选择文件夹"
                    if a.has_local_records
                    else "本机未发现开发记录 · 0 个项目 · 可直接选择文件夹"
                ),
            )
            self._empty_state.show()
        other_projects = [
            p for p in a.projects
            if first_project is None or p.path != first_project.path
        ]
        self._section_label.set_context(a.name, len(other_projects))
        self._project_list.clear()
        if not a.projects:
            self._project_list.setAccessibleDescription(f"{a.name} 暂无可复盘项目")
            self._section_label.hide()
            self._project_list.hide()
            self._apply_detail_readability()
            return True
        if not other_projects:
            self._project_list.setAccessibleDescription(f"{a.name} 没有其他项目记忆")
            self._section_label.hide()
            self._project_list.hide()
            self._apply_detail_readability()
            return True
        self._section_label.show()
        self._project_list.show()
        self._project_list.setAccessibleDescription(
            f"{a.name} 的其他 {len(other_projects)} 个可复盘项目; 单击或按 Enter 进入课程闯关"
        )
        for p in other_projects:
            idx = self._index_for(p)
            route = ProjectMemoryRoute(
                p,
                idx,
                compact_row=True,
                learning_state=self._learning_state_for(p),
            )
            self._project_list.add_route(route, p.path)
        self._project_list.setFixedHeight(len(other_projects) * 162 + 4)
        self._apply_detail_readability()
        return True

    def _apply_detail_readability(self) -> None:
        from .visual_helpers import bump_explicit_font_sizes

        bump_explicit_font_sizes(self._detail_scene, 1)

    def _empty_message(self, agent: AgentInfo) -> str:
        if agent.has_local_records:
            return (
                f"debrief 已发现本机 {agent.name} 的会话或工作区记录，"
                "但其中没有能够关联到当前有效代码项目的数据。\n"
                "项目可能已移动、删除或尚未保存；可以直接选择项目文件夹重新关联。"
            )
        return (
            f"debrief 已检查本机 {agent.name} 的配置、会话记录和工作区数据，"
            "没有发现可导入的本地开发记录。\n"
            f"你可能尚未用 {agent.name} 做过项目；也可以直接选择项目文件夹建立复盘入口。"
        )

    def _format_project(self, p: AgentProject) -> str:
        date = p.last_active[:10] if p.last_active else "?"
        idx = self._index_for(p)
        title = idx.get("title") or p.name
        tagline = idx.get("tagline") or ""
        detail = idx.get("detail") or ""
        cues = idx.get("cues") or []
        tech = idx.get("tech") or []
        line1 = f"{title}  —  {tagline}    ·  {date}" if tagline else f"{title}    ·  {date}"
        line2 = f"  {detail}" if detail else f"  文件夹: {p.name}"
        extras = []
        if cues:
            extras.append("记忆点: " + " / ".join(cues[:4]))
        if tech:
            extras.append("技术: " + " / ".join(tech[:4]))
        line3 = "  " + "    ·    ".join(extras) if extras else f"  路径: {p.path}"
        return "\n".join([line1, line2, line3])

    def _index_for(self, p: AgentProject) -> dict:
        idx = self._project_indexes.get(p.path)
        if idx is None:
            if getattr(self, "_indexes_prepared_off_thread", False):
                idx = {
                    "title": p.name,
                    "tagline": "本地代码项目",
                    "detail": f"路径: {p.path}",
                    "cues": [],
                    "tech": [],
                    "source": "placeholder",
                }
            else:
                idx = project_namer.build_local_project_index(p.path)
            self._project_indexes[p.path] = idx
        return idx

    def _learning_state_for(self, project: AgentProject | None) -> dict:
        if project is None:
            return {}
        return dict(self._project_learning_states.get(project.path) or {})

    def apply_taglines(self, taglines: dict[str, str]) -> None:
        """合并新拿到的标签 (路径 -> 短描述), 当前列表立即重绘."""
        if not taglines:
            return
        cache = project_namer.load_cache()
        for path, tag in taglines.items():
            idx = project_namer.get_cached_project_index(path)
            if idx is None and path in cache:
                idx = cache[path]
            if idx is None:
                idx = {"title": Path(path).name, "tagline": tag, "detail": tag}
            self._project_indexes[path] = idx
        if self._active_id and self._active_id in self._agents:
            self._on_source_cell_clicked(self._active_id)

    def paths_needing_local_index(self, agent_id: str) -> list[str]:
        """Return generic startup entries that still lack useful local detail."""
        agent = self._agents.get(agent_id)
        if agent is None:
            return []
        paths: list[str] = []
        for project in agent.projects:
            index = self._project_indexes.get(project.path) or {}
            source = str(index.get("source") or "").strip().casefold()
            tagline = str(index.get("tagline") or "").strip()
            if source in {"placeholder", "local", ""} and (
                tagline in {"", "本地代码项目"}
                or not index.get("cues")
                or not index.get("tech")
            ):
                paths.append(project.path)
        return paths

    def apply_project_indexes(self, indexes: dict[str, dict]) -> None:
        """Apply locally enriched project memory and refresh the active Agent page."""
        if not indexes:
            return
        self._project_indexes.update(
            {
                str(path): dict(index)
                for path, index in indexes.items()
                if path and isinstance(index, dict)
            }
        )
        if self._active_id and self._active_id in self._agents:
            self._on_source_cell_clicked(self._active_id)

    def all_project_paths(self) -> list[str]:
        """主窗口拿到这个列表喂给 TaglineWorker."""
        out: list[str] = []
        for a in self._agents.values():
            for p in a.projects:
                out.append(p.path)
        return out

    def _on_project_activated(self, project_path: str) -> None:
        if Path(project_path).exists():
            self.project_selected.emit(project_path)

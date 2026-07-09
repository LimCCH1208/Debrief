"""Knowledge tree view.

This renders the restored v3 knowledge data as a calm concept signal atlas: a
summary strip, a spatial repair trace, a grouped concept ledger, and a static
inspector for the selected repair node. It keeps the public API expected by
``MainWindow``.
"""
from __future__ import annotations

from collections import defaultdict
import json
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..engine import mastery_ladder
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import (
    paint_black_field_lumen,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_LEVEL_COLOR = {
    0: "#7D837D",
    1: "#AEB3AC",
    2: "#D4D8D1",
    3: "#F3F1EA",
}

_NODE_DIM = "#899088"
_NODE_MID = "#C0C5BC"
_NODE_HOT = "#F3F1EA"


_LEVEL_LABEL_ZH = {
    0: "已遇到",
    1: "练习中",
    2: "可复述",
    3: "已掌握",
}

_ROW_KIND_ROLE = int(Qt.ItemDataRole.UserRole) + 1
_ROW_META_ROLE = int(Qt.ItemDataRole.UserRole) + 2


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
    alpha = max(1, int(alpha * 0.46))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.50))
    painter.drawLine(QPointF(rect.left(), rect.top() + corner), QPointF(rect.left(), rect.top()))
    painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), QPointF(rect.right(), rect.top()))
    painter.drawLine(QPointF(rect.right(), rect.top()), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), QPointF(rect.left(), rect.bottom()))
    painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), QPointF(rect.right(), rect.bottom()))
    painter.drawLine(QPointF(rect.right(), rect.bottom() - corner), QPointF(rect.right(), rect.bottom()))


def _paint_source_field_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 7,
    edge_alpha: int = 15,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_SURFACE if active else theme.BG_PANEL)
    base.setAlpha(128 if active else 82)
    painter.setBrush(base)
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, min(5, fill_alpha)))
    wash.setColorAt(0.42, QColor(255, 255, 255, max(1, fill_alpha // 5)))
    wash.setColorAt(1.0, QColor(0, 0, 0, 18 if active else 10))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, max(1, int(edge_alpha * 0.46) + (2 if active else 0))), 0.34))
    painter.drawRect(rect)
    _paint_corner_frame(
        rect=rect.adjusted(1.0, 1.0, -1.0, -1.0),
        painter=painter,
        alpha=4 + (4 if active else 0),
        corner=13.0,
    )
    _paint_source_scan_spine(painter, rect, signal_alpha=max(1, int(edge_alpha * 0.48) + (1 if active else 0)))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 12,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.5),
        QPointF(rect.right() - 12, rect.bottom() - 1.5),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(1, signal_alpha // 9)))
    bottom.setColorAt(0.70, QColor(214, 232, 238, max(1, signal_alpha // 10)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.30))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.5),
        QPointF(rect.right() - 12, rect.bottom() - 1.5),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(1, int(signal_alpha * 0.42))))
    spine.setColorAt(0.72, QColor(214, 232, 238, max(1, signal_alpha // 6)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 0.56, max(1.0, rect.height() - 26))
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
        wash.setColorAt(0.0, QColor(255, 255, 255, 7 if active else 4))
        wash.setColorAt(0.48, _alpha(tone_color, 5 if active else 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(4.4, max(2.4, port.width() * 0.24))
    frame_alpha = 64 if engaged else 44 if active else 22
    cross_alpha = 24 if engaged else 15 if active else 6
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone_color, frame_alpha), 0.54))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_alpha(tone_color, cross_alpha), 0.40))
    painter.drawLine(
        QPointF(port.left() + corner, port.center().y()),
        QPointF(port.right() - corner, port.center().y()),
    )
    painter.drawLine(
        QPointF(port.center().x(), port.top() + corner),
        QPointF(port.center().x(), port.bottom() - corner),
    )


def _shorten(text: object, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


def _level_source_code(level: int) -> str:
    labels = ("E0", "R1", "P2", "M3")
    return labels[max(0, min(3, level))]


class _ConceptRepairActionButton(QPushButton):
    """Quiet action command inside the concept focus lens."""

    def __init__(self, parent=None):
        super().__init__("选择概念", parent)
        self.setObjectName("conceptRepairActionButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(34)
        self.setStyleSheet("QPushButton#conceptRepairActionButton { background: transparent; border: none; }")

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
            fill_alpha=18 if enabled else 7,
            edge_alpha=28 if enabled else 12,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 13))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        port = QRectF(rect.left() + 7.5, rect.center().y() - 10.5, 21.0, 21.0)
        _paint_source_port(
            painter,
            port,
            active=engaged,
            engaged=engaged,
            tone=_NODE_HOT if enabled else theme.FG_FAINT,
        )
        self._paint_arrow(painter, port.center(), enabled)

        font = QFont()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 8, rect.width() - 42, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_arrow(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 126 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 3.5, center.y()), QPointF(center.x() + 3.5, center.y()))
        path = QPainterPath()
        path.moveTo(center.x() + 0.2, center.y() - 3.5)
        path.lineTo(center.x() + 4.2, center.y())
        path.lineTo(center.x() + 0.2, center.y() + 3.5)
        painter.drawPath(path)
        painter.restore()


class _KnowledgeBackCommandButton(QPushButton):
    """Quiet command node for returning from concept repair to code review."""

    def __init__(self, text: str = "回到代码复盘", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("回到代码复盘")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(180, 38)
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
            fill_alpha=14 if enabled else 6,
            edge_alpha=24 if enabled else 11,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        port = QRectF(rect.left() + 7.0, rect.center().y() - 10.0, 20.0, 20.0)
        _paint_source_port(
            painter,
            port,
            active=engaged,
            engaged=engaged,
            tone=_NODE_HOT if enabled else theme.FG_FAINT,
        )
        self._paint_back_glyph(painter, port.center(), enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else theme.FG if enabled else theme.FG_FAINT))
        text_width = max(68, int(rect.width() - 44))
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, text_width
        )
        painter.drawText(
            QRectF(rect.left() + 33, rect.top() + 11, text_width, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_back_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 132 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 4.2, center.y()),
            QPointF(center.x() + 4.2, center.y()),
        )
        painter.drawLine(
            QPointF(center.x() - 1.1, center.y() - 3.4),
            QPointF(center.x() - 4.2, center.y()),
        )
        painter.drawLine(
            QPointF(center.x() - 1.1, center.y() + 3.4),
            QPointF(center.x() - 4.2, center.y()),
        )
        painter.fillRect(QRectF(center.x() + 3.4, center.y() - 1.2, 2.4, 2.4), _alpha(_NODE_HOT, 132 if enabled else 42))
        painter.restore()


class _KnowledgeOverview(QFrame):
    """Source-field ledger dock for concept mastery metrics."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeOverview")
        self.setAccessibleName("知识复盘总览")
        self._metrics = {"total": 0, "learning": 0, "mastered": 0, "domains": 0}
        self._focus: dict[str, object] | None = None
        self.setMinimumHeight(116)
        self.setMaximumHeight(128)
        self.setStyleSheet("QFrame#knowledgeOverview { background: transparent; border: none; }")

    def sizeHint(self) -> QSize:
        return QSize(920, 122)

    def uses_pixel_title_language(self) -> bool:
        return True

    def set_metrics(self, metrics: dict[str, int]) -> None:
        self._metrics = {
            "total": int(metrics.get("total", 0)),
            "learning": int(metrics.get("learning", 0)),
            "mastered": int(metrics.get("mastered", 0)),
            "domains": int(metrics.get("domains", 0)),
        }
        self._sync_accessible_description()
        self.update()

    def set_focus(self, row: dict | None) -> None:
        if not row:
            self._focus = None
            self._sync_accessible_description()
            self.update()
            return
        level = _level_from_row(row)
        domain = (row.get("domain") or "未分类").strip() or "未分类"
        subdomain = (row.get("subdomain") or "基础").strip() or "基础"
        action, _why, result = _repair_action_copy(row, level)
        self._focus = {
            "concept": str(row.get("concept_name") or "未命名概念"),
            "domain": f"{domain} / {subdomain}",
            "source": _source_text(row),
            "status": _LEVEL_LABEL_ZH.get(level, "练习中"),
            "level": level,
            "action": action,
            "result": result,
        }
        self._sync_accessible_description()
        self.update()

    def _sync_accessible_description(self) -> None:
        total = self._metrics.get("total", 0)
        mastered = self._metrics.get("mastered", 0)
        learning = self._metrics.get("learning", 0)
        domains = self._metrics.get("domains", 0)
        rate = int(round((mastered / total) * 100)) if total else 0
        focus = ""
        if self._focus:
            focus = (
                f", 当前焦点 {self._focus['concept']}, "
                f"{self._focus['status']}, {self._focus['source']}, "
                f"练后结果 {self._focus['result']}"
            )
        self.setAccessibleDescription(
            f"{total} 个概念, {learning} 个复盘中, "
            f"{mastered} 个已固化, {domains} 个领域, 固化率 {rate}%{focus}"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _paint_source_field_surface(painter, rect, active=bool(self._focus), fill_alpha=4, edge_alpha=9)

        total = self._metrics.get("total", 0)
        learning = self._metrics.get("learning", 0)
        mastered = self._metrics.get("mastered", 0)
        domains = self._metrics.get("domains", 0)
        rate = int(round((mastered / total) * 100)) if total else 0

        self._paint_hero_copy(painter, rect, total, learning, mastered, domains, rate)
        self._paint_signal_rail(painter, rect, total, learning, mastered, domains, rate)
        painter.end()

    def _paint_hero_copy(
        self,
        painter: QPainter,
        rect: QRectF,
        total: int,
        learning: int,
        mastered: int,
        domains: int,
        rate: int,
    ) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 18, rect.top() + 15),
            "CONCEPT REPLAY",
            scale=3,
            color=QColor(246, 248, 250, 176),
        )

        subtitle_font = QFont()
        subtitle_font.setPointSize(11)
        subtitle_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(subtitle_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 18, rect.top() + 53, rect.width() * 0.42, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "概念复盘图谱 · 项目记忆",
        )

        meta_font = QFont()
        meta_font.setPointSize(10)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        meta_text = "把 AI 开发痕迹里的概念、证据和掌握度接成可回看的项目记忆图谱"
        if self._focus:
            self._paint_outcome_trace(painter, rect)
        else:
            painter.drawText(
                QRectF(rect.left() + 18, rect.top() + 75, rect.width() * 0.48, 16),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                meta_text,
            )

        rate_font = QFont()
        rate_font.setPointSize(8)
        painter.setFont(rate_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 18, rect.bottom() - 18, rect.width() * 0.42, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{total} 个概念 · {domains} 个领域 · {learning} 复盘中 · {mastered} 已固化 · {rate}% 固化率",
        )

    def _paint_outcome_trace(self, painter: QPainter, rect: QRectF) -> None:
        if not self._focus:
            return
        level = int(self._focus.get("level", 1))
        tone = _LEVEL_COLOR.get(level, _NODE_MID)
        signal = QRectF(rect.left() + 18, rect.top() + 67, min(420.0, rect.width() * 0.44), 28)
        y = signal.bottom() - 7
        node = QPointF(signal.left() + 8, y)

        trace = QLinearGradient(QPointF(signal.left(), y), QPointF(signal.right(), y))
        trace.setColorAt(0.0, _alpha(tone, 82))
        trace.setColorAt(0.42, QColor(255, 255, 255, 34))
        trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(trace), 0.85))
        painter.drawLine(QPointF(signal.left(), y), QPointF(signal.right(), y))
        painter.setBrush(_alpha(tone, 82))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(QRectF(node.x() - 2.4, node.y() - 2.4, 4.8, 4.8))

        label_font = QFont()
        label_font.setPointSize(7)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(signal.left() + 16, signal.top() + 1, 54, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "练后会",
        )

        value_font = QFont()
        value_font.setPointSize(10)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(signal.left() + 72, signal.top(), signal.width() - 86, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(self._focus.get("result") or ""), 18),
        )

    def _paint_signal_rail(
        self,
        painter: QPainter,
        rect: QRectF,
        total: int,
        learning: int,
        mastered: int,
        domains: int,
        rate: int,
    ) -> None:
        rail = QRectF(rect.left() + rect.width() * 0.52, rect.top() + 54, rect.width() * 0.43, rect.height() - 72)
        left = rail.left() + 8
        right = rail.right() - 8
        span = max(1.0, right - left)
        y = rail.center().y() - 1

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        steps = (
            ("概念", str(total), _NODE_DIM),
            ("复盘", str(learning), _NODE_MID),
            ("固化", str(mastered), _NODE_HOT),
            ("领域", str(domains), _NODE_MID),
        )
        if self._focus:
            focus_level = int(self._focus.get("level", 0))
            active_index = 2 if focus_level >= 3 else (1 if focus_level > 0 else 0)
        else:
            active_index = 2 if mastered else (1 if learning else 0)
        for index, (label, value, tone) in enumerate(steps):
            x = left + span * index / (len(steps) - 1)
            active = index == active_index
            size = 11.4 if active else 9.2
            _paint_source_port(
                painter,
                QRectF(x - size / 2, y - size / 2, size, size),
                active=active,
                engaged=active,
                tone=tone,
            )

            small = QFont()
            small.setPointSize(7)
            small.setBold(active)
            painter.setFont(small)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(QRectF(x - 30, rail.bottom() - 14, 60, 12), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(QColor(theme.FG_FAINT))
            painter.drawText(QRectF(x - 30, rail.top() - 1, 60, 12), Qt.AlignmentFlag.AlignCenter, value)
        if self._focus:
            focus_x = left + span * active_index / (len(steps) - 1)
            painter.setPen(QPen(QColor(255, 255, 255, 38), 0.58))
            painter.drawLine(QPointF(focus_x, rail.bottom() - 2), QPointF(focus_x, rect.bottom() - 11))


class _ConceptSignalStrip(QFrame):
    """Restrained spatial signal for the knowledge replay atlas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._profile = _concept_signal_profile([])
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(92)
        self.setMaximumHeight(106)
        self.setAccessibleName("概念复盘信号带")
        self.setToolTip("领域、掌握度和来源证据汇成的知识复盘轨迹")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(860, 96)

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_knowledge_workspace(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_rows(self, rows: list[dict]) -> None:
        self._profile = _concept_signal_profile(rows)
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
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = bool(self._profile["total"]) and not theme.reduce_motion_enabled() and self.isVisible()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.0026) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        _paint_source_field_surface(painter, rect, active=bool(self._profile["total"]), fill_alpha=4, edge_alpha=8)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            phase + 0.10,
            tone="#D6E8EE",
            intensity=0.10 if self._profile["total"] else 0.06,
            upper_bias=0.26,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(16.0, 12.0, -16.0, -12.0),
            phase + 0.08,
            density=2,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 62.0, rect.top() + 18.0, 22.0, 18.0),
            phase + 0.26,
            tone="#D6E8EE",
            alpha=1,
        )

        compact = rect.width() < 760
        copy_w = min(260.0 if not compact else 210.0, max(190.0, rect.width() * 0.29))
        copy_rect = QRectF(rect.left() + 18, rect.top() + 14, copy_w, rect.height() - 28)
        self._paint_copy(painter, copy_rect, compact)

        plot = QRectF(copy_rect.right() + 22, rect.top() + 16, rect.right() - copy_rect.right() - 40, rect.height() - 32)
        if plot.width() < 220:
            plot = rect.adjusted(18, 44, -18, -12)
        self._paint_signal(painter, plot)
        painter.end()

    def _paint_copy(self, painter: QPainter, rect: QRectF, compact: bool) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left(), rect.top() + 2),
            "CONCEPT DNA",
            scale=1,
            color=QColor(178, 186, 196, 132),
        )

        primary = self._profile["primary_domain"] or "等待概念接入"
        value_font = QFont()
        value_font.setPointSize(14 if not compact else 13)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QPen(QColor(theme.FG)))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 20, rect.width(), 23),
            Qt.AlignmentFlag.AlignLeft,
            _shorten(primary, 18 if not compact else 14),
        )

        meta = (
            f"{self._profile['total']} 概念 · {self._profile['domains']} 领域 · "
            f"{self._profile['source_projects']} 来源"
        )
        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 47, rect.width(), 14),
            Qt.AlignmentFlag.AlignLeft,
            _shorten(meta, 31 if not compact else 24),
        )

        bar = QRectF(rect.left(), rect.bottom() - 13, rect.width(), 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 12))
        painter.drawRect(bar)
        total = max(1, int(self._profile["total"]))
        repair_ratio = (int(self._profile["mastered"]) + int(self._profile["learning"]) * 0.45) / total
        painter.setBrush(QColor(242, 246, 250, 42))
        painter.drawRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, repair_ratio), bar.height()))

    def _paint_signal(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.setClipRect(rect.adjusted(-2, -2, 2, 2))
        mid_y = rect.center().y()
        left = rect.left() + 8
        right = rect.right() - 8
        width = max(1.0, right - left)
        amplitude = min(24.0, max(12.0, rect.height() * 0.25))
        cycles = 2.65
        phase = self._phase * math.pi * 2

        painter.setPen(QPen(QColor(255, 255, 255, 1), 0.30))
        for index in range(3):
            y = rect.top() + rect.height() * (index + 1) / 5
            painter.drawLine(QPointF(left, y), QPointF(right, y))

        upper = QPainterPath()
        lower = QPainterPath()
        rungs: list[tuple[QPointF, QPointF, float]] = []
        samples = 64
        for index in range(samples + 1):
            t = index / samples
            x = left + width * t
            taper = math.sin(math.pi * t)
            wave = math.sin(t * math.pi * cycles + phase)
            amp = amplitude * (0.62 + 0.38 * taper)
            point_a = QPointF(x, mid_y + wave * amp)
            point_b = QPointF(x, mid_y - wave * amp)
            rungs.append((point_a, point_b, taper))
            if index == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(232, 237, 242, 32), 0.62))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(156, 164, 174, 22), 0.52))
        painter.drawPath(lower)
        for index, (point_a, point_b, taper) in enumerate(rungs[4:-4:6], start=4):
            shimmer = 0.5 + 0.5 * math.sin(phase + index * 0.45)
            painter.setPen(QPen(QColor(255, 255, 255, int(3 + taper * 4 + shimmer * 3)), 0.34))
            painter.drawLine(point_a, point_b)

        total = max(1, int(self._profile["total"]))
        progress = (int(self._profile["mastered"]) + int(self._profile["learning"]) * 0.45) / total
        painter.setPen(QPen(QColor(242, 246, 250, 24), 0.62))
        painter.drawLine(QPointF(left, rect.bottom() - 8), QPointF(left + width * min(1.0, progress), rect.bottom() - 8))

        nodes = list(self._profile["domain_nodes"])
        if not nodes:
            self._paint_empty_signal(painter, rect)
            painter.restore()
            return

        for index, node in enumerate(nodes):
            t = (index + 1) / (len(nodes) + 1)
            wave = math.sin(t * math.pi * cycles + phase)
            point = QPointF(left + width * t, mid_y + wave * amplitude * 0.72)
            mastery_ratio = node["mastered"] / max(1, node["count"])
            tone = _NODE_HOT if mastery_ratio >= 0.66 else (_NODE_MID if mastery_ratio >= 0.28 else _NODE_DIM)
            radius = 4.4 + min(3.2, node["count"] * 0.42)
            self._paint_node(painter, point, radius, tone)
            label_font = QFont()
            label_font.setPointSize(7)
            painter.setFont(label_font)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            align_rect = QRectF(point.x() - 42, rect.bottom() - 24, 84, 12)
            painter.drawText(align_rect, Qt.AlignmentFlag.AlignCenter, _shorten(node["domain"], 8))
            painter.setPen(QPen(_alpha(tone, 38), 0.42))
            painter.drawLine(QPointF(point.x(), point.y() + radius + 2), QPointF(point.x(), rect.bottom() - 27))

        pulse_t = self._phase
        pulse_x = left + width * pulse_t
        pulse_y = mid_y + math.sin(pulse_t * math.pi * cycles + phase) * amplitude * 0.62
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.58))
        painter.drawLine(QPointF(max(left, pulse_x - width * 0.08), pulse_y), QPointF(pulse_x, pulse_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 30))
        painter.drawRect(QRectF(pulse_x - 1.1, pulse_y - 1.1, 2.2, 2.2))
        painter.restore()

    def _paint_empty_signal(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor(theme.FG_FAINT), 1))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "等待代码复盘生成概念信号")

    def _paint_node(self, painter: QPainter, point: QPointF, radius: float, tone: str) -> None:
        size = radius * 2.0
        _paint_source_port(
            painter,
            QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
            active=True,
            engaged=False,
            tone=tone,
        )


class _ConceptFocusLens(QWidget):
    """Single-surface focus lens for concept evidence and memory write-back."""

    practice_requested = Signal()

    _STEPS = (
        ("项目证据", _NODE_DIM),
        ("练习验证", _NODE_MID),
        ("记忆固化", _NODE_HOT),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(236)
        self.setMaximumHeight(276)
        self.setAccessibleName("概念焦点镜")
        self.setStyleSheet("background: transparent;")
        self._empty = True
        self._concept = "等待概念接入"
        self._status = "选择左侧概念"
        self._domain = "等待领域"
        self._source = "等待项目证据"
        self._parent = "等待上游概念"
        self._review = "完成练习后写回记忆"
        self._level = 0
        self._xp = 0
        self._next_action = "选择一个概念"
        self._why = "查看它来自哪个项目证据"
        self._unlock = "生成练习后写回记忆"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(240)
        self._timer.timeout.connect(self._advance)
        self._action_button = _ConceptRepairActionButton(self)
        self._action_button.setEnabled(False)
        self._action_button.clicked.connect(self.practice_requested.emit)
        self._sync_action_button()

    def sizeHint(self) -> QSize:
        return QSize(320, 232)

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_knowledge_workspace(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_empty(self, message: str) -> None:
        self._empty = True
        self._concept = "概念证据待绑定"
        self._status = message
        self._domain = "等待领域"
        self._source = "等待项目证据"
        self._parent = "等待上游概念"
        self._review = "完成练习后写回记忆"
        self._level = 0
        self._xp = 0
        self._next_action = "选择一个概念"
        self._why = "查看它来自哪个项目证据"
        self._unlock = "生成练习后写回记忆"
        self.setAccessibleDescription(
            "概念焦点镜待绑定: 选择概念后显示项目证据、练习验证和记忆固化路径"
        )
        self._sync_action_button()
        self._sync_timer()
        self.update()

    def set_row(self, row: dict) -> None:
        self._empty = False
        self._level = _level_from_row(row)
        self._xp = int(row.get("xp") or 0)
        self._concept = str(row.get("concept_name") or "未命名概念")
        self._status = f"{_LEVEL_LABEL_ZH.get(self._level, '练习中')} · XP {self._xp}"
        domain = (row.get("domain") or "未分类").strip() or "未分类"
        subdomain = (row.get("subdomain") or "基础").strip() or "基础"
        self._domain = f"{domain} / {subdomain}"
        self._source = _source_summary(row)
        self._parent = str(row.get("parent_concept") or "独立概念")
        self._review = str(row.get("next_review_due_at") or "完成下一次练习后生成")
        self._next_action, self._why, self._unlock = _repair_action_copy(row, self._level)
        self.setAccessibleDescription(
            f"{self._concept}: {self._status}; {self._domain}; "
            f"{self._source}; 下一步 {self._next_action}; 原因 {self._why}; "
            f"练后结果 {self._unlock}; 上游 {self._parent}; {self._review}"
        )
        self._sync_action_button()
        self._sync_timer()
        self.update()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._sync_action_button()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = (not self._empty) and not theme.reduce_motion_enabled() and self.isVisible()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.0024) % 1.0
        self.update()

    def _sync_action_button(self) -> None:
        if not hasattr(self, "_action_button"):
            return
        label = "选择概念" if self._empty else _repair_action_button_label(self._level)
        self._action_button.setText(label)
        self._action_button.setEnabled(not self._empty)
        self._action_button.setAccessibleName("开始概念练习")
        self._action_button.setAccessibleDescription(
            f"{self._next_action}; {self._why}; 练后结果 {self._unlock}"
        )
        self._action_button.setToolTip(f"{self._next_action} · {self._why} · 练后会 {self._unlock}")
        reactor_rect = QRectF(self.rect()).adjusted(18, 78, -18, -92)
        center = QPointF(reactor_rect.center().x(), reactor_rect.top() + reactor_rect.height() * 0.42)
        width = min(148, max(116, int(self.width() * 0.38)))
        height = 34
        x = int(center.x() - width / 2)
        y = int(center.y() - height / 2)
        self._action_button.setGeometry(x, y, width, height)
        self._action_button.raise_()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        tone = _LEVEL_COLOR.get(self._level, _NODE_MID)

        _paint_source_field_surface(painter, rect, active=not self._empty, fill_alpha=4, edge_alpha=8)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            phase + 0.16,
            tone=tone,
            intensity=0.09 if not self._empty else 0.05,
            upper_bias=0.28,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(10.0, 11.0, -10.0, -12.0),
            phase + 0.12,
            density=2,
            tone=tone,
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 56.0, rect.top() + 72.0, 19.0, 16.0),
            phase + 0.33,
            tone=tone,
            alpha=1,
        )

        self._paint_header(painter, rect, tone)
        self._paint_reactor(painter, rect.adjusted(18, 78, -18, -92), tone)
        self._paint_next_action(painter, rect.adjusted(18, rect.height() - 82, -18, -12), tone)
        painter.end()

    def _paint_header(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 14, rect.top() + 13),
            "CONCEPT FOCUS",
            scale=1,
            color=QColor(178, 186, 196, 132),
        )

        title = QFont()
        title.setPointSize(15)
        title.setBold(True)
        painter.setFont(title)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 31, rect.width() - 28, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(self._concept, 18),
        )

        meta = QFont()
        meta.setPointSize(8)
        painter.setFont(meta)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 55, rect.width() - 28, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(f"{self._status} · {self._domain}", 34),
        )

        if not self._empty:
            telemetry_y = rect.top() + 23
            painter.setPen(QPen(_alpha(tone, 30), 0.44))
            painter.drawLine(
                QPointF(rect.right() - 92, telemetry_y),
                QPointF(rect.right() - 22, telemetry_y),
            )
            xp_port = QRectF(rect.right() - 76, telemetry_y - 4.2, 8.4, 8.4)
            _paint_source_port(painter, xp_port, active=True, tone=tone)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(rect.right() - 62, rect.top() + 14, 44, 17),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"XP {self._xp}",
            )

    def _paint_reactor(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        painter.save()
        painter.setClipRect(rect.adjusted(-1, -1, 1, 1))
        center = QPointF(rect.center().x(), rect.top() + rect.height() * 0.42)
        field_w = min(rect.width() * 0.52, 142.0)
        field_h = min(rect.height() * 0.34, 34.0)
        reactor_radius = min(12.0, max(9.0, rect.height() * 0.12))
        progress = 0.18 if self._empty else max(0.28, min(1.0, (self._level + 1) / 4))

        for index, scale in enumerate((1.0, 0.68)):
            trace_rect = QRectF(
                center.x() - field_w * scale / 2,
                center.y() - field_h * scale / 2 + index * 2,
                field_w * scale,
                field_h * scale,
            )
            painter.setPen(QPen(QColor(255, 255, 255, 3 - index), 0.30))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(trace_rect)

        core_size = reactor_radius * 1.72
        _paint_source_port(
            painter,
            QRectF(center.x() - core_size / 2, center.y() - core_size / 2, core_size, core_size),
            active=not self._empty,
            engaged=not self._empty,
            tone=tone,
        )
        if not self._empty:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 13), 0.40))
            painter.drawRect(
                QRectF(center.x() - reactor_radius - 13, center.y() - reactor_radius - 7, (reactor_radius + 13) * 2, (reactor_radius + 7) * 2)
            )
            painter.setPen(QPen(_alpha(theme.FG, 5), 0.30))
            painter.drawRect(
                QRectF(center.x() - reactor_radius - 23, center.y() - reactor_radius - 10, (reactor_radius + 23) * 2, (reactor_radius + 10) * 2)
            )

        left = rect.left() + 24
        right = rect.right() - 24
        points = [
            QPointF(left, center.y() + 4),
            center,
            QPointF(right, center.y() + 4),
        ]
        route = QPainterPath()
        route.moveTo(points[0])
        route.cubicTo(
            QPointF(rect.left() + rect.width() * 0.35, rect.top() + 4),
            QPointF(rect.left() + rect.width() * 0.46, rect.bottom() - 12),
            points[1],
        )
        route.cubicTo(
            QPointF(rect.left() + rect.width() * 0.58, rect.top() + 4),
            QPointF(rect.left() + rect.width() * 0.66, rect.bottom() - 12),
            points[2],
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.38))
        painter.drawPath(route)
        progress_path = QPainterPath(route)
        painter.setPen(QPen(_alpha(tone, 26 if not self._empty else 12), 0.52))
        trim_right = left + (right - left) * progress
        painter.save()
        painter.setClipRect(QRectF(left - 4, rect.top(), trim_right - left + 4, rect.height()))
        painter.drawPath(progress_path)
        painter.restore()

        if not self._empty:
            pulse_t = 0.14 + 0.72 * self._phase
            pulse = self._reactor_route_point(rect, points, pulse_t)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone, 24))
            painter.drawRect(QRectF(pulse.x() - 1.0, pulse.y() - 1.0, 2.0, 2.0))
            painter.setBrush(_alpha(tone, 4))
            painter.drawRect(QRectF(pulse.x() - 3.6, pulse.y() - 0.35, 7.2, 0.7))

        label_font = QFont()
        label_font.setPointSize(7)
        painter.setFont(label_font)
        for index, ((label, step_tone), point) in enumerate(zip(self._STEPS, points)):
            active = (not self._empty) and index <= min(2, self._level)
            size = 10.8 if active else 8.8
            node_tone = tone if active else step_tone
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active,
                tone=node_tone,
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 39, rect.bottom() - 16, 78, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.restore()

    def _reactor_route_point(self, rect: QRectF, points: list[QPointF], t: float) -> QPointF:
        if t <= 0.5:
            local = t / 0.5
            return self._cubic_point(
                points[0],
                QPointF(rect.left() + rect.width() * 0.35, rect.top() + 4),
                QPointF(rect.left() + rect.width() * 0.46, rect.bottom() - 12),
                points[1],
                local,
            )
        local = (t - 0.5) / 0.5
        return self._cubic_point(
            points[1],
            QPointF(rect.left() + rect.width() * 0.58, rect.top() + 4),
            QPointF(rect.left() + rect.width() * 0.66, rect.bottom() - 12),
            points[2],
            local,
        )

    def _cubic_point(self, start: QPointF, control_a: QPointF, control_b: QPointF, end: QPointF, t: float) -> QPointF:
        inv = 1.0 - t
        x = (
            inv * inv * inv * start.x()
            + 3 * inv * inv * t * control_a.x()
            + 3 * inv * t * t * control_b.x()
            + t * t * t * end.x()
        )
        y = (
            inv * inv * inv * start.y()
            + 3 * inv * inv * t * control_a.y()
            + 3 * inv * t * t * control_b.y()
            + t * t * t * end.y()
        )
        return QPointF(x, y)

    def _paint_next_action(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        rows = (
            ("现在练", self._next_action),
            ("为什么", self._why),
            ("练后会", self._unlock),
        )
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.42))
        painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.top()))
        row_h = rect.height() / 3
        font_label = QFont()
        font_label.setPointSize(7)
        font_label.setBold(True)
        font_value = QFont()
        font_value.setPointSize(8)
        for index, (label, value) in enumerate(rows):
            y = rect.top() + index * row_h
            current_h = row_h
            if index:
                painter.setPen(QPen(QColor(255, 255, 255, 7), 0.42))
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            painter.setFont(font_label)
            painter.setPen(QColor(theme.FG_FAINT))
            painter.drawText(
                QRectF(rect.left(), y + 4, 50, current_h - 8),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            if not value:
                continue
            painter.setFont(font_value)
            painter.setPen(QColor(theme.FG_DIM if index < 2 else tone))
            painter.drawText(
                QRectF(rect.left() + 56, y + 4, rect.width() - 56, current_h - 8),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _shorten(value, 26),
            )


class _KnowledgeInspector(QFrame):
    """Right-side focus lens for the selected concept."""

    practice_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeInspector")
        self.setMinimumWidth(330)
        self.setMaximumWidth(420)
        self.setAccessibleName("概念焦点镜面板")
        self.setStyleSheet(
            "QFrame#knowledgeInspector { background: transparent; border: none; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._lens = _ConceptFocusLens()
        self._lens.practice_requested.connect(self.practice_requested.emit)
        layout.addWidget(self._lens)
        layout.addStretch(1)
        self.set_empty("选择左侧概念后，这里会显示领域、来源项目和下一次复习。")

    def set_empty(self, message: str) -> None:
        self._lens.set_empty(message)
        self.setAccessibleDescription(f"概念证据待绑定: {message}")

    def set_row(self, row: dict) -> None:
        self._lens.set_row(row)
        self.setAccessibleDescription(self._lens.accessibleDescription())


class _ConceptRepairStage(QFrame):
    """Shared stage surface for the concept lineage and focus lens."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptRepairStage")
        self.setAccessibleName("概念复盘舞台")
        self.setStyleSheet("QFrame#ConceptRepairStage { background: transparent; border: none; }")
        self._focus: dict[str, object] | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(240)
        self._timer.timeout.connect(self._advance)

    def set_focus(self, row: dict | None) -> None:
        if not row:
            self._focus = None
            self.setAccessibleDescription("概念复盘舞台等待概念接入")
            self._sync_timer()
            self.update()
            return
        level = _level_from_row(row)
        action, _why, result = _repair_action_copy(row, level)
        self._focus = {
            "concept": str(row.get("concept_name") or "未命名概念"),
            "status": _LEVEL_LABEL_ZH.get(level, "练习中"),
            "source": _source_text(row),
            "level": level,
            "action": action,
            "result": result,
        }
        self.setAccessibleDescription(
            f"概念复盘舞台: 当前焦点 {self._focus['concept']}, "
            f"{self._focus['status']}, {self._focus['source']}, "
            f"练后结果 {self._focus['result']}"
        )
        self._sync_timer()
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_knowledge_workspace(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = bool(self._focus) and not theme.reduce_motion_enabled() and self.isVisible()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.0024) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = _LEVEL_COLOR.get(int(self._focus.get("level", 1)) if self._focus else 1, _NODE_MID)

        _paint_source_field_surface(painter, rect, active=bool(self._focus), fill_alpha=4, edge_alpha=8)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            phase + 0.21,
            tone=tone,
            intensity=0.08 if self._focus else 0.05,
            upper_bias=0.22,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 16.0, -18.0, -16.0),
            phase + 0.18,
            density=2,
            tone=tone,
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.left() + rect.width() * 0.68, rect.top() + 30.0, 22.0, 18.0),
            phase + 0.41,
            tone=tone,
            alpha=1,
        )
        self._paint_stage_field(painter, rect, tone)
        painter.end()

    def _paint_stage_field(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        field = rect.adjusted(26, 26, -26, -22)
        center_y = field.top() + field.height() * 0.38
        left = field.left() + field.width() * 0.10
        right = field.right() - field.width() * 0.12
        mid = field.left() + field.width() * 0.64

        bridge = QPainterPath()
        bridge.moveTo(left, center_y)
        control_a = QPointF(field.left() + field.width() * 0.38, center_y - 28)
        control_b = QPointF(field.left() + field.width() * 0.58, center_y + 20)
        end = QPointF(right, center_y - 4)
        bridge.cubicTo(
            control_a,
            control_b,
            end,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(tone, 6 if self._focus else 3), 0.34))
        painter.drawPath(bridge)

        if self._focus:
            target = QPointF(right, center_y - 4)
            _paint_source_port(
                painter,
                QRectF(target.x() - 5.8, target.y() - 5.8, 11.6, 11.6),
                active=True,
                engaged=True,
                tone=tone,
            )

            pulse = 0.18 + 0.64 * self._phase
            pulse_point = self._cubic_point(QPointF(left, center_y), control_a, control_b, end, pulse)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 20))
            painter.drawRect(QRectF(pulse_point.x() - 0.9, pulse_point.y() - 0.9, 1.8, 1.8))
            painter.setBrush(QColor(255, 255, 255, 4))
            painter.drawRect(QRectF(pulse_point.x() - 3.2, pulse_point.y() - 0.3, 6.4, 0.6))

    def _cubic_point(self, start: QPointF, control_a: QPointF, control_b: QPointF, end: QPointF, t: float) -> QPointF:
        inv = 1.0 - t
        x = (
            inv * inv * inv * start.x()
            + 3 * inv * inv * t * control_a.x()
            + 3 * inv * t * t * control_b.x()
            + t * t * t * end.x()
        )
        y = (
            inv * inv * inv * start.y()
            + 3 * inv * inv * t * control_a.y()
            + 3 * inv * t * t * control_b.y()
            + t * t * t * end.y()
        )
        return QPointF(x, y)


class _LedgerEmptySignal(QWidget):
    """Static evidence path for the empty knowledge ledger."""

    _STEPS = (
        ("复盘", _NODE_DIM),
        ("概念", _NODE_MID),
        ("记忆", _NODE_HOT),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(96)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(58)
        self.setMaximumHeight(66)
        self.setAccessibleName("知识账本接入信号")
        self.setToolTip("代码复盘、概念抽取和项目记忆的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(520, 62)

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = not theme.reduce_motion_enabled() and self.isVisible()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        _paint_source_field_surface(painter, rect, fill_alpha=4, edge_alpha=12)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(8.0, 6.0, -8.0, -6.0),
            phase + 0.22,
            density=12,
            tone="#D6E8EE",
            signal_alpha=7,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 70.0, rect.top() + 8.0, 34.0, 28.0),
            phase + 0.48,
            tone="#D6E8EE",
            alpha=6,
        )

        left = rect.left() + rect.width() * 0.18
        right = rect.right() - rect.width() * 0.18
        y = rect.center().y() - 3
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.9))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, ((label, tone), point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            size = 12.6 if active else 10.4
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=active,
                engaged=active,
                tone=tone,
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 28, rect.bottom() - 16, 56, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _LedgerEmptyRow(QFrame):
    def __init__(self, label: str, value: str, tone: str, parent=None):
        super().__init__(parent)
        self.setObjectName("LedgerEmptyRow")
        self._tone = tone
        self.setMinimumHeight(36)
        self.setStyleSheet(
            "QFrame#LedgerEmptyRow { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 8, 6, 8)
        layout.setSpacing(8)
        left = QLabel(label)
        left.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        right = QLabel(value)
        right.setWordWrap(True)
        right.setStyleSheet(f"color: {tone}; font-size: 11px; font-weight: 650; font-family: {theme.FONT_MONO};")
        layout.addWidget(left)
        layout.addStretch(1)
        layout.addWidget(right, 2)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        node = QPointF(rect.left() + 6, rect.center().y())

        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.7))
        painter.drawLine(QPointF(rect.left() + 22, rect.bottom()), QPointF(rect.right() - 4, rect.bottom()))
        painter.setPen(QPen(_alpha(self._tone, 64), 0.9))
        painter.drawLine(QPointF(node.x(), rect.top() + 8), QPointF(node.x(), rect.bottom() - 8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        _paint_source_port(
            painter,
            QRectF(node.x() - 4.2, node.y() - 4.2, 8.4, 8.4),
            active=True,
            tone=self._tone,
        )
        painter.end()


class _KnowledgeLedgerEmptyState(QFrame):
    """Designed empty state for the grouped concept ledger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("KnowledgeLedgerEmptyState")
        self.setAccessibleName("知识账本空状态")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            "QFrame#KnowledgeLedgerEmptyState { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 18, 16)
        layout.setSpacing(10)

        layout.addWidget(_PixelLabel("KNOWLEDGE LEDGER", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignLeft)

        self._title = QLabel("等待第一组项目概念")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 18px; font-weight: 750;")
        layout.addWidget(self._title)

        self._body = QLabel("完成一次代码复盘后，概念会按领域、证据来源和掌握度进入这里。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        layout.addWidget(self._body)

        self._signal = _LedgerEmptySignal()
        layout.addWidget(self._signal)

        for label, value, tone in (
            ("来源", "等待代码复盘", _NODE_DIM),
            ("结构", "领域 · 证据 · 掌握度", _NODE_MID),
            ("下一步", "回到代码复盘生成第一组概念", _NODE_HOT),
        ):
            layout.addWidget(_LedgerEmptyRow(label, value, tone))

        self._detail = QLabel("复盘 → 概念 → 项目记忆 · 等待接入")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            f"border-top: 1px solid {theme.BORDER_SOFT}; padding-top: 8px;"
        )
        layout.addWidget(self._detail)
        layout.addStretch(1)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_field_surface(painter, rect, fill_alpha=5, edge_alpha=13)
        painter.end()


class _KnowledgeTreeItemDelegate(QStyledItemDelegate):
    """Draw concept lineage rows instead of a backend-style table."""

    def uses_source_coordinates(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        kind = index.data(_ROW_KIND_ROLE)
        if kind == "domain":
            return QSize(option.rect.width(), 58)
        if kind == "subdomain":
            return QSize(option.rect.width(), 38)
        if kind == "concept":
            return QSize(option.rect.width(), 66)
        return super().sizeHint(option, index)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        kind = index.data(_ROW_KIND_ROLE)
        if kind == "domain":
            self._paint_domain(painter, option, index)
            return
        if kind == "subdomain":
            self._paint_subdomain(painter, option, index)
            return
        if kind == "concept":
            self._paint_concept(painter, option, index)
            return
        super().paint(painter, option, index)

    def _paint_domain(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        meta = index.data(_ROW_META_ROLE) or {}
        rect = QRectF(option.rect).adjusted(18, 10, -14, -8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        top_scan = QLinearGradient(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.top()))
        top_scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_scan.setColorAt(0.08, QColor(255, 255, 255, 14))
        top_scan.setColorAt(0.42, QColor(214, 232, 238, 3))
        top_scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_scan), 0.36))
        painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.top()))
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.34))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))

        _paint_source_port(
            painter,
            QRectF(rect.left() + 1.0, rect.top() + 15.0, 9.6, 9.6),
            active=True,
            engaged=False,
            tone=theme.FG_DIM,
        )

        title_font = QFont()
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 20, rect.top() + 3, rect.width() * 0.56, 17),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(meta.get("domain") or index.data()), 24),
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 20, rect.top() + 26, rect.width() * 0.56, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{meta.get('count', 0)} 个概念 · {meta.get('mastered', 0)} 已固化 · {meta.get('rate', 0)}%",
        )

        rail = QRectF(rect.right() - min(224.0, rect.width() * 0.38), rect.center().y() - 1.5, min(186.0, rect.width() * 0.31), 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 6))
        painter.drawRect(rail)
        rate = max(0.0, min(1.0, float(meta.get("rate", 0)) / 100))
        progress = QLinearGradient(rail.topLeft(), rail.topRight())
        progress.setColorAt(0.0, QColor(180, 188, 198, 36))
        progress.setColorAt(1.0, QColor(255, 255, 255, 52))
        painter.setBrush(QBrush(progress))
        painter.drawRect(QRectF(rail.left(), rail.top(), rail.width() * rate, rail.height()))
        painter.restore()

    def _paint_subdomain(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        meta = index.data(_ROW_META_ROLE) or {}
        if not isinstance(meta, dict):
            meta = {}
        count = int(meta.get("count") or 0)
        mastered = int(meta.get("mastered") or 0)
        rate = int(meta.get("rate") or 0)
        rect = QRectF(option.rect).adjusted(24, 4, -12, -4)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.34))
        painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right() - 10, rect.bottom()))
        _paint_source_port(
            painter,
            QRectF(rect.left(), rect.center().y() - 3.8, 7.6, 7.6),
            active=False,
            tone=theme.FG_DIM,
        )
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 18, rect.top(), 88, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"SOURCE {count:02d}",
        )
        painter.setPen(QColor(theme.FG_DIM))
        label_width = max(90.0, rect.width() - 224.0)
        painter.drawText(
            QRectF(rect.left() + 106, rect.top(), label_width, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            str(index.data() or "概念组"),
        )
        meter = QRectF(rect.right() - 108, rect.center().y() - 1.5, 72, 3.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 5))
        painter.drawRect(meter)
        painter.setBrush(QColor(236, 241, 247, 30))
        painter.drawRect(QRectF(meter.left(), meter.top(), meter.width() * max(0.0, min(1.0, rate / 100)), meter.height()))
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.right() - 30, rect.top(), 28, rect.height()),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{mastered}/{count}",
        )
        painter.restore()

    def _paint_concept(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        row = index.data(Qt.ItemDataRole.UserRole) or {}
        if not isinstance(row, dict):
            row = {}
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        level = _level_from_row(row)
        tone = _LEVEL_COLOR.get(level, _NODE_MID)
        status = _LEVEL_LABEL_ZH.get(level, mastery_ladder.LEVEL_LABEL.get(level, "Encountered"))
        source = _source_text(row)
        xp = str(row.get("xp") or 0)
        rect = QRectF(option.rect).adjusted(28, 6, -12, -6)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if selected or hovered:
            _paint_source_field_surface(
                painter,
                rect,
                active=selected,
                fill_alpha=6 if selected else 2,
                edge_alpha=12 if selected else 6,
            )
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 4), 0.34))
            painter.drawLine(QPointF(rect.left() + 28, rect.bottom()), QPointF(rect.right() - 10, rect.bottom()))

        if selected:
            scan = QLinearGradient(QPointF(rect.left() + 26, rect.top() + 1), QPointF(rect.right() - 8, rect.top() + 1))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.18, _alpha(tone, 16))
            scan.setColorAt(0.58, QColor(255, 255, 255, 7))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.36))
            painter.drawLine(QPointF(rect.left() + 26, rect.top() + 1), QPointF(rect.right() - 8, rect.top() + 1))

        node_center = QPointF(rect.left() + 16, rect.center().y())
        node_size = 11.6 if selected else 9.6
        _paint_source_port(
            painter,
            QRectF(
                node_center.x() - node_size / 2,
                node_center.y() - node_size / 2,
                node_size,
                node_size,
            ),
            active=selected,
            engaged=selected,
            tone=tone,
        )

        code_rect = QRectF(rect.left() + 32, rect.top() + 11, 32, 15)
        painter.setPen(QPen(_alpha(tone, 30 if selected else 16), 0.36))
        painter.setBrush(QColor(255, 255, 255, 3 if selected else 1))
        painter.drawRect(code_rect)
        code_font = QFont()
        code_font.setPointSize(7)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(_alpha(tone, 142 if selected else 82))
        painter.drawText(code_rect, Qt.AlignmentFlag.AlignCenter, _level_source_code(level))

        title_rect = QRectF(rect.left() + 76, rect.top() + 10, rect.width() * 0.38, 17)
        title_font = QFont()
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(row.get("concept_name") or index.data() or "未命名概念"), 24),
        )

        meta_font = QFont()
        meta_font.setFamily(theme.FONT_MONO)
        meta_font.setStyleHint(QFont.StyleHint.Monospace)
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 76, rect.top() + 34, rect.width() * 0.38, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(f"{status} / {source}", 32),
        )

        right = QRectF(rect.right() - min(250.0, rect.width() * 0.40), rect.top() + 12, min(224.0, rect.width() * 0.36), rect.height() - 24)
        self._paint_concept_route(painter, right, tone, level, xp, selected)
        painter.restore()

    def _paint_concept_route(self, painter: QPainter, rect: QRectF, tone: str, level: int, xp: str, selected: bool) -> None:
        left = rect.left() + 8
        right = rect.right() - 8
        y = rect.center().y() - 2
        progress = max(0.12, min(1.0, (level + 1) / 4))
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.50))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(238, 243, 248, 48), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))
        if selected:
            sync = QLinearGradient(QPointF(left, y), QPointF(right, y))
            sync.setColorAt(0.0, QColor(255, 255, 255, 0))
            sync.setColorAt(0.62, QColor(255, 255, 255, 24))
            sync.setColorAt(1.0, QColor(255, 255, 255, 42))
            painter.setPen(QPen(QBrush(sync), 0.86))
            painter.drawLine(QPointF(left + (right - left) * 0.58, y), QPointF(right, y))

        steps = ("概念", "证据", "练习")
        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, label in enumerate(steps):
            x = left + (right - left) * index / 2
            active = index <= min(2, level)
            size = 7.8 if active else 6.6
            _paint_source_port(
                painter,
                QRectF(x - size / 2, y - size / 2, size, size),
                active=active,
                tone=tone if active else theme.FG_DIM,
            )
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(QRectF(x - 24, rect.bottom() - 11, 48, 10), Qt.AlignmentFlag.AlignCenter, label)
        if selected:
            result_center = QPointF(right, y)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 76), 0.62))
            painter.drawRect(QRectF(result_center.x() - 5.8, result_center.y() - 5.8, 11.6, 11.6))
            painter.setPen(QPen(_alpha(theme.FG, 24), 0.48))
            painter.drawRect(QRectF(result_center.x() - 8.0, result_center.y() - 8.0, 16.0, 16.0))

        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(QRectF(rect.left(), rect.top() - 1, rect.width(), 10), Qt.AlignmentFlag.AlignRight, f"XP {xp}")


class KnowledgeTreeView(QWidget):
    """Grouped concept mastery view."""

    back_to_main = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(240)
        self._timer.timeout.connect(self._advance_background)
        self.setStyleSheet(f"KnowledgeTreeView {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 26, 34, 24)
        layout.setSpacing(18)

        self._overview = _KnowledgeOverview()
        hero_controls = QHBoxLayout(self._overview)
        hero_controls.setContentsMargins(0, 14, 18, 0)
        hero_controls.setSpacing(8)
        hero_controls.addStretch(1)
        self._summary = QLabel("")
        self._summary.setObjectName("knowledgeHeroSummary")
        self._summary.setStyleSheet(
            f"QLabel#knowledgeHeroSummary {{ background: transparent; "
            f"color: {theme.FG_DIM}; border: none; border-top: 1px solid rgba(255,255,255,9); "
            f"border-bottom: 1px solid rgba(174,231,255,4); padding: 6px 9px; "
            f"font-size: 12px; font-family: {theme.FONT_MONO}; }}"
        )
        hero_controls.addWidget(self._summary, 0, Qt.AlignmentFlag.AlignTop)

        self._back_btn = _KnowledgeBackCommandButton("回到代码复盘")
        self._back_btn.clicked.connect(self.back_to_main.emit)
        hero_controls.addWidget(self._back_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self._overview)

        self._signal_strip = _ConceptSignalStrip()
        layout.addWidget(self._signal_strip)

        self._repair_stage = _ConceptRepairStage()
        body = QHBoxLayout(self._repair_stage)
        body.setContentsMargins(20, 18, 20, 18)
        body.setSpacing(24)

        left_stack = QVBoxLayout()
        left_stack.setContentsMargins(0, 0, 0, 0)
        left_stack.setSpacing(0)

        self._tree = QTreeWidget()
        self._tree.setColumnCount(1)
        self._tree.setHeaderLabels(["概念谱系"])
        self._tree.setHeaderHidden(True)
        self._tree.setAlternatingRowColors(False)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setStyleSheet(
            "QTreeWidget { background: transparent; border: none; outline: none; padding: 12px; }\n"
            f"QTreeWidget::item {{ padding: 0; color: {theme.FG}; border: none; }}\n"
            "QTreeWidget::item:hover { background: transparent; }\n"
            f"QTreeWidget::item:selected {{ background: transparent; color: {theme.FG}; }}\n"
            "QTreeWidget::branch, QTreeWidget::branch:hover, QTreeWidget::branch:selected { "
            "background: transparent; }\n"
            f"QHeaderView::section {{ background: {theme.BG}; color: {theme.FG_DIM}; "
            f"border: none; border-bottom: 1px solid {theme.BORDER_SOFT}; padding: 8px; }}\n"
            "QScrollBar:vertical { background: transparent; width: 3px; margin: 18px 1px 18px 1px; }\n"
            "QScrollBar::handle:vertical { background: rgba(214,232,238,14); min-height: 34px; }\n"
            "QScrollBar::handle:vertical:hover { background: rgba(245,248,250,26); }\n"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; background: transparent; border: none; }\n"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }\n"
            "QScrollBar:horizontal { background: transparent; height: 3px; margin: 1px 18px 1px 18px; }\n"
            "QScrollBar::handle:horizontal { background: rgba(214,232,238,14); min-width: 34px; }\n"
            "QScrollBar::handle:horizontal:hover { background: rgba(245,248,250,26); }\n"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; background: transparent; border: none; }\n"
            "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }\n"
            "QTreeView { show-decoration-selected: 0; }"
        )
        self._tree.setRootIsDecorated(False)
        self._tree.setFrameShape(QFrame.Shape.NoFrame)
        self._tree.setIndentation(10)
        self._tree.setUniformRowHeights(False)
        self._tree.setAllColumnsShowFocus(True)
        self._tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tree.setItemDelegate(_KnowledgeTreeItemDelegate(self._tree))
        self._tree.itemSelectionChanged.connect(self._on_selection_changed)
        header = self._tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        left_stack.addWidget(self._tree, 1)

        self._empty_ledger = _KnowledgeLedgerEmptyState()
        self._empty_ledger.hide()
        left_stack.addWidget(self._empty_ledger, 1)
        body.addLayout(left_stack, 1)

        self._inspector = _KnowledgeInspector()
        self._inspector.practice_requested.connect(self.back_to_main.emit)
        body.addWidget(self._inspector)
        layout.addWidget(self._repair_stage, 1)

    def uses_knowledge_field_plane(self) -> bool:
        return True

    def uses_knowledge_black_field(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_knowledge_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_knowledge_workspace(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_background(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self._phase = (self._phase + 0.0024) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        content = rect.adjusted(22, 18, -22, -18)
        self._paint_knowledge_black_field(painter, content)
        self._paint_knowledge_field_plane(painter, content)
        self._paint_knowledge_motion_accents(painter, content)

        spacing = 116
        phase_px = int(self._phase * spacing)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for x in range(int(content.left()) - spacing + phase_px, int(content.right()) + spacing, spacing):
            for y in range(int(content.top()) + 5, int(content.bottom()), spacing):
                pulse = (1 + math.sin(self._phase * math.tau + x * 0.017 + y * 0.023)) / 2
                if pulse < 0.68 and (x * 7 + y * 11) % 5:
                    continue
                alpha = 1 + int(pulse * 1)
                if (x * 7 + y * 11) % 19 == 0:
                    alpha += 1
                painter.setPen(QPen(QColor(255, 255, 255, min(alpha, 3)), 1))
                painter.drawPoint(QPointF(x, y))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.end()

    def _paint_knowledge_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(24, 25, 22, 238))
        base.setColorAt(0.42, QColor(16, 17, 15, 250))
        base.setColorAt(1.0, QColor(10, 11, 10, 255))
        painter.fillRect(content, QBrush(base))
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            content.adjusted(8.0, 6.0, -8.0, -10.0),
            phase + 0.13,
            tone="#D6E8EE",
            intensity=0.13,
            upper_bias=0.19,
        )

        upper = QLinearGradient(
            QPointF(content.left() + content.width() * 0.08, content.top() + content.height() * 0.05),
            QPointF(content.left() + content.width() * 0.82, content.top() + content.height() * 0.18),
        )
        upper.setColorAt(0.0, QColor(255, 255, 255, 0))
        upper.setColorAt(0.42, QColor(246, 248, 250, 2))
        upper.setColorAt(0.66, QColor(214, 232, 238, 1))
        upper.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(upper))
        painter.drawRect(
            QRectF(
                content.left() + content.width() * 0.08,
                content.top() + content.height() * 0.05,
                content.width() * 0.70,
                content.height() * 0.18,
            )
        )

        side = QLinearGradient(
            QPointF(content.right() - content.width() * 0.30, content.top() + content.height() * 0.10),
            QPointF(content.right() - content.width() * 0.05, content.bottom() - content.height() * 0.22),
        )
        side.setColorAt(0.0, QColor(255, 255, 255, 0))
        side.setColorAt(0.55, QColor(214, 232, 238, 1))
        side.setColorAt(1.0, QColor(0, 0, 0, 42))
        side_path = QPainterPath()
        side_path.moveTo(content.right() - content.width() * 0.30, content.top() + content.height() * 0.08)
        side_path.lineTo(content.right() - content.width() * 0.04, content.top() + content.height() * 0.16)
        side_path.lineTo(content.right() - content.width() * 0.06, content.bottom() - content.height() * 0.12)
        side_path.lineTo(content.right() - content.width() * 0.24, content.bottom() - content.height() * 0.25)
        side_path.closeSubpath()
        painter.setBrush(QBrush(side))
        painter.drawPath(side_path)

        fade = QLinearGradient(QPointF(content.center().x(), content.top()), QPointF(content.center().x(), content.bottom()))
        fade.setColorAt(0.0, QColor(0, 0, 0, 0))
        fade.setColorAt(0.55, QColor(0, 0, 0, 24))
        fade.setColorAt(1.0, QColor(0, 0, 0, 104))
        painter.setBrush(QBrush(fade))
        painter.drawRect(content)

    def _paint_knowledge_motion_accents(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            content.adjusted(30.0, 22.0, -30.0, -24.0),
            phase + 0.05,
            density=3,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        marks = (
            (0.11, 0.16, 0.18),
            (0.22, 0.34, 0.53),
            (0.39, 0.13, 0.74),
            (0.57, 0.24, 0.31),
            (0.78, 0.12, 0.66),
            (0.90, 0.35, 0.41),
            (0.15, 0.76, 0.87),
            (0.33, 0.63, 0.09),
            (0.62, 0.78, 0.58),
            (0.84, 0.68, 0.26),
        )
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for index, (rx, ry, seed) in enumerate(marks):
            signal = (1 + math.sin((phase + seed) * math.tau + index * 0.43)) / 2
            if signal < 0.24:
                continue
            x = content.left() + content.width() * rx + math.sin((phase + seed * 0.31) * math.tau) * 1.3
            y = content.top() + content.height() * ry + math.cos((phase + seed * 0.47) * math.tau) * 1.0
            alpha = 1 + int(signal * 5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(214, 232, 238, alpha if index in {2, 7} else max(2, alpha - 3)))
            size = 0.8 + (0.5 if signal > 0.72 else 0.0)
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
            if signal > 0.80:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(246, 248, 250, min(alpha + 2, 10)), 0.20))
                painter.drawLine(QPointF(x - 1.8, y), QPointF(x + 1.8, y))
                painter.drawLine(QPointF(x, y - 1.8), QPointF(x, y + 1.8))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.left() + content.width() * 0.55,
                content.top() + content.height() * 0.50,
                20.0,
                16.0,
            ),
            phase + 0.32,
            tone="#D6E8EE",
            alpha=1,
        )

        self._paint_knowledge_wire_space(
            painter,
            center=QPointF(content.left() + content.width() * 0.81, content.top() + content.height() * 0.18),
            scale=20,
            phase=(phase + 0.17) % 1.0,
        )
        self._paint_knowledge_wire_space(
            painter,
            center=QPointF(content.left() + content.width() * 0.25, content.top() + content.height() * 0.70),
            scale=14,
            phase=(phase + 0.54) % 1.0,
        )

    def _paint_knowledge_wire_space(self, painter: QPainter, *, center: QPointF, scale: float, phase: float) -> None:
        angle = phase * math.tau
        ca = math.cos(angle)
        sa = math.sin(angle)
        raw_points = (
            (-0.94, -0.58, -0.72),
            (0.94, -0.58, -0.72),
            (-0.94, 0.58, -0.72),
            (0.94, 0.58, -0.72),
            (-0.62, -0.40, 0.72),
            (0.62, -0.40, 0.72),
            (-0.62, 0.40, 0.72),
            (0.62, 0.40, 0.72),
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

    def _paint_knowledge_field_plane(self, painter: QPainter, content: QRectF) -> None:
        plane = QRectF(
            content.left() + content.width() * 0.06,
            content.top() + content.height() * 0.17,
            content.width() * 0.88,
            content.height() * 0.74,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        field = QLinearGradient(plane.topLeft(), plane.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 1))
        field.setColorAt(0.30, QColor(214, 232, 238, 1))
        field.setColorAt(0.64, QColor(255, 255, 255, 1))
        field.setColorAt(1.0, QColor(0, 0, 0, 28))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(plane)

        top_edge = QLinearGradient(QPointF(plane.left(), plane.top()), QPointF(plane.right(), plane.top()))
        top_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_edge.setColorAt(0.20, QColor(255, 255, 255, 3))
        top_edge.setColorAt(0.58, QColor(214, 232, 238, 4))
        top_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_edge), 0.36))
        painter.drawLine(QPointF(plane.left() + 8, plane.top()), QPointF(plane.right() - 8, plane.top()))

        bottom_edge = QLinearGradient(QPointF(plane.left(), plane.bottom()), QPointF(plane.right(), plane.bottom()))
        bottom_edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_edge.setColorAt(0.44, QColor(255, 255, 255, 2))
        bottom_edge.setColorAt(0.74, QColor(214, 232, 238, 2))
        bottom_edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_edge), 0.32))
        painter.drawLine(QPointF(plane.left() + 20, plane.bottom()), QPointF(plane.right() - 20, plane.bottom()))

        focus = QPointF(plane.left() + plane.width() * 0.55, plane.top() - plane.height() * 0.28)
        for index, ratio in enumerate((0.0, 0.16, 0.34, 0.50, 0.68, 0.84, 1.0)):
            x = plane.left() + plane.width() * ratio
            trace = QLinearGradient(QPointF(x, plane.bottom()), focus)
            trace.setColorAt(0.0, QColor(255, 255, 255, 2 if index in {0, 6} else 1))
            trace.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(trace), 0.28))
            painter.drawLine(QPointF(x, plane.bottom()), focus)

        for row in range(5):
            t = (row + 1) / 6
            y = plane.top() + plane.height() * t
            field_line = QLinearGradient(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))
            field_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            field_line.setColorAt(0.36, QColor(255, 255, 255, 1))
            field_line.setColorAt(0.72, QColor(214, 232, 238, 1))
            field_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(field_line), 0.28))
            painter.drawLine(QPointF(plane.left() + 24, y), QPointF(plane.right() - 24, y))

        route = QPainterPath()
        y = plane.top() + plane.height() * 0.32
        route.moveTo(plane.left() + 30, y)
        route.cubicTo(
            plane.left() + plane.width() * 0.26,
            y - 46 + math.sin(phase * math.tau) * 8,
            plane.left() + plane.width() * 0.56,
            y + 42,
            plane.right() - 34,
            y - 12,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
        painter.drawPath(route)

        pulse_x = plane.left() + plane.width() * phase
        pulse = QLinearGradient(
            QPointF(pulse_x - 68, plane.top() + 18),
            QPointF(pulse_x + 68, plane.bottom() - 18),
        )
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.50, QColor(245, 248, 250, 3))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.36))
        painter.drawLine(QPointF(pulse_x - 68, plane.top() + 18), QPointF(pulse_x + 68, plane.bottom() - 18))

    def load_data(self, main_window) -> None:
        """Load user knowledge rows from MainWindow/DB into the grouped tree."""
        rows = self._read_rows(main_window)
        self._tree.clear()
        self._overview.set_metrics(_atlas_metrics(rows))
        self._signal_strip.set_rows(rows)
        if not rows:
            self._tree.hide()
            self._empty_ledger.show()
            self._summary.setText("0 个概念")
            self._overview.set_focus(None)
            self._repair_stage.set_focus(None)
            self._inspector.set_empty("完成一次代码复盘后，概念、来源项目和练习状态会汇入这里。")
            return
        self._empty_ledger.hide()
        self._tree.show()

        grouped: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for row in rows:
            domain = (row.get("domain") or "未分类").strip() or "未分类"
            subdomain = (row.get("subdomain") or "基础").strip() or "基础"
            grouped[domain][subdomain].append(row)

        total = len(rows)
        mastered = sum(1 for r in rows if _level_from_row(r) >= 3)
        learning = sum(1 for r in rows if 0 < _level_from_row(r) < 3)
        domains = len({(r.get("domain") or "未分类").strip() or "未分类" for r in rows})
        self._summary.setText(f"{total} 个概念 · {domains} 个领域 · {learning} 复盘中 · {mastered} 已固化")

        for domain in sorted(grouped):
            domain_count = sum(len(v) for v in grouped[domain].values())
            domain_mastered = sum(1 for rows_ in grouped[domain].values() for row in rows_ if _level_from_row(row) >= 3)
            domain_rate = int(round(domain_mastered / domain_count * 100)) if domain_count else 0
            domain_item = QTreeWidgetItem([domain])
            domain_item.setData(0, _ROW_KIND_ROLE, "domain")
            domain_item.setData(0, _ROW_META_ROLE, {
                "domain": domain,
                "count": domain_count,
                "mastered": domain_mastered,
                "rate": domain_rate,
            })
            domain_item.setFirstColumnSpanned(True)
            domain_item.setForeground(0, QBrush(QColor(theme.FG)))
            domain_item.setFlags(domain_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self._tree.addTopLevelItem(domain_item)
            for subdomain in sorted(grouped[domain]):
                concepts = sorted(grouped[domain][subdomain], key=lambda r: (str(r.get("concept_name") or "")).lower())
                sub_count = len(concepts)
                sub_mastered = sum(1 for row in concepts if _level_from_row(row) >= 3)
                sub_rate = int(round(sub_mastered / sub_count * 100)) if sub_count else 0
                sub_item = QTreeWidgetItem([f"{subdomain}  ·  {len(concepts)}"])
                sub_item.setData(0, _ROW_KIND_ROLE, "subdomain")
                sub_item.setData(0, _ROW_META_ROLE, {
                    "subdomain": subdomain,
                    "count": sub_count,
                    "mastered": sub_mastered,
                    "rate": sub_rate,
                })
                sub_item.setFirstColumnSpanned(True)
                sub_item.setForeground(0, QBrush(QColor(theme.FG_DIM)))
                sub_item.setFlags(sub_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                domain_item.addChild(sub_item)
                for row in concepts:
                    level = _level_from_row(row)
                    color = _LEVEL_COLOR.get(level, theme.FG_DIM)
                    status = _LEVEL_LABEL_ZH.get(level, mastery_ladder.LEVEL_LABEL.get(level, "Encountered"))
                    source = _source_text(row)
                    xp = str(row.get("xp") or 0)
                    item = QTreeWidgetItem([f"{row.get('concept_name') or ''} · {status} · {source} · XP {xp}"])
                    item.setData(0, Qt.ItemDataRole.UserRole, dict(row))
                    item.setData(0, _ROW_KIND_ROLE, "concept")
                    item.setForeground(0, QBrush(QColor(color)))
                    sub_item.addChild(item)
        self._tree.expandToDepth(1)
        self._select_first_concept()

    def play_entrance(self) -> None:
        """Reserved animation hook for MainWindow; keep it cheap and reliable."""
        self._tree.setFocus(Qt.FocusReason.OtherFocusReason)

    def _select_first_concept(self) -> None:
        for top_index in range(self._tree.topLevelItemCount()):
            domain = self._tree.topLevelItem(top_index)
            for sub_index in range(domain.childCount()):
                subdomain = domain.child(sub_index)
                if subdomain.childCount():
                    self._tree.setCurrentItem(subdomain.child(0))
                    return
        self._inspector.set_empty("还没有可查看的概念证据。")

    def _on_selection_changed(self) -> None:
        item = self._tree.currentItem()
        if item is None:
            return
        row = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(row, dict):
            self._overview.set_focus(row)
            self._repair_stage.set_focus(row)
            self._inspector.set_row(row)

    def _read_rows(self, main_window) -> list[dict]:
        db = getattr(main_window, "_db", None)
        if db is not None and hasattr(db, "get_user_knowledge_for_tree"):
            try:
                rows = db.get_user_knowledge_for_tree()
                if rows:
                    return [dict(r) for r in rows]
            except Exception:
                pass
        concepts = getattr(main_window, "_concepts", None) or []
        rows: list[dict] = []
        for concept in concepts:
            name = concept.get("name")
            if not name:
                continue
            status = concept.get("status") or "pending"
            rows.append({
                "concept_name": name,
                "mastery": status,
                "mastery_level": mastery_ladder.STATUS_TO_LEVEL.get(status, 0),
                "domain": "当前项目",
                "subdomain": concept.get("kind") or "概念",
                "source_projects": "[]",
                "xp": 0,
            })
        return rows


def _level_from_row(row: dict) -> int:
    level = row.get("mastery_level")
    if level is None:
        return mastery_ladder.STATUS_TO_LEVEL.get(str(row.get("mastery") or "pending"), 0)
    return mastery_ladder.clamp_level(level)


def _source_text(row: dict) -> str:
    count = _source_count(row)
    if count <= 0:
        return "本项目"
    return f"{count} 个项目"


def _source_summary(row: dict) -> str:
    count = _source_count(row)
    sessions = int(row.get("sessions_count") or 0)
    if count <= 0 and sessions <= 0:
        return "来自当前代码复盘"
    if count <= 0:
        return f"{sessions} 次复盘会话"
    if sessions <= 0:
        return f"{count} 个来源项目"
    return f"{count} 个来源项目 · {sessions} 次复盘会话"


def _repair_action_copy(row: dict, level: int) -> tuple[str, str, str]:
    source = _source_text(row)
    parent = str(row.get("parent_concept") or "上游概念")
    if level <= 0:
        return (
            "先复盘 1 条项目证据",
            f"把陌生概念接到 {source}",
            "把证据接回项目记忆",
        )
    if level == 1:
        reason = "本项目证据暴露了这个薄弱点" if source == "本项目" else f"来自 {source}的证据暴露了这个薄弱点"
        return (
            "完成 1 次练习验证",
            reason,
            "能独立说清并复现",
        )
    if level == 2:
        return (
            "无提示复盘一遍",
            f"已连到 {parent}, 还缺稳定回忆",
            "下次在新代码里主动迁移",
        )
    return (
        "安排一次轻复盘",
        "已固化, 防止遗忘回潮",
        "保持跨项目迁移能力",
    )


def _repair_action_button_label(level: int) -> str:
    if level <= 0:
        return "复盘证据"
    if level == 1:
        return "开始练习"
    if level == 2:
        return "无提示复盘"
    return "轻复盘"


def _source_count(row: dict) -> int:
    raw = row.get("source_projects")
    if not raw:
        return 0
    if isinstance(raw, list):
        return len(raw)
    try:
        value = json.loads(str(raw))
    except (json.JSONDecodeError, TypeError, ValueError):
        return 0
    return len(value) if isinstance(value, list) else 0


def _source_keys(row: dict) -> set[str]:
    raw = row.get("source_projects")
    if not raw:
        return set()
    if isinstance(raw, list):
        return {str(item) for item in raw}
    try:
        value = json.loads(str(raw))
    except (json.JSONDecodeError, TypeError, ValueError):
        return set()
    return {str(item) for item in value} if isinstance(value, list) else set()


def _atlas_metrics(rows: list[dict]) -> dict[str, int]:
    total = len(rows)
    mastered = sum(1 for row in rows if _level_from_row(row) >= 3)
    learning = sum(1 for row in rows if 0 < _level_from_row(row) < 3)
    domains = len({(row.get("domain") or "未分类").strip() or "未分类" for row in rows})
    return {
        "total": total,
        "learning": learning,
        "mastered": mastered,
        "domains": domains,
    }


def _concept_signal_profile(rows: list[dict]) -> dict:
    """Summarize concept rows for the spatial repair signal."""
    domain_rows: dict[str, list[dict]] = defaultdict(list)
    source_keys: set[str] = set()
    pending = learning = mastered = 0
    for row in rows:
        domain = (row.get("domain") or "未分类").strip() or "未分类"
        domain_rows[domain].append(row)
        source_keys.update(_source_keys(row))
        level = _level_from_row(row)
        if level >= 3:
            mastered += 1
        elif level > 0:
            learning += 1
        else:
            pending += 1

    nodes = []
    for domain, domain_items in domain_rows.items():
        domain_mastered = sum(1 for item in domain_items if _level_from_row(item) >= 3)
        domain_learning = sum(1 for item in domain_items if 0 < _level_from_row(item) < 3)
        domain_sources: set[str] = set()
        for item in domain_items:
            domain_sources.update(_source_keys(item))
        nodes.append({
            "domain": domain,
            "count": len(domain_items),
            "mastered": domain_mastered,
            "learning": domain_learning,
            "source_projects": len(domain_sources),
        })
    nodes.sort(key=lambda item: (-item["count"], -item["mastered"], item["domain"]))
    primary = nodes[0]["domain"] if nodes else ""
    return {
        "total": len(rows),
        "pending": pending,
        "learning": learning,
        "mastered": mastered,
        "domains": len(domain_rows),
        "source_projects": len(source_keys),
        "primary_domain": primary,
        "domain_nodes": nodes[:6],
    }

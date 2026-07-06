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
from .icon_loader import load_icon


_LEVEL_COLOR = {
    0: "#777E87",
    1: "#A1A8B1",
    2: "#CAD1D8",
    3: "#F2F4F7",
}

_NODE_DIM = "#8C949E"
_NODE_MID = "#BBC2CA"
_NODE_HOT = "#F4F7FA"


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


def _shorten(text: object, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


class _ConceptRepairActionButton(QPushButton):
    """Cold black action node inside the concept focus reactor."""

    def __init__(self, parent=None):
        super().__init__("选择概念", parent)
        self.setObjectName("conceptRepairActionButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(34)
        self.setStyleSheet("QPushButton#conceptRepairActionButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        painter.setPen(QPen(QColor(255, 255, 255, 76 if engaged else 48 if enabled else 22), 1))
        painter.setBrush(QColor(12 if not pressed else 18, 13 if not pressed else 19, 15 if not pressed else 21, 238 if enabled else 158))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 104 if engaged else 56 if enabled else 20))
        painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 7, 2.0, rect.height() - 14), 1, 1)

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 56))
        painter.drawEllipse(QPointF(node.x() + 1.2, node.y() + 1.8), 8.5, 8.5)
        painter.setPen(QPen(QColor(255, 255, 255, 104 if enabled else 36), 1.0))
        painter.setBrush(QColor(255, 255, 255, 24 if enabled else 8))
        painter.drawEllipse(node, 7.0, 7.0)
        self._paint_arrow(painter, node, enabled)

        label = "ACTION" if enabled else "WAIT"
        pixel = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            label,
            scale=1,
            color=QColor(255, 255, 255, 68 if enabled else 28),
        )

        font = QFont()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 33, rect.top() + 10, rect.width() - 43, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_arrow(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 126 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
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
    """Quiet command node for returning from concept repair to code/chat."""

    def __init__(self, text: str = "回到代码 + 聊天", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("回到代码和聊天")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(180, 38)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        painter.setPen(QPen(_alpha(_NODE_HOT, 86 if engaged else 42 if enabled else 18), 1.0))
        painter.setBrush(
            QColor(
                9 if not pressed else 15,
                10 if not pressed else 16,
                12 if not pressed else 18,
                214 if enabled else 132,
            )
        )
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 96 if engaged else 42 if enabled else 16))
        painter.drawRoundedRect(
            QRectF(rect.left() + 1.4, rect.top() + 7, 2.0, rect.height() - 14),
            1,
            1,
        )

        node = QPointF(rect.left() + 17, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 54))
        painter.drawEllipse(QPointF(node.x() + 1.0, node.y() + 1.6), 7.8, 7.8)
        painter.setPen(QPen(_alpha(_NODE_HOT, 112 if enabled else 36), 1.0))
        painter.setBrush(_alpha(_NODE_HOT, 18 if enabled else 7))
        painter.drawEllipse(node, 6.2, 6.2)
        self._paint_back_glyph(painter, node, enabled)

        code = "BACK" if enabled else "WAIT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 8, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_DIM, 160 if enabled else 70),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else theme.FG if enabled else theme.FG_FAINT))
        text_width = max(68, int(rect.width() - pixel.width() - 42))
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
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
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
        painter.drawEllipse(QPointF(center.x() + 4.6, center.y()), 1.2, 1.2)
        painter.restore()


class _KnowledgeOverview(QFrame):
    """Product-style ledger dock for concept mastery metrics."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeOverview")
        self.setAccessibleName("知识修复总览")
        self._metrics = {"total": 0, "learning": 0, "mastered": 0, "domains": 0}
        self._focus: dict[str, object] | None = None
        self.setMinimumHeight(116)
        self.setMaximumHeight(128)
        self.setStyleSheet("QFrame#knowledgeOverview { background: transparent; border: none; }")

    def sizeHint(self) -> QSize:
        return QSize(920, 122)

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
            f"{total} 个概念, {learning} 个修复中, "
            f"{mastered} 个已固化, {domains} 个领域, 修复率 {rate}%{focus}"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _paint_corner_frame(painter, rect, alpha=18, corner=14.0)

        glow = QLinearGradient(QPointF(rect.left(), rect.top()), QPointF(rect.right(), rect.top()))
        glow.setColorAt(0.0, QColor(255, 255, 255, 64))
        glow.setColorAt(0.42, QColor(255, 255, 255, 18))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(glow), 0.75))
        painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1), QPointF(rect.left() + rect.width() * 0.58, rect.top() + 1))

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
            "KNOWLEDGE REPAIR",
            scale=1,
            color=QColor(178, 186, 196, 205),
        )

        value_font = QFont()
        value_font.setPointSize(22)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 18, rect.top() + 34, rect.width() * 0.38, 28),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "概念修复地图",
        )

        meta_font = QFont()
        meta_font.setPointSize(10)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        meta_text = "把 AI 项目里欠下的概念按领域、证据和掌握度整理成一张安静的知识账本"
        if self._focus:
            self._paint_outcome_capsule(painter, rect)
        else:
            painter.drawText(
                QRectF(rect.left() + 18, rect.top() + 68, rect.width() * 0.48, 16),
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
            f"{total} 个概念 · {domains} 个领域 · {learning} 修复中 · {mastered} 已固化 · {rate}% 修复率",
        )

    def _paint_outcome_capsule(self, painter: QPainter, rect: QRectF) -> None:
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
        painter.drawEllipse(node, 3.0, 3.0)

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

        field = QPainterPath()
        field.moveTo(left, rail.bottom() - 8)
        field.cubicTo(
            QPointF(left + span * 0.24, rail.top() + 1),
            QPointF(left + span * 0.64, rail.bottom() - 2),
            QPointF(right, rail.top() + 7),
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.8))
        painter.drawPath(field)

        track = QLinearGradient(QPointF(left, y), QPointF(right, y))
        track.setColorAt(0.0, QColor(255, 255, 255, 28))
        track.setColorAt(0.48, QColor(255, 255, 255, 86))
        track.setColorAt(1.0, QColor(255, 255, 255, 38))
        painter.setPen(QPen(QBrush(track), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        steps = (
            ("概念", str(total), _NODE_DIM),
            ("修复", str(learning), _NODE_MID),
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
            radius = 7.0 if active else 5.0
            node = QLinearGradient(QPointF(x - radius, y - radius), QPointF(x + radius, y + radius))
            node.setColorAt(0.0, QColor(255, 255, 255, 64 if active else 30))
            node.setColorAt(0.58, _alpha(tone, 112 if active else 70))
            node.setColorAt(1.0, QColor(0, 0, 0, 68))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(x + 1.2, y + 1.8), radius + 2.2, radius + 2.2)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(tone, 128 if active else 76), 0.9))
            painter.drawEllipse(QPointF(x, y), radius, radius)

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
            painter.setPen(QPen(QColor(255, 255, 255, 76), 1.0))
            painter.drawLine(QPointF(focus_x, rail.bottom() - 2), QPointF(focus_x, rect.bottom() - 11))


class _ConceptSignalStrip(QFrame):
    """Restrained spatial signal for the knowledge-repair atlas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._profile = _concept_signal_profile([])
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(58)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(106)
        self.setMaximumHeight(124)
        self.setAccessibleName("概念修复信号带")
        self.setToolTip("领域、掌握度和来源证据汇成的知识修复轨迹")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(860, 116)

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
        self._phase = (self._phase + 0.014) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        _paint_corner_frame(painter, rect, alpha=16, corner=13.0)

        compact = rect.width() < 760
        copy_w = min(250.0 if not compact else 205.0, max(184.0, rect.width() * 0.29))
        copy_rect = QRectF(rect.left() + 14, rect.top() + 12, copy_w, rect.height() - 24)
        self._paint_copy(painter, copy_rect, compact)

        plot = QRectF(copy_rect.right() + 16, rect.top() + 12, rect.right() - copy_rect.right() - 30, rect.height() - 24)
        if plot.width() < 220:
            plot = rect.adjusted(14, 42, -14, -11)
        self._paint_signal(painter, plot)
        painter.end()

    def _paint_copy(self, painter: QPainter, rect: QRectF, compact: bool) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left(), rect.top() + 2),
            "CONCEPT DNA",
            scale=1,
            color=QColor(178, 186, 196, 205),
        )

        primary = self._profile["primary_domain"] or "等待概念接入"
        value_font = QFont()
        value_font.setPointSize(15 if not compact else 13)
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
        painter.setBrush(_alpha(theme.FG, 22))
        painter.drawRoundedRect(bar, 2, 2)
        total = max(1, int(self._profile["total"]))
        repair_ratio = (int(self._profile["mastered"]) + int(self._profile["learning"]) * 0.45) / total
        painter.setBrush(QColor(242, 246, 250, 118))
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, repair_ratio), bar.height()), 2, 2)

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

        painter.setPen(QPen(QColor(255, 255, 255, 13), 1))
        for index in range(4):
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
        painter.setPen(QPen(QColor(232, 237, 242, 92), 1.35))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(156, 164, 174, 78), 1.2))
        painter.drawPath(lower)
        for index, (point_a, point_b, taper) in enumerate(rungs[4:-4:6], start=4):
            shimmer = 0.5 + 0.5 * math.sin(phase + index * 0.45)
            painter.setPen(QPen(QColor(255, 255, 255, int(18 + taper * 24 + shimmer * 14)), 1.0))
            painter.drawLine(point_a, point_b)

        total = max(1, int(self._profile["total"]))
        progress = (int(self._profile["mastered"]) + int(self._profile["learning"]) * 0.45) / total
        painter.setPen(QPen(QColor(242, 246, 250, 86), 2.0))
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
            radius = 5.5 + min(5.0, node["count"] * 0.65)
            self._paint_node(painter, point, radius, tone)
            label_font = QFont()
            label_font.setPointSize(7)
            painter.setFont(label_font)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            align_rect = QRectF(point.x() - 42, rect.bottom() - 24, 84, 12)
            painter.drawText(align_rect, Qt.AlignmentFlag.AlignCenter, _shorten(node["domain"], 8))
            painter.setPen(QPen(_alpha(tone, 118), 1))
            painter.drawLine(QPointF(point.x(), point.y() + radius + 2), QPointF(point.x(), rect.bottom() - 27))

        pulse_t = self._phase
        pulse_x = left + width * pulse_t
        pulse_y = mid_y + math.sin(pulse_t * math.pi * cycles + phase) * amplitude * 0.62
        painter.setPen(QPen(QColor(255, 255, 255, 96), 1.7))
        painter.drawLine(QPointF(max(left, pulse_x - width * 0.08), pulse_y), QPointF(pulse_x, pulse_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 86))
        painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.6, 2.6)
        painter.restore()

    def _paint_empty_signal(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor(theme.FG_FAINT), 1))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "等待代码复盘生成概念信号")

    def _paint_node(self, painter: QPainter, point: QPointF, radius: float, tone: str) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 54))
        painter.drawEllipse(QPointF(point.x() + 1.8, point.y() + 2.4), radius + 3.2, radius + 3.2)

        material = QLinearGradient(
            QPointF(point.x() - radius, point.y() - radius),
            QPointF(point.x() + radius, point.y() + radius),
        )
        material.setColorAt(0.0, QColor(255, 255, 255, 52))
        material.setColorAt(0.42, _alpha(tone, 126))
        material.setColorAt(1.0, QColor(0, 0, 0, 72))
        painter.setBrush(QBrush(material))
        painter.setPen(QPen(_alpha(tone, 138), 1))
        painter.drawEllipse(point, radius, radius)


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
        self.setMinimumHeight(238)
        self.setMaximumHeight(278)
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
        self._timer.setInterval(82)
        self._timer.timeout.connect(self._advance)
        self._action_button = _ConceptRepairActionButton(self)
        self._action_button.setEnabled(False)
        self._action_button.clicked.connect(self.practice_requested.emit)
        self._sync_action_button()

    def sizeHint(self) -> QSize:
        return QSize(320, 252)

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
        self._phase = (self._phase + 0.015) % 1.0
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
        reactor_rect = QRectF(self.rect()).adjusted(13, 72, -13, -84)
        center = QPointF(reactor_rect.center().x(), reactor_rect.top() + reactor_rect.height() * 0.42)
        width = min(154, max(118, int(self.width() * 0.42)))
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

        _paint_corner_frame(painter, rect, alpha=16, corner=13.0)

        rail = QLinearGradient(QPointF(rect.left() + 10, rect.top() + 18), QPointF(rect.left() + 10, rect.bottom() - 18))
        rail.setColorAt(0.0, QColor(255, 255, 255, 54))
        rail.setColorAt(0.5, _alpha(tone, 48))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.85))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 18), QPointF(rect.left() + 10, rect.bottom() - 18))

        self._paint_header(painter, rect, tone)
        self._paint_reactor(painter, rect.adjusted(13, 72, -13, -84), tone)
        self._paint_next_action(painter, rect.adjusted(13, rect.height() - 74, -13, -10), tone)
        painter.end()

    def _paint_header(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 14, rect.top() + 13),
            "FOCUS REACTOR",
            scale=1,
            color=QColor(178, 186, 196, 205),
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
            badge = QRectF(rect.right() - 66, rect.top() + 13, 48, 20)
            painter.setPen(QPen(_alpha(tone, 84), 1.0))
            painter.setBrush(_alpha(tone, 18))
            painter.drawRoundedRect(badge, 10, 10)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, f"XP {self._xp}")

    def _paint_reactor(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        painter.save()
        painter.setClipRect(rect.adjusted(-1, -1, 1, 1))
        floor = rect.adjusted(4, rect.height() * 0.43, -4, -6)
        vanishing = QPointF(rect.center().x(), rect.top() + 4)
        for row in range(4):
            y = floor.top() + floor.height() * row / 3
            painter.setPen(QPen(QColor(255, 255, 255, 7 + row * 4), 0.8))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for index in range(7):
            x = floor.left() + floor.width() * index / 6
            painter.setPen(QPen(QColor(255, 255, 255, 7), 0.8))
            painter.drawLine(QPointF(x, floor.bottom()), vanishing)

        center = QPointF(rect.center().x(), rect.top() + rect.height() * 0.42)
        orbit_w = min(rect.width() * 0.62, 178.0)
        orbit_h = min(rect.height() * 0.42, 46.0)
        reactor_radius = min(18.0, max(13.0, rect.height() * 0.16))
        progress = 0.18 if self._empty else max(0.28, min(1.0, (self._level + 1) / 4))

        for index, scale in enumerate((1.0, 0.68)):
            orbit_rect = QRectF(
                center.x() - orbit_w * scale / 2,
                center.y() - orbit_h * scale / 2 + index * 2,
                orbit_w * scale,
                orbit_h * scale,
            )
            painter.setPen(QPen(QColor(255, 255, 255, 18 - index * 5), 0.9))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(orbit_rect)

        reactor = QLinearGradient(
            QPointF(center.x() - reactor_radius, center.y() - reactor_radius),
            QPointF(center.x() + reactor_radius, center.y() + reactor_radius),
        )
        reactor.setColorAt(0.0, QColor(255, 255, 255, 72 if not self._empty else 38))
        reactor.setColorAt(0.42, _alpha(tone, 140 if not self._empty else 76))
        reactor.setColorAt(1.0, QColor(0, 0, 0, 84))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 46))
        painter.drawEllipse(QPointF(center.x() + 1.6, center.y() + 2.4), reactor_radius + 4.2, reactor_radius + 4.2)
        painter.setBrush(QBrush(reactor))
        painter.setPen(QPen(_alpha(tone, 130 if not self._empty else 62), 1.0))
        painter.drawEllipse(center, reactor_radius, reactor_radius)
        if not self._empty:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 54), 1.0))
            painter.drawEllipse(center, reactor_radius + 12, reactor_radius + 5)
            painter.setPen(QPen(_alpha(theme.FG, 24), 0.8))
            painter.drawEllipse(center, reactor_radius + 22, reactor_radius + 9)

        left = rect.left() + 20
        right = rect.right() - 20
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
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1.0))
        painter.drawPath(route)
        progress_path = QPainterPath(route)
        painter.setPen(QPen(_alpha(tone, 104 if not self._empty else 50), 1.7))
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
            painter.drawEllipse(pulse, 7.2, 7.2)
            painter.setBrush(_alpha(tone, 86))
            painter.drawEllipse(pulse, 2.5, 2.5)

        label_font = QFont()
        label_font.setPointSize(7)
        painter.setFont(label_font)
        for index, ((label, step_tone), point) in enumerate(zip(self._STEPS, points)):
            active = (not self._empty) and index <= min(2, self._level)
            radius = 7.2 if active else 5.4
            node_tone = tone if active else step_tone
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 52 if active else 28))
            node.setColorAt(0.55, _alpha(node_tone, 122 if active else 66))
            node.setColorAt(1.0, QColor(0, 0, 0, 68))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 48))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 2.0), radius + 2.4, radius + 2.4)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(node_tone, 122 if active else 72), 1.0))
            painter.drawEllipse(point, radius, radius)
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
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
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
                painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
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
        self.setMinimumWidth(300)
        self.setMaximumWidth(380)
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
        self.setAccessibleName("概念修复舞台")
        self.setStyleSheet("QFrame#ConceptRepairStage { background: transparent; border: none; }")
        self._focus: dict[str, object] | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(74)
        self._timer.timeout.connect(self._advance)

    def set_focus(self, row: dict | None) -> None:
        if not row:
            self._focus = None
            self.setAccessibleDescription("概念修复舞台等待概念接入")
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
            f"概念修复舞台: 当前焦点 {self._focus['concept']}, "
            f"{self._focus['status']}, {self._focus['source']}, "
            f"练后结果 {self._focus['result']}"
        )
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
        should_animate = bool(self._focus) and not theme.reduce_motion_enabled() and self.isVisible()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = _LEVEL_COLOR.get(int(self._focus.get("level", 1)) if self._focus else 1, _NODE_MID)

        _paint_corner_frame(painter, rect, alpha=16, corner=14.0)

        self._paint_stage_field(painter, rect, tone)
        painter.end()

    def _paint_stage_field(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        field = rect.adjusted(20, 20, -20, -18)
        center_y = field.top() + field.height() * 0.38
        left = field.left() + field.width() * 0.10
        right = field.right() - field.width() * 0.12
        mid = field.left() + field.width() * 0.64

        painter.setPen(QPen(QColor(255, 255, 255, 4), 0.7))
        for row in range(4):
            y = field.top() + field.height() * (row + 1) / 5
            painter.drawLine(QPointF(field.left(), y), QPointF(field.right(), y))
        for index in range(7):
            x = field.left() + field.width() * index / 6
            painter.drawLine(QPointF(x, field.bottom()), QPointF(mid, field.top() + 6))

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
        painter.setPen(QPen(_alpha(tone, 34 if self._focus else 14), 0.95))
        painter.drawPath(bridge)

        if self._focus:
            target = QPointF(right, center_y - 4)
            painter.setPen(QPen(QColor(255, 255, 255, 58), 0.9))
            painter.drawEllipse(target, 7.2, 7.2)
            painter.drawEllipse(target, 3.2, 3.2)

            pulse = 0.18 + 0.64 * self._phase
            pulse_point = self._cubic_point(QPointF(left, center_y), control_a, control_b, end, pulse)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 28))
            painter.drawEllipse(pulse_point, 6.8, 6.8)
            painter.setBrush(QColor(255, 255, 255, 92))
            painter.drawEllipse(pulse_point, 2.6, 2.6)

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
        self.setMinimumHeight(58)
        self.setMaximumHeight(66)
        self.setAccessibleName("知识账本接入信号")
        self.setToolTip("代码复盘、概念抽取和项目记忆的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(520, 62)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        _paint_corner_frame(painter, rect, alpha=14, corner=12.0)

        top_line = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1), QPointF(rect.right() - 18, rect.top() + 1))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.5, QColor(255, 255, 255, 34))
        top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_line), 0.7))
        painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1), QPointF(rect.right() - 18, rect.top() + 1))

        left = rect.left() + rect.width() * 0.18
        right = rect.right() - rect.width() * 0.18
        y = rect.center().y() - 3
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3))
        painter.drawLine(QPointF(left, y + 1.7), QPointF(right, y + 1.7))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, ((label, tone), point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            radius = 5.8 if active else 4.8
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 46 if active else 28))
            node.setColorAt(0.48, _alpha(tone, 106 if active else 74))
            node.setColorAt(1.0, QColor(0, 0, 0, 52))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.8), radius + 1.8, radius + 1.8)
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 112 if active else 76), 1))
            painter.drawEllipse(point, radius, radius)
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
        painter.setBrush(_alpha(self._tone, 82))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(node, 2.8, 2.8)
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
            ("下一步", "回到代码 + 聊天生成第一组概念", _NODE_HOT),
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

        _paint_corner_frame(painter, rect, alpha=17, corner=14.0)
        rail = QLinearGradient(QPointF(rect.left() + 11, rect.top() + 18), QPointF(rect.left() + 11, rect.bottom() - 18))
        rail.setColorAt(0.0, QColor(255, 255, 255, 78))
        rail.setColorAt(0.46, _alpha(_NODE_MID, 62))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 1.05))
        painter.drawLine(QPointF(rect.left() + 11, rect.top() + 18), QPointF(rect.left() + 11, rect.bottom() - 18))

        pulse = QLinearGradient(QPointF(rect.left() + 20, rect.top() + 2), QPointF(rect.right() - 20, rect.top() + 2))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.28, QColor(255, 255, 255, 42))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.75))
        painter.drawLine(QPointF(rect.left() + 20, rect.top() + 2), QPointF(rect.right() - 20, rect.top() + 2))
        painter.end()


class _KnowledgeTreeItemDelegate(QStyledItemDelegate):
    """Draw concept lineage rows instead of a backend-style table."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        kind = index.data(_ROW_KIND_ROLE)
        if kind == "domain":
            return QSize(option.rect.width(), 48)
        if kind == "subdomain":
            return QSize(option.rect.width(), 32)
        if kind == "concept":
            return QSize(option.rect.width(), 54)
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
        rect = QRectF(option.rect).adjusted(14, 7, -10, -5)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.8))
        painter.drawLine(QPointF(rect.left() + 2, rect.bottom()), QPointF(rect.right(), rect.bottom()))

        accent = QLinearGradient(QPointF(rect.left(), rect.top()), QPointF(rect.left(), rect.bottom()))
        accent.setColorAt(0.0, QColor(255, 255, 255, 106))
        accent.setColorAt(1.0, QColor(255, 255, 255, 30))
        painter.setPen(QPen(QBrush(accent), 1.2))
        painter.drawLine(QPointF(rect.left(), rect.top() + 3), QPointF(rect.left(), rect.bottom() - 4))

        title_font = QFont()
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 1, rect.width() * 0.56, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(meta.get("domain") or index.data()), 24),
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 21, rect.width() * 0.56, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{meta.get('count', 0)} 个概念 · {meta.get('mastered', 0)} 已固化 · {meta.get('rate', 0)}%",
        )

        rail = QRectF(rect.right() - min(220.0, rect.width() * 0.38), rect.center().y() - 2, min(190.0, rect.width() * 0.32), 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 16))
        painter.drawRoundedRect(rail, 2, 2)
        rate = max(0.0, min(1.0, float(meta.get("rate", 0)) / 100))
        progress = QLinearGradient(rail.topLeft(), rail.topRight())
        progress.setColorAt(0.0, QColor(180, 188, 198, 96))
        progress.setColorAt(1.0, QColor(255, 255, 255, 124))
        painter.setBrush(QBrush(progress))
        painter.drawRoundedRect(QRectF(rail.left(), rail.top(), rail.width() * rate, rail.height()), 2, 2)
        painter.restore()

    def _paint_subdomain(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        rect = QRectF(option.rect).adjusted(20, 3, -8, -3)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(_alpha(theme.FG_FAINT, 34), 1.0))
        painter.drawLine(QPointF(rect.left() - 8, rect.center().y()), QPointF(rect.left() + 6, rect.center().y()))
        font = QFont()
        font.setPointSize(9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(index.data() or "概念组"))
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
        rect = QRectF(option.rect).adjusted(24, 3, -8, -3)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if selected or hovered:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 9 if selected else 5))
            wash.setColorAt(0.55, _alpha(tone, 14 if selected else 8))
            wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRoundedRect(rect, theme.RADIUS_SM, theme.RADIUS_SM)
            _paint_corner_frame(painter, rect, alpha=32 if selected else 20, corner=9.0)
        else:
            painter.setPen(QPen(QColor(255, 255, 255, 10), 0.65))
            painter.drawLine(QPointF(rect.left() + 28, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))

        line_x = rect.left() - 11
        painter.setPen(QPen(_alpha(tone, 80 if selected else 34), 1.0))
        painter.drawLine(QPointF(line_x, rect.top() + 2), QPointF(line_x, rect.bottom() - 2))

        node_center = QPointF(rect.left() + 16, rect.center().y())
        node = QLinearGradient(QPointF(node_center.x() - 7, node_center.y() - 7), QPointF(node_center.x() + 7, node_center.y() + 7))
        node.setColorAt(0.0, QColor(255, 255, 255, 54 if selected else 34))
        node.setColorAt(0.55, _alpha(tone, 128 if selected else 92))
        node.setColorAt(1.0, QColor(0, 0, 0, 62))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 44))
        painter.drawEllipse(QPointF(node_center.x() + 1.1, node_center.y() + 1.8), 8.5, 8.5)
        painter.setBrush(QBrush(node))
        painter.drawEllipse(node_center, 6.8, 6.8)

        title_rect = QRectF(rect.left() + 34, rect.top() + 8, rect.width() * 0.46, 16)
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
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 28, rect.width() * 0.46, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(f"{status} · {source}", 32),
        )

        right = QRectF(rect.right() - min(250.0, rect.width() * 0.42), rect.top() + 9, min(230.0, rect.width() * 0.39), rect.height() - 18)
        self._paint_concept_route(painter, right, tone, level, xp, selected)
        painter.restore()

    def _paint_concept_route(self, painter: QPainter, rect: QRectF, tone: str, level: int, xp: str, selected: bool) -> None:
        left = rect.left() + 8
        right = rect.right() - 8
        y = rect.center().y() - 2
        progress = max(0.12, min(1.0, (level + 1) / 4))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(238, 243, 248, 118), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))
        if selected:
            sync = QLinearGradient(QPointF(left, y), QPointF(right, y))
            sync.setColorAt(0.0, QColor(255, 255, 255, 0))
            sync.setColorAt(0.62, QColor(255, 255, 255, 54))
            sync.setColorAt(1.0, QColor(255, 255, 255, 92))
            painter.setPen(QPen(QBrush(sync), 2.6))
            painter.drawLine(QPointF(left + (right - left) * 0.58, y), QPointF(right, y))

        steps = ("概念", "证据", "练习")
        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, label in enumerate(steps):
            x = left + (right - left) * index / 2
            active = index <= min(2, level)
            radius = 4.8 if active else 3.8
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone if active else theme.FG_DIM, 118 if active else 48))
            painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.setPen(QColor(theme.FG_DIM if active else theme.FG_FAINT))
            painter.drawText(QRectF(x - 24, rect.bottom() - 11, 48, 10), Qt.AlignmentFlag.AlignCenter, label)
        if selected:
            result_center = QPointF(right, y)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 118), 0.9))
            painter.drawEllipse(result_center, 7.4, 7.4)
            painter.setPen(QPen(_alpha(theme.FG, 40), 0.8))
            painter.drawEllipse(result_center, 10.4, 10.4)

        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(QRectF(rect.left(), rect.top() - 1, rect.width(), 10), Qt.AlignmentFlag.AlignRight, f"XP {xp}")


class KnowledgeTreeView(QWidget):
    """Grouped concept mastery view."""

    back_to_main = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"KnowledgeTreeView {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)

        self._overview = _KnowledgeOverview()
        hero_controls = QHBoxLayout(self._overview)
        hero_controls.setContentsMargins(0, 14, 18, 0)
        hero_controls.setSpacing(8)
        hero_controls.addStretch(1)
        self._summary = QLabel("")
        self._summary.setObjectName("knowledgeHeroSummary")
        self._summary.setStyleSheet(
            f"QLabel#knowledgeHeroSummary {{ background: transparent; "
            f"color: {theme.FG_DIM}; border: none; border-left: 1px solid rgba(255,255,255,34); "
            f"padding: 7px 0 7px 11px; "
            f"font-size: 12px; font-family: {theme.FONT_MONO}; }}"
        )
        hero_controls.addWidget(self._summary, 0, Qt.AlignmentFlag.AlignTop)

        self._back_btn = _KnowledgeBackCommandButton("回到代码 + 聊天")
        self._back_btn.clicked.connect(self.back_to_main.emit)
        hero_controls.addWidget(self._back_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self._overview)

        self._signal_strip = _ConceptSignalStrip()
        layout.addWidget(self._signal_strip)

        self._repair_stage = _ConceptRepairStage()
        body = QHBoxLayout(self._repair_stage)
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(14)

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
            "QTreeWidget { background: transparent; border: none; outline: none; padding: 8px; }\n"
            f"QTreeWidget::item {{ padding: 0; color: {theme.FG}; border-radius: {theme.RADIUS_MD}px; }}\n"
            "QTreeWidget::item:hover { background: transparent; }\n"
            f"QTreeWidget::item:selected {{ background: transparent; color: {theme.FG}; }}\n"
            "QTreeWidget::branch, QTreeWidget::branch:hover, QTreeWidget::branch:selected { "
            "background: transparent; }\n"
            f"QHeaderView::section {{ background: {theme.BG}; color: {theme.FG_DIM}; "
            f"border: none; border-bottom: 1px solid {theme.BORDER_SOFT}; padding: 8px; }}\n"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }\n"
            "QScrollBar::handle:vertical { background: rgba(255,255,255,58); border-radius: 4px; min-height: 24px; }\n"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; background: transparent; border: none; }\n"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }\n"
            "QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }\n"
            "QScrollBar::handle:horizontal { background: rgba(255,255,255,58); border-radius: 4px; min-width: 24px; }\n"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; background: transparent; border: none; }\n"
            "QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }\n"
            "QTreeView { show-decoration-selected: 0; }"
        )
        self._tree.setRootIsDecorated(False)
        self._tree.setFrameShape(QFrame.Shape.NoFrame)
        self._tree.setIndentation(16)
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
        self._summary.setText(f"{total} 个概念 · {domains} 个领域 · {learning} 修复中 · {mastered} 已固化")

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
                sub_item = QTreeWidgetItem([f"{subdomain}  ·  {len(concepts)}"])
                sub_item.setData(0, _ROW_KIND_ROLE, "subdomain")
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
                    try:
                        icon_name = "check-circle" if level >= 3 else ("hourglass" if level else "square")
                        item.setIcon(0, load_icon(icon_name, 14, color))
                    except Exception:
                        pass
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
            "先读 1 条项目证据",
            f"把陌生概念接到 {source}",
            "看懂它在项目里的用法",
        )
    if level == 1:
        reason = "本项目证据暴露了这个薄弱点" if source == "本项目" else f"来自 {source}的证据暴露了这个薄弱点"
        return (
            "完成 1 次练习验证",
            reason,
            "能独立解释并复现",
        )
    if level == 2:
        return (
            "做一次无提示复述",
            f"已连到 {parent}, 还缺稳定回忆",
            "下次项目里主动迁移",
        )
    return (
        "安排一次轻复盘",
        "已固化, 防止遗忘回潮",
        "保持跨项目迁移能力",
    )


def _repair_action_button_label(level: int) -> str:
    if level <= 0:
        return "读证据"
    if level == 1:
        return "开始练习"
    if level == 2:
        return "无提示复述"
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

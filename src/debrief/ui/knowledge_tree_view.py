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
    QAccessible, QAccessibleEvent, QBrush, QColor, QFont, QLinearGradient,
    QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..engine import mastery_ladder
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_luminous_pixel_text, _draw_pixel_text, _pixel_text_size
from .pixel_title import apply_pixel_title, draw_pixel_title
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

_SUBDOMAIN_LABELS = {
    "async_def": "异步函数",
    "function_def": "函数",
    "class_def": "类与对象",
    "interface_def": "接口",
    "struct_def": "结构体",
    "enum_def": "枚举",
    "context_mgr": "上下文管理",
    "decorator": "装饰器",
    "call": "标准库调用",
    "import": "模块与依赖",
}

_CONCEPT_DISPLAY_NAMES = {
    "entry_point": "程序入口",
    "script_entry": "脚本入口",
    "command_line_arguments": "命令行参数",
    "arithmetic_operator": "算术运算符",
    "comparison_operator": "比较运算符",
    "floor_division": "整除",
    "string_concatenation": "字符串拼接",
    "for_loop": "for 循环",
    "conditional": "条件判断",
    "assignment": "变量赋值",
    "iteration": "逐项遍历",
    "exception": "异常处理",
}


def _concept_display_name(value: object) -> str:
    """Return a learner-facing label without changing the stored concept key."""
    raw = str(value or "").strip()
    if not raw:
        return "未命名概念"
    mapped = _CONCEPT_DISPLAY_NAMES.get(raw.casefold())
    if mapped:
        return mapped
    if "_" in raw and " " not in raw:
        return raw.replace("_", " ")
    return raw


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


def _paint_open_signal_node(
    painter: QPainter,
    center: QPointF,
    *,
    tone: str | QColor = theme.FG,
    active: bool = False,
    size: float | None = None,
) -> None:
    node_size = size if size is not None else (3.4 if active else 2.4)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_alpha(tone, 174 if active else 78))
    painter.drawRect(
        QRectF(
            center.x() - node_size / 2,
            center.y() - node_size / 2,
            node_size,
            node_size,
        )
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
        self.setMinimumHeight(38)
        self.setStyleSheet("QPushButton#conceptRepairActionButton { background: transparent; border: none; }")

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
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        if engaged or pressed:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 0))
            wash.setColorAt(1.0, QColor(174, 231, 255, 9 if pressed else 5))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.5, QColor(255, 255, 255, 30 if engaged else 15 if enabled else 5))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 0.62))
        painter.drawLine(QPointF(rect.left(), rect.top() + 6), QPointF(rect.left(), rect.bottom() - 6))

        glyph_center = QPointF(rect.left() + 17.0, rect.center().y())
        self._paint_arrow(painter, glyph_center, enabled)

        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 31, rect.top() + 8, rect.width() - 39, rect.height() - 12),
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
    """Quiet command node for returning to the workspace that opened the ledger."""

    def __init__(self, text: str = "返回上一页", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(164, 38)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_port(self) -> bool:
        return False

    def uses_unboxed_command_glyph(self) -> bool:
        return True

    def uses_open_command_surface(self) -> bool:
        return True

    def uses_pixel_title_language(self) -> bool:
        return False

    def uses_system_label_language(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        if engaged or pressed:
            wash = QLinearGradient(rect.topLeft(), rect.topRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 0))
            wash.setColorAt(1.0, QColor(174, 231, 255, 8 if pressed else 5))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        divider = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.5, QColor(255, 255, 255, 30 if engaged else 14 if enabled else 5))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 0.62))
        painter.drawLine(QPointF(rect.left(), rect.top() + 7), QPointF(rect.left(), rect.bottom() - 7))

        glyph_center = QPointF(rect.left() + 17.0, rect.center().y())
        self._paint_back_glyph(painter, glyph_center, enabled)

        font = painter.font()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 32, rect.top() + 7, rect.width() - 38, rect.height() - 10),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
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
        self._metrics = {
            "total": 0,
            "course_total": 0,
            "learning": 0,
            "mastered": 0,
            "domains": 0,
        }
        self._focus: dict[str, object] | None = None
        self.setMinimumHeight(144)
        self.setMaximumHeight(154)
        self.setStyleSheet("QFrame#knowledgeOverview { background: transparent; border: none; }")

    def sizeHint(self) -> QSize:
        return QSize(920, 148)

    def uses_pixel_title_language(self) -> bool:
        return True

    def set_metrics(self, metrics: dict[str, int]) -> None:
        self._metrics = {
            "total": int(metrics.get("total", 0)),
            "index_total": int(
                metrics.get("index_total", metrics.get("total", 0))
            ),
            "course_total": int(metrics.get("course_total", 0)),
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
        subdomain = _subdomain_display_name(row.get("subdomain"))
        action, _why, result = _repair_action_copy(row, level)
        self._focus = {
            "concept": _concept_display_name(row.get("concept_name")),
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
        index_total = self._metrics.get("index_total", total)
        course_total = self._metrics.get("course_total", 0)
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
        if course_total:
            summary = (
                f"当前课程 {course_total} 个概念, 项目索引 {index_total} 项, "
                f"合并去重后 {total} 个概念, "
                f"{learning} 个复盘中, {mastered} 个已固化"
            )
        else:
            summary = (
                f"{total} 个概念, {learning} 个复盘中, "
                f"{mastered} 个已固化, {domains} 个领域, 固化率 {rate}%"
            )
        self.setAccessibleDescription(f"{summary}{focus}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        _paint_source_field_surface(painter, rect, active=bool(self._focus), fill_alpha=4, edge_alpha=9)

        total = self._metrics.get("total", 0)
        index_total = self._metrics.get("index_total", total)
        course_total = self._metrics.get("course_total", 0)
        learning = self._metrics.get("learning", 0)
        mastered = self._metrics.get("mastered", 0)
        domains = self._metrics.get("domains", 0)
        rate = int(round((mastered / total) * 100)) if total else 0

        self._paint_hero_copy(
            painter,
            rect,
            total,
            index_total,
            course_total,
            learning,
            mastered,
            domains,
            rate,
        )
        painter.end()

    def _paint_hero_copy(
        self,
        painter: QPainter,
        rect: QRectF,
        total: int,
        index_total: int,
        course_total: int,
        learning: int,
        mastered: int,
        domains: int,
        rate: int,
    ) -> None:
        _draw_luminous_pixel_text(
            painter,
            QPointF(rect.left() + 18, rect.top() + 12),
            "CONCEPT REPLAY",
            scale=3,
            color=QColor(246, 248, 250, 176),
        )

        subtitle_font = QFont()
        subtitle_font.setPointSize(13)
        subtitle_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(subtitle_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            self._hero_subtitle_layout(rect),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "概念复盘图谱 · 项目记忆",
        )

        meta_font = QFont()
        meta_font.setPointSize(13)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        meta_text = "把 AI 开发痕迹里的概念、证据和掌握度接成可回看的项目记忆图谱"
        if self._focus:
            self._paint_outcome_trace(painter, rect)
        else:
            painter.drawText(
                QRectF(rect.left() + 18, rect.top() + 73, rect.width() * 0.48, 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                meta_text,
            )

        rate_font = QFont()
        rate_font.setPointSize(12)
        painter.setFont(rate_font)
        painter.setPen(QColor(theme.FG_DIM))
        summary = (
            f"当前课程 {course_total} 个概念 · 项目索引 {index_total} 项 · "
            f"{learning} 复盘中 · {mastered} 已固化"
            if course_total
            else (
                f"{total} 个概念 · {domains} 个领域 · {learning} 复盘中 · "
                f"{mastered} 已固化 · {rate}% 固化率"
            )
        )
        painter.drawText(
            QRectF(rect.left() + 18, rect.bottom() - 21, rect.width() * 0.48, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            summary,
        )

    def _paint_outcome_trace(self, painter: QPainter, rect: QRectF) -> None:
        if not self._focus:
            return
        level = int(self._focus.get("level", 1))
        tone = _LEVEL_COLOR.get(level, _NODE_MID)
        signal, label_rect, title_rect = self._outcome_trace_layout(rect)
        y = signal.bottom() - 1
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
        label_font.setPointSize(11)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "下一次实践",
        )

        result_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 13)
        result_font.setWeight(QFont.Weight.DemiBold)
        result_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.0)
        painter.setFont(result_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(self._focus.get("result") or ""), 18),
        )

    def _hero_subtitle_layout(self, rect: QRectF) -> QRectF:
        return QRectF(rect.left() + 18, rect.top() + 43, rect.width() * 0.42, 18)

    def _outcome_trace_layout(self, rect: QRectF) -> tuple[QRectF, QRectF, QRectF]:
        signal = QRectF(rect.left() + 18, rect.top() + 69, min(440.0, rect.width() * 0.46), 50)
        label_rect = QRectF(signal.left(), signal.top(), signal.width(), 14)
        title_rect = QRectF(signal.left(), signal.top() + 27, signal.width(), 22)
        return signal, label_rect, title_rect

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
        self.setMinimumHeight(270)
        self.setMaximumHeight(316)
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
        return False

    def uses_open_signal_nodes(self) -> bool:
        return True

    def uses_pixel_title_language(self) -> bool:
        return True

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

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
        self._concept = _concept_display_name(row.get("concept_name"))
        self._status = f"{_LEVEL_LABEL_ZH.get(self._level, '练习中')} · XP {self._xp}"
        domain = (row.get("domain") or "未分类").strip() or "未分类"
        subdomain = _subdomain_display_name(row.get("subdomain"))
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
        if self._timer.isActive():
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
        self._action_button.setAccessibleName(label)
        if self._empty:
            description = "先从左侧选择一个概念"
            tooltip = description
        else:
            description = (
                f"打开 {self._concept} 的课程代码证据；"
                f"当前学习建议：{self._next_action}；{self._why}"
            )
            tooltip = f"打开 {self._concept} 的课程代码证据"
        self._action_button.setAccessibleDescription(description)
        self._action_button.setToolTip(tooltip)
        reactor_rect = QRectF(self.rect()).adjusted(18, 78, -18, -102)
        center = QPointF(reactor_rect.center().x(), reactor_rect.top() + reactor_rect.height() * 0.42)
        width = min(148, max(116, int(self.width() * 0.38)))
        height = 38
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
        paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            0.16,
            tone=tone,
            intensity=0.09 if not self._empty else 0.05,
            upper_bias=0.28,
        )

        self._paint_header(painter, rect, tone)
        self._paint_reactor(painter, rect.adjusted(18, 78, -18, -102), tone)
        self._paint_next_action(painter, rect.adjusted(18, rect.height() - 94, -18, -12), tone)
        painter.end()

    def _paint_header(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 14, rect.top() + 13),
            "CONCEPT FOCUS",
            scale=1,
            color=QColor(178, 186, 196, 132),
        )

        draw_pixel_title(
            painter,
            QRectF(rect.left() + 14, rect.top() + 31, rect.width() - 140, 24),
            _shorten(self._concept, 18),
            17,
        )

        meta = QFont()
        meta.setPointSize(14)
        painter.setFont(meta)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 55, rect.width() - 28, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(f"{self._status} · {self._domain}", 34),
        )

        if not self._empty:
            line_start, line_end, marker, telemetry_text = self._telemetry_layout(rect)
            painter.setPen(QPen(_alpha(tone, 30), 0.44))
            painter.drawLine(line_start, line_end)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone, 158))
            painter.drawRect(marker)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                telemetry_text,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"XP {self._xp}",
            )

    @staticmethod
    def _telemetry_layout(rect: QRectF) -> tuple[QPointF, QPointF, QRectF, QRectF]:
        telemetry_y = rect.top() + 23
        return (
            QPointF(rect.right() - 110, telemetry_y),
            QPointF(rect.right() - 76, telemetry_y),
            QRectF(rect.right() - 83.4, telemetry_y - 1.4, 2.8, 2.8),
            QRectF(rect.right() - 68, rect.top() + 13, 50, 20),
        )

    def _paint_reactor(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        painter.save()
        painter.setClipRect(rect.adjusted(-1, -1, 1, 1))
        center = QPointF(rect.center().x(), rect.top() + rect.height() * 0.42)
        progress = 0.18 if self._empty else max(0.28, min(1.0, (self._level + 1) / 4))

        points = self._reactor_points(rect, center)
        left = points[0].x()
        right = points[2].x()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.68))
        painter.drawLine(points[0], points[2])
        painter.setPen(QPen(QColor(theme.ACCENT), 0.92))
        painter.drawLine(points[0], QPointF(left + (right - left) * progress, center.y()))

        label_font = QFont()
        label_font.setPointSize(13)
        painter.setFont(label_font)
        for index, ((label, _step_tone), point) in enumerate(zip(self._STEPS, points)):
            current = (not self._empty) and index == min(2, self._level)
            done = (not self._empty) and index < min(2, self._level)
            color = QColor(theme.ACCENT if current else theme.FG if done else theme.FG_FAINT)
            color.setAlpha(190 if current else 154 if done else 68)
            size = 5.0 if current else 3.8
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
            painter.setPen(QColor(theme.FG if current or done else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 39, rect.bottom() - 20, 78, 18),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.restore()

    @staticmethod
    def _reactor_points(rect: QRectF, center: QPointF | None = None) -> list[QPointF]:
        route_center = center or QPointF(
            rect.center().x(),
            rect.top() + rect.height() * 0.42,
        )
        return [
            QPointF(rect.left() + 42, route_center.y()),
            route_center,
            QPointF(rect.right() - 42, route_center.y()),
        ]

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
        font_label.setPointSize(13)
        font_label.setBold(True)
        font_value = QFont()
        font_value.setPointSize(14)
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
        self.setMinimumWidth(360)
        self.setMaximumWidth(460)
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
            "concept": _concept_display_name(row.get("concept_name")),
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
        font.setPointSize(9)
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
        apply_pixel_title(self._title, 18, accent_light=True)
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

    def uses_open_signal_nodes(self) -> bool:
        return True

    @staticmethod
    def _subdomain_progress_layout(
        rect: QRectF,
        *,
        label_left: float,
        count_text_width: float,
    ) -> tuple[QRectF, QRectF, QRectF]:
        count_width = max(40.0, count_text_width + 8.0)
        count_rect = QRectF(
            rect.right() - count_width,
            rect.top(),
            count_width,
            rect.height(),
        )
        meter_width = min(72.0, max(42.0, rect.width() * 0.12))
        meter = QRectF(
            count_rect.left() - 12.0 - meter_width,
            rect.center().y() - 1.5,
            meter_width,
            3.0,
        )
        label_rect = QRectF(
            label_left,
            rect.top(),
            max(0.0, meter.left() - 14.0 - label_left),
            rect.height(),
        )
        return label_rect, meter, count_rect

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        kind = index.data(_ROW_KIND_ROLE)
        if kind == "domain":
            return QSize(option.rect.width(), 68)
        if kind == "subdomain":
            return QSize(option.rect.width(), 48)
        if kind == "concept":
            return QSize(option.rect.width(), 82)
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

        _paint_open_signal_node(
            painter,
            QPointF(rect.left() + 5.8, rect.top() + 19.8),
            active=True,
            tone=theme.FG_DIM,
            size=3.2,
        )

        title_font = QFont()
        title_font.setPointSize(15)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 20, rect.top() + 3, rect.width() * 0.56, 19),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(meta.get("domain") or index.data()), 24),
        )

        meta_font = QFont()
        meta_font.setPointSize(14)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 20, rect.top() + 26, rect.width() * 0.56, 16),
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
        _paint_open_signal_node(
            painter,
            QPointF(rect.left() + 3.8, rect.center().y()),
            tone=theme.FG_DIM,
            size=2.4,
        )
        font = QFont()
        font.setPointSize(14)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM))
        source_label = f"SOURCE {count:02d}"
        source_width = painter.fontMetrics().horizontalAdvance(source_label)
        painter.drawText(
            QRectF(rect.left() + 18, rect.top(), source_width + 2, rect.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            source_label,
        )
        painter.setPen(QColor(theme.FG_DIM))
        label_left = rect.left() + 18 + source_width + 14
        count_text = f"{mastered}/{count}"
        label_rect, meter, count_rect = self._subdomain_progress_layout(
            rect,
            label_left=label_left,
            count_text_width=painter.fontMetrics().horizontalAdvance(count_text),
        )
        label_text = painter.fontMetrics().elidedText(
            str(meta.get("subdomain") or index.data() or "概念组"),
            Qt.TextElideMode.ElideRight,
            max(0, int(label_rect.width())),
        )
        painter.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label_text,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 5))
        painter.drawRect(meter)
        painter.setBrush(QColor(236, 241, 247, 30))
        painter.drawRect(QRectF(meter.left(), meter.top(), meter.width() * max(0.0, min(1.0, rate / 100)), meter.height()))
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            count_rect,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            count_text,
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
        _paint_open_signal_node(
            painter,
            node_center,
            active=selected,
            tone=tone,
            size=3.6 if selected else 2.6,
        )

        code = _level_source_code(level)
        code_color = QColor(
            theme.FG if level >= 3 else theme.ACCENT if level == 2 else theme.ACCENT_CYAN if level == 1 else theme.ACCENT_LILAC
        )
        code_color.setAlpha(188 if selected else 112)
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 38, rect.top() + 14),
            code,
            scale=1,
            color=code_color,
        )

        title_rect = QRectF(rect.left() + 66, rect.top() + 10, rect.width() * 0.38, 19)
        draw_pixel_title(
            painter,
            title_rect,
            _shorten(_concept_display_name(row.get("concept_name") or index.data()), 24),
            16,
            accent_light=selected,
        )

        meta_font = QFont()
        meta_font.setFamilies(list(theme.FONT_MONO_FAMILIES))
        meta_font.setPointSize(14)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 66, rect.top() + 36, rect.width() * 0.38, 18),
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
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.68))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(theme.ACCENT), 0.92))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))

        steps = ("概念", "证据", "练习")
        font = QFont()
        font.setPointSize(13)
        painter.setFont(font)
        for index, label in enumerate(steps):
            x = left + (right - left) * index / 2
            done = index < min(2, level)
            current = index == min(2, level)
            color = QColor(theme.FG if done else theme.ACCENT if current else theme.FG_FAINT)
            color.setAlpha(166 if done else 196 if current else 68)
            size = 4.8 if current else 3.6
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(QRectF(x - 24, rect.bottom() - 16, 48, 15), Qt.AlignmentFlag.AlignCenter, label)

        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(QRectF(rect.left(), rect.top() - 1, rect.width(), 14), Qt.AlignmentFlag.AlignRight, f"XP {xp}")


class KnowledgeTreeView(QWidget):
    """Grouped concept mastery view."""

    back_to_main = Signal()
    concept_evidence_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("概念账本页面")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._phase = 0.0
        self._loaded_rows_snapshot: list[dict] | None = None
        self._accessible_overview = "概念账本暂无内容。"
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
        # Metrics are already drawn by _KnowledgeOverview. Keep this label as
        # the state mirror used by callers and accessibility tests, but do not
        # duplicate it visibly over the signal rail.
        self._summary.hide()

        self._back_btn = _KnowledgeBackCommandButton()
        self._back_btn.clicked.connect(self.back_to_main.emit)
        hero_controls.addWidget(self._back_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self._overview)

        self._repair_stage = _ConceptRepairStage()
        body = QHBoxLayout(self._repair_stage)
        body.setContentsMargins(20, 18, 20, 18)
        body.setSpacing(24)

        left_stack = QVBoxLayout()
        left_stack.setContentsMargins(0, 0, 0, 0)
        left_stack.setSpacing(0)

        self._tree = QTreeWidget()
        self._tree.setAccessibleName("概念谱系列表")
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
        self._inspector.practice_requested.connect(self._request_current_concept_evidence)
        body.addWidget(self._inspector)
        layout.addWidget(self._repair_stage, 1)

    def set_return_destination(self, label: str) -> None:
        destination = (label or "").strip() or "上一页"
        text = f"返回{destination}"
        self._back_btn.setText(text)
        self._back_btn.setAccessibleName(text)
        self._back_btn.update()

    def uses_knowledge_field_plane(self) -> bool:
        return False

    def uses_knowledge_black_field(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_knowledge_motion_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_knowledge_workspace(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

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
        content = rect.adjusted(14, 12, -14, -14)
        self._paint_knowledge_black_field(painter, content)
        painter.end()

    def _paint_knowledge_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(theme.WORKSPACE_SURFACE))
        base.setColorAt(0.44, QColor(theme.WORKSPACE_PANEL))
        base.setColorAt(1.0, QColor(theme.WORKSPACE_BG))
        painter.fillRect(content, QBrush(base))
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            content.adjusted(8.0, 6.0, -8.0, -10.0),
            phase + 0.13,
            tone="#D6E8EE",
            intensity=0.11,
            upper_bias=0.19,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.48))
        painter.drawLine(content.topLeft(), content.topRight())

    def _paint_knowledge_motion_accents(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            content.adjusted(44.0, 34.0, -44.0, -38.0),
            phase + 0.05,
            density=2,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.right() - 58.0,
                content.top() + 30.0,
                24.0,
                20.0,
            ),
            phase + 0.32,
            tone="#D6E8EE",
            alpha=2,
        )

    def _paint_knowledge_field_plane(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        line_y = content.top() + content.height() * 0.57
        line_left = content.left() + 48.0
        line_right = content.right() - 48.0
        dna = QPainterPath()
        dna.moveTo(line_left, line_y)
        dna.cubicTo(
            line_left + (line_right - line_left) * 0.28,
            line_y - 18.0,
            line_left + (line_right - line_left) * 0.72,
            line_y + 18.0,
            line_right,
            line_y,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(214, 232, 238, 7), 0.52))
        painter.drawPath(dna)

        pulse_x = line_left + (line_right - line_left) * phase
        pulse = QLinearGradient(
            QPointF(pulse_x - 42.0, line_y),
            QPointF(pulse_x + 18.0, line_y),
        )
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.68, QColor(214, 232, 238, 16))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.64))
        painter.drawLine(QPointF(pulse_x - 42.0, line_y), QPointF(pulse_x + 18.0, line_y))

    def load_data(self, main_window) -> None:
        """Load user knowledge rows from MainWindow/DB into the grouped tree."""
        rows = self._read_rows(main_window)
        project_index_total = len(rows)
        preferred_concepts, curriculum_context = self._curriculum_concept_context(
            main_window
        )
        rows = self._merge_curriculum_concepts(rows, curriculum_context)
        snapshot = [dict(row) for row in rows]
        if snapshot == self._loaded_rows_snapshot:
            if preferred_concepts:
                self._select_preferred_concept(preferred_concepts)
            return
        self._tree.clear()
        metrics = _atlas_metrics(rows)
        metrics["index_total"] = project_index_total
        metrics["course_total"] = len(curriculum_context)
        self._overview.set_metrics(metrics)
        if not rows:
            self._tree.hide()
            self._empty_ledger.show()
            self._summary.setText("0 个概念")
            self._overview.set_focus(None)
            self._repair_stage.set_focus(None)
            self._inspector.set_empty("完成一次代码复盘后，概念、来源项目和练习状态会汇入这里。")
            self._tree.setAccessibleDescription("概念谱系列表暂无内容")
            self._accessible_overview = (
                "概念账本暂无学习概念。完成一次代码复盘后，概念、来源项目和练习状态会汇入这里。"
            )
            self.setAccessibleDescription(self._accessible_overview)
            self._loaded_rows_snapshot = snapshot
            return
        self._empty_ledger.hide()
        self._tree.show()

        grouped: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for row in rows:
            domain = (row.get("domain") or "未分类").strip() or "未分类"
            subdomain = _subdomain_display_name(row.get("subdomain"))
            grouped[domain][subdomain].append(row)

        total = len(rows)
        mastered = sum(1 for r in rows if _level_from_row(r) >= 3)
        learning = sum(1 for r in rows if 0 < _level_from_row(r) < 3)
        domains = len({(r.get("domain") or "未分类").strip() or "未分类" for r in rows})
        course_total = len(curriculum_context)
        if course_total:
            self._summary.setText(
                f"当前课程 {course_total} 个概念 · "
                f"项目索引 {project_index_total} 项 · "
                f"{learning} 复盘中 · {mastered} 已固化"
            )
        else:
            self._summary.setText(
                f"{total} 个概念 · {domains} 个领域 · "
                f"{learning} 复盘中 · {mastered} 已固化"
            )
        self._tree.setAccessibleDescription(
            f"按领域分组的 {total} 个概念，{learning} 个复盘中，{mastered} 个已固化"
        )
        preview_rows = rows[:8]
        preview = "；".join(
            f"{_concept_display_name(row.get('concept_name'))} "
            f"{_LEVEL_LABEL_ZH.get(_level_from_row(row), '待复盘')}"
            for row in preview_rows
        )
        remainder = (
            f"；合并列表另有 {total - len(preview_rows)} 个概念"
            if total > len(preview_rows)
            else ""
        )
        if course_total:
            overview = (
                f"概念账本，当前课程 {course_total} 个概念，"
                f"项目索引 {project_index_total} 项，"
                f"合并去重后 {total} 个概念，{learning} 个复盘中，"
                f"{mastered} 个已固化。"
            )
        else:
            overview = (
                f"概念账本，共 {total} 个概念，{domains} 个领域，"
                f"{learning} 个复盘中，{mastered} 个已固化。"
            )
        self._accessible_overview = (
            f"{overview}概念预览：{preview}{remainder}。"
        )
        self.setAccessibleDescription(self._accessible_overview)

        for domain in sorted(grouped):
            domain_count = sum(len(v) for v in grouped[domain].values())
            domain_mastered = sum(1 for rows_ in grouped[domain].values() for row in rows_ if _level_from_row(row) >= 3)
            domain_rate = int(round(domain_mastered / domain_count * 100)) if domain_count else 0
            domain_item = QTreeWidgetItem([domain])
            domain_accessible = (
                f"领域 {domain}，{domain_count} 个概念，"
                f"{domain_mastered} 个已固化，掌握率 {domain_rate}%"
            )
            domain_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, domain_accessible)
            domain_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, domain_accessible)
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
                concepts = sorted(
                    grouped[domain][subdomain],
                    key=lambda row: _concept_display_name(
                        row.get("concept_name")
                    ).casefold(),
                )
                sub_count = len(concepts)
                sub_mastered = sum(1 for row in concepts if _level_from_row(row) >= 3)
                sub_rate = int(round(sub_mastered / sub_count * 100)) if sub_count else 0
                sub_item = QTreeWidgetItem([f"{subdomain}  ·  {len(concepts)}"])
                subdomain_accessible = (
                    f"概念组 {subdomain}，{sub_count} 个概念，"
                    f"{sub_mastered} 个已固化，掌握率 {sub_rate}%"
                )
                sub_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, subdomain_accessible)
                sub_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, subdomain_accessible)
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
                    concept_name = _concept_display_name(row.get("concept_name"))
                    concept_accessible = f"概念 {concept_name}，{status}，来源 {source}，XP {xp}"
                    item = QTreeWidgetItem([f"{concept_name} · {status} · {source} · XP {xp}"])
                    item.setData(0, Qt.ItemDataRole.AccessibleTextRole, concept_accessible)
                    item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, concept_accessible)
                    item.setData(0, Qt.ItemDataRole.UserRole, dict(row))
                    item.setData(0, _ROW_KIND_ROLE, "concept")
                    item.setForeground(0, QBrush(QColor(color)))
                    sub_item.addChild(item)
        self._tree.expandToDepth(1)
        if not self._select_preferred_concept(preferred_concepts):
            self._select_first_concept()
        self._loaded_rows_snapshot = snapshot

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

    def _select_preferred_concept(self, concept_names: list[str]) -> bool:
        preferred = [
            normalized
            for name in concept_names
            if (normalized := str(name or "").strip().casefold())
        ]
        if not preferred:
            return False
        for preferred_name in dict.fromkeys(preferred):
            for top_index in range(self._tree.topLevelItemCount()):
                domain = self._tree.topLevelItem(top_index)
                for sub_index in range(domain.childCount()):
                    subdomain = domain.child(sub_index)
                    for concept_index in range(subdomain.childCount()):
                        item = subdomain.child(concept_index)
                        row = item.data(0, Qt.ItemDataRole.UserRole)
                        name = (
                            str((row or {}).get("concept_name") or "")
                            .strip()
                            .casefold()
                        )
                        if name == preferred_name:
                            self._tree.setCurrentItem(item)
                            self._tree.scrollToItem(item)
                            return True
        return False

    @staticmethod
    def _curriculum_concept_context(main_window) -> tuple[list[str], dict[str, dict]]:
        curriculum = getattr(main_window, "_curriculum", None)
        skeleton = list(getattr(curriculum, "skeleton", None) or [])
        if not skeleton:
            return [], {}

        active_lesson_id = str(
            getattr(main_window, "_current_lesson_id", None)
            or getattr(getattr(main_window, "_curriculum_view", None), "_active_lesson_id", None)
            or ""
        ).split("#", 1)[0]
        active_spec = next(
            (spec for spec in skeleton if str(getattr(spec, "id", "")) == active_lesson_id),
            None,
        )
        if active_spec is None:
            active_spec = next(
                (
                    spec
                    for spec in skeleton
                    if str(getattr(spec, "status", "pending")) in {"current", "pending"}
                ),
                skeleton[0],
            )

        ordered_specs = [active_spec, *(spec for spec in skeleton if spec is not active_spec)]
        project_id = getattr(main_window, "_project_id", None)
        contexts: dict[str, dict] = {}
        for spec in ordered_specs:
            refs = [
                str(value or "").strip()
                for value in (getattr(spec, "concept_refs", None) or [])
                if str(value or "").strip()
            ]
            code_ref = next(
                (
                    ref
                    for ref in (getattr(spec, "user_code_refs", None) or [])
                    if str(getattr(ref, "file", "") or "").strip()
                ),
                None,
            )
            file_path = str(getattr(code_ref, "file", "") or "").strip()
            lines = list(getattr(code_ref, "lines", None) or [])
            line = int(lines[0]) if lines else 1
            for concept_name in refs:
                key = concept_name.casefold()
                contexts.setdefault(
                    key,
                    {
                        "concept_name": concept_name,
                        "mastery": "pending",
                        "mastery_level": 0,
                        "domain": "当前课程",
                        "subdomain": f"第 {max(1, int(getattr(spec, 'part', 1) or 1))} 部分",
                        "parent_concept": str(getattr(spec, "title", "") or ""),
                        "source_projects": json.dumps(
                            [int(project_id)] if project_id is not None else [],
                            ensure_ascii=False,
                        ),
                        "sessions_count": 0,
                        "xp": 0,
                        "file_path": file_path or None,
                        "line": line if file_path else None,
                        "kind": "course_concept",
                        "evidence_count": 1 if file_path else 0,
                        "current_project_id": project_id,
                        "curriculum_lesson_id": str(getattr(spec, "id", "") or ""),
                    },
                )
        preferred = [
            str(value or "").strip()
            for value in (getattr(active_spec, "concept_refs", None) or [])
            if str(value or "").strip()
        ]
        return preferred, contexts

    @staticmethod
    def _merge_curriculum_concepts(
        rows: list[dict], curriculum_context: dict[str, dict]
    ) -> list[dict]:
        merged = [dict(row) for row in rows]
        by_name = {
            str(row.get("concept_name") or "").strip().casefold(): row
            for row in merged
            if str(row.get("concept_name") or "").strip()
        }
        for key, context in curriculum_context.items():
            existing = by_name.get(key)
            if existing is None:
                row = dict(context)
                merged.append(row)
                by_name[key] = row
                continue
            for field in (
                "domain",
                "subdomain",
                "parent_concept",
                "curriculum_lesson_id",
            ):
                if context.get(field):
                    existing[field] = context[field]
            for field in ("file_path", "line"):
                if not existing.get(field) and context.get(field):
                    existing[field] = context[field]
        return merged

    def _on_selection_changed(self) -> None:
        item = self._tree.currentItem()
        if item is None:
            return
        row = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(row, dict):
            self._overview.set_focus(row)
            self._repair_stage.set_focus(row)
            self._inspector.set_row(row)
            concept_name = _concept_display_name(row.get("concept_name"))
            status = _LEVEL_LABEL_ZH.get(_level_from_row(row), "待复盘")
            self.setAccessibleDescription(
                f"{self._accessible_overview}当前焦点：{concept_name}，{status}，"
                f"来源 {_source_text(row)}。"
            )
            if QAccessible.isActive():
                QAccessible.updateAccessibility(
                    QAccessibleEvent(self, QAccessible.Event.DescriptionChanged)
                )

    def _request_current_concept_evidence(self) -> None:
        item = self._tree.currentItem()
        row = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        if isinstance(row, dict):
            self.concept_evidence_requested.emit(dict(row))
            return
        self.back_to_main.emit()

    def _read_rows(self, main_window) -> list[dict]:
        db = getattr(main_window, "_db", None)
        project_id = getattr(main_window, "_project_id", None)
        if (
            project_id is not None
            and db is not None
            and hasattr(db, "get_project_knowledge_for_tree")
        ):
            try:
                return [dict(row) for row in db.get_project_knowledge_for_tree(project_id)]
            except Exception:
                pass
        if (
            project_id is None
            and db is not None
            and hasattr(db, "get_user_knowledge_for_tree")
        ):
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
                "source_projects": json.dumps(
                    [int(project_id)] if project_id is not None else []
                ),
                "xp": 0,
            })
        return rows


def _level_from_row(row: dict) -> int:
    level = row.get("mastery_level")
    if level is None:
        return mastery_ladder.STATUS_TO_LEVEL.get(str(row.get("mastery") or "pending"), 0)
    return mastery_ladder.clamp_level(level)


def _subdomain_display_name(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "基础"
    return _SUBDOMAIN_LABELS.get(raw, raw.replace("_", " "))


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
    parent = str(row.get("parent_concept") or "上游概念")
    if level <= 0:
        return (
            "看 1 处真实代码",
            "先确认它在项目里负责什么",
            "能说清它在当前项目里的作用",
        )
    if level == 1:
        return (
            "做 1 次短练习",
            "已经见过它，但还需要无提示判断",
            "能独立解释并复现",
        )
    if level == 2:
        return (
            "无提示复盘一遍",
            f"已经连到上游概念「{parent}」，现在练稳定回忆",
            "能在新代码中主动使用",
        )
    return (
        "安排一次轻复习",
        "已经掌握，这次只防止遗忘",
        "保持跨项目迁移能力",
    )


def _repair_action_button_label(level: int) -> str:
    return "查看概念证据"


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

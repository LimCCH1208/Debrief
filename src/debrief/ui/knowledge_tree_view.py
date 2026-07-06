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
from .icon_loader import load_icon


_LEVEL_COLOR = {
    0: theme.STATUS_PENDING,
    1: theme.STATUS_LEARNING,
    2: theme.ACCENT,
    3: theme.STATUS_MASTERED,
}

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


def _shorten(text: object, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


class _KnowledgeOverview(QFrame):
    """Product-style ledger dock for concept mastery metrics."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeOverview")
        self.setAccessibleName("知识修复总览")
        self._metrics = {"total": 0, "learning": 0, "mastered": 0, "domains": 0}
        self._focus: dict[str, object] | None = None
        self.setMinimumHeight(68)
        self.setMaximumHeight(78)
        self.setStyleSheet("QFrame#knowledgeOverview { background: transparent; border: none; }")

    def sizeHint(self) -> QSize:
        return QSize(920, 72)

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
        self._focus = {
            "concept": str(row.get("concept_name") or "未命名概念"),
            "domain": f"{domain} / {subdomain}",
            "source": _source_text(row),
            "status": _LEVEL_LABEL_ZH.get(level, "练习中"),
            "level": level,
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
                f"{self._focus['status']}, {self._focus['source']}"
            )
        self.setAccessibleDescription(
            f"{total} 个概念, {learning} 个修复中, "
            f"{mastered} 个已固化, {domains} 个领域, 修复率 {rate}%{focus}"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.36, _alpha(theme.DEBT_PRIMARY, 16))
        material.setColorAt(0.72, QColor(20, 23, 27, 224))
        material.setColorAt(1.0, QColor(0, 0, 0, 22))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.9))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        total = self._metrics.get("total", 0)
        learning = self._metrics.get("learning", 0)
        mastered = self._metrics.get("mastered", 0)
        domains = self._metrics.get("domains", 0)
        rate = int(round((mastered / total) * 100)) if total else 0

        title_font = QFont()
        title_font.setPointSize(8)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(
            QRectF(rect.left() + 15, rect.top() + 10, rect.width() * 0.28, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "KNOWLEDGE LEDGER",
        )

        value_font = QFont()
        value_font.setPointSize(14)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 15, rect.top() + 26, rect.width() * 0.30, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{total} 个概念 · {rate}%",
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        meta_text = f"{domains} 个领域 · {learning} 修复中 · {mastered} 已固化"
        if self._focus:
            painter.setPen(QColor(theme.FG_DIM))
            meta_text = (
                f"FOCUS · {_shorten(self._focus['concept'], 11)} · "
                f"{self._focus['status']} · {self._focus['source']}"
            )
        painter.drawText(
            QRectF(rect.left() + 15, rect.top() + 49, rect.width() * 0.35, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            meta_text,
        )

        rail = QRectF(rect.left() + rect.width() * 0.39, rect.top() + 15, rect.width() * 0.57, rect.height() - 26)
        left = rail.left() + 8
        right = rail.right() - 8
        span = max(1.0, right - left)
        y = rail.center().y() - 2
        track = QLinearGradient(QPointF(left, y), QPointF(right, y))
        track.setColorAt(0.0, _alpha(theme.DEBT_PRIMARY, 38))
        track.setColorAt(0.48, _alpha(theme.ACCENT, 72))
        track.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 44))
        painter.setPen(QPen(QBrush(track), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        steps = (
            ("概念", str(total), theme.DEBT_PRIMARY),
            ("修复", str(learning), theme.STATUS_LEARNING),
            ("固化", str(mastered), theme.STATUS_MASTERED),
            ("领域", str(domains), theme.ACCENT),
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
            painter.setPen(QPen(_alpha(theme.ACCENT, 70), 1.0))
            painter.drawLine(QPointF(focus_x, rail.bottom() - 2), QPointF(focus_x, rect.bottom() - 11))
        painter.end()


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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.44, _alpha(theme.DEBT_PRIMARY, 19))
        material.setColorAt(0.78, _alpha(theme.STATUS_MASTERED, 11))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 23), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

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
        title_font = QFont()
        title_font.setPointSize(9)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QPen(QColor(theme.ACCENT)))
        painter.drawText(QRectF(rect.left(), rect.top(), rect.width(), 14), Qt.AlignmentFlag.AlignLeft, "概念修复信号")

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
        painter.setBrush(_alpha(theme.STATUS_MASTERED, 118))
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * min(1.0, repair_ratio), bar.height()), 2, 2)

    def _paint_signal(self, painter: QPainter, rect: QRectF) -> None:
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
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 86), 1.35))
        painter.drawPath(upper)
        painter.setPen(QPen(_alpha(theme.DEBT_SECONDARY, 66), 1.2))
        painter.drawPath(lower)
        for index, (point_a, point_b, taper) in enumerate(rungs[4:-4:6], start=4):
            shimmer = 0.5 + 0.5 * math.sin(phase + index * 0.45)
            painter.setPen(QPen(_alpha(theme.STATUS_LEARNING, int(16 + taper * 22 + shimmer * 12)), 1.0))
            painter.drawLine(point_a, point_b)

        total = max(1, int(self._profile["total"]))
        progress = (int(self._profile["mastered"]) + int(self._profile["learning"]) * 0.45) / total
        painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 72), 2.0))
        painter.drawLine(QPointF(left, rect.bottom() - 8), QPointF(left + width * min(1.0, progress), rect.bottom() - 8))

        nodes = list(self._profile["domain_nodes"])
        if not nodes:
            self._paint_empty_signal(painter, rect)
            painter.setClipping(False)
            return

        for index, node in enumerate(nodes):
            t = (index + 1) / (len(nodes) + 1)
            wave = math.sin(t * math.pi * cycles + phase)
            point = QPointF(left + width * t, mid_y + wave * amplitude * 0.72)
            mastery_ratio = node["mastered"] / max(1, node["count"])
            tone = theme.STATUS_MASTERED if mastery_ratio >= 0.66 else (theme.DEBT_PRIMARY if mastery_ratio >= 0.28 else theme.STATUS_LEARNING)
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
        painter.setPen(QPen(_alpha(theme.ACCENT, 82), 1.7))
        painter.drawLine(QPointF(max(left, pulse_x - width * 0.08), pulse_y), QPointF(pulse_x, pulse_y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 86))
        painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.6, 2.6)
        painter.setClipping(False)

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

    _STEPS = (
        ("项目证据", theme.DEBT_PRIMARY),
        ("练习验证", theme.STATUS_LEARNING),
        ("记忆固化", theme.STATUS_MASTERED),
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
        self.setAccessibleDescription(
            "概念焦点镜待绑定: 选择概念后显示项目证据、练习验证和记忆固化路径"
        )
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
        self.setAccessibleDescription(
            f"{self._concept}: {self._status}; {self._domain}; "
            f"{self._source}; 上游 {self._parent}; {self._review}"
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        tone = _LEVEL_COLOR.get(self._level, theme.ACCENT)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.42, _alpha(tone, 18 if not self._empty else 10))
        material.setColorAt(0.78, QColor(16, 18, 21, 214))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        self._paint_header(painter, rect, tone)
        self._paint_lens_path(painter, rect.adjusted(13, 82, -13, -70), tone)
        self._paint_story(painter, rect.adjusted(13, rect.height() - 62, -13, -10), tone)
        painter.end()

    def _paint_header(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        eyebrow = QFont()
        eyebrow.setPointSize(8)
        eyebrow.setBold(True)
        painter.setFont(eyebrow)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(
            QRectF(rect.left() + 14, rect.top() + 12, rect.width() - 28, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "CONCEPT FOCUS LENS",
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

    def _paint_lens_path(self, painter: QPainter, rect: QRectF, tone: str) -> None:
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

        left = rect.left() + 22
        right = rect.right() - 22
        y = rect.center().y() - 5
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]
        progress = 0.18 if self._empty else max(0.28, min(1.0, (self._level + 1) / 4))
        painter.setPen(QPen(QColor(0, 0, 0, 50), 3.2))
        painter.drawLine(QPointF(left, y + 1.8), QPointF(right, y + 1.8))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(_alpha(tone, 106 if not self._empty else 58), 2.0))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))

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
                QRectF(point.x() - 36, rect.bottom() - 18, 72, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.restore()

    def _paint_story(self, painter: QPainter, rect: QRectF, tone: str) -> None:
        rows = (
            ("证据", self._source),
            ("上游", self._parent),
            ("写回", self._review),
        )
        row_h = rect.height() / 3
        font_label = QFont()
        font_label.setPointSize(7)
        font_label.setBold(True)
        font_value = QFont()
        font_value.setPointSize(8)
        for index, (label, value) in enumerate(rows):
            y = rect.top() + index * row_h
            if index:
                painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            painter.setFont(font_label)
            painter.setPen(QColor(theme.FG_FAINT))
            painter.drawText(
                QRectF(rect.left(), y + 4, 44, row_h - 8),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            painter.setFont(font_value)
            painter.setPen(QColor(theme.FG_DIM if index < 2 else tone))
            painter.drawText(
                QRectF(rect.left() + 48, y + 4, rect.width() - 48, row_h - 8),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _shorten(value, 24),
            )


class _KnowledgeInspector(QFrame):
    """Right-side focus lens for the selected concept."""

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
        layout.addWidget(self._lens)
        layout.addStretch(1)
        self.set_empty("选择左侧概念后，这里会显示领域、来源项目和下一次复习。")

    def set_empty(self, message: str) -> None:
        self._lens.set_empty(message)
        self.setAccessibleDescription(f"概念证据待绑定: {message}")

    def set_row(self, row: dict) -> None:
        self._lens.set_row(row)
        self.setAccessibleDescription(self._lens.accessibleDescription())


class _LedgerEmptySignal(QWidget):
    """Static evidence path for the empty knowledge ledger."""

    _STEPS = (
        ("复盘", theme.DEBT_PRIMARY),
        ("概念", theme.ACCENT),
        ("记忆", theme.STATUS_MASTERED),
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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.48, _alpha(theme.DEBT_PRIMARY, 14))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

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
        self.setStyleSheet(
            f"QFrame#LedgerEmptyRow {{ background: {theme.BG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_MD}px; }}"
            "QLabel { background: transparent; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 8, 11, 8)
        layout.setSpacing(8)
        left = QLabel(label)
        left.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        right = QLabel(value)
        right.setWordWrap(True)
        right.setStyleSheet(f"color: {tone}; font-size: 11px; font-weight: 650;")
        layout.addWidget(left)
        layout.addStretch(1)
        layout.addWidget(right, 2)


class _KnowledgeLedgerEmptyState(QFrame):
    """Designed empty state for the grouped concept ledger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("KnowledgeLedgerEmptyState")
        self.setAccessibleName("知识账本空状态")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            f"QFrame#KnowledgeLedgerEmptyState {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        eyebrow = QLabel("知识账本")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700;")
        layout.addWidget(eyebrow)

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
            ("来源", "等待代码复盘", theme.DEBT_PRIMARY),
            ("结构", "领域 · 证据 · 掌握度", theme.ACCENT),
            ("下一步", "回到代码 + 聊天生成第一组概念", theme.STATUS_MASTERED),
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
        rect = QRectF(option.rect).adjusted(4, 5, -4, -4)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.44, _alpha(theme.DEBT_PRIMARY, 14))
        material.setColorAt(1.0, QColor(0, 0, 0, 16))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.9))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_MD, theme.RADIUS_MD)

        title_font = QFont()
        title_font.setPointSize(10)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 7, rect.width() * 0.54, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _shorten(str(meta.get("domain") or index.data()), 24),
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 25, rect.width() * 0.54, 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{meta.get('count', 0)} 个概念 · {meta.get('mastered', 0)} 已固化 · {meta.get('rate', 0)}%",
        )

        rail = QRectF(rect.right() - min(210.0, rect.width() * 0.36), rect.center().y() - 4, min(180.0, rect.width() * 0.31), 8)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 18))
        painter.drawRoundedRect(rail, 4, 4)
        rate = max(0.0, min(1.0, float(meta.get("rate", 0)) / 100))
        progress = QLinearGradient(rail.topLeft(), rail.topRight())
        progress.setColorAt(0.0, _alpha(theme.DEBT_PRIMARY, 118))
        progress.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 118))
        painter.setBrush(QBrush(progress))
        painter.drawRoundedRect(QRectF(rail.left(), rail.top(), rail.width() * rate, rail.height()), 4, 4)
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
        tone = _LEVEL_COLOR.get(level, theme.ACCENT)
        status = _LEVEL_LABEL_ZH.get(level, mastery_ladder.LEVEL_LABEL.get(level, "Encountered"))
        source = _source_text(row)
        xp = str(row.get("xp") or 0)
        rect = QRectF(option.rect).adjusted(24, 3, -8, -3)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, 10 if selected else 5))
        fill.setColorAt(0.54, _alpha(tone, 25 if selected else (15 if hovered else 9)))
        fill.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(_alpha(tone, 98 if selected else (42 if hovered else 22)), 1.0))
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(rect, theme.RADIUS_MD, theme.RADIUS_MD)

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
        self._paint_concept_route(painter, right, tone, level, xp)
        painter.restore()

    def _paint_concept_route(self, painter: QPainter, rect: QRectF, tone: str, level: int, xp: str) -> None:
        left = rect.left() + 8
        right = rect.right() - 8
        y = rect.center().y() - 2
        progress = max(0.12, min(1.0, (level + 1) / 4))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(_alpha(tone, 100), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))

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

        top = QHBoxLayout()
        title_block = QVBoxLayout()
        title_block.setSpacing(4)
        title = QLabel("概念修复地图")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 700; "
            f"border-left: 3px solid {theme.ACCENT}; padding-left: 12px;"
        )
        subtitle = QLabel("把 AI 项目里欠下的概念按领域、证据和掌握度整理成一张安静的知识账本")
        subtitle.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px; padding-left: 15px;")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        top.addLayout(title_block, 1)

        self._summary = QLabel("")
        self._summary.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
        top.addWidget(self._summary)

        back = QPushButton("回到代码 + 聊天")
        try:
            back.setIcon(load_icon("message-circle", 14, theme.FG))
        except Exception:
            pass
        back.setStyleSheet(theme.SECONDARY_BTN_QSS)
        back.clicked.connect(self.back_to_main.emit)
        top.addWidget(back)
        layout.addLayout(top)

        self._overview = _KnowledgeOverview()
        layout.addWidget(self._overview)

        self._signal_strip = _ConceptSignalStrip()
        layout.addWidget(self._signal_strip)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)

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
            f"QTreeWidget {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; outline: none; padding: 8px; }}\n"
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
        body.addWidget(self._inspector)
        layout.addLayout(body, 1)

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

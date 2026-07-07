"""概念追踪面板。状态标记 + 列表。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QStyle,
    QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from . import theme
from .icon_loader import load_icon


_STATUS_LABEL = {"pending": "待学", "learning": "学习中", "mastered": "已掌握"}
# Workflow B+: 状态前缀色 — 让 [ ]/[~]/[v] 在视觉上有强烈区分
_STATUS_COLOR = {
    "pending":  theme.FG_DIM,           # 灰
    "learning": theme.STATUS_LEARNING,  # 暖橙
    "mastered": theme.STATUS_MASTERED,  # 软绿
}
# 概念名前的 SVG icon 名 (替代 ASCII prefix 的视觉锚点)
_STATUS_SVG = {
    "pending":  "square",         # 空方块
    "learning": "hourglass",      # 进行中
    "mastered": "check-square",   # 完成
}

_ROLE_NAME = Qt.ItemDataRole.UserRole + 1
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 2

_CONCEPT_BLACK = "#000000"
_CONCEPT_EDGE_SOFT = "rgba(255,255,255,10)"


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 78))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_alpha(theme.FG, min(126, color.alpha() + 24)), 0.52))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_source_port(
    painter: QPainter,
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 18 if active else 8))
    body.setColorAt(0.48, _alpha(qtone, 36 if active else 18))
    body.setColorAt(1.0, QColor(0, 0, 0, 132))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 72))
    painter.drawRect(rect.translated(1.0, 1.5).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_alpha(qtone, 134 if active else 74), 0.86))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.8)
    painter.setPen(QPen(_alpha(theme.FG if active else qtone, 160 if active else 74), 0.72))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.20), _alpha(theme.FG, 174))


def _short_location(path: str, line: object) -> str:
    if not path:
        return ""
    name = str(path).replace("\\", "/").rstrip("/").split("/")[-1]
    return f"{name}:{line}" if line else name


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 18,
    corner: float = 12.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, max(5, alpha)))
    rim.setColorAt(0.45, QColor(255, 255, 255, max(2, alpha // 3)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(4, alpha - 4)))
    painter.setPen(QPen(QBrush(rim), 0.66))
    painter.drawRect(rect)
    mark = min(corner, rect.width() * 0.15, rect.height() * 0.34)
    painter.setPen(QPen(QColor(255, 255, 255, max(6, alpha + 7)), 0.54))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + mark, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + mark))
    painter.drawLine(QPointF(rect.right() - mark, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + mark))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - mark), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + mark, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - mark, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - mark))


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 22) -> None:
    signal = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1.1), QPointF(rect.right() - 18, rect.top() + 1.1))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.38, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.1), QPointF(rect.right() - 18, rect.top() + 1.1))


def _paint_panel_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 4,
    frame_alpha: int = 15,
    signal_alpha: int = 18,
    corner: float = 12.0,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(1, 2, 4, min(244, 188 + fill_alpha * 8)))
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.30, QColor(255, 255, 255, min(11, fill_alpha + 4)))
    wash.setColorAt(0.72, QColor(255, 255, 255, max(1, fill_alpha // 2)))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    field_sweep = QLinearGradient(rect.topLeft(), rect.topRight())
    field_sweep.setColorAt(0.0, _alpha(theme.STATUS_MASTERED, 0))
    field_sweep.setColorAt(0.58, _alpha(theme.STATUS_MASTERED, max(2, signal_alpha // 4)))
    field_sweep.setColorAt(0.82, _alpha(theme.DEBT_PRIMARY, max(1, signal_alpha // 10)))
    field_sweep.setColorAt(1.0, _alpha(theme.DEBT_PRIMARY, 0))
    painter.setBrush(QBrush(field_sweep))
    painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

    _paint_corner_frame(painter, rect, alpha=frame_alpha, corner=corner)
    _paint_top_signal(painter, rect, alpha=signal_alpha)
    lower = QLinearGradient(QPointF(rect.left() + 18, rect.bottom() - 1.1), QPointF(rect.right() - 18, rect.bottom() - 1.1))
    lower.setColorAt(0.0, QColor(255, 255, 255, 0))
    lower.setColorAt(0.45, QColor(255, 255, 255, max(2, signal_alpha // 3)))
    lower.setColorAt(0.78, _alpha(theme.DEBT_PRIMARY, max(1, signal_alpha // 5)))
    lower.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lower), 0.52))
    painter.drawLine(QPointF(rect.left() + 18, rect.bottom() - 1.1), QPointF(rect.right() - 18, rect.bottom() - 1.1))
    if rect.height() > 34:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.STATUS_MASTERED, max(6, min(32, signal_alpha))))
        painter.drawRect(QRectF(rect.left() + 1.0, rect.top() + 12.0, 1.0, rect.height() - 24.0))


class _ConceptMasteryRail(QWidget):
    """Spatial count rail for pending, learning, and mastered concepts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending = 0
        self._learning = 0
        self._mastered = 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(42)
        self.setMaximumHeight(46)
        self.setAccessibleName("概念掌握修复源线")
        self.setToolTip("待学、学习中、已掌握概念的固化路径")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def sizeHint(self) -> QSize:
        return QSize(360, 44)

    def set_counts(self, pending: int, learning: int, mastered: int) -> None:
        self._pending = max(0, pending)
        self._learning = max(0, learning)
        self._mastered = max(0, mastered)
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)
        _paint_panel_field(painter, rect, fill_alpha=3, frame_alpha=14, signal_alpha=18, corner=11.0)

        left = rect.left() + rect.width() * 0.16
        right = rect.right() - rect.width() * 0.16
        y = rect.center().y() + 1
        nodes = [
            ("待学", self._pending, theme.FG_DIM),
            ("学习中", self._learning, theme.STATUS_LEARNING),
            ("已掌握", self._mastered, theme.STATUS_MASTERED),
        ]
        total = max(1, self._pending + self._learning + self._mastered)
        active_index = 2 if self._mastered >= max(self._pending, self._learning) and self._mastered else (1 if self._learning else 0)
        points = [QPointF(left + (right - left) * i / 2, y) for i in range(3)]
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3))
        painter.drawLine(QPointF(left, y + 1.8), QPointF(right, y + 1.8))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        progress = min(1.0, (self._mastered + self._learning * 0.45) / total)
        painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 74), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))

        pulse_x = left + (right - left) * self._phase
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 56), 1.4))
        painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.07), y), QPointF(pulse_x, y))

        for index, (label, count, tone) in enumerate(nodes):
            point = points[index]
            active = index == active_index
            _paint_source_port(painter, point, 13.5 if active else 11.5, tone, active=active)

            font = QFont()
            font.setPointSize(7)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(point.x() - 38, point.y() + 8, 76, 12),
                Qt.AlignmentFlag.AlignCenter,
                f"{label} {count}",
            )
        painter.end()


class _ConceptMetric(QFrame):
    def __init__(self, label: str, value: str = "0", tone: str | QColor = theme.FG_DIM, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptMetric")
        self._tone = QColor(tone)
        self.setMinimumHeight(42)
        self.setMaximumHeight(46)
        self.setStyleSheet(
            "QFrame#ConceptMetric { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(1)
        self._value = QLabel(value)
        self._value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._value.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 700;")
        self._label = QLabel(label)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px;")
        layout.addWidget(self._value)
        layout.addWidget(self._label)

    def uses_source_ports(self) -> bool:
        return True

    def set_value(self, value: str) -> None:
        self._value.setText(value)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.0)
        _paint_panel_field(painter, rect, fill_alpha=3, frame_alpha=13, signal_alpha=16, corner=10.0)

        tone = QColor(self._tone)
        painter.setPen(Qt.PenStyle.NoPen)
        rail = QLinearGradient(QPointF(rect.left() + 13, rect.bottom() - 3), QPointF(rect.right() - 13, rect.bottom() - 3))
        rail.setColorAt(0.0, _alpha(tone, 0))
        rail.setColorAt(0.46, _alpha(tone, 42))
        rail.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(QPen(QBrush(rail), 0.9))
        painter.drawLine(QPointF(rect.left() + 13, rect.bottom() - 3), QPointF(rect.right() - 13, rect.bottom() - 3))
        _paint_signal_pixel(painter, QPointF(rect.left() + 13, rect.top() + 12), 3.8, _alpha(tone, 86))
        painter.end()


class _ConceptSeedTrace(QWidget):
    """Small concept-intake signal for the empty mastery ledger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(58)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(64)
        self.setMaximumHeight(74)
        self.setAccessibleName("概念证据接入源场")
        self.setToolTip("代码证据、AI 解释和复习索引的接入状态")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def sizeHint(self) -> QSize:
        return QSize(280, 70)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            if self._timer.isActive():
                self._timer.stop()
            return
        self._phase = (self._phase + 0.014) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        _paint_panel_field(painter, rect, fill_alpha=3, frame_alpha=12, signal_alpha=16, corner=10.0)

        labels = ["代码", "解释", "索引"]
        tones = [theme.DEBT_MUTED, theme.DEBT_PRIMARY, theme.STATUS_MASTERED]
        left = rect.left() + rect.width() * 0.16
        right = rect.right() - rect.width() * 0.16
        center_y = rect.center().y() - 4
        points = [QPointF(left + (right - left) * index / 2, center_y) for index in range(3)]

        upper = QPainterPath()
        lower = QPainterPath()
        samples = 26
        rung_points: list[tuple[QPointF, QPointF, float]] = []
        for index in range(samples + 1):
            t = index / samples
            x = left + (right - left) * t
            taper = math.sin(math.pi * t)
            wave = math.sin((t * 2.5 + self._phase) * math.pi * 2)
            amp = rect.height() * 0.15 * (0.45 + taper * 0.55)
            point_a = QPointF(x, center_y + wave * amp)
            point_b = QPointF(x, center_y - wave * amp)
            rung_points.append((point_a, point_b, taper))
            if index == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3))
        painter.drawLine(QPointF(left, center_y + 2), QPointF(right, center_y + 2))
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 76), 1.15))
        painter.drawPath(upper)
        painter.setPen(QPen(_alpha(theme.DEBT_SECONDARY, 58), 1.15))
        painter.drawPath(lower)
        for point_a, point_b, taper in rung_points[3:-3:5]:
            painter.setPen(QPen(_alpha(theme.DEBT_RISK, int(18 + taper * 34)), 0.9))
            painter.drawLine(point_a, point_b)

        pulse_t = self._phase
        pulse_x = left + (right - left) * pulse_t
        pulse_y = center_y + math.sin((pulse_t * 2.5 + self._phase) * math.pi * 2) * rect.height() * 0.11
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 66), 1.4))
        painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.10), pulse_y), QPointF(pulse_x, pulse_y))
        _paint_signal_pixel(painter, QPointF(pulse_x, pulse_y), 4.2, _alpha(theme.FG, 76))

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, point in enumerate(points):
            active = index == 1
            tone = tones[index]
            _paint_source_port(painter, point, 13.2 if active else 11.4, tone, active=active)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 24, rect.bottom() - 16, 48, 12),
                Qt.AlignmentFlag.AlignCenter,
                labels[index],
            )

        painter.end()


class _ConceptEmptyState(QFrame):
    """Designed empty state before the first concept has been extracted."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptEmptyState")
        self.setMinimumHeight(178)
        self.setMaximumHeight(218)
        self.setAccessibleName("概念索引空状态")
        self.setStyleSheet(
            "QFrame#ConceptEmptyState { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 13, 14, 13)
        root.setSpacing(8)

        eyebrow = QLabel("概念索引")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700;")
        root.addWidget(eyebrow)

        self._title = QLabel("等待第一条概念证据")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 750;")
        root.addWidget(self._title)

        self._body = QLabel("选中一行代码并让 AI 解释，术语会进入待学、学习中、已掌握账本。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        root.addWidget(self._body)

        self._trace = _ConceptSeedTrace()
        root.addWidget(self._trace)

        self._detail = QLabel("代码证据 → AI 解释 → 可复习索引")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            f"border-top: 1px solid {_CONCEPT_EDGE_SOFT}; padding-top: 8px;"
        )
        root.addWidget(self._detail)

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_panel_field(painter, rect, fill_alpha=4, frame_alpha=15, signal_alpha=20, corner=13.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 52))
        painter.drawRect(QRectF(rect.left() + 1.2, rect.top() + 15, 1.1, rect.height() - 30))
        painter.end()


class _ConceptListItemDelegate(QStyledItemDelegate):
    """Draw a quiet source-row state for the concept ledger list."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.showDecorationSelected = False
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        opt.state &= ~QStyle.StateFlag.State_Selected
        opt.state &= ~QStyle.StateFlag.State_HasFocus

        if selected or hovered:
            painter.save()
            rect = QRectF(option.rect).adjusted(2.0, 2.0, -2.0, -2.0)
            tone = _alpha(theme.ACCENT if selected else theme.FG, 22 if selected else 8)
            border = _alpha(theme.ACCENT if selected else theme.FG_DIM, 86 if selected else 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            painter.drawRect(rect)
            if selected:
                painter.setPen(QPen(border, 1))
                painter.drawLine(
                    QPointF(rect.left() + 7, rect.bottom() - 0.8),
                    QPointF(rect.right() - 7, rect.bottom() - 0.8),
                )
                painter.setPen(QPen(_alpha(theme.ACCENT, 132), 2.0))
                painter.drawLine(QPointF(rect.left() + 2, rect.top() + 5), QPointF(rect.left() + 2, rect.bottom() - 5))
            painter.restore()

        super().paint(painter, opt, index)


class _ConceptLedgerShell(QFrame):
    """Black-field shell for the concept list so the ledger is not a gray slab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptLedgerShell")
        self.setAccessibleName("概念黑场索引")
        self.setStyleSheet(
            "QFrame#ConceptLedgerShell { background: transparent; border: none; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 7)
        layout.setSpacing(0)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802 - Qt helper
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            layout.addWidget(widget)

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_panel_field(painter, rect, fill_alpha=1, frame_alpha=11, signal_alpha=10, corner=10.0)

        field = rect.adjusted(16, 14, -16, -14)
        painter.setPen(QPen(QColor(255, 255, 255, 5), 0.54))
        for index in range(1, 4):
            x = field.left() + field.width() * index / 4
            painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.58))
        painter.drawLine(QPointF(field.left(), field.top() + 36), QPointF(field.right(), field.top() + 36))
        painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 20), 0.72))
        painter.drawLine(QPointF(field.left() + 8, field.bottom() - 1.2), QPointF(field.right() - 8, field.bottom() - 1.2))
        painter.end()


class ConceptPanel(QWidget):
    concept_clicked = Signal(int, str)         # 单击: 跳代码出处
    concept_ask_ai = Signal(int, str)          # 双击: 让右边 AI 解释这个概念

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("概念掌握账本")
        self._phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(88)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title = QLabel("你学到的概念")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 700; "
            "background: transparent;"
        )
        title.setToolTip(
            "和 AI 复盘代码时，提到的关键术语会出现在这里。\n"
            "待学：你大概率还没真正理解\n"
            "学习中：刚被 AI 解释过\n"
            "已掌握：自己点过"
        )
        subtitle = QLabel("把 AI 提到的术语沉淀成可复习索引")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
        self._count_label.setToolTip("待学 / 学习中 / 已掌握")
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._count_label.setMinimumWidth(34)
        header.addWidget(self._count_label)
        layout.addLayout(header)

        hint = QLabel("点概念跳到代码出处，双击让 AI 解释它为什么出现在这里")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        metrics = QHBoxLayout()
        metrics.setContentsMargins(0, 0, 0, 0)
        metrics.setSpacing(6)
        self._pending_metric = _ConceptMetric("待学", tone=theme.FG_DIM)
        self._learning_metric = _ConceptMetric("学习中", tone=theme.STATUS_LEARNING)
        self._mastered_metric = _ConceptMetric("已掌握", tone=theme.STATUS_MASTERED)
        for metric in (self._pending_metric, self._learning_metric, self._mastered_metric):
            metrics.addWidget(metric, 1)
        layout.addLayout(metrics)

        self._mastery_rail = _ConceptMasteryRail()
        layout.addWidget(self._mastery_rail)

        self._empty_state = _ConceptEmptyState()
        layout.addWidget(self._empty_state)

        self._list_shell = _ConceptLedgerShell()
        self._list = QListWidget()
        self._list.setAccessibleName("概念列表")
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setStyleSheet(
            "QListWidget { background: transparent; border: none; "
            "padding: 7px; outline: 0; }"
            f"QListWidget::item {{ color: {theme.FG}; padding: 8px 8px; }}"
            "QListWidget::item:hover { background: transparent; }"
            "QListWidget::item:selected { background: transparent; }"
            "QListView { show-decoration-selected: 0; }"
        )
        self._list.setItemDelegate(_ConceptListItemDelegate(self._list))
        self._list.itemClicked.connect(self._on_clicked)
        self._list.itemDoubleClicked.connect(self._on_double_clicked)
        self._list_shell.addWidget(self._list)
        layout.addWidget(self._list_shell, 1)

        self._items_by_id: dict[int, QListWidgetItem] = {}

    def uses_source_ports(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self._phase = (self._phase + 0.006) % 1.0
        self.update()

    def _sync_ambient_timer(self) -> None:
        live = self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not live and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(_CONCEPT_BLACK))

        inset = rect.adjusted(6, 8, -6, -8)
        horizon = inset.top() + inset.height() * 0.47
        vanishing = QPointF(inset.left() + inset.width() * (0.46 + math.sin(self._phase * math.pi * 2) * 0.015), horizon)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 1))
        for index in range(6):
            y = horizon + index * inset.height() * 0.095
            painter.drawLine(QPointF(inset.left(), y), vanishing)
            painter.drawLine(vanishing, QPointF(inset.right(), y + index * 1.5))

        rail_top = inset.bottom() - 92
        path = QPainterPath()
        path.moveTo(inset.left() + 18, rail_top + 42)
        samples = 28
        for index in range(1, samples + 1):
            t = index / samples
            x = inset.left() + 18 + (inset.width() - 36) * t
            wave = math.sin((t * 1.4 + self._phase) * math.pi * 2)
            y = rail_top + 42 + wave * 9.0 * math.sin(math.pi * t)
            path.lineTo(QPointF(x, y))
        painter.setPen(QPen(_alpha(theme.DEBT_SECONDARY, 23), 1.0))
        painter.drawPath(path)

        for index, tone in enumerate((theme.FG_DIM, theme.STATUS_LEARNING, theme.STATUS_MASTERED)):
            t = ((self._phase * 0.38) + index * 0.31) % 1.0
            x = inset.left() + 18 + (inset.width() - 36) * t
            wave = math.sin((t * 1.4 + self._phase) * math.pi * 2)
            y = rail_top + 42 + wave * 9.0 * math.sin(math.pi * t)
            _paint_signal_pixel(painter, QPointF(x, y), 4.2 + index * 0.5, _alpha(tone, 56))

        painter.end()
        super().paintEvent(event)

    def set_concepts(self, concepts: list[dict]) -> None:
        self._list.clear()
        self._items_by_id.clear()
        # 排序：状态 pending → learning → mastered，组内按 name
        order = {"pending": 0, "learning": 1, "mastered": 2}
        concepts_sorted = sorted(concepts, key=lambda c: (order.get(c.get("status", "pending"), 0), c.get("name", "")))
        for c in concepts_sorted:
            status = c.get("status", "pending")
            name = str(c["name"])
            kind = c.get("kind") or ""
            loc = _short_location(str(c.get("file_path", "")), c.get("line"))
            full_loc = f"{c.get('file_path', '?')}:{c.get('line', '?')}" if c.get("file_path") else ""
            descriptor = " · ".join(part for part in (name, kind, loc) if part)
            tooltip = f"{kind} · {full_loc or loc}\n状态: {_STATUS_LABEL.get(status)}"
            item = QListWidgetItem(descriptor or name)
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setData(_ROLE_NAME, name)
            item.setData(_ROLE_STATUS, status)
            item.setToolTip(tooltip)
            try:
                svg_name = _STATUS_SVG.get(status, "square")
                color = _STATUS_COLOR.get(status, theme.FG_DIM)
                item.setIcon(load_icon(svg_name, 14, color))
                item.setForeground(QBrush(QColor(theme.FG if status == "mastered" else color)))
            except Exception:
                pass
            self._list.addItem(item)
            self._items_by_id[c["id"]] = item
        pending = sum(1 for c in concepts if c.get("status") == "pending")
        learning = sum(1 for c in concepts if c.get("status") == "learning")
        mastered = sum(1 for c in concepts if c.get("status") == "mastered")
        self._apply_counts(pending, learning, mastered)
        self._mastery_rail.set_counts(pending, learning, mastered)
        self._empty_state.setVisible(not concepts_sorted)
        self._list.setVisible(bool(concepts_sorted))
        self._list_shell.setVisible(bool(concepts_sorted))
        # 避免默认选中第一项
        self._list.clearSelection()
        self._list.setCurrentRow(-1)

    def update_status_by_name(self, name: str, status: str) -> None:
        """name 命中时更新状态标记并刷新计数。"""
        changed = False
        for cid, item in self._items_by_id.items():
            current_name = str(item.data(_ROLE_NAME) or item.text())
            current_status = str(item.data(_ROLE_STATUS) or "pending")
            if current_name == name and current_status != status:
                item.setData(_ROLE_STATUS, status)
                try:
                    color = _STATUS_COLOR.get(status, theme.FG_DIM)
                    svg_name = _STATUS_SVG.get(status, "square")
                    item.setIcon(load_icon(svg_name, 14, color))
                    item.setForeground(QBrush(QColor(theme.FG if status == "mastered" else color)))
                except Exception:
                    pass
                changed = True
        if changed:
            self._recount_status_index()

    def _recount_status_index(self) -> None:
        pending = learning = mastered = 0
        for _cid, item in self._items_by_id.items():
            status = str(item.data(_ROLE_STATUS) or "pending")
            if status == "learning":
                learning += 1
            elif status == "mastered":
                mastered += 1
            else:
                pending += 1
        self._apply_counts(pending, learning, mastered)
        self._mastery_rail.set_counts(pending, learning, mastered)

    def _apply_counts(self, pending: int, learning: int, mastered: int) -> None:
        total = pending + learning + mastered
        self._count_label.setText(f"{total} 项")
        self._pending_metric.set_value(str(pending))
        self._learning_metric.set_value(str(learning))
        self._mastered_metric.set_value(str(mastered))

    def _on_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = str(item.data(_ROLE_NAME) or item.text())
        self.concept_clicked.emit(int(cid), name)

    def _on_double_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = str(item.data(_ROLE_NAME) or item.text())
        self.concept_ask_ai.emit(int(cid), name)

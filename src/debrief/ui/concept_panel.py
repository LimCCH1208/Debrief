"""概念追踪面板。状态徽章 + 列表。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget,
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
    "mastered": "check-circle",   # 完成
}

_ROLE_NAME = Qt.ItemDataRole.UserRole + 1
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 2


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _short_location(path: str, line: object) -> str:
    if not path:
        return ""
    name = str(path).replace("\\", "/").rstrip("/").split("/")[-1]
    return f"{name}:{line}" if line else name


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
        self.setAccessibleName("概念掌握修复轨道")
        self.setToolTip("待学、学习中、已掌握概念的固化路径")
        self.setStyleSheet("background: transparent;")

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
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0, QColor(255, 255, 255, 7))
        material.setColorAt(0.5, _alpha(theme.DEBT_PRIMARY, 15))
        material.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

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
            radius = 5.8 if active else 4.8
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0, QColor(255, 255, 255, 50 if active else 30))
            node.setColorAt(0.48, _alpha(tone, 108 if active else 72))
            node.setColorAt(1, QColor(0, 0, 0, 44))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 40))
            painter.drawEllipse(QPointF(point.x() + 1.1, point.y() + 1.8), radius + 1.8, radius + 1.8)
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 118 if active else 76), 1))
            painter.drawEllipse(point, radius, radius)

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
    def __init__(self, label: str, value: str = "0", parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptMetric")
        self.setStyleSheet(
            f"QFrame#ConceptMetric {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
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

    def set_value(self, value: str) -> None:
        self._value.setText(value)


class ConceptPanel(QWidget):
    concept_clicked = Signal(int, str)         # 单击: 跳代码出处
    concept_ask_ai = Signal(int, str)          # 双击: 让右边 AI 解释这个概念

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("概念掌握账本")
        self.setStyleSheet(f"background: {theme.BG_PANEL};")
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
        self._pending_metric = _ConceptMetric("待学")
        self._learning_metric = _ConceptMetric("学习中")
        self._mastered_metric = _ConceptMetric("已掌握")
        for metric in (self._pending_metric, self._learning_metric, self._mastered_metric):
            metrics.addWidget(metric, 1)
        layout.addLayout(metrics)

        self._mastery_rail = _ConceptMasteryRail()
        layout.addWidget(self._mastery_rail)

        self._empty_label = QLabel("还没有概念索引。选一行代码并让 AI 解释后，这里会形成可复习的术语账本。")
        self._empty_label.setWordWrap(True)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: {theme.BG_SURFACE}; "
            f"border: 1px solid #343840; border-radius: {theme.RADIUS_LG}px; "
            "padding: 14px; font-size: 11px;"
        )
        layout.addWidget(self._empty_label)

        self._list = QListWidget()
        self._list.setAccessibleName("概念列表")
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setStyleSheet(
            f"QListWidget {{ background: {theme.BG_SURFACE}; border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 6px; outline: 0; }}"
            f"QListWidget::item {{ color: {theme.FG}; padding: 8px 8px; "
            f"border-radius: {theme.RADIUS_MD}px; }}"
            f"QListWidget::item:hover {{ background: {theme.BG_HOVER}; }}"
            f"QListWidget::item:selected {{ background: {theme.BG_SELECTED}; }}"
        )
        self._list.itemClicked.connect(self._on_clicked)
        self._list.itemDoubleClicked.connect(self._on_double_clicked)
        layout.addWidget(self._list, 1)

        self._items_by_id: dict[int, QListWidgetItem] = {}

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
        self._empty_label.setVisible(not concepts_sorted)
        self._list.setVisible(bool(concepts_sorted))
        # 避免默认选中第一项
        self._list.clearSelection()
        self._list.setCurrentRow(-1)

    def update_status_by_name(self, name: str, status: str) -> None:
        """name 命中时更新状态徽章并刷新计数。"""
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
            self._recount_badge()

    def _recount_badge(self) -> None:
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

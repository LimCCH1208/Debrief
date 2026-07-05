"""概念追踪面板。状态徽章 + 列表。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget,
)

from . import theme
from .icon_loader import load_icon


_STATUS_ICON = {"pending": "[ ]", "learning": "[~]", "mastered": "[v]"}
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


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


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


class ConceptPanel(QWidget):
    concept_clicked = Signal(int, str)         # 单击: 跳代码出处
    concept_ask_ai = Signal(int, str)          # 双击: 让右边 AI 解释这个概念

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {theme.BG_PANEL};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        header = QHBoxLayout()
        title = QLabel("你学到的概念")
        # Workflow B+: 加左 2px accent 竖线 (section title 统一样式)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 600; "
            f"background: transparent; "
            f"border-left: 2px solid {theme.ACCENT}; padding-left: 10px;"
        )
        title.setToolTip(
            "和 AI 复盘代码时，提到的关键术语会出现在这里。\n"
            "[ ] 待学：你大概率还没真正理解\n"
            "[~] 学习中：刚被 AI 解释过\n"
            "[v] 已掌握：自己点过"
        )
        header.addWidget(title)
        header.addStretch(1)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        self._count_label.setToolTip(
            "[ ] 待学  /  [~] 学习中  /  [v] 已掌握"
        )
        header.addWidget(self._count_label)
        layout.addLayout(header)

        hint = QLabel("点一条概念 → 跳到代码出处，或在右侧问 AI 它是什么")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._mastery_rail = _ConceptMasteryRail()
        layout.addWidget(self._mastery_rail)

        self._list = QListWidget()
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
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
            # Workflow B+: 保留 ASCII prefix (兼容 update_status_by_name 的字符串匹配),
            # 同时叠 SVG icon + 状态色, 给纯文字加视觉锚点
            text = f"{_STATUS_ICON.get(status, '[ ]')} {c['name']}"
            kind = c.get("kind") or ""
            loc = f"{c.get('file_path', '?')}:{c.get('line', '?')}" if c.get("file_path") else ""
            tooltip = f"{kind} · {loc}\n状态: {_STATUS_LABEL.get(status)}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setToolTip(tooltip)
            # Workflow B+: 状态色 + SVG icon
            try:
                svg_name = _STATUS_SVG.get(status, "square")
                color = _STATUS_COLOR.get(status, theme.FG_DIM)
                item.setIcon(load_icon(svg_name, 14, color))
                item.setForeground(QBrush(QColor(color)))
            except Exception:
                pass
            self._list.addItem(item)
            self._items_by_id[c["id"]] = item
        pending = sum(1 for c in concepts if c.get("status") == "pending")
        learning = sum(1 for c in concepts if c.get("status") == "learning")
        mastered = sum(1 for c in concepts if c.get("status") == "mastered")
        self._count_label.setText(f"[ ]{pending} [~]{learning} [v]{mastered}")
        self._mastery_rail.set_counts(pending, learning, mastered)
        # 避免默认选中第一项
        self._list.clearSelection()
        self._list.setCurrentRow(-1)

    def update_status_by_name(self, name: str, status: str) -> None:
        """name 命中时更新状态徽章并刷新计数。"""
        new_icon = _STATUS_ICON.get(status, "[ ]")
        changed = False
        for cid, item in self._items_by_id.items():
            txt = item.text()
            current_name = txt.split(" ", 1)[1] if " " in txt else txt
            if current_name == name and not txt.startswith(new_icon):
                item.setText(f"{new_icon} {current_name}")
                # Workflow B+: 同步刷新 SVG icon + 颜色 (状态色)
                try:
                    color = _STATUS_COLOR.get(status, theme.FG_DIM)
                    svg_name = _STATUS_SVG.get(status, "square")
                    item.setIcon(load_icon(svg_name, 14, color))
                    item.setForeground(QBrush(QColor(color)))
                except Exception:
                    pass
                changed = True
        if changed:
            self._recount_badge()

    def _recount_badge(self) -> None:
        pending = learning = mastered = 0
        for _cid, item in self._items_by_id.items():
            txt = item.text()
            if txt.startswith(_STATUS_ICON["learning"]):
                learning += 1
            elif txt.startswith(_STATUS_ICON["mastered"]):
                mastered += 1
            else:
                pending += 1
        self._count_label.setText(f"[ ]{pending} [~]{learning} [v]{mastered}")
        self._mastery_rail.set_counts(pending, learning, mastered)

    def _on_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = item.text().split(" ", 1)[1] if " " in item.text() else item.text()
        self.concept_clicked.emit(int(cid), name)

    def _on_double_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = item.text().split(" ", 1)[1] if " " in item.text() else item.text()
        self.concept_ask_ai.emit(int(cid), name)

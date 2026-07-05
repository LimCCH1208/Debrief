"""概念追踪面板。状态徽章 + 列表。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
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

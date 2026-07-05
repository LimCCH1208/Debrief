"""Knowledge tree view.

This is a pragmatic first Mac-ready implementation: it renders the restored v3
knowledge data as a grouped tree and keeps the public API expected by
``MainWindow``. A richer QGraphicsView map can build on the same ``load_data``
contract later.
"""
from __future__ import annotations

from collections import defaultdict

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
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


class KnowledgeTreeView(QWidget):
    """Grouped concept mastery view."""

    back_to_main = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {theme.BG};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel("知识树")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 700; "
            f"border-left: 3px solid {theme.ACCENT}; padding-left: 12px;"
        )
        top.addWidget(title)
        top.addStretch(1)

        self._summary = QLabel("")
        self._summary.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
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

        self._tree = QTreeWidget()
        self._tree.setColumnCount(4)
        self._tree.setHeaderLabels(["概念", "掌握", "来源", "XP"])
        self._tree.setAlternatingRowColors(False)
        self._tree.setStyleSheet(
            f"QTreeWidget {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; outline: none; padding: 6px; }}\n"
            f"QTreeWidget::item {{ padding: 7px 8px; color: {theme.FG}; "
            f"border-radius: {theme.RADIUS_MD}px; }}\n"
            f"QTreeWidget::item:hover {{ background: rgba(255,255,255,16); }}\n"
            f"QTreeWidget::item:selected {{ background: {theme.BG_SELECTED}; "
            f"border-left: 2px solid {theme.ACCENT}; }}\n"
            f"QHeaderView::section {{ background: {theme.BG_PANEL}; color: {theme.FG_DIM}; "
            f"border: none; border-bottom: 1px solid {theme.BORDER_SOFT}; padding: 8px; }}"
        )
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        layout.addWidget(self._tree, 1)

    def load_data(self, main_window) -> None:
        """Load user knowledge rows from MainWindow/DB into the grouped tree."""
        rows = self._read_rows(main_window)
        self._tree.clear()
        if not rows:
            empty = QTreeWidgetItem(["还没有知识记录", "pending", "", ""])
            empty.setForeground(0, QBrush(QColor(theme.FG_DIM)))
            self._tree.addTopLevelItem(empty)
            self._summary.setText("0 个概念")
            return

        grouped: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
        for row in rows:
            domain = (row.get("domain") or "未分类").strip() or "未分类"
            subdomain = (row.get("subdomain") or "基础").strip() or "基础"
            grouped[domain][subdomain].append(row)

        total = len(rows)
        mastered = sum(1 for r in rows if _level_from_row(r) >= 3)
        learning = sum(1 for r in rows if 0 < _level_from_row(r) < 3)
        self._summary.setText(f"{total} 个概念 · {learning} 学习中 · {mastered} 已掌握")

        for domain in sorted(grouped):
            domain_count = sum(len(v) for v in grouped[domain].values())
            domain_item = QTreeWidgetItem([f"{domain} ({domain_count})", "", "", ""])
            domain_item.setForeground(0, QBrush(QColor(theme.FG)))
            self._tree.addTopLevelItem(domain_item)
            for subdomain in sorted(grouped[domain]):
                concepts = sorted(grouped[domain][subdomain], key=lambda r: (str(r.get("concept_name") or "")).lower())
                sub_item = QTreeWidgetItem([f"{subdomain} ({len(concepts)})", "", "", ""])
                sub_item.setForeground(0, QBrush(QColor(theme.FG_DIM)))
                domain_item.addChild(sub_item)
                for row in concepts:
                    level = _level_from_row(row)
                    color = _LEVEL_COLOR.get(level, theme.FG_DIM)
                    status = mastery_ladder.LEVEL_LABEL.get(level, "Encountered")
                    source = _source_text(row)
                    xp = str(row.get("xp") or 0)
                    item = QTreeWidgetItem([str(row.get("concept_name") or ""), status, source, xp])
                    try:
                        icon_name = "check-circle" if level >= 3 else ("hourglass" if level else "square")
                        item.setIcon(0, load_icon(icon_name, 14, color))
                    except Exception:
                        pass
                    item.setForeground(0, QBrush(QColor(color)))
                    item.setForeground(1, QBrush(QColor(color)))
                    sub_item.addChild(item)
        self._tree.expandToDepth(1)
        for i in range(self._tree.columnCount()):
            self._tree.resizeColumnToContents(i)

    def play_entrance(self) -> None:
        """Reserved animation hook for MainWindow; keep it cheap and reliable."""
        self._tree.setFocus(Qt.FocusReason.OtherFocusReason)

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
    raw = row.get("source_projects")
    if not raw:
        return ""
    text = str(raw)
    if text == "[]":
        return ""
    return text

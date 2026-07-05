"""Knowledge tree view.

This renders the restored v3 knowledge data as a calm concept atlas: a summary
strip, a grouped concept ledger, and a static inspector for the selected repair
node. It keeps the public API expected by ``MainWindow``.
"""
from __future__ import annotations

from collections import defaultdict
import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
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


class _MetricPill(QFrame):
    def __init__(self, label: str, value: str = "0", tone: str = theme.FG_DIM, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeMetricPill")
        self.setStyleSheet(
            f"QFrame#knowledgeMetricPill {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)

        self._value = QLabel(value)
        self._value.setStyleSheet(f"background: transparent; color: {tone}; font-size: 17px; font-weight: 700;")
        self._label = QLabel(label)
        self._label.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(self._value)
        layout.addWidget(self._label)

    def set_value(self, value: str) -> None:
        self._value.setText(value)


class _KnowledgeOverview(QFrame):
    """Static summary strip for the concept atlas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeOverview")
        self.setAccessibleName("知识修复总览")
        self.setStyleSheet("QFrame#knowledgeOverview { background: transparent; border: none; }")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._total = _MetricPill("概念节点", "0", theme.FG)
        self._learning = _MetricPill("修复中", "0", theme.STATUS_LEARNING)
        self._mastered = _MetricPill("已固化", "0", theme.STATUS_MASTERED)
        self._domains = _MetricPill("领域", "0", theme.DEBT_PRIMARY)
        self._rate = _MetricPill("修复率", "0%", theme.ACCENT)
        for pill in (self._total, self._learning, self._mastered, self._domains, self._rate):
            layout.addWidget(pill, 1)

    def set_metrics(self, metrics: dict[str, int]) -> None:
        total = metrics.get("total", 0)
        mastered = metrics.get("mastered", 0)
        rate = int(round((mastered / total) * 100)) if total else 0
        self._total.set_value(str(total))
        self._learning.set_value(str(metrics.get("learning", 0)))
        self._mastered.set_value(str(mastered))
        self._domains.set_value(str(metrics.get("domains", 0)))
        self._rate.set_value(f"{rate}%")


class _KnowledgeInspector(QFrame):
    """Right-side static inspector for the selected concept."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("knowledgeInspector")
        self.setMinimumWidth(300)
        self.setMaximumWidth(380)
        self.setAccessibleName("概念证据检查器")
        self.setStyleSheet(
            f"QFrame#knowledgeInspector {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        eyebrow = QLabel("当前概念")
        eyebrow.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px; font-weight: 700;")
        layout.addWidget(eyebrow)

        self._title = QLabel("选择一个概念节点")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"background: transparent; color: {theme.FG}; font-size: 17px; font-weight: 700;")
        layout.addWidget(self._title)

        self._status = QLabel("从左侧知识树查看证据、来源和下一次复习。")
        self._status.setWordWrap(True)
        self._status.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
        layout.addWidget(self._status)

        self._domain = _InspectorLine("领域")
        self._parent = _InspectorLine("上游概念")
        self._source = _InspectorLine("证据来源")
        self._review = _InspectorLine("下一次复习")
        for line in (self._domain, self._parent, self._source, self._review):
            layout.addWidget(line)
        layout.addStretch(1)

    def set_empty(self, message: str) -> None:
        self._title.setText("等待知识记录")
        self._status.setText(message)
        for line in (self._domain, self._parent, self._source, self._review):
            line.set_value("—")

    def set_row(self, row: dict) -> None:
        level = _level_from_row(row)
        self._title.setText(str(row.get("concept_name") or "未命名概念"))
        self._status.setText(f"{_LEVEL_LABEL_ZH.get(level, '练习中')} · XP {row.get('xp') or 0}")
        domain = (row.get("domain") or "未分类").strip() or "未分类"
        subdomain = (row.get("subdomain") or "基础").strip() or "基础"
        self._domain.set_value(f"{domain} / {subdomain}")
        self._parent.set_value(str(row.get("parent_concept") or "独立概念"))
        self._source.set_value(_source_summary(row))
        self._review.set_value(str(row.get("next_review_due_at") or "完成下一次练习后生成"))


class _InspectorLine(QWidget):
    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        title = QLabel(label)
        title.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        self._value = QLabel("—")
        self._value.setWordWrap(True)
        self._value.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
        layout.addWidget(title)
        layout.addWidget(self._value)

    def set_value(self, value: str) -> None:
        self._value.setText(value or "—")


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

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)

        self._tree = QTreeWidget()
        self._tree.setColumnCount(4)
        self._tree.setHeaderLabels(["概念节点", "状态", "证据", "XP"])
        self._tree.setAlternatingRowColors(False)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tree.setStyleSheet(
            f"QTreeWidget {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; outline: none; padding: 8px; }}\n"
            f"QTreeWidget::item {{ padding: 8px 9px; color: {theme.FG}; "
            f"border-radius: {theme.RADIUS_MD}px; }}\n"
            f"QTreeWidget::item:hover {{ background: rgba(255,255,255,16); }}\n"
            f"QTreeWidget::item:selected {{ background: {theme.BG_SELECTED}; color: {theme.FG}; }}\n"
            f"QHeaderView::section {{ background: {theme.BG}; color: {theme.FG_DIM}; "
            f"border: none; border-bottom: 1px solid {theme.BORDER_SOFT}; padding: 8px; }}"
        )
        self._tree.setRootIsDecorated(True)
        self._tree.setUniformRowHeights(True)
        self._tree.itemSelectionChanged.connect(self._on_selection_changed)
        header = self._tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        body.addWidget(self._tree, 1)

        self._inspector = _KnowledgeInspector()
        body.addWidget(self._inspector)
        layout.addLayout(body, 1)

    def load_data(self, main_window) -> None:
        """Load user knowledge rows from MainWindow/DB into the grouped tree."""
        rows = self._read_rows(main_window)
        self._tree.clear()
        self._overview.set_metrics(_atlas_metrics(rows))
        if not rows:
            empty = QTreeWidgetItem(["还没有知识记录", "等待 AI 复盘生成", "", ""])
            empty.setForeground(0, QBrush(QColor(theme.FG_DIM)))
            self._tree.addTopLevelItem(empty)
            self._summary.setText("0 个概念")
            self._inspector.set_empty("完成一次代码复盘后，概念、来源项目和练习状态会汇入这里。")
            return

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
            domain_item = QTreeWidgetItem([f"{domain}  ·  {domain_count} 概念  ·  {domain_rate}%", "", "", ""])
            domain_item.setFirstColumnSpanned(True)
            domain_item.setForeground(0, QBrush(QColor(theme.FG)))
            self._tree.addTopLevelItem(domain_item)
            for subdomain in sorted(grouped[domain]):
                concepts = sorted(grouped[domain][subdomain], key=lambda r: (str(r.get("concept_name") or "")).lower())
                sub_item = QTreeWidgetItem([f"{subdomain}  ·  {len(concepts)}", "", "", ""])
                sub_item.setFirstColumnSpanned(True)
                sub_item.setForeground(0, QBrush(QColor(theme.FG_DIM)))
                domain_item.addChild(sub_item)
                for row in concepts:
                    level = _level_from_row(row)
                    color = _LEVEL_COLOR.get(level, theme.FG_DIM)
                    status = _LEVEL_LABEL_ZH.get(level, mastery_ladder.LEVEL_LABEL.get(level, "Encountered"))
                    source = _source_text(row)
                    xp = str(row.get("xp") or 0)
                    item = QTreeWidgetItem([str(row.get("concept_name") or ""), status, source, xp])
                    item.setData(0, Qt.ItemDataRole.UserRole, dict(row))
                    try:
                        icon_name = "check-circle" if level >= 3 else ("hourglass" if level else "square")
                        item.setIcon(0, load_icon(icon_name, 14, color))
                    except Exception:
                        pass
                    item.setForeground(0, QBrush(QColor(color)))
                    item.setForeground(1, QBrush(QColor(color)))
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

"""空状态页 = 「找你的老师」.

顶部一行 agent 卡片 (icon + 完整名字 + N 个项目数).
中间项目列表 (默认选中第 1 个 agent).
底部仍然支持拖文件夹 (旧入口保留).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ..engine.agent_discovery import AgentInfo, AgentProject
from ..engine import project_namer
from . import theme


class AgentCard(QFrame):
    """单张 agent 卡片. 默认/激活/hover 三态."""
    clicked = Signal(str)  # agent id

    def __init__(self, agent: AgentInfo, parent=None):
        super().__init__(parent)
        self._agent_id = agent.id
        self._active = False
        self.setFixedSize(140, 170)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._build(agent)
        self._refresh_style()

    def _build(self, agent: AgentInfo) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 14, 10, 10)
        v.setSpacing(6)
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)

        icon = QLabel()
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(80, 80)
        if agent.icon_path and Path(agent.icon_path).exists():
            pix = QPixmap(str(agent.icon_path)).scaled(
                80, 80, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon.setPixmap(pix)
        else:
            # Workflow B+: fallback 用 agent 名首字母, 套 accent chip 边框
            # (替代 80px '?' 一字, 视觉上太大太空)
            initial = (agent.name or "?").strip()[:1].upper() or "?"
            icon.setText(initial)
            icon.setStyleSheet(
                f"color: {theme.ACCENT}; font-size: 28px; font-weight: 600; "
                f"background: rgba(34,141,242,20); "
                f"border: 1px solid {theme.ACCENT}; "
                f"border-radius: 40px;"
            )
        v.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)

        name = QLabel(agent.name)
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 600;")
        v.addWidget(name)

        count = QLabel(f"{agent.project_count} 个项目")
        count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        count.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        v.addWidget(count)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._refresh_style()

    def _refresh_style(self) -> None:
        if self._active:
            self.setStyleSheet(
                f"AgentCard {{ background: rgba(110,168,254,30); "
                f"border: 1px solid {theme.BORDER_HOT}; border-radius: 6px; }}"
                f"AgentCard:hover {{ background: rgba(110,168,254,45); }}"
            )
        else:
            self.setStyleSheet(
                f"AgentCard {{ background: {theme.BG_PANEL}; "
                f"border: 1px solid {theme.BORDER}; border-radius: 6px; }}"
                f"AgentCard:hover {{ background: rgba(245,246,248,16); }}"
            )

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._agent_id)
        super().mousePressEvent(ev)


class AgentDiscoveryView(QWidget):
    """空状态总页面."""
    project_selected = Signal(str)  # 项目文件夹路径
    session_unavailable = Signal(str, str)  # (agent_name, message) — 暂不可导入的 session 提示

    def __init__(self, parent=None):
        super().__init__(parent)
        self._agents: dict[str, AgentInfo] = {}
        self._cards: dict[str, AgentCard] = {}
        self._active_id: str | None = None
        self._project_indexes: dict[str, dict] = {}  # path -> 记忆索引
        self.setStyleSheet(f"AgentDiscoveryView {{ background: {theme.BG}; }}")
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 30, 40, 30)
        root.setSpacing(20)

        title = QLabel("选你的 agent")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 16px; font-weight: 600; "
            f"font-family: {theme.FONT_UI};"
        )
        root.addWidget(title)

        subtitle = QLabel("你的 agent 带你写过哪些项目, 回来复盘一遍")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px;")
        root.addWidget(subtitle)

        # 卡片横排
        self._cards_row = QHBoxLayout()
        self._cards_row.setSpacing(14)
        self._cards_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addLayout(self._cards_row)

        # 分隔提示
        self._section_label = QLabel("")
        self._section_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; margin-top: 8px;"
        )
        root.addWidget(self._section_label)

        # 项目列表 (滚动)
        self._project_list = QListWidget()
        self._project_list.setStyleSheet(
            f"QListWidget {{ background: {theme.BG_PANEL}; border: 1px solid {theme.BORDER}; "
            f"border-radius: 6px; padding: 4px; }}"
            f"QListWidget::item {{ padding: 8px 12px; border-radius: 4px; }}"
            f"QListWidget::item:hover {{ background: rgba(245,246,248,14); }}"
        )
        # 单击即进 (用户偏好: 选了 agent 后再点项目直接打开, 不要双击)
        self._project_list.itemClicked.connect(self._on_project_activated)
        root.addWidget(self._project_list, 1)

        # 兜底拖文件夹提示
        drop_hint = QLabel("…  或者直接拖一个项目文件夹进来  …")
        drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px;")
        root.addWidget(drop_hint)

    # ---------- 数据 ----------

    def set_agents(self, agents: list[AgentInfo]) -> None:
        self._agents = {a.id: a for a in agents}
        # 预填缓存里已有的项目记忆索引; 没有缓存时用本地文件做一个轻量索引.
        cached = project_namer.load_cache()
        for a in agents:
            for p in a.projects:
                idx = project_namer.get_cached_project_index(p.path)
                if idx is None and p.path not in cached:
                    idx = project_namer.build_local_project_index(p.path)
                if idx:
                    self._project_indexes[p.path] = idx
        # 清空旧卡片
        while self._cards_row.count():
            item = self._cards_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._cards.clear()
        # 重建
        for a in agents:
            card = AgentCard(a)
            card.clicked.connect(self._on_card_clicked)
            self._cards_row.addWidget(card)
            self._cards[a.id] = card
        # 自动选第 1 张有项目的
        first_with = next((a for a in agents if a.project_count > 0), None)
        if first_with:
            self._on_card_clicked(first_with.id)

    def _on_card_clicked(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            return
        self._active_id = agent_id
        for aid, card in self._cards.items():
            card.set_active(aid == agent_id)
        a = self._agents[agent_id]
        self._section_label.setText(
            f"「<b style='color:{theme.FG}'>{a.name}</b>」带你写过的项目 ({a.project_count})"
        )
        self._section_label.setTextFormat(Qt.TextFormat.RichText)
        self._project_list.clear()
        if not a.projects:
            # 友好说明 (Hermes 主要走这条路 — 它的 session 不绑文件夹)
            msg = self._empty_message(a.id, a.name)
            placeholder = QListWidgetItem(msg)
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self._project_list.addItem(placeholder)
            return
        for p in a.projects:
            item = QListWidgetItem(self._format_project(p))
            item.setSizeHint(QSize(0, 82))
            item.setData(Qt.ItemDataRole.UserRole, (a.id, p))
            item.setToolTip(p.path)
            self._project_list.addItem(item)

    def _empty_message(self, agent_id: str, agent_name: str) -> str:
        if agent_id == "hermes":
            return (
                "Hermes session 里没扫到指向真实项目文件夹的路径.\n"
                "(只看最近 150 个 session, 旧的没扫. 你也可以直接拖项目文件夹进来.)"
            )
        return f"{agent_name} 还没找到可复盘的项目 — 直接拖个文件夹进来也行."

    def _format_project(self, p: AgentProject) -> str:
        date = p.last_active[:10] if p.last_active else "?"
        idx = self._project_indexes.get(p.path)
        if idx is None:
            idx = project_namer.build_local_project_index(p.path)
            self._project_indexes[p.path] = idx
        title = idx.get("title") or p.name
        tagline = idx.get("tagline") or ""
        detail = idx.get("detail") or ""
        cues = idx.get("cues") or []
        tech = idx.get("tech") or []
        line1 = f"{title}  —  {tagline}    ·  {date}" if tagline else f"{title}    ·  {date}"
        line2 = f"  {detail}" if detail else f"  文件夹: {p.name}"
        extras = []
        if cues:
            extras.append("记忆点: " + " / ".join(cues[:4]))
        if tech:
            extras.append("技术: " + " / ".join(tech[:4]))
        line3 = "  " + "    ·    ".join(extras) if extras else f"  路径: {p.path}"
        return "\n".join([line1, line2, line3])

    def apply_taglines(self, taglines: dict[str, str]) -> None:
        """合并新拿到的标签 (路径 -> 短描述), 当前列表立即重绘."""
        if not taglines:
            return
        cache = project_namer.load_cache()
        for path, tag in taglines.items():
            idx = project_namer.get_cached_project_index(path)
            if idx is None and path in cache:
                idx = cache[path]
            if idx is None:
                idx = {"title": Path(path).name, "tagline": tag, "detail": tag}
            self._project_indexes[path] = idx
        if self._active_id and self._active_id in self._agents:
            self._on_card_clicked(self._active_id)

    def all_project_paths(self) -> list[str]:
        """主窗口拿到这个列表喂给 TaglineWorker."""
        out: list[str] = []
        for a in self._agents.values():
            for p in a.projects:
                out.append(p.path)
        return out

    def _on_project_activated(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        _agent_id, project = data
        if Path(project.path).exists():
            self.project_selected.emit(project.path)

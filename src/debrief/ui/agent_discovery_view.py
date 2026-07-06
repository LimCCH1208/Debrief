"""空状态页 = 「找你的老师」.

顶部一行 agent 来源索引 (icon + 完整名字 + 项目记忆状态).
中间项目列表 (默认选中第 1 个 agent).
底部仍然支持拖文件夹 (旧入口保留).
"""
from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ..engine.agent_discovery import AgentInfo, AgentProject
from ..engine import project_namer
from . import theme
from .debt_map import DebtMapWidget, repair_order, score_from_project_index
from .icon_loader import load_pixmap
from .project_intake_signal import ProjectIntakeSignal


_AGENT_ACCENTS = {
    "claude_code": theme.DEBT_PRIMARY,
    "codex": theme.ACCENT,
    "cursor": theme.DEBT_SECONDARY,
    "vscode": theme.DEBT_PRIMARY,
    "hermes": theme.DEBT_MUTED,
}

_AGENT_ICONS = {
    "claude_code": "message-circle",
    "codex": "git-compare",
    "cursor": "play-circle",
    "vscode": "book",
    "hermes": "clock-3",
}

_AGENT_BLURBS = {
    "claude_code": "对话项目线索",
    "codex": "本机工作区记忆",
    "cursor": "编辑器开发轨迹",
    "vscode": "最近工作区",
    "hermes": "会话待绑定",
}


def _agent_accent(agent_id: str) -> str:
    return _AGENT_ACCENTS.get(agent_id, theme.ACCENT)


def _agent_blurb(agent: AgentInfo) -> str:
    return _AGENT_BLURBS.get(agent.id, "可复盘的 AI 开发来源")


def _short_date(value: str) -> str:
    return value[:10] if value else "未记录"


def _latest_active(projects: list[AgentProject]) -> str:
    if not projects:
        return "暂无项目"
    latest = max((p.last_active for p in projects if p.last_active), default="")
    return f"最近 {_short_date(latest)}" if latest else "最近未记录"


def _with_alpha(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _clip_line(text: str, limit: int) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip(" ,，。.;；:：/-") + "…"


_ACTIVATION_KEYS = {
    Qt.Key.Key_Return,
    Qt.Key.Key_Enter,
    Qt.Key.Key_Space,
}


class _Chip(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        color = {
            "accent": theme.ACCENT,
            "mint": theme.DEBT_PRIMARY,
            "amber": theme.DEBT_RISK,
        }.get(tone, theme.FG_DIM)
        bg = {
            "accent": theme.ACCENT_SOFT,
            "mint": "rgba(159,184,199,20)",
            "amber": "rgba(182,168,137,20)",
        }.get(tone, "rgba(255,255,255,20)")
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: {bg}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 7px; "
            f"padding: 3px 8px; font-size: 11px; }}"
        )


class _ProjectMemoryIndexStrip(QFrame):
    """Static memory-index rail for a project card."""

    def __init__(self, cues: list[str], tech: list[str], order: list[str], *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._cues = list(cues)
        self._tech = list(tech)
        self._order = list(order)
        self._compact = compact
        self.setMinimumHeight(46 if compact else 54)
        self.setMaximumHeight(50 if compact else 58)
        self.setAccessibleName("项目记忆索引轨道")
        self.setAccessibleDescription(self._description())
        self.setStyleSheet("background: transparent; border: none;")

    def _description(self) -> str:
        route = " -> ".join(self._order[:3]) if self._order else "等待修复路线"
        cues = " / ".join(self._cues[:4]) if self._cues else "暂无线索"
        tech = " / ".join(self._tech[:4]) if self._tech else "未知技术"
        return f"记忆点: {cues}; 技术: {tech}; 建议路线: {route}"

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.42, _with_alpha(theme.DEBT_PRIMARY, 18))
        material.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 17), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        labels = ("文件", "线索", "修复", "课程")
        y = rect.center().y() - (4 if self._compact else 5)
        left = rect.left() + 22
        right = rect.right() - 22
        points = [
            QPointF(left + (right - left) * idx / (len(labels) - 1), y + (2 if idx in (1, 2) else 0))
            for idx in range(len(labels))
        ]

        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.0))
        painter.drawLine(points[0], points[-1])
        line = QLinearGradient(points[0], points[-1])
        line.setColorAt(0.0, _with_alpha(theme.ACCENT_MINT, 58))
        line.setColorAt(0.48, _with_alpha(theme.ACCENT, 90))
        line.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 34))
        painter.setPen(QPen(QBrush(line), 1.25))
        painter.drawLine(points[0], points[-1])

        for idx, point in enumerate(points):
            radius = 4.8 if idx in (1, 2) else 4.0
            tone = (theme.ACCENT_MINT, theme.ACCENT, theme.DEBT_RISK, theme.DEBT_PRIMARY)[idx]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 1.5), radius + 2.2, radius + 2.2)
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 38))
            node.setColorAt(0.52, _with_alpha(tone, 104))
            node.setColorAt(1.0, QColor(0, 0, 0, 64))
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_with_alpha(tone, 112), 1.0))
            painter.drawEllipse(point, radius, radius)

        font = QFont()
        font.setPointSize(8)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        for idx, label in enumerate(labels):
            painter.drawText(
                QRectF(points[idx].x() - 28, rect.bottom() - 16, 56, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        metric = f"{len(self._cues)} 线索 · {len(self._tech)} 技术"
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 5, rect.width() - 24, 12),
            Qt.AlignmentFlag.AlignRight,
            metric,
        )
        painter.end()


class ProjectCard(QFrame):
    """A review-ready project row rendered inside the list widget."""
    clicked = Signal()

    def __init__(self, project: AgentProject, index: dict, *, compact_row: bool = False, parent=None):
        super().__init__(parent)
        self._compact_row = compact_row
        self.setObjectName("ProjectCard")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("QFrame#ProjectCard { background: transparent; border: none; }")
        self.setMinimumHeight(150 if compact_row else 206)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(7)

        title = str(index.get("title") or project.name)
        tagline = str(index.get("tagline") or "")
        detail = str(index.get("detail") or "")
        cues = [str(x) for x in (index.get("cues") or []) if x][:4]
        tech = [str(x) for x in (index.get("tech") or []) if x][:5]
        debt_signal_count = max(1, min(9, len(cues) + len(tech)))
        debt_scores = score_from_project_index(index)
        order = repair_order(debt_scores, limit=3)
        if detail:
            self.setToolTip(detail)
        self.setAccessibleName(f"项目复盘: {title}")
        self.setAccessibleDescription(
            "; ".join(
                part for part in [
                    tagline,
                    detail,
                    f"最近 {_short_date(project.last_active)}",
                    f"记忆点 {' / '.join(cues) if cues else '暂无'}",
                    f"技术 {' / '.join(tech) if tech else '未知'}",
                    f"建议路线 {' -> '.join(order) if order else '先修路径'}",
                ] if part
            )
        )

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(10)
        name = QLabel(title)
        name.setWordWrap(True)
        name.setStyleSheet(f"color: {theme.FG}; font-size: 15px; font-weight: 720; background: transparent;")
        head.addWidget(name, 1)
        date = _Chip(_short_date(project.last_active), tone="neutral")
        head.addWidget(date)
        action = QLabel("进入复盘")
        action.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 680; "
            f"background: rgba(126,174,211,34); border: 1px solid {theme.BORDER_HOT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 4px 10px;"
        )
        head.addWidget(action)
        root.addLayout(head)

        if tagline:
            summary = QLabel(_clip_line(tagline, 92) if compact_row else tagline)
            summary.setWordWrap(not compact_row)
            summary.setStyleSheet(f"color: {theme.FG}; font-size: 13px; background: transparent;")
            root.addWidget(summary)
        if detail and not compact_row:
            detail_label = QLabel(_clip_line(detail, 112))
            detail_label.setWordWrap(True)
            detail_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
            root.addWidget(detail_label)
        if compact_row:
            meta_parts = []
            if tech:
                meta_parts.append("技术 " + " / ".join(tech[:3]))
            if cues:
                meta_parts.append("入口 " + " / ".join(cues[:3]))
            if meta_parts:
                meta = QLabel(_clip_line(" · ".join(meta_parts), 112))
                meta.setWordWrap(False)
                meta.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
                root.addWidget(meta)

        if not compact_row:
            chips = QHBoxLayout()
            chips.setContentsMargins(0, 0, 0, 0)
            chips.setSpacing(6)
            chips.addWidget(_Chip(f"线索 {debt_signal_count}", tone="amber"))
            for cue in cues[:2]:
                chips.addWidget(_Chip(_clip_line(cue, 16), tone="neutral"))
            for item in tech[:3]:
                chips.addWidget(_Chip(_clip_line(item, 16), tone="mint"))
            chips.addStretch(1)
            root.addLayout(chips)

        root.addWidget(_ProjectMemoryIndexStrip(cues, tech, order, compact=compact_row))

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawRoundedRect(rect.adjusted(2.0, 5.0, -2.0, 2.0), theme.RADIUS_LG + 1, theme.RADIUS_LG + 1)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.32, _with_alpha(theme.ACCENT_CYAN, 14))
        material.setColorAt(0.72, QColor(theme.BG_SURFACE))
        material.setColorAt(1.0, QColor(0, 0, 0, 30))
        border = theme.FOCUS_RING if self.hasFocus() else theme.BORDER_SOFT
        painter.setPen(QPen(QColor(border), 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        inset = rect.adjusted(7, 7, -7, -7)
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.8))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(inset, theme.RADIUS_MD, theme.RADIUS_MD)

        top_light = QLinearGradient(QPointF(rect.left() + 14, rect.top()), QPointF(rect.right() - 14, rect.top()))
        top_light.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        top_light.setColorAt(0.34, _with_alpha(theme.ACCENT, 46))
        top_light.setColorAt(0.64, QColor(255, 255, 255, 24))
        top_light.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.2), QPointF(rect.right() - 14, rect.top() + 1.2))

        side = QLinearGradient(QPointF(rect.left(), rect.top() + 20), QPointF(rect.left(), rect.bottom() - 20))
        side.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        side.setColorAt(0.5, _with_alpha(theme.ACCENT, 74))
        side.setColorAt(1.0, _with_alpha(theme.ACCENT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(side))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 20, 2, rect.height() - 40), 1, 1)

        painter.end()
        super().paintEvent(event)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS:
            self.clicked.emit()
            ev.accept()
            return
        super().keyPressEvent(ev)


class _DiagnosisReadinessRail(QFrame):
    """Static readiness path for the selected project diagnosis."""

    def __init__(self, order: list[str], parent=None):
        super().__init__(parent)
        self._order = list(order)
        self.setMinimumHeight(48)
        self.setMaximumHeight(52)
        route = " -> ".join(self._order[:3]) if self._order else "先修路径"
        self.setAccessibleName("复盘诊断准备轨道")
        self.setAccessibleDescription(f"项目索引 -> 知识缺口 -> 课程入口; 建议路线: {route}")
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.46, _with_alpha(theme.ACCENT, 16))
        material.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        labels = ("索引", "缺口", "课程")
        left = rect.left() + 18
        right = rect.right() - 18
        y = rect.center().y() - 4
        points = [
            QPointF(left + (right - left) * index / (len(labels) - 1), y + (2 if index == 1 else 0))
            for index in range(len(labels))
        ]
        painter.setPen(QPen(QColor(0, 0, 0, 48), 3.0))
        painter.drawLine(points[0], points[-1])
        progress = QLinearGradient(points[0], points[-1])
        progress.setColorAt(0.0, _with_alpha(theme.ACCENT_MINT, 62))
        progress.setColorAt(0.55, _with_alpha(theme.ACCENT, 94))
        progress.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 42))
        painter.setPen(QPen(QBrush(progress), 1.2))
        painter.drawLine(points[0], points[-1])

        for index, point in enumerate(points):
            tone = (theme.ACCENT_MINT, theme.ACCENT, theme.DEBT_RISK)[index]
            radius = 4.6 if index == 1 else 4.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.5), radius + 2.0, radius + 2.0)
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 36))
            node.setColorAt(0.54, _with_alpha(tone, 106))
            node.setColorAt(1.0, QColor(0, 0, 0, 58))
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_with_alpha(tone, 108), 1.0))
            painter.drawEllipse(point, radius, radius)

        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        for index, label in enumerate(labels):
            painter.drawText(
                QRectF(points[index].x() - 28, rect.bottom() - 16, 56, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _DiagnosisReadinessDock(QFrame):
    """Material action dock for entering the next project diagnosis."""

    def __init__(self, project: AgentProject, order: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("DiagnosisReadinessDock")
        self.setMinimumWidth(132)
        self.setAccessibleName("复盘诊断准备舱")
        self.setAccessibleDescription(
            f"诊断准备就绪; 预计修复 {max(1, len(order))} 类知识缺口; 最近 {_short_date(project.last_active)}"
        )
        self.setStyleSheet("QFrame#DiagnosisReadinessDock { background: transparent; border: none; }")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addStretch(1)

        status = QLabel("诊断准备就绪")
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 760; background: transparent;"
        )
        layout.addWidget(status)

        self._rail = _DiagnosisReadinessRail(order)
        layout.addWidget(self._rail)

        impact = QLabel(f"{max(1, len(order))} 类缺口待修复")
        impact.setAlignment(Qt.AlignmentFlag.AlignCenter)
        impact.setWordWrap(False)
        impact.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;")
        layout.addWidget(impact)

        action = QLabel("进入诊断")
        action.setAlignment(Qt.AlignmentFlag.AlignCenter)
        action.setStyleSheet(
            f"color: {theme.FG}; background: rgba(126,174,211,42); "
            f"border: 1px solid {theme.BORDER_HOT}; border-radius: 12px; "
            f"padding: 9px 14px; font-size: 13px; font-weight: 760;"
        )
        layout.addWidget(action)

        hint = QLabel(_short_date(project.last_active))
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
        layout.addWidget(hint)
        layout.addStretch(1)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 46))
        painter.drawRoundedRect(rect.adjusted(2.0, 4.0, -2.0, 2.0), theme.RADIUS_LG + 1, theme.RADIUS_LG + 1)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.42, _with_alpha(theme.ACCENT_CYAN, 13))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        top_light = QLinearGradient(QPointF(rect.left() + 10, rect.top()), QPointF(rect.right() - 10, rect.top()))
        top_light.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        top_light.setColorAt(0.42, _with_alpha(theme.ACCENT, 48))
        top_light.setColorAt(1.0, _with_alpha(theme.ACCENT_MINT, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 1.2), QPointF(rect.right() - 10, rect.top() + 1.2))
        painter.end()
        super().paintEvent(event)


class DiagnosisPanel(QFrame):
    """The selected agent's recommended next review."""
    clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._project_path = ""
        self.setObjectName("DiagnosisPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            "QFrame#DiagnosisPanel { background: transparent; border: none; }"
        )
        self.setMinimumHeight(268)
        self.setMaximumHeight(296)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._root = QHBoxLayout(self)
        self._root.setContentsMargins(22, 20, 22, 20)
        self._root.setSpacing(22)
        self.hide()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        shadow = rect.adjusted(2.0, 6.0, -2.0, 2.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 76))
        painter.drawRoundedRect(shadow, theme.RADIUS_LG + 1, theme.RADIUS_LG + 1)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.36, _with_alpha(theme.DEBT_PRIMARY, 18))
        material.setColorAt(0.74, QColor(theme.BG_PANEL))
        material.setColorAt(1.0, QColor(0, 0, 0, 28))
        border = theme.FOCUS_RING if self.hasFocus() else theme.BORDER
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        top_light = QLinearGradient(QPointF(rect.left() + 18, rect.top()), QPointF(rect.right() - 18, rect.top()))
        top_light.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        top_light.setColorAt(0.25, _with_alpha(theme.ACCENT, 36))
        top_light.setColorAt(0.58, QColor(255, 255, 255, 24))
        top_light.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 1.2), QPointF(rect.right() - 16, rect.top() + 1.2))

        side = QLinearGradient(QPointF(rect.left(), rect.top() + 22), QPointF(rect.left(), rect.bottom() - 22))
        side.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        side.setColorAt(0.5, _with_alpha(theme.ACCENT, 94))
        side.setColorAt(1.0, _with_alpha(theme.ACCENT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(side))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 22, 2, rect.height() - 44), 1, 1)

        painter.end()

    def set_project(self, project: AgentProject | None, index: dict | None) -> None:
        while self._root.count():
            self._dispose_layout_item(self._root.takeAt(0))
        self._project_path = project.path if project else ""
        if not project or not index:
            self.hide()
            return
        self.show()
        self.setAccessibleName(f"下一次复盘诊断: {index.get('title') or project.name}")
        scores = score_from_project_index(index)
        order = repair_order(scores, limit=3)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        eyebrow = QLabel("下一次复盘诊断")
        eyebrow.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 700; "
            f"background: transparent;"
        )
        copy.addWidget(eyebrow)
        title = QLabel(str(index.get("title") or project.name))
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 20px; font-weight: 750; "
            f"background: transparent;"
        )
        copy.addWidget(title)
        summary = QLabel(str(index.get("tagline") or "从这个项目开始修复知识负债。"))
        summary.setWordWrap(True)
        summary.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        copy.addWidget(summary)
        route = QLabel("建议路线: " + ("  →  ".join(order) if order else "先修路径"))
        route.setWordWrap(True)
        route.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 600; "
            f"background: transparent;"
        )
        copy.addWidget(route)
        copy.addStretch(1)
        self._root.addLayout(copy, 3)

        self._root.addWidget(DebtMapWidget(scores, compact=False, hero=True), 7)

        self._root.addWidget(_DiagnosisReadinessDock(project, order), 1)

    def _dispose_layout_item(self, item) -> None:
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
            return
        layout = item.layout()
        if layout is None:
            return
        while layout.count():
            self._dispose_layout_item(layout.takeAt(0))
        layout.setParent(None)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self._project_path:
            self.clicked.emit(self._project_path)
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS and self._project_path:
            self.clicked.emit(self._project_path)
            ev.accept()
            return
        super().keyPressEvent(ev)


class _MemoryIntakeTrace(QFrame):
    """Small spatial signal for empty agent memory intake."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(260, 88)
        self.setMaximumHeight(98)
        self.setAccessibleName("项目记忆接入轨道")
        self.setToolTip("agent 记忆、本地索引和复盘路径的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(300, 94)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        if self._reduced_motion:
            if self._timer.isActive():
                self._timer.stop()
            return
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.046) % (math.pi * 2)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % (math.pi * 2)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.48, _with_alpha(theme.DEBT_PRIMARY, 18))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        center_y = rect.center().y() - 1
        nodes = [
            ("agent", "记忆", QPointF(rect.left() + rect.width() * 0.17, center_y), theme.DEBT_MUTED),
            ("index", "索引", QPointF(rect.center().x(), center_y + 3), theme.DEBT_PRIMARY),
            ("repair", "复盘", QPointF(rect.right() - rect.width() * 0.17, center_y), theme.DEBT_RISK),
        ]
        start = nodes[0][2]
        end = nodes[-1][2]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3.0))
        painter.drawLine(QPointF(start.x(), start.y() + 2), QPointF(end.x(), end.y() + 2))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(start, end)

        upper = QPainterPath()
        lower = QPainterPath()
        rung_points: list[tuple[QPointF, QPointF, float]] = []
        samples = 34
        for index in range(samples + 1):
            t = index / samples
            x = start.x() + (end.x() - start.x()) * t
            wave = math.sin(t * math.pi * 3.2 + self._phase)
            taper = math.sin(math.pi * t)
            amp = rect.height() * 0.14 * (0.55 + taper * 0.45)
            y_a = center_y + wave * amp
            y_b = center_y - wave * amp
            point_a = QPointF(x, y_a)
            point_b = QPointF(x, y_b)
            rung_points.append((point_a, point_b, taper))
            if index == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setPen(QPen(_with_alpha(theme.DEBT_PRIMARY, 82), 1.25))
        painter.drawPath(upper)
        painter.setPen(QPen(_with_alpha(theme.DEBT_SECONDARY, 62), 1.25))
        painter.drawPath(lower)
        for index, (point_a, point_b, taper) in enumerate(rung_points[3:-3:5], start=3):
            shimmer = (1 + math.sin(self._phase + index * 0.34)) / 2
            painter.setPen(QPen(_with_alpha(theme.DEBT_RISK, int(18 + taper * 24 + shimmer * 18)), 1.0))
            painter.drawLine(point_a, point_b)

        pulse_t = (self._phase / (math.pi * 2)) % 1.0
        pulse_x = start.x() + (end.x() - start.x()) * pulse_t
        pulse_y = center_y + math.sin(pulse_t * math.pi * 3.2 + self._phase) * rect.height() * 0.09
        pulse = QPointF(pulse_x, pulse_y)
        trail = QPointF(max(start.x(), pulse_x - rect.width() * 0.12), pulse_y)
        painter.setPen(QPen(_with_alpha(theme.DEBT_PRIMARY, 72), 1.8))
        painter.drawLine(trail, pulse)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_with_alpha(theme.FG, 88))
        painter.drawEllipse(pulse, 2.5, 2.5)

        for idx, (_key, label, point, tone) in enumerate(nodes):
            active = idx == 1
            radius = 8.2 if active else 6.6
            node_material = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node_material.setColorAt(0.0, QColor(255, 255, 255, 50 if active else 34))
            node_material.setColorAt(0.48, _with_alpha(tone, 108 if active else 78))
            node_material.setColorAt(1.0, QColor(0, 0, 0, 56))
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.4, point.y() + 2.0), radius + 2.8, radius + 2.8)
            painter.setBrush(QBrush(node_material))
            painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_with_alpha(tone, 112 if active else 86), 1.1))
            painter.drawEllipse(point, radius, radius)
            painter.setPen(QPen(QColor(theme.FG_DIM if not active else theme.FG)))
            painter.drawText(
                QRectF(point.x() - 24, rect.bottom() - 19, 48, 13),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        painter.end()


class _EmptyMemoryStageRail(QFrame):
    """Static intake receipt for the empty project-memory state."""

    _STAGES = (
        ("来源", "agent 记忆", theme.DEBT_PRIMARY),
        ("索引", "本地项目", theme.ACCENT),
        ("复盘", "学习路径", theme.DEBT_RISK),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(94)
        self.setMaximumHeight(104)
        self.setAccessibleName("项目记忆接入凭证")
        self.setAccessibleDescription(
            "项目接入步骤: agent 记忆 -> 本地项目 -> 学习路径; 当前等待项目文件夹或 agent 记忆"
        )
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.38, _with_alpha(theme.DEBT_PRIMARY, 13))
        material.setColorAt(1.0, QColor(0, 0, 0, 22))
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        header = QFont()
        header.setPointSize(7)
        header.setBold(True)
        painter.setFont(header)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 8, rect.width() - 24, 11),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "INTAKE RECEIPT",
        )
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 8, rect.width() - 24, 11),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "WAITING",
        )

        content = rect.adjusted(12, 28, -12, -12)
        cell_w = content.width() / len(self._STAGES)
        connector_y = content.top() + 21
        left = content.left() + cell_w * 0.16
        right = content.right() - cell_w * 0.16
        painter.setPen(QPen(QColor(0, 0, 0, 42), 2.8))
        painter.drawLine(QPointF(left, connector_y + 1.3), QPointF(right, connector_y + 1.3))
        route = QLinearGradient(QPointF(left, connector_y), QPointF(right, connector_y))
        route.setColorAt(0.0, _with_alpha(theme.DEBT_PRIMARY, 52))
        route.setColorAt(0.52, _with_alpha(theme.ACCENT, 66))
        route.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 38))
        painter.setPen(QPen(QBrush(route), 1.1))
        painter.drawLine(QPointF(left, connector_y), QPointF(right, connector_y))

        for index, (label, value, tone) in enumerate(self._STAGES):
            cell = QRectF(content.left() + cell_w * index, content.top(), cell_w, content.height())
            if index:
                divider = QLinearGradient(QPointF(cell.left(), cell.top() + 2), QPointF(cell.left(), cell.bottom() - 2))
                divider.setColorAt(0.0, QColor(255, 255, 255, 0))
                divider.setColorAt(0.5, QColor(255, 255, 255, 16))
                divider.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.setPen(QPen(QBrush(divider), 1))
                painter.drawLine(QPointF(cell.left(), cell.top() + 2), QPointF(cell.left(), cell.bottom() - 2))

            node = QPointF(cell.center().x(), connector_y)
            radius = 4.8 if index == 1 else 4.1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(node.x() + 1.0, node.y() + 1.5), radius + 1.8, radius + 1.8)
            node_material = QLinearGradient(
                QPointF(node.x() - radius, node.y() - radius),
                QPointF(node.x() + radius, node.y() + radius),
            )
            node_material.setColorAt(0.0, QColor(255, 255, 255, 38 if index == 1 else 28))
            node_material.setColorAt(0.55, _with_alpha(tone, 106 if index == 1 else 76))
            node_material.setColorAt(1.0, QColor(0, 0, 0, 58))
            painter.setBrush(QBrush(node_material))
            painter.setPen(QPen(_with_alpha(tone, 106 if index == 1 else 70), 0.9))
            painter.drawEllipse(node, radius, radius)

            label_font = QFont()
            label_font.setPointSize(8)
            label_font.setBold(True)
            painter.setFont(label_font)
            painter.setPen(QPen(QColor(theme.FG if index == 1 else theme.FG_DIM)))
            painter.drawText(
                QRectF(cell.left() + 4, content.bottom() - 32, cell.width() - 8, 13),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
            value_font = QFont()
            value_font.setPointSize(8)
            painter.setFont(value_font)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            painter.drawText(
                QRectF(cell.left() + 4, content.bottom() - 17, cell.width() - 8, 12),
                Qt.AlignmentFlag.AlignCenter,
                value,
            )
        painter.end()


class EmptyMemoryPanel(QFrame):
    """Designed empty state for agent discovery before any project is available."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("EmptyMemoryPanel")
        self.setMinimumHeight(282)
        self.setMaximumHeight(326)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("项目记忆空状态")
        self.setAccessibleDescription(
            "等待项目接入; 拖入项目文件夹后建立本地索引, 生成知识负债和下一节课"
        )
        self.setStyleSheet(
            "QFrame#EmptyMemoryPanel { background: transparent; border: none; }"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(28)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(10)
        eyebrow = QLabel("PROJECT MEMORY INTAKE")
        eyebrow.setStyleSheet(
            f"background: transparent; color: {theme.ACCENT}; "
            f"font-size: 10px; font-weight: 760;"
        )
        copy.addWidget(eyebrow)

        self._title = QLabel("把 AI 开发痕迹变成可复盘路线")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"background: transparent; color: {theme.FG}; "
            f"font-size: 23px; font-weight: 770;"
        )
        copy.addWidget(self._title)

        self._body = QLabel("拖入一个项目文件夹，debrief 会把本地代码、agent 记忆和下一节课接成一条复盘路径。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 13px; line-height: 150%;")
        copy.addWidget(self._body)

        chips = QHBoxLayout()
        chips.setContentsMargins(0, 2, 0, 0)
        chips.setSpacing(6)
        for text, tone in (
            ("本地索引", "mint"),
            ("知识负债", "neutral"),
            ("下一节课", "amber"),
        ):
            chips.addWidget(_Chip(text, tone=tone))
        chips.addStretch(1)
        copy.addLayout(chips)
        copy.addStretch(1)

        self._detail = QLabel("等待 Claude Code / Codex / Cursor 记忆，或直接拖入本地项目。")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        copy.addWidget(self._detail)
        root.addLayout(copy, 3)

        rail = QVBoxLayout()
        rail.setContentsMargins(0, 0, 0, 0)
        rail.setSpacing(10)
        self._memory_trace = _MemoryIntakeTrace()
        rail.addWidget(self._memory_trace)
        self._stage_rail = _EmptyMemoryStageRail()
        rail.addWidget(self._stage_rail)
        rail.addStretch(1)
        root.addLayout(rail, 2)

    def set_message(self, title: str, body: str, detail: str) -> None:
        self._title.setText(title)
        self._body.setText(body)
        self._detail.setText(detail)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        shadow = rect.adjusted(2.0, 5.0, -2.0, 2.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawRoundedRect(shadow, theme.RADIUS_LG + 1, theme.RADIUS_LG + 1)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.34, _with_alpha(theme.DEBT_PRIMARY, 16))
        material.setColorAt(0.72, QColor(theme.BG_PANEL))
        material.setColorAt(1.0, QColor(0, 0, 0, 26))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        top_light = QLinearGradient(QPointF(rect.left() + 18, rect.top()), QPointF(rect.right() - 18, rect.top()))
        top_light.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        top_light.setColorAt(0.22, _with_alpha(theme.ACCENT, 42))
        top_light.setColorAt(0.58, QColor(255, 255, 255, 32))
        top_light.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 1.2), QPointF(rect.right() - 16, rect.top() + 1.2))

        side = QLinearGradient(QPointF(rect.left(), rect.top() + 22), QPointF(rect.left(), rect.bottom() - 22))
        side.setColorAt(0.0, _with_alpha(theme.ACCENT, 0))
        side.setColorAt(0.5, _with_alpha(theme.ACCENT, 108))
        side.setColorAt(1.0, _with_alpha(theme.ACCENT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(side))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 22, 2, rect.height() - 44), 1, 1)

        split_x = rect.left() + rect.width() * 0.58
        divider = QLinearGradient(QPointF(split_x, rect.top() + 24), QPointF(split_x, rect.bottom() - 24))
        divider.setColorAt(0.0, QColor(255, 255, 255, 0))
        divider.setColorAt(0.5, QColor(255, 255, 255, 18))
        divider.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(divider), 1))
        painter.drawLine(QPointF(split_x, rect.top() + 24), QPointF(split_x, rect.bottom() - 24))

        baseline = QLinearGradient(
            QPointF(rect.left() + 22, rect.bottom() - 21),
            QPointF(rect.right() - 22, rect.bottom() - 21),
        )
        baseline.setColorAt(0.0, _with_alpha(theme.DEBT_PRIMARY, 0))
        baseline.setColorAt(0.38, _with_alpha(theme.DEBT_PRIMARY, 34))
        baseline.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(baseline), 0.8))
        painter.drawLine(QPointF(rect.left() + 22, rect.bottom() - 21), QPointF(rect.right() - 22, rect.bottom() - 21))
        painter.end()


class _AgentSourceRail(QFrame):
    """Static provenance rail for agent source cards."""

    def __init__(self, project_count: int, *, active: bool = False, parent=None):
        super().__init__(parent)
        self._project_count = max(0, int(project_count or 0))
        self._active = active
        self.setMinimumHeight(23)
        self.setMaximumHeight(25)
        self.setAccessibleName("AI 来源项目索引轨道")
        self._sync_accessibility()
        self.setStyleSheet("background: transparent; border: none;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._sync_accessibility()
            self.update()

    def _sync_accessibility(self) -> None:
        status = "已选中" if self._active else "可选择"
        self.setAccessibleDescription(f"{status}; agent 记忆 -> 项目索引 -> 复盘入口; {self._project_count} 个项目")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.0, -0.5, -3.0)
        if rect.width() <= 4:
            painter.end()
            return

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 7 if self._active else 5))
        material.setColorAt(0.55, _with_alpha(theme.ACCENT, 18 if self._active else 10))
        material.setColorAt(1.0, QColor(0, 0, 0, 10))
        painter.setPen(QPen(QColor(255, 255, 255, 13 if self._active else 8), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, 6, 6)

        left = rect.left() + 12
        right = rect.right() - 12
        y = rect.center().y() - 1
        points = [
            QPointF(left, y),
            QPointF(left + (right - left) * 0.50, y + 1.5),
            QPointF(right, y),
        ]
        painter.setPen(QPen(QColor(0, 0, 0, 44), 2.4))
        painter.drawLine(points[0], points[-1])
        line = QLinearGradient(points[0], points[-1])
        line.setColorAt(0.0, _with_alpha(theme.DEBT_PRIMARY, 48))
        line.setColorAt(0.48, _with_alpha(theme.ACCENT, 84 if self._active else 48))
        line.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 38 if self._project_count else 12))
        painter.setPen(QPen(QBrush(line), 1.0))
        painter.drawLine(points[0], points[-1])

        for idx, point in enumerate(points):
            radius = 3.8 if (self._active and idx == 1) else 3.1
            tone = (theme.DEBT_PRIMARY, theme.ACCENT, theme.DEBT_RISK)[idx]
            alpha = 106 if (idx == 1 and self._active) else 70
            if idx == 2 and self._project_count == 0:
                alpha = 34
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.2), radius + 1.8, radius + 1.8)
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 34 if self._active else 22))
            node.setColorAt(0.55, _with_alpha(tone, alpha))
            node.setColorAt(1.0, QColor(0, 0, 0, 54))
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_with_alpha(tone, alpha), 0.9))
            painter.drawEllipse(point, radius, radius)
        painter.end()


class AgentCard(QFrame):
    """单张 agent 卡片. 默认/激活/hover 三态."""
    clicked = Signal(str)  # agent id

    def __init__(self, agent: AgentInfo, parent=None):
        super().__init__(parent)
        self._agent_id = agent.id
        self._agent = agent
        self._active = False
        self._source_rail: _AgentSourceRail | None = None
        self.setFixedSize(226, 118)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("AgentCard { background: transparent; border: none; }")
        self.setAccessibleName(f"AI 来源: {agent.name}")
        self.setAccessibleDescription(
            f"{_agent_blurb(agent)}; {agent.project_count} 个项目; {_latest_active(agent.projects)}"
        )
        self._build(agent)
        self._refresh_style()

    def _build(self, agent: AgentInfo) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(13, 11, 13, 10)
        v.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        icon = QLabel()
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(30, 30)
        accent = _agent_accent(agent.id)
        if agent.icon_path and Path(agent.icon_path).exists():
            pix = QPixmap(str(agent.icon_path)).scaled(
                30, 30, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon.setPixmap(pix)
        else:
            pix = load_pixmap(_AGENT_ICONS.get(agent.id, "robot"), 19, accent)
            icon.setPixmap(pix)
            icon.setStyleSheet(
                f"background: rgba(255,255,255,14); "
                f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 15px;"
            )
        top.addWidget(icon)

        name_box = QVBoxLayout()
        name_box.setContentsMargins(0, 0, 0, 0)
        name_box.setSpacing(2)
        name = QLabel(agent.name)
        name.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 650;")
        name_box.addWidget(name)
        blurb = QLabel(_agent_blurb(agent))
        blurb.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        name_box.addWidget(blurb)
        top.addLayout(name_box, 1)

        metric = QLabel(f"{agent.project_count} 项目")
        metric.setAlignment(Qt.AlignmentFlag.AlignCenter)
        metric.setStyleSheet(
            f"color: {theme.FG}; background: rgba(255,255,255,18); "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: 8px; "
            f"padding: 4px 8px; font-size: 12px; font-weight: 720;"
        )
        top.addWidget(metric)
        v.addLayout(top)

        self._source_rail = _AgentSourceRail(agent.project_count, active=self._active)
        v.addWidget(self._source_rail)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(8)
        latest = QLabel(_latest_active(agent.projects))
        latest.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        meta.addWidget(latest)
        meta.addStretch(1)
        route = QLabel("记忆 → 索引 → 复盘")
        route.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 620;")
        meta.addWidget(route)
        v.addLayout(meta)
        v.addStretch(1)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            if self._source_rail:
                self._source_rail.set_active(active)
            self._refresh_style()

    def _refresh_style(self) -> None:
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor(_agent_accent(self._agent_id))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 44 if self._active else 28))
        painter.drawRoundedRect(rect.adjusted(1.5, 4.0, -1.5, 1.5), theme.RADIUS_LG, theme.RADIUS_LG)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10 if self._active else 6))
        material.setColorAt(0.36, _with_alpha(accent, 18 if self._active else 8))
        material.setColorAt(0.76, QColor(theme.BG_SURFACE if self._active else theme.BG_PANEL))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        border = QColor(theme.FOCUS_RING if self.hasFocus() else (theme.BORDER_HOT if self._active else theme.BORDER_SOFT))
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        top_light = QLinearGradient(QPointF(rect.left() + 14, rect.top()), QPointF(rect.right() - 14, rect.top()))
        top_light.setColorAt(0.0, _with_alpha(accent, 0))
        top_light.setColorAt(0.32, _with_alpha(accent, 46 if self._active else 20))
        top_light.setColorAt(0.64, QColor(255, 255, 255, 26 if self._active else 12))
        top_light.setColorAt(1.0, _with_alpha(theme.DEBT_RISK, 0))
        painter.setPen(QPen(QBrush(top_light), 1.0))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1.2), QPointF(rect.right() - 14, rect.top() + 1.2))

        painter.setPen(Qt.PenStyle.NoPen)
        side = QLinearGradient(QPointF(rect.left(), rect.top() + 17), QPointF(rect.left(), rect.bottom() - 17))
        side.setColorAt(0.0, _with_alpha(accent, 0))
        side.setColorAt(0.5, _with_alpha(accent, 102 if self._active else 30))
        side.setColorAt(1.0, _with_alpha(accent, 0))
        painter.setBrush(QBrush(side))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 17, 2, rect.height() - 34), 1, 1)

        painter.end()
        super().paintEvent(event)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._agent_id)
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in _ACTIVATION_KEYS:
            self.clicked.emit(self._agent_id)
            ev.accept()
            return
        super().keyPressEvent(ev)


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
        root.setContentsMargins(46, 28, 46, 26)
        root.setSpacing(14)
        root.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel("复盘你的 AI 项目")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        title.setMaximumHeight(34)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 700; "
            f"font-family: {theme.FONT_UI};"
        )
        root.addWidget(title)

        subtitle = QLabel("从 agent 记忆里找回项目、知识负债和下一节课")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        subtitle.setMaximumHeight(22)
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px;")
        root.addWidget(subtitle)

        # 卡片横排
        self._cards_row = QHBoxLayout()
        self._cards_row.setSpacing(12)
        self._cards_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addLayout(self._cards_row)

        self._diagnosis = DiagnosisPanel()
        self._diagnosis.clicked.connect(self.project_selected.emit)
        root.addWidget(self._diagnosis)

        self._empty_state = EmptyMemoryPanel()
        root.addWidget(self._empty_state)

        # 分隔提示
        self._section_label = QLabel("")
        self._section_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; margin-top: 8px;"
        )
        root.addWidget(self._section_label)
        self._section_label.hide()

        # 项目列表 (滚动)
        self._project_list = QListWidget()
        self._project_list.setSpacing(10)
        self._project_list.setFrameShape(QFrame.Shape.NoFrame)
        self._project_list.setMaximumHeight(320)
        self._project_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._project_list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; padding: 2px; }}"
            f"QListWidget::item {{ background: transparent; border: none; }}"
            f"QListWidget::item:selected {{ background: transparent; }}"
            f"QListWidget QScrollBar:vertical {{ background: transparent; width: 8px; margin: 6px 1px 6px 1px; }}"
            f"QListWidget QScrollBar::handle:vertical {{ background: rgba(255,255,255,42); "
            f"border-radius: 4px; min-height: 34px; }}"
            f"QListWidget QScrollBar::handle:vertical:hover {{ background: rgba(255,255,255,66); }}"
            f"QListWidget QScrollBar::add-line:vertical, QListWidget QScrollBar::sub-line:vertical {{ height: 0px; }}"
            f"QListWidget QScrollBar::add-page:vertical, QListWidget QScrollBar::sub-page:vertical {{ background: transparent; }}"
        )
        # 单击即进 (用户偏好: 选了 agent 后再点项目直接打开, 不要双击)
        self._project_list.itemClicked.connect(self._on_project_activated)
        root.addWidget(self._project_list)
        self._project_list.hide()

        root.addStretch(1)

        # 兜底拖文件夹提示
        self._drop_signal = ProjectIntakeSignal(compact=True, active=True)
        root.addWidget(self._drop_signal)

    # ---------- 数据 ----------

    def set_agents(self, agents: list[AgentInfo]) -> None:
        self._agents = {a.id: a for a in agents}
        self._project_indexes.clear()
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
        elif agents:
            self._on_card_clicked(agents[0].id)
        else:
            self._diagnosis.hide()
            self._section_label.hide()
            self._project_list.hide()
            self._empty_state.set_message(
                "把 AI 开发痕迹接入可复盘路线",
                "可以直接拖入一个项目文件夹；等 Claude Code、Codex 或编辑器记录出现后，这里会自动整理复盘入口。",
                "本机扫描完成 · 等待项目记忆或本地文件夹",
            )
            self._empty_state.show()

    def _on_card_clicked(self, agent_id: str) -> None:
        if agent_id not in self._agents:
            return
        self._active_id = agent_id
        for aid, card in self._cards.items():
            card.set_active(aid == agent_id)
        a = self._agents[agent_id]
        first_project = a.projects[0] if a.projects else None
        self._diagnosis.set_project(first_project, self._index_for(first_project) if first_project else None)
        if first_project:
            self._empty_state.hide()
        else:
            self._diagnosis.hide()
            self._empty_state.set_message(
                f"接入 {a.name} 的可复盘路线",
                self._empty_message(a.id, a.name),
                "等待 agent 记忆 · 也可以直接拖入项目文件夹",
            )
            self._empty_state.show()
        other_projects = [
            p for p in a.projects
            if first_project is None or p.path != first_project.path
        ]
        self._section_label.setText(
            f"<span style='color:{theme.FG}; font-weight:650'>{a.name}</span>"
            f"<span style='color:{theme.FG_DIM}'> 的其他复盘线索 ({len(other_projects)})</span>"
        )
        self._section_label.setTextFormat(Qt.TextFormat.RichText)
        self._project_list.clear()
        if not a.projects:
            self._section_label.hide()
            self._project_list.hide()
            return
        if not other_projects:
            self._section_label.hide()
            self._project_list.hide()
            return
        self._section_label.show()
        self._project_list.show()
        for p in other_projects:
            idx = self._index_for(p)
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 164))
            item.setData(Qt.ItemDataRole.UserRole, (a.id, p))
            item.setToolTip(p.path)
            self._project_list.addItem(item)
            card = ProjectCard(p, idx, compact_row=True)
            card.clicked.connect(lambda item=item: self._on_project_activated(item))
            self._project_list.setItemWidget(item, card)

    def _empty_message(self, agent_id: str, agent_name: str) -> str:
        if agent_id == "hermes":
            return (
                "Hermes session 里没扫到指向真实项目文件夹的路径.\n"
                "(只看最近 150 个 session, 旧的没扫. 你也可以直接拖项目文件夹进来.)"
            )
        return f"{agent_name} 还没找到可复盘的项目 — 直接拖个文件夹进来也行."

    def _format_project(self, p: AgentProject) -> str:
        date = p.last_active[:10] if p.last_active else "?"
        idx = self._index_for(p)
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

    def _index_for(self, p: AgentProject) -> dict:
        idx = self._project_indexes.get(p.path)
        if idx is None:
            idx = project_namer.build_local_project_index(p.path)
            self._project_indexes[p.path] = idx
        return idx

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

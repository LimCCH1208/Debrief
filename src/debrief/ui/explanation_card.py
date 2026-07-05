"""Concept expansion card shown after a line-level explanation."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from .icon_loader import load_icon


_BUTTONS = [
    ("principle", "原理", "看底层机制、调用栈和 Python 实现", "book", theme.ACCENT),
    ("alternatives", "替代写法", "比较 2-3 种等价写法和取舍", "git-compare", theme.ACCENT_MINT),
    ("if_not", "不这么写", "推演潜在风险和 AI 当时的选择原因", "alert-triangle", theme.ACCENT_AMBER),
]


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class _ExpansionPathRail(QWidget):
    """Small static rail showing which explanation branches are already opened."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._completed: set[str] = set()
        self.setMinimumHeight(22)
        self.setMaximumHeight(24)
        self.setAccessibleName("概念展开进度")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(220, 22)

    def set_completed(self, completed: set[str]) -> None:
        self._completed = set(completed)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2.5, 3.5, -2.5, -3.5)
        if rect.width() <= 8:
            painter.end()
            return

        left = rect.left() + 8
        right = rect.right() - 8
        y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 25), 1.1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        node_count = len(_BUTTONS)
        for index, (key, _label, _tooltip, _icon, accent) in enumerate(_BUTTONS):
            x = left + (right - left) * index / max(1, node_count - 1)
            done = key in self._completed
            radius = 4.8 if done else 3.8
            glow = QLinearGradient(QPointF(x - radius, y - radius), QPointF(x + radius, y + radius))
            glow.setColorAt(0, QColor(255, 255, 255, 52 if done else 24))
            glow.setColorAt(0.52, _alpha(accent, 118 if done else 56))
            glow.setColorAt(1, QColor(0, 0, 0, 56))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(x + 1, y + 1.2), radius + 1.5, radius + 1.5)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(QPointF(x, y), radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(accent, 112 if done else 58), 1))
            painter.drawEllipse(QPointF(x, y), radius, radius)
        painter.end()


class ExplanationCard(QFrame):
    """嵌入 chat_panel 底部的 3 按钮卡片. 不参与流式渲染."""

    expansion_requested = Signal(str)  # 参数: "principle" / "alternatives" / "if_not"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._completed: set[str] = set()
        self._build()

    def _build(self) -> None:
        self.setAccessibleName("概念展开面板")
        self.setStyleSheet(
            f"ExplanationCard {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 10)
        v.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(2)
        title = QLabel("继续拆解这一行")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 700;")
        hint = QLabel("按需展开概念、写法和风险，不打断当前上下文")
        hint.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        text_box.addWidget(title)
        text_box.addWidget(hint)
        top.addLayout(text_box, 1)

        self._progress_label = QLabel("0/3")
        self._progress_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._progress_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; font-weight: 650;")
        top.addWidget(self._progress_label)
        v.addLayout(top)

        self._rail = _ExpansionPathRail()
        v.addWidget(self._rail)

        row = QHBoxLayout()
        row.setSpacing(8)
        for key, label, tooltip, svg_name, accent_color in _BUTTONS:
            btn = QPushButton(label)
            btn.setObjectName("ExpansionChoice")
            btn.setAccessibleName(f"展开{label}")
            btn.setToolTip(tooltip)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            try:
                btn.setIcon(load_icon(svg_name, 14, accent_color))
            except Exception:
                pass
            btn.setMinimumHeight(36)
            btn.setStyleSheet(
                f"QPushButton#ExpansionChoice {{ background: {theme.BG_ELEVATED}; color: {theme.FG}; "
                f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; "
                f"padding: 7px 11px; font-size: 12px; font-weight: 600; text-align: left; }}"
                f"QPushButton#ExpansionChoice:hover {{ background: {theme.BG_HOVER}; "
                f"border: 1px solid {_alpha(accent_color, 120).name(QColor.NameFormat.HexArgb)}; }}"
                f"QPushButton#ExpansionChoice:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
                f"QPushButton#ExpansionChoice:disabled {{ color: {theme.FG_FAINT}; "
                f"background: rgba(255,255,255,8); border: 1px solid {theme.BORDER_SOFT}; }}"
            )
            btn.clicked.connect(lambda _checked=False, k=key: self._on_clicked(k))
            row.addWidget(btn, 1)
            self._buttons[key] = btn
        v.addLayout(row)
        self._sync_progress()

    def _on_clicked(self, kind: str) -> None:
        btn = self._buttons.get(kind)
        if btn is None or not btn.isEnabled():
            return
        btn.setEnabled(False)
        self._completed.add(kind)
        btn.setText(f"已展开 · {btn.text()}")
        try:
            btn.setIcon(load_icon("check", 14, theme.ACCENT_MINT))
        except Exception:
            pass
        self._sync_progress()
        self.expansion_requested.emit(kind)
        if len(self._completed) == len(_BUTTONS):
            self.setStyleSheet(
                f"ExplanationCard {{ background: rgba(255,255,255,9); "
                f"border: 1px solid {theme.BORDER_SOFT}; "
                f"border-radius: {theme.RADIUS_LG}px; }}"
                "QLabel { background: transparent; }"
            )

    def disable_all(self) -> None:
        """切换文件 / 用户重新点行时, 锁死老卡片防止误触发."""
        for b in self._buttons.values():
            b.setEnabled(False)

    def completed_count(self) -> int:
        return len(self._completed)

    def _sync_progress(self) -> None:
        self._progress_label.setText(f"{len(self._completed)}/{len(_BUTTONS)}")
        self._rail.set_completed(self._completed)

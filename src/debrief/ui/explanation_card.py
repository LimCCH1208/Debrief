"""Step 2 Part B: 3 按钮 "渐进揭示" 卡片.

锚点流完后, chat_panel 在末尾插入一个 ExplanationCard.
用户点 [原理] / [替代写法] / [如果不这么写] 任意按钮 →
emit `expansion_requested("principle" | "alternatives" | "if_not")`.
点过的按钮自动 disabled, 三个都点完后卡片整体淡灰.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import theme
from .icon_loader import load_icon


# Workflow B+: 每个按钮配 (key, label, tooltip, svg_icon, accent_color)
# 左 3px 竖线 + 各自 SVG 给 3 个按钮加视觉区分 (原理蓝 / 替代橙 / 如果不红)
_BUTTONS = [
    ("principle",    "原理",       "讲底层机制 / 调用栈 / Python 实现",
     "book",          theme.ACCENT),
    ("alternatives", "替代写法",   "给 2-3 种等价写法, 标代价",
     "git-compare",   theme.STATUS_LEARNING),  # 暖橙
    ("if_not",       "如果不这么写", "推断 AI 当时为什么这么选",
     "alert-triangle", "#f48771"),             # 软红
]


class ExplanationCard(QFrame):
    """嵌入 chat_panel 底部的 3 按钮卡片. 不参与流式渲染."""

    expansion_requested = Signal(str)  # 参数: "principle" / "alternatives" / "if_not"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._build()

    def _build(self) -> None:
        self.setStyleSheet(
            f"ExplanationCard {{ background: rgba(110,168,254,18); "
            f"border: 1px solid {theme.BORDER}; border-radius: 6px; padding: 6px; }}"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(6)

        hint = QLabel("想深挖? 点下面按钮按需展开:")
        hint.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        v.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(8)
        for key, label, tooltip, svg_name, accent_color in _BUTTONS:
            btn = QPushButton(label)
            btn.setToolTip(tooltip)
            btn.setCursor(self.cursor())
            # Workflow B+: 加 SVG icon (各自颜色) + 左 3px 竖线给按钮分类
            try:
                btn.setIcon(load_icon(svg_name, 14, accent_color))
            except Exception:
                pass
            btn.setStyleSheet(
                f"QPushButton {{ background: {theme.BG_PANEL}; color: {theme.FG}; "
                f"border: 1px solid {theme.BORDER}; "
                f"border-left: 3px solid {accent_color}; "
                f"border-radius: 4px; "
                f"padding: 6px 12px; font-size: 12px; text-align: left; }}"
                f"QPushButton:hover {{ background: rgba(110,168,254,30); "
                f"border: 1px solid {theme.BORDER_HOT}; "
                f"border-left: 3px solid {accent_color}; }}"
                f"QPushButton:disabled {{ color: {theme.FG_FAINT}; "
                f"background: rgba(120,120,128,18); "
                f"border-left: 3px solid {theme.FG_FAINT}; }}"
            )
            btn.clicked.connect(lambda _checked=False, k=key: self._on_clicked(k))
            row.addWidget(btn)
            self._buttons[key] = btn
        row.addStretch(1)
        v.addLayout(row)

    def _on_clicked(self, kind: str) -> None:
        btn = self._buttons.get(kind)
        if btn is None or not btn.isEnabled():
            return
        btn.setEnabled(False)
        self.expansion_requested.emit(kind)
        # 三个都用完整体灰一下, 提示"已经全展开"
        if all(not b.isEnabled() for b in self._buttons.values()):
            self.setStyleSheet(
                f"ExplanationCard {{ background: rgba(120,120,128,12); "
                f"border: 1px solid {theme.BORDER}; border-radius: 6px; padding: 6px; }}"
            )

    def disable_all(self) -> None:
        """切换文件 / 用户重新点行时, 锁死老卡片防止误触发."""
        for b in self._buttons.values():
            b.setEnabled(False)

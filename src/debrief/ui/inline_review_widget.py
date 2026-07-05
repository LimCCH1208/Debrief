"""Inline lesson review widget."""
from __future__ import annotations

import html
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout,
)

from . import theme
from .icon_loader import load_icon


def _mini_md_to_html(md: str) -> str:
    """Tiny markdown renderer used by lesson paragraph labels."""
    out = html.escape(md or "")
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    lines = []
    for raw in out.split("\n"):
        s = raw.rstrip()
        if s.lstrip().startswith("- "):
            lines.append(f"&bull; {s.lstrip()[2:]}")
        else:
            lines.append(s)
    return "<br/>".join(lines)


class _QuestionInput(QLineEdit):
    submitted = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.submitted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class InlineReviewWidget(QFrame):
    """A compact in-place question box plus streaming answer area."""

    submitted = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buffer: list[str] = []
        self.setObjectName("InlineReviewWidget")
        self.setAccessibleName("段落追问面板")
        self.setStyleSheet(
            f"QFrame#InlineReviewWidget {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}\n"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(9)

        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title = QLabel("段落追问")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        subtitle = QLabel("只围绕当前段落补齐理解，不切走学习现场")
        subtitle.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        self._status_label = QLabel("待提问")
        self._status_label.setObjectName("ReviewStatusPill")
        self._status_label.setAccessibleName("段落追问状态")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setMinimumWidth(72)
        self._status_label.setMaximumHeight(28)
        self._status_label.setStyleSheet(self._status_qss(theme.FG_FAINT, theme.BG_ELEVATED))
        header.addWidget(self._status_label, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._input = _QuestionInput()
        self._input.setAccessibleName("段落追问输入框")
        self._input.setPlaceholderText("哪里没懂？直接问这一段")
        self._input.setStyleSheet(
            f"QLineEdit {{ background: {theme.BG_EDITOR}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; "
            "padding: 7px 10px; selection-background-color: "
            f"{theme.ACCENT_DIM}; }}"
            f"QLineEdit:focus {{ border: 1px solid {theme.BORDER_HOT}; }}"
            f"QLineEdit:disabled {{ color: {theme.FG_FAINT}; background: {theme.BG_PANEL}; }}"
        )
        self._input.submitted.connect(self._on_submit)
        row.addWidget(self._input, 1)

        self._submit_btn = QPushButton("提问")
        self._submit_btn.setAccessibleName("提交段落追问")
        self._submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        try:
            self._submit_btn.setIcon(load_icon("message-circle", 14, "white"))
        except Exception:
            pass
        self._submit_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
        self._submit_btn.clicked.connect(self._on_submit)
        row.addWidget(self._submit_btn)

        self._cancel_btn = QPushButton("收起")
        self._cancel_btn.setAccessibleName("收起段落追问")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.setStyleSheet(theme.SECONDARY_BTN_QSS)
        self._cancel_btn.clicked.connect(self.cancelled.emit)
        row.addWidget(self._cancel_btn)
        layout.addLayout(row)

        self._answer_label = QLabel("回答会在这里形成一个短复盘")
        self._answer_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(self._answer_label)

        self._answer = QTextBrowser()
        self._answer.setAccessibleName("段落追问回答")
        self._answer.setOpenExternalLinks(True)
        self._answer.setMaximumHeight(260)
        self._answer.setVisible(False)
        self._answer.setStyleSheet(
            f"QTextBrowser {{ background: {theme.BG_PANEL}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 10px; }}"
        )
        layout.addWidget(self._answer)

    def _status_qss(self, color: str, background: str) -> str:
        return (
            f"color: {color}; background: {background}; "
            f"border: 1px solid #343840; border-radius: {theme.RADIUS_LG}px; "
            "padding: 4px 8px; font-size: 11px; font-weight: 600;"
        )

    def _set_status(self, text: str, color: str, background: str | None = None) -> None:
        self._status_label.setText(text)
        self._status_label.setStyleSheet(self._status_qss(color, background or theme.BG_ELEVATED))

    def _on_submit(self) -> None:
        question = self._input.text().strip()
        if not question:
            return
        self._buffer = []
        self._input.clear()
        self._input.setEnabled(False)
        self._submit_btn.setEnabled(False)
        self._submit_btn.setText("梳理中")
        self._set_status("生成中", theme.ACCENT)
        self._answer_label.setText("AI 正在把问题对齐到当前段落")
        self._answer.setVisible(True)
        self._answer.setPlainText("正在梳理这一段...")
        self.submitted.emit(question)

    def append_chunk(self, text: str) -> None:
        if not text:
            return
        self._buffer.append(text)
        self._set_status("回答中", theme.ACCENT)
        self._answer_label.setText("保持在当前段落内解释")
        self._answer.setPlainText("".join(self._buffer))
        self._answer.moveCursor(self._answer.textCursor().MoveOperation.End)

    def mark_done(self, full_text: str) -> None:
        final = full_text or "".join(self._buffer)
        self._answer.setPlainText(final.strip() or "(AI 这次没有生成回复)")
        self._input.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("继续问")
        self._set_status("可追问", theme.ACCENT_MINT)
        self._answer_label.setText("已生成段落复盘，可以继续追问")
        self._input.setPlaceholderText("继续追问这一段")
        self._input.setFocus()

    def append_error(self, message: str) -> None:
        self._answer.setVisible(True)
        self._set_status("失败", theme.GRADE_WRONG)
        self._answer_label.setText("这次没有完成，可以重试或切到右侧聊天")
        self._answer.setHtml(
            f"<div style='color:{theme.GRADE_WRONG}; font-weight:600;'>提问失败</div>"
            f"<div style='color:{theme.FG_DIM}; white-space:pre-wrap;'>"
            f"{html.escape(message or '未知错误')}</div>"
        )
        self._input.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("重试")
        self._input.setFocus()

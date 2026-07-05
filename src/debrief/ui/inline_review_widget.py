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
        self.setStyleSheet(
            f"QFrame {{ background: {theme.BG_EDITOR}; border: 1px solid {theme.BORDER}; "
            "border-radius: 6px; }\n"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        title = QLabel("在这一段里追问")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 600; "
            f"border-left: 2px solid {theme.ACCENT}; padding-left: 8px;"
        )
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(6)
        self._input = _QuestionInput()
        self._input.setPlaceholderText("哪里没懂？直接问这一段")
        self._input.setStyleSheet(
            f"QLineEdit {{ background: {theme.BG}; color: {theme.FG}; border: 1px solid {theme.BORDER}; "
            "border-radius: 4px; padding: 6px 9px; }}"
            f"QLineEdit:focus {{ border: 1px solid {theme.ACCENT}; }}"
        )
        self._input.submitted.connect(self._on_submit)
        row.addWidget(self._input, 1)

        self._submit_btn = QPushButton("提问")
        self._submit_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
        self._submit_btn.clicked.connect(self._on_submit)
        row.addWidget(self._submit_btn)

        cancel_btn = QPushButton("收起")
        cancel_btn.setStyleSheet(theme.SECONDARY_BTN_QSS)
        cancel_btn.clicked.connect(self.cancelled.emit)
        row.addWidget(cancel_btn)
        layout.addLayout(row)

        self._answer = QTextBrowser()
        self._answer.setOpenExternalLinks(True)
        self._answer.setMaximumHeight(260)
        self._answer.setVisible(False)
        self._answer.setStyleSheet(
            f"QTextBrowser {{ background: {theme.BG_PANEL}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER}; border-radius: 4px; padding: 8px; }}"
        )
        layout.addWidget(self._answer)

    def _on_submit(self) -> None:
        question = self._input.text().strip()
        if not question:
            return
        self._buffer = []
        self._input.clear()
        self._input.setEnabled(False)
        self._submit_btn.setEnabled(False)
        self._submit_btn.setText("思考中…")
        self._answer.setVisible(True)
        self._answer.setPlainText("AI 思考中...")
        self.submitted.emit(question)

    def append_chunk(self, text: str) -> None:
        if not text:
            return
        self._buffer.append(text)
        self._answer.setPlainText("".join(self._buffer))
        self._answer.moveCursor(self._answer.textCursor().MoveOperation.End)

    def mark_done(self, full_text: str) -> None:
        final = full_text or "".join(self._buffer)
        self._answer.setPlainText(final.strip() or "(AI 这次没有生成回复)")
        self._input.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("继续问")
        self._input.setPlaceholderText("继续追问这一段")
        self._input.setFocus()

    def append_error(self, message: str) -> None:
        self._answer.setVisible(True)
        self._answer.setHtml(
            f"<div style='color:{theme.GRADE_WRONG}; font-weight:600;'>提问失败</div>"
            f"<div style='color:{theme.FG_DIM}; white-space:pre-wrap;'>"
            f"{html.escape(message or '未知错误')}</div>"
        )
        self._input.setEnabled(True)
        self._submit_btn.setEnabled(True)
        self._submit_btn.setText("重试")
        self._input.setFocus()

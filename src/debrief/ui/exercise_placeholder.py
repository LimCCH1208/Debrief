"""v0.2 占位：练习区。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme


class ExercisePlaceholder(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"background: {theme.BG_PANEL};")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title = QLabel("练习区")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 13px; font-weight: 600;")
        sub = QLabel("v0.2 上线")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 12px; margin-top: 6px;")
        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addStretch(1)

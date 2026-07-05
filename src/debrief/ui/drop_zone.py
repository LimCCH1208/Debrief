"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .project_intake_signal import ProjectIntakeSignal


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"DropZone {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(46, 42, 46, 42)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(18)

        title = QLabel("拖入项目文件夹")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-size: 26px; color: {theme.FG}; font-family: {theme.FONT_UI}; "
            "font-weight: 750; background: transparent;"
        )

        hint = QLabel("把你想复盘的项目目录拖进窗口，debrief 会接入代码证据、知识负债和下一节课。")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMaximumWidth(620)
        hint.setStyleSheet(f"font-size: 13px; color: {theme.FG_DIM}; background: transparent;")

        self._signal = ProjectIntakeSignal(compact=False, active=True)
        self._signal.setMaximumWidth(760)

        chips = QHBoxLayout()
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(8)
        chips.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for text in ("本机项目", "代码证据", "AI 复盘", "练习固化"):
            chip = QLabel(text)
            chip.setStyleSheet(
                f"color: {theme.FG_DIM}; background: {theme.BG_SURFACE}; "
                f"border: 1px solid #34383F; border-radius: {theme.RADIUS_LG}px; "
                "padding: 5px 10px; font-size: 11px;"
            )
            chips.addWidget(chip)

        layout.addStretch(1)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self._signal)
        layout.addLayout(chips)
        layout.addStretch(2)

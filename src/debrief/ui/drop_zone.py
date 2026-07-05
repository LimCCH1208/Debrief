"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .icon_loader import load_pixmap


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Workflow B+: 顶部加 48px accent 色 book SVG (assets 里没 folder-open, book 是最近的)
        # 给纯文字加图形锚点; 失败时不显示, 不破坏布局
        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet("background: transparent;")
        try:
            pix = load_pixmap("book", 48, theme.ACCENT)
            if not pix.isNull():
                icon_label.setPixmap(pix)
        except Exception:
            pass

        title = QLabel("拖入项目文件夹")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-size: 16px; color: {theme.FG}; font-family: {theme.FONT_UI}; "
            f"font-weight: 600; margin-top: 12px;"
        )

        hint = QLabel("把你想复盘的项目目录拖进窗口任意位置")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(f"font-size: 12px; color: {theme.FG_DIM}; margin-top: 12px;")

        small = QLabel("debrief 不教你写代码——它陪你把已经写过的代码重新看一遍")
        small.setAlignment(Qt.AlignmentFlag.AlignCenter)
        small.setStyleSheet(f"font-size: 12px; color: {theme.FG_FAINT}; margin-top: 32px;")

        layout.addStretch(1)
        layout.addWidget(icon_label)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(small)
        layout.addStretch(2)

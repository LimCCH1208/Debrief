"""空状态下的拖入提示界面（零 onboarding 直接进入）。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from . import theme
from .project_intake_signal import ProjectIntakeSignal


class DropZone(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(False)
        self.setStyleSheet("DropZone { background: transparent; }")
        self.setAccessibleName("项目接入空状态")
        self.setAccessibleDescription("把项目文件夹拖入窗口后，本地代码会进入证据索引、复盘路径和练习固化")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(58, 50, 58, 50)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(16)

        eyebrow = QLabel("DEBRIEF / LOCAL PROJECT INTAKE")
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        eyebrow.setStyleSheet(
            f"font-size: 11px; color: {theme.ACCENT}; font-family: {theme.FONT_UI}; "
            "font-weight: 750; letter-spacing: 0px; background: transparent;"
        )

        title = QLabel("把项目拖进 debrief")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet(
            f"font-size: 31px; color: {theme.FG}; font-family: {theme.FONT_UI}; "
            "font-weight: 750; background: transparent;"
        )

        hint = QLabel("debrief 会在本地读取代码证据，生成知识负债复盘、下一节课和可练习的修复路径。")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMaximumWidth(660)
        hint.setStyleSheet(
            f"font-size: 14px; color: {theme.FG_DIM}; background: transparent; line-height: 150%;"
        )

        self._signal = ProjectIntakeSignal(compact=False, active=True)
        self._signal.setMaximumWidth(820)

        route = QLabel("本地项目  ->  代码证据  ->  AI 复盘  ->  练习固化")
        route.setAlignment(Qt.AlignmentFlag.AlignCenter)
        route.setStyleSheet(
            f"font-size: 11px; color: {theme.FG_FAINT}; font-family: {theme.FONT_UI}; "
            "font-weight: 650; background: transparent;"
        )

        layout.addStretch(1)
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self._signal)
        layout.addWidget(route)
        layout.addStretch(2)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor(theme.BG_DEEPEST))
        bg.setColorAt(0.46, QColor("#15181C"))
        bg.setColorAt(1.0, QColor("#101113"))
        painter.fillRect(rect, QBrush(bg))

        width = rect.width()
        height = rect.height()
        center_y = height * 0.53
        rail = QRectF(width * 0.11, center_y - 118, width * 0.78, 236)
        wash = QLinearGradient(rail.topLeft(), rail.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.34, QColor(126, 174, 211, 9))
        wash.setColorAt(0.68, QColor(255, 255, 255, 8))
        wash.setColorAt(1.0, QColor(182, 168, 137, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRoundedRect(rail, 18, 18)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 11), 1))
        for index in range(5):
            t = index / 4
            x = width * (0.16 + t * 0.68)
            painter.drawLine(QPointF(x, center_y - 146), QPointF(x + width * 0.045, center_y + 152))

        horizon = QLinearGradient(QPointF(width * 0.19, center_y + 114), QPointF(width * 0.81, center_y + 114))
        horizon.setColorAt(0.0, QColor(126, 174, 211, 0))
        horizon.setColorAt(0.5, QColor(126, 174, 211, 46))
        horizon.setColorAt(1.0, QColor(126, 174, 211, 0))
        painter.setPen(QPen(QBrush(horizon), 1))
        painter.drawLine(QPointF(width * 0.18, center_y + 114), QPointF(width * 0.82, center_y + 114))

        painter.end()
        super().paintEvent(event)

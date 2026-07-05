"""Fallback practice readiness surface."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class _PracticeReadinessSignal(QWidget):
    """Static readiness signal for the fallback practice surface."""

    _STEPS = (
        ("概念", theme.DEBT_PRIMARY),
        ("代码", theme.ACCENT),
        ("沙箱", theme.STATUS_MASTERED),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(58)
        self.setMaximumHeight(66)
        self.setAccessibleName("练习准备验证信号")
        self.setToolTip("概念、代码和隔离沙箱的练习准备状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(360, 62)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.48, _alpha(theme.DEBT_PRIMARY, 15))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        left = rect.left() + rect.width() * 0.16
        right = rect.right() - rect.width() * 0.16
        y = rect.center().y() - 3
        points = [QPointF(left + (right - left) * index / 2, y) for index in range(3)]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 44), 3))
        painter.drawLine(QPointF(left, y + 1.7), QPointF(right, y + 1.7))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, ((label, tone), point) in enumerate(zip(self._STEPS, points)):
            active = index == 1
            radius = 5.8 if active else 4.8
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 46 if active else 28))
            node.setColorAt(0.48, _alpha(tone, 106 if active else 76))
            node.setColorAt(1.0, QColor(0, 0, 0, 52))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1.0, point.y() + 1.8), radius + 1.8, radius + 1.8)
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 112 if active else 76), 1))
            painter.drawEllipse(point, radius, radius)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 26, rect.bottom() - 16, 52, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        painter.end()


class _ReadinessRow(QFrame):
    def __init__(self, label: str, value: str, tone: str, parent=None):
        super().__init__(parent)
        self.setObjectName("ReadinessRow")
        self.setStyleSheet(
            f"QFrame#ReadinessRow {{ background: {theme.BG_PANEL}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_MD}px; }}"
            "QLabel { background: transparent; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(8)

        left = QLabel(label)
        left.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        right = QLabel(value)
        right.setWordWrap(True)
        right.setStyleSheet(f"color: {tone}; font-size: 11px; font-weight: 650;")
        layout.addWidget(left)
        layout.addStretch(1)
        layout.addWidget(right, 2)


class ExercisePlaceholder(QWidget):
    """Static fallback shown before the full practice console is attached."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证准备状态")
        self.setStyleSheet(f"background: {theme.BG_PANEL};")

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(0)
        root.addStretch(1)

        self._card = QFrame()
        self._card.setObjectName("ExerciseReadinessCard")
        self._card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._card.setMinimumHeight(236)
        self._card.setMaximumHeight(280)
        self._card.setStyleSheet(
            f"QFrame#ExerciseReadinessCard {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(16, 15, 16, 15)
        card_layout.setSpacing(9)

        eyebrow = QLabel("练习验证")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700;")
        card_layout.addWidget(eyebrow)

        self._title = QLabel("等待可练习的概念")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 16px; font-weight: 750;")
        card_layout.addWidget(self._title)

        self._body = QLabel("完成一次代码复盘或打开课程后，这里会变成可运行的 Python 验证台。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        card_layout.addWidget(self._body)

        self._signal = _PracticeReadinessSignal()
        card_layout.addWidget(self._signal)

        for label, value, tone in (
            ("输入", "等待课程概念", theme.DEBT_PRIMARY),
            ("运行", "Python -I · 5s 沙箱", theme.ACCENT),
            ("输出", "结果会沉淀为复盘证据", theme.STATUS_MASTERED),
        ):
            card_layout.addWidget(_ReadinessRow(label, value, tone))

        self._detail = QLabel("概念 → 代码 → 沙箱 · 准备开始练习")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            f"border-top: 1px solid {theme.BORDER_SOFT}; padding-top: 8px;"
        )
        card_layout.addWidget(self._detail)

        root.addWidget(self._card)
        root.addStretch(1)

"""Fallback practice readiness surface."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class _PracticeReadinessSignal(QWidget):
    """Static readiness signal for the fallback practice surface."""

    _STEPS = (
        ("概念", "代码证据", "沙箱结果"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(104)
        self.setMaximumHeight(118)
        self.setAccessibleName("练习验证网页式预览")
        self.setAccessibleDescription("概念、代码证据和沙箱结果会被连接成一条练习验证路径")
        self.setToolTip("概念、代码证据和沙箱结果的练习验证路径")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(420, 108)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.38, _alpha(theme.ACCENT, 16))
        material.setColorAt(0.72, QColor(21, 24, 28, 230))
        material.setColorAt(1.0, QColor(0, 0, 0, 22))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.9))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(4, 4, -4, -4), theme.RADIUS_MD, theme.RADIUS_MD)
        painter.setClipPath(clip)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.65))
        for i in range(1, 5):
            x = rect.left() + rect.width() * i / 5
            painter.drawLine(QPointF(x, rect.top() + 12), QPointF(x, rect.bottom() - 12))
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.65))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 14), QPointF(rect.right() - 16, rect.top() + 14))
        painter.restore()

        concept = QRectF(rect.left() + 18, rect.top() + 28, rect.width() * 0.26, 42)
        code = QRectF(rect.center().x() - rect.width() * 0.16, rect.top() + 20, rect.width() * 0.32, 54)
        result = QRectF(rect.right() - rect.width() * 0.30 - 18, rect.top() + 32, rect.width() * 0.30, 38)

        def panel(path_rect: QRectF, tone: str, alpha: int) -> None:
            panel_gradient = QLinearGradient(path_rect.topLeft(), path_rect.bottomRight())
            panel_gradient.setColorAt(0.0, QColor(255, 255, 255, 12))
            panel_gradient.setColorAt(0.52, _alpha(tone, alpha))
            panel_gradient.setColorAt(1.0, QColor(0, 0, 0, 36))
            painter.setPen(QPen(_alpha(tone, 72), 0.8))
            painter.setBrush(QBrush(panel_gradient))
            painter.drawRoundedRect(path_rect, theme.RADIUS_MD, theme.RADIUS_MD)

        panel(concept, theme.DEBT_PRIMARY, 18)
        panel(code, theme.ACCENT, 28)
        panel(result, theme.STATUS_MASTERED, 18)

        curve = QPainterPath(QPointF(concept.right() - 4, concept.center().y()))
        curve.cubicTo(
            QPointF(code.left() - 22, concept.center().y() - 28),
            QPointF(code.left() - 22, code.center().y()),
            QPointF(code.left(), code.center().y()),
        )
        curve.cubicTo(
            QPointF(code.right() + 24, code.center().y()),
            QPointF(result.left() - 20, result.center().y() + 22),
            QPointF(result.left(), result.center().y()),
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(theme.ACCENT, 96), 1.15))
        painter.drawPath(curve)

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(concept.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "概念")
        painter.drawText(result.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "结果")
        painter.setPen(QColor(theme.FG))
        painter.drawText(concept.adjusted(9, 20, -8, -6), Qt.AlignmentFlag.AlignLeft, "等待接入")
        painter.drawText(result.adjusted(9, 20, -8, -6), Qt.AlignmentFlag.AlignLeft, "复盘证据")

        code_font = QFont("Menlo", 7)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(code.adjusted(10, 8, -10, -32), Qt.AlignmentFlag.AlignLeft, "python -I")
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(code.adjusted(10, 24, -10, -18), Qt.AlignmentFlag.AlignLeft, "assert ok")
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(code.adjusted(10, 38, -10, -4), Qt.AlignmentFlag.AlignLeft, "5s sandbox")

        painter.end()


class ExercisePlaceholder(QWidget):
    """Static fallback shown before the full practice console is attached."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证准备状态")
        self.setAccessibleDescription("打开课程或完成复盘后生成可运行的 Python 沙箱验证题")
        self.setStyleSheet(f"background: {theme.BG_PANEL};")

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(0)
        root.addStretch(1)

        self._card = QFrame()
        self._card.setObjectName("ExerciseReadinessCard")
        self._card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._card.setAccessibleName("练习验证网页式待接入卡")
        self._card.setMinimumHeight(276)
        self._card.setMaximumHeight(318)
        self._card.setStyleSheet(
            f"QFrame#ExerciseReadinessCard {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(18, 17, 18, 16)
        card_layout.setSpacing(10)

        eyebrow = QLabel("Practice validation")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700;")
        card_layout.addWidget(eyebrow)

        self._title = QLabel("把概念变成可运行练习")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 18px; font-weight: 780;")
        card_layout.addWidget(self._title)

        self._body = QLabel("打开课程后，debrief 会把代码证据改写成 5 秒 Python 沙箱验证题。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        card_layout.addWidget(self._body)

        self._signal = _PracticeReadinessSignal()
        card_layout.addWidget(self._signal)

        self._detail = QLabel("概念 → 代码证据 → 沙箱结果 · 等待课程接入")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            f"border-top: 1px solid {theme.BORDER_SOFT}; padding-top: 8px;"
        )
        card_layout.addWidget(self._detail)

        root.addWidget(self._card)
        root.addStretch(1)

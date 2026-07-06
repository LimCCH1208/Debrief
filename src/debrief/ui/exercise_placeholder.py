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

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(122)
        self.setMaximumHeight(136)
        self.setAccessibleName("练习验证实验台预览")
        self.setAccessibleDescription("概念、代码证据、隔离沙箱和验证结果会被连接成一条练习实验路径")
        self.setToolTip("概念、代码证据、隔离沙箱和验证结果的练习实验路径")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(500, 128)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 12))
        material.setColorAt(0.32, _alpha(theme.ACCENT, 18))
        material.setColorAt(0.68, QColor(21, 24, 28, 226))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.9))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect.adjusted(4, 4, -4, -4), theme.RADIUS_MD, theme.RADIUS_MD)
        painter.setClipPath(clip)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.65))
        vanish = QPointF(rect.center().x(), rect.top() + 18)
        floor = QRectF(rect.left() + 16, rect.bottom() - 32, rect.width() - 32, 17)
        for row in range(3):
            y = floor.top() + floor.height() * row / 2
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))
        for i in range(7):
            t = i / 6
            x = floor.left() + floor.width() * t
            painter.drawLine(QPointF(x, floor.bottom()), vanish)
        header_grad = QLinearGradient(QPointF(rect.left() + 16, rect.top() + 16), QPointF(rect.right() - 16, rect.top() + 16))
        header_grad.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        header_grad.setColorAt(0.50, _alpha(theme.ACCENT, 42))
        header_grad.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(QPen(QBrush(header_grad), 0.9))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 16), QPointF(rect.right() - 16, rect.top() + 16))
        painter.restore()

        concept = QRectF(rect.left() + 20, rect.top() + 36, rect.width() * 0.20, 46)
        code = QRectF(rect.center().x() - rect.width() * 0.20, rect.top() + 27, rect.width() * 0.30, 60)
        sandbox = QRectF(rect.right() - rect.width() * 0.38, rect.top() + 34, rect.width() * 0.18, 48)
        result = QRectF(rect.right() - rect.width() * 0.18 - 20, rect.top() + 40, rect.width() * 0.18, 40)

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
        panel(sandbox, theme.DEBT_PRIMARY, 20)
        panel(result, theme.STATUS_MASTERED, 20)

        curve = QPainterPath(QPointF(concept.right() - 4, concept.center().y()))
        curve.cubicTo(
            QPointF(code.left() - 18, concept.center().y() - 26),
            QPointF(code.left() - 18, code.center().y()),
            QPointF(code.left(), code.center().y()),
        )
        curve.cubicTo(
            QPointF(code.right() + 26, code.center().y()),
            QPointF(sandbox.left() - 16, sandbox.center().y() + 18),
            QPointF(sandbox.left(), sandbox.center().y()),
        )
        curve.cubicTo(
            QPointF(sandbox.right() + 18, sandbox.center().y() - 16),
            QPointF(result.left() - 16, result.center().y()),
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
        painter.drawText(sandbox.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "沙箱")
        painter.drawText(result.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "结果")
        painter.setPen(QColor(theme.FG))
        painter.drawText(concept.adjusted(9, 20, -8, -6), Qt.AlignmentFlag.AlignLeft, "等待接入")
        painter.drawText(sandbox.adjusted(9, 20, -8, -6), Qt.AlignmentFlag.AlignLeft, "隔离运行")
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

        route_font = QFont()
        route_font.setPointSize(7)
        route_font.setBold(True)
        painter.setFont(route_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 18, rect.bottom() - 20, rect.width() - 36, 12),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "CONCEPT -> CODE EVIDENCE -> ISOLATED PROOF",
        )

        painter.end()


class ExercisePlaceholder(QWidget):
    """Static fallback shown before the full practice console is attached."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证准备状态")
        self.setAccessibleDescription("打开课程后，概念、代码证据和隔离沙箱会进入练习验证实验台")
        self.setAutoFillBackground(False)
        self.setStyleSheet("ExercisePlaceholder { background: transparent; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 22)
        root.setSpacing(0)
        root.addStretch(1)

        self._card = QFrame()
        self._card.setObjectName("ExerciseReadinessCard")
        self._card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._card.setAccessibleName("练习验证实验台待接入卡")
        self._card.setMaximumWidth(760)
        self._card.setMinimumHeight(316)
        self._card.setMaximumHeight(356)
        self._card.setStyleSheet(
            f"QFrame#ExerciseReadinessCard {{ background: rgba(32,35,40,218); "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
            "QLabel { background: transparent; }"
        )

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(20, 18, 20, 17)
        card_layout.setSpacing(11)

        eyebrow = QLabel("PRACTICE LAB / ISOLATED PROOF")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 10px; font-weight: 700;")
        card_layout.addWidget(eyebrow)

        self._title = QLabel("把概念送进练习实验台")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 22px; font-weight: 780;")
        card_layout.addWidget(self._title)

        self._body = QLabel("打开课程后，debrief 会把代码证据改写成可运行的小验证，在隔离 Python 沙箱里证明你真的会了。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        card_layout.addWidget(self._body)

        self._signal = _PracticeReadinessSignal()
        card_layout.addWidget(self._signal)

        self._detail = QLabel("概念 -> 代码证据 -> 隔离沙箱 -> 验证结果 · 等待课程接入")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            f"border-top: 1px solid {theme.BORDER_SOFT}; padding-top: 8px;"
        )
        card_layout.addWidget(self._detail)

        root.addWidget(self._card, 0, Qt.AlignmentFlag.AlignCenter)
        root.addStretch(1)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor(theme.BG_DEEPEST))
        bg.setColorAt(0.46, QColor("#171A1E"))
        bg.setColorAt(1.0, QColor("#101113"))
        painter.fillRect(rect, QBrush(bg))

        width = rect.width()
        height = rect.height()
        center_y = height * 0.52
        band = QRectF(width * 0.08, center_y - 126, width * 0.84, 252)
        wash = QLinearGradient(band.topLeft(), band.topRight())
        wash.setColorAt(0.0, QColor(126, 174, 211, 0))
        wash.setColorAt(0.42, QColor(126, 174, 211, 10))
        wash.setColorAt(0.70, QColor(255, 255, 255, 7))
        wash.setColorAt(1.0, QColor(134, 181, 167, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRoundedRect(band, 18, 18)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.8))
        for index in range(6):
            t = index / 5
            x = width * (0.12 + t * 0.76)
            painter.drawLine(QPointF(x, center_y - 154), QPointF(x + width * 0.04, center_y + 158))

        horizon = QLinearGradient(QPointF(width * 0.18, center_y + 116), QPointF(width * 0.82, center_y + 116))
        horizon.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        horizon.setColorAt(0.5, _alpha(theme.ACCENT, 42))
        horizon.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(QPen(QBrush(horizon), 1))
        painter.drawLine(QPointF(width * 0.18, center_y + 116), QPointF(width * 0.82, center_y + 116))

        painter.end()
        super().paintEvent(event)

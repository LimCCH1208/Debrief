"""Fallback practice readiness surface."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 12,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(2, signal_alpha // 3)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 4)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.56))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(5, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 2)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 1.0, max(1.0, rect.height() - 26))
    )


class _PracticeReadinessSignal(QWidget):
    """Readiness signal for the fallback practice surface."""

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

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_readiness_motion(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)
        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 4))
        field.setColorAt(0.50, QColor(255, 255, 255, 0))
        field.setColorAt(1.0, _alpha(theme.ACCENT, 5))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=10)

        left = rect.left() + 38
        right = rect.right() - 38
        y = rect.center().y() + 3
        route_pen = QLinearGradient(QPointF(left, y), QPointF(right, y))
        route_pen.setColorAt(0.0, _alpha(theme.FG, 24))
        route_pen.setColorAt(0.48, _alpha(theme.ACCENT, 82))
        route_pen.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 58))
        painter.setPen(QPen(QBrush(route_pen), 0.86))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        ratios = (0.0, 0.38, 0.72, 1.0)
        labels = (("CONCEPT", "待接入"), ("CODE", "代码证据"), ("SANDBOX", "隔离验证"), ("PROOF", "结果回写"))
        points = [QPointF(left + (right - left) * ratio, y) for ratio in ratios]

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        for index, (point, (code, label)) in enumerate(zip(points, labels, strict=True)):
            active = index == 1
            tone = theme.ACCENT if active else theme.STATUS_MASTERED if index == 3 else theme.FG_DIM
            _paint_signal_pixel(painter, point, 3.6 if active else 2.4, _alpha(tone, 174 if active else 92))
            painter.setPen(_alpha(tone, 220 if active else 154))
            painter.drawText(
                QRectF(point.x() - 48, y - 31, 96, 12),
                Qt.AlignmentFlag.AlignCenter,
                code,
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 48, y + 10, 96, 13),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

        code_font = QFont("Menlo", 7)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(QColor(theme.FG))
        code_x = points[1].x()
        painter.drawText(QRectF(code_x - 70, rect.top() + 8, 140, 12), Qt.AlignmentFlag.AlignCenter, "python -I")
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(QRectF(code_x - 70, rect.top() + 20, 140, 12), Qt.AlignmentFlag.AlignCenter, "assert repair.ok()")

        painter.end()


class _PracticeReadinessField(QFrame):
    """Open readiness band that carries the practice preview."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent; border: none; QLabel { background: transparent; }")

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_readiness_band(self) -> bool:
        return True

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(840, 268)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 1))
        wash.setColorAt(0.54, _alpha(theme.ACCENT, 4))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect)

        edge = QLinearGradient(rect.topLeft(), rect.topRight())
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.12, QColor(255, 255, 255, 16))
        edge.setColorAt(0.78, _alpha(theme.ACCENT, 7))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(edge), 0.6))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.end()


class ExercisePlaceholder(QWidget):
    """Fallback shown before the full practice console is attached."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("练习验证准备状态")
        self.setAccessibleDescription("打开复盘路线中的练习节点后，代码证据会进入隔离沙箱完成验证")
        self.setAutoFillBackground(False)
        self.setStyleSheet("ExercisePlaceholder { background: transparent; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(44, 44, 44, 40)
        root.setSpacing(0)
        root.addStretch(1)

        self._readiness_field = _PracticeReadinessField()
        self._readiness_field.setObjectName("ExerciseReadinessField")
        self._readiness_field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._readiness_field.setAccessibleName("练习验证实验台待接入场")
        self._readiness_field.setMaximumWidth(10_000)
        self._readiness_field.setMinimumHeight(252)
        self._readiness_field.setMaximumHeight(286)

        field_layout = QVBoxLayout(self._readiness_field)
        field_layout.setContentsMargins(18, 14, 18, 14)
        field_layout.setSpacing(11)

        eyebrow = QLabel("PRACTICE LAB / ISOLATED PROOF")
        eyebrow.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 700; "
            f"font-family: {theme.FONT_MONO}; letter-spacing: 0px;"
        )
        field_layout.addWidget(eyebrow)

        self._title = QLabel("用代码验证项目概念")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 21px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        field_layout.addWidget(self._title)

        self._body = QLabel(
            "打开复盘路线里的练习节点后，debrief 会把项目代码改写成一个可运行的小验证，"
            "放进隔离 Python 沙箱里检查结果。"
        )
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        field_layout.addWidget(self._body)

        self._signal = _PracticeReadinessSignal()
        field_layout.addWidget(self._signal)

        self._detail = QLabel("等待复盘路线中的练习节点")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            "padding-top: 8px;"
        )
        field_layout.addWidget(self._detail)

        root.addWidget(self._readiness_field)
        root.addStretch(1)

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_readiness_motion(self) -> bool:
        return False

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG))
        painter.end()
        super().paintEvent(event)

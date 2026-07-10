"""Fallback practice readiness surface."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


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


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = theme.FG_DIM,
    alpha: int = 66,
    span: float = 18.0,
    inset: float = 7.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(color, alpha), 0.64))
    left = rect.left() + inset
    right = rect.right() - inset
    top = rect.top() + inset
    bottom = rect.bottom() - inset
    for sx, ex, y in (
        (left, left + span, top),
        (right, right - span, top),
        (left, left + span, bottom),
        (right, right - span, bottom),
    ):
        painter.drawLine(QPointF(sx, y), QPointF(ex, y))
    for x, sy, ey in (
        (left, top, top + span),
        (right, top, top + span),
        (left, bottom, bottom - span),
        (right, bottom, bottom - span),
    ):
        painter.drawLine(QPointF(x, sy), QPointF(x, ey))
    painter.restore()


def _paint_source_port(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    show_lane: bool = True,
    tone: str | QColor = theme.FG,
) -> None:
    intensity = 1.0 if active else 0.46
    tone_color = _alpha(tone, int(44 + intensity * 78))

    field = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, int(3 + intensity * 8)))
    field.setColorAt(0.52, _alpha(tone, int(2 + intensity * 10)))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(field))
    painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(tone_color, 0.64 if active else 0.52))
    corner = min(7.0, rect.width() * 0.22, rect.height() * 0.34)
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))

    if show_lane:
        painter.setPen(QPen(_alpha(theme.FG, int(12 + intensity * 24)), 0.46))
        painter.drawLine(QPointF(rect.left() + 7.0, rect.center().y()), QPointF(rect.right() - 7.0, rect.center().y()))
    _paint_signal_pixel(painter, rect.center(), 2.2 if active else 1.6, _alpha(theme.FG, int(76 + intensity * 88)))


class _PracticeReadinessSignal(QWidget):
    """Readiness signal for the fallback practice surface."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setMinimumHeight(122)
        self.setMaximumHeight(136)
        self.setAccessibleName("练习验证实验台预览")
        self.setAccessibleDescription("概念、代码证据、隔离沙箱和验证结果会被连接成一条练习实验路径")
        self.setToolTip("概念、代码证据、隔离沙箱和验证结果的练习实验路径")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(500, 128)

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_readiness_motion(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 4))
        field.setColorAt(0.50, QColor(255, 255, 255, 0))
        field.setColorAt(1.0, _alpha(theme.ACCENT, 5))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=10)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(14.0, 10.0, -14.0, -10.0),
            phase + 0.17,
            density=8,
            tone=theme.ACCENT,
            signal_alpha=5,
        )
        if rect.width() > 320:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 58.0, rect.top() + 14.0, 28.0, 23.0),
                phase + 0.41,
                tone=theme.FG_DIM,
                alpha=5,
            )

        painter.save()
        clip = QPainterPath()
        clip.addRect(rect.adjusted(3, 3, -3, -3))
        painter.setClipPath(clip)
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.54))
        for row in range(3):
            y = rect.top() + 28 + row * 29
            painter.drawLine(QPointF(rect.left() + 18, y), QPointF(rect.right() - 18, y))
        for index, x_ratio in enumerate((0.08, 0.18, 0.31, 0.47, 0.66, 0.82, 0.93)):
            x = rect.left() + rect.width() * x_ratio
            y = rect.top() + 17 + ((index * 19) % 84)
            _paint_signal_pixel(painter, QPointF(x, y), 1.3, QColor(255, 255, 255, 16 + (index % 3) * 7))
        header_scan = QLinearGradient(
            QPointF(rect.left() + 16, rect.top() + 16),
            QPointF(rect.right() - 16, rect.top() + 16),
        )
        header_scan.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        header_scan.setColorAt(0.50, _alpha(theme.ACCENT, 34))
        header_scan.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(QPen(QBrush(header_scan), 0.72))
        painter.drawLine(QPointF(rect.left() + 16, rect.top() + 16), QPointF(rect.right() - 16, rect.top() + 16))
        painter.restore()

        concept = QRectF(rect.left() + 22, rect.top() + 44, 92, 42)
        code = QRectF(rect.center().x() - 92, rect.top() + 33, 184, 64)
        sandbox = QRectF(rect.right() - 224, rect.top() + 45, 86, 40)
        result = QRectF(rect.right() - 112, rect.top() + 45, 88, 40)

        route = QPainterPath(QPointF(concept.right(), concept.center().y()))
        route.lineTo(QPointF(code.left() - 18, concept.center().y()))
        route.lineTo(QPointF(code.left(), code.center().y()))
        route.moveTo(QPointF(code.right(), code.center().y()))
        route.lineTo(QPointF(sandbox.left(), sandbox.center().y()))
        route.lineTo(QPointF(result.left(), result.center().y()))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        route_pen = QLinearGradient(QPointF(concept.right(), rect.center().y()), QPointF(result.left(), rect.center().y()))
        route_pen.setColorAt(0.0, _alpha(theme.FG, 24))
        route_pen.setColorAt(0.48, _alpha(theme.ACCENT, 82))
        route_pen.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 58))
        painter.setPen(QPen(QBrush(route_pen), 0.86))
        painter.drawPath(route)
        pulse_x = concept.right() + (result.left() - concept.right()) * phase
        pulse_y = code.center().y() + (sandbox.center().y() - code.center().y()) * min(1.0, phase * 1.4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(246, 248, 250, 60))
        painter.drawRect(QRectF(pulse_x - 1.2, pulse_y - 1.2, 2.4, 2.4))

        _paint_source_port(painter, concept, active=False, tone=theme.FG_DIM)
        _paint_source_port(painter, code, active=True, show_lane=False, tone=theme.ACCENT)
        _paint_source_port(painter, sandbox, active=False, tone=theme.FG_DIM)
        _paint_source_port(painter, result, active=False, tone=theme.STATUS_MASTERED)

        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)
        painter.setPen(_alpha(theme.FG_DIM, 210))
        painter.drawText(concept.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "CONCEPT")
        painter.drawText(sandbox.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "SANDBOX")
        painter.drawText(result.adjusted(9, 7, -8, -22), Qt.AlignmentFlag.AlignLeft, "PROOF")
        painter.setPen(QColor(theme.FG))
        painter.drawText(concept.adjusted(9, 22, -8, -6), Qt.AlignmentFlag.AlignLeft, "待接入")
        painter.drawText(sandbox.adjusted(9, 22, -8, -6), Qt.AlignmentFlag.AlignLeft, "隔离")
        painter.drawText(result.adjusted(9, 22, -8, -6), Qt.AlignmentFlag.AlignLeft, "回写")

        code_font = QFont("Menlo", 7)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(code.adjusted(12, 8, -10, -36), Qt.AlignmentFlag.AlignLeft, "python -I")
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(code.adjusted(12, 24, -10, -22), Qt.AlignmentFlag.AlignLeft, "assert repair.ok()")
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(code.adjusted(12, 40, -10, -6), Qt.AlignmentFlag.AlignLeft, "5s isolated proof")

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


class _PracticeReadinessField(QFrame):
    """Source field that carries the practice readiness preview."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent; border: none; QLabel { background: transparent; }")

    def uses_source_ports(self) -> bool:
        return True

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(760, 320)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 5))
        field.setColorAt(0.44, QColor(2, 3, 5, 232))
        field.setColorAt(1.0, QColor(0, 0, 0, 218))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.72))
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)

        inner = rect.adjusted(8, 8, -8, -8)
        source_field = QLinearGradient(inner.topLeft(), inner.bottomRight())
        source_field.setColorAt(0.0, QColor(255, 255, 255, 3))
        source_field.setColorAt(0.52, _alpha(theme.ACCENT, 5))
        source_field.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.58))
        painter.setBrush(QBrush(source_field))
        painter.drawRect(inner)

        _paint_source_scan_spine(painter, rect, signal_alpha=12)
        _paint_corner_brackets(painter, rect, color=theme.FG, alpha=52, span=22, inset=8)
        painter.end()


class ExercisePlaceholder(QWidget):
    """Fallback shown before the full practice console is attached."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(118)
        self._timer.timeout.connect(self._advance)
        self.setAccessibleName("练习验证准备状态")
        self.setAccessibleDescription("打开复盘路线中的练习节点后，代码证据会进入隔离沙箱完成验证")
        self.setAutoFillBackground(False)
        self.setStyleSheet("ExercisePlaceholder { background: transparent; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 22)
        root.setSpacing(0)
        root.addStretch(1)

        self._readiness_field = _PracticeReadinessField()
        self._readiness_field.setObjectName("ExerciseReadinessField")
        self._readiness_field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._readiness_field.setAccessibleName("练习验证实验台待接入场")
        self._readiness_field.setMaximumWidth(760)
        self._readiness_field.setMinimumHeight(300)
        self._readiness_field.setMaximumHeight(336)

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
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 22px; font-weight: 780;")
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

        self._detail = QLabel("概念 -> 代码证据 -> 隔离沙箱 -> 验证结果 · 等待复盘节点")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; "
            "padding-top: 8px;"
        )
        field_layout.addWidget(self._detail)

        root.addWidget(self._readiness_field, 0, Qt.AlignmentFlag.AlignCenter)
        root.addStretch(1)

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_readiness_motion(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self._signal.set_animation_phase(self._phase)
        self.update()

    def _sync_timer(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self.set_animation_phase(self._phase + 0.008)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        painter.fillRect(rect, QColor(theme.BG))

        width = rect.width()
        height = rect.height()
        center_y = height * 0.52
        for index in range(42):
            x = width * ((index * 37) % 100) / 100
            y = height * ((index * 53 + 17) % 100) / 100
            if abs(y - center_y) < 86:
                alpha = 6 + (index % 5) * 3
                _paint_signal_pixel(painter, QPointF(x, y), 1.1, QColor(255, 255, 255, alpha))
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(28.0, 24.0, -28.0, -24.0),
            phase + 0.29,
            density=18,
            tone=theme.ACCENT,
            signal_alpha=5,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(width * 0.78, center_y - 132.0, 30.0, 25.0),
            phase + 0.62,
            tone=theme.FG_DIM,
            alpha=5,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.62))
        for index in range(6):
            t = index / 5
            x = width * (0.12 + t * 0.76)
            painter.drawLine(QPointF(x, center_y - 144), QPointF(x + width * 0.035, center_y + 148))

        horizon = QLinearGradient(QPointF(width * 0.18, center_y + 116), QPointF(width * 0.82, center_y + 116))
        horizon.setColorAt(0.0, _alpha(theme.ACCENT, 0))
        horizon.setColorAt(0.5, _alpha(theme.ACCENT, 34))
        horizon.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(QPen(QBrush(horizon), 0.82))
        painter.drawLine(QPointF(width * 0.18, center_y + 116), QPointF(width * 0.82, center_y + 116))

        painter.end()
        super().paintEvent(event)

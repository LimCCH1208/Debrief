"""Knowledge-debt insight banner for the split workbench."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _draw_pixel_text, _pixel_text_size
from .inline_review_widget import _mini_md_to_html
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, int(value))))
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


def _paint_telemetry_ticks(
    painter: QPainter,
    rect: QRectF,
    *,
    phase: float,
    tone: str | QColor,
    active: bool = False,
) -> None:
    tone_color = QColor(tone)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    top = rect.top() + 8.0
    bottom = rect.bottom() - 8.0
    width = max(1.0, rect.width() - 36.0)
    left = rect.left() + 18.0
    for index in range(12):
        x = left + width * index / 11
        alpha = 8 + (index % 3) * 5
        if active:
            alpha += int((0.5 + 0.5 * math.sin(phase * math.tau + index * 0.7)) * 12)
        painter.setPen(QPen(_alpha(tone_color, alpha), 0.42))
        painter.drawLine(QPointF(x, top), QPointF(x, top + 3.0 + (index % 2) * 2.0))
        painter.drawLine(QPointF(x, bottom - 2.0 - (index % 2)), QPointF(x, bottom))

    if active:
        packet_x = left + width * (phase % 1.0)
        _paint_signal_pixel(
            painter,
            QPointF(packet_x, top + 1.0),
            1.8,
            _alpha(theme.FG, 92),
        )
    painter.restore()


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = theme.FG,
    alpha: int = 78,
) -> None:
    backing = port.adjusted(-2.0, -2.0, 2.0, 2.0)
    field = QLinearGradient(port.topLeft(), port.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    field.setColorAt(0.48, _alpha(tone, 11 if active else 4))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(field))
    painter.drawRect(backing)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, min(150, alpha + (28 if emphasis else 0))), 0.66 if emphasis else 0.54))
    corner = min(4.2, port.width() * 0.26, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_alpha(tone, 18 if active else 8), 0.42))
    painter.drawLine(QPointF(port.center().x(), port.top() - 1.6), QPointF(port.center().x(), port.bottom() + 1.6))

    lane = QLinearGradient(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.5, _alpha(tone, 24 if emphasis else 12))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.6 if emphasis else 1.8,
        _alpha(tone, 134 if emphasis else (86 if active else 42)),
    )


def _clean_summary_line(value: str, *, limit: int = 108) -> str:
    line = (value or "").strip().splitlines()[0] if (value or "").strip() else ""
    line = line.replace("**", "").replace("*", "").replace("`", "")
    if len(line) > limit:
        return line[:limit - 1] + "..."
    return line


def _mode_tone(mode: str) -> str:
    if mode == "error":
        return theme.DEBT_RISK
    if mode == "config":
        return theme.ACCENT_AMBER
    if mode == "generating":
        return theme.ACCENT
    return theme.STATUS_MASTERED


class _DebtSettingsCommandButton(QPushButton):
    """Cold black command node for linking the local model route."""

    def __init__(self, text: str = "打开设置", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setAccessibleName("打开模型链路设置")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(118, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        command_field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        command_field.setColorAt(
            0.0,
            QColor(
                10 if not pressed else 17,
                11 if not pressed else 18,
                13 if not pressed else 20,
                240 if enabled else 152,
            ),
        )
        command_field.setColorAt(0.58, QColor(3, 4, 5, 248 if enabled else 164))
        command_field.setColorAt(1.0, QColor(14, 15, 17, 230 if enabled else 142))
        painter.setPen(QPen(_alpha(theme.FG, 92 if engaged else 50 if enabled else 22), 1.0))
        painter.setBrush(QBrush(command_field))
        painter.drawRect(rect)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 8 if enabled else 3), 0.54))
        painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))
        _paint_source_scan_spine(painter, rect, signal_alpha=18 if engaged else 12 if enabled else 5)

        node = QPointF(rect.left() + 18, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 7.4, node.y() - 5.4, 14.8, 10.8),
            active=enabled,
            emphasis=engaged,
            tone=theme.FG,
            alpha=112 if enabled else 40,
        )
        self._paint_link_glyph(painter, node, enabled)

        code = "LINK" if enabled else "WAIT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(theme.FG, 76 if enabled else 30),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top() + 12,
            max(34, rect.width() - 48),
            rect.height() - 13,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_link_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(theme.FG, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        left = QRectF(center.x() - 5.6, center.y() - 2.6, 4.8, 5.2)
        right = QRectF(center.x() + 0.8, center.y() - 2.6, 4.8, 5.2)
        painter.drawRect(left)
        painter.drawRect(right)
        painter.drawLine(
            QPointF(left.right(), center.y()),
            QPointF(right.left(), center.y()),
        )
        painter.drawLine(QPointF(center.x() - 0.3, center.y() - 2.0), QPointF(center.x() + 0.3, center.y() + 2.0))
        painter.restore()

    def uses_source_port(self) -> bool:
        return True


class _DebtInsightSignal(QFrame):
    """A compact signal strip for debt insight states."""

    _LABELS = ("证据", "概念", "风险", "路径")

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = "summary"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(156, 42)
        self.setMaximumWidth(188)
        self.setAccessibleName("知识负债洞察信号")
        self.setToolTip("代码证据、概念风险和复盘路线的索引状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(168, 44)

    def set_mode(self, mode: str) -> None:
        self._mode = mode or "summary"
        self._sync_timer()
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audits."""
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_telemetry_signal_strip(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        live = self._mode == "generating" and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()
        parent = self.parentWidget()
        if parent is not None:
            parent.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        tone = self._tone()
        source_field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        top = QColor(theme.BG_ELEVATED)
        top.setAlpha(236)
        middle = QColor(theme.BG_SURFACE)
        middle.setAlpha(248)
        bottom = QColor(theme.BG_PANEL)
        bottom.setAlpha(228)
        source_field.setColorAt(0.0, top)
        source_field.setColorAt(0.44, middle)
        source_field.setColorAt(1.0, bottom)
        painter.setBrush(QBrush(source_field))
        painter.setPen(QPen(QColor(255, 255, 255, 13), 0.72))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=14 if self._mode == "generating" else 9)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(8, 5, -8, -5),
            self._phase + 0.18,
            density=7,
            tone=tone,
            signal_alpha=7 if self._mode == "generating" else 3,
        )
        _paint_telemetry_ticks(
            painter,
            rect,
            phase=self._phase,
            tone=tone,
            active=self._mode == "generating",
        )

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 0))
        field.setColorAt(0.42, _alpha(tone, 8 if self._mode == "generating" else 4))
        field.setColorAt(0.76, _alpha(tone, 2))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.48))
        painter.drawLine(QPointF(rect.left() + 8, rect.top() + 1.0), QPointF(rect.left() + 34, rect.top() + 1.0))
        painter.drawLine(QPointF(rect.right() - 34, rect.bottom() - 1.0), QPointF(rect.right() - 8, rect.bottom() - 1.0))
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 32, rect.center().y() - 10, 18, 16),
            self._phase + 0.41,
            tone=tone,
            alpha=5 if self._mode == "generating" else 3,
        )

        plot = rect.adjusted(12, 8, -12, -8)
        floor = plot.adjusted(0, 3, 0, 2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(2):
            y = floor.top() + floor.height() * (row + 1) / 3
            painter.setPen(QPen(QColor(255, 255, 255, 5 + row * 3), 0.58))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))

        left = plot.left()
        right = plot.right()
        y = plot.center().y() - 1
        span = max(1.0, right - left)
        points = [QPointF(left + span * index / 3, y + math.sin(index * 0.9) * 3.0) for index in range(4)]
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setPen(QPen(QColor(0, 0, 0, 50), 3.0))
        painter.drawPath(path)
        painter.setPen(QPen(_alpha(tone, 70), 1.08))
        painter.drawPath(path)

        if self._mode == "generating":
            pulse_x = left + span * self._phase
            segment = min(2, int(self._phase * 3))
            start = points[segment]
            end = points[segment + 1]
            local = self._phase * 3 - segment
            pulse_y = start.y() + (end.y() - start.y()) * local
            painter.setPen(QPen(_alpha(theme.ACCENT, 82), 1.18))
            painter.drawLine(QPointF(max(left, pulse_x - span * 0.18), pulse_y), QPointF(pulse_x, pulse_y))
            _paint_signal_pixel(painter, QPointF(pulse_x, pulse_y), 3.0, _alpha(theme.FG, 96))

        for index, point in enumerate(points):
            active = self._active_index() == index
            tone = self._tone() if active else theme.DEBT_PRIMARY
            port_width = 14.8 if active else 12.4
            port_height = 10.4 if active else 8.8
            _paint_source_port(
                painter,
                QRectF(point.x() - port_width / 2, point.y() - port_height / 2, port_width, port_height),
                active=True,
                emphasis=active,
                tone=tone,
                alpha=108 if active else 60,
            )

        painter.end()

    def _active_index(self) -> int:
        return {
            "config": 0,
            "generating": 1,
            "error": 2,
            "summary": 3,
        }.get(self._mode, 3)

    def _tone(self) -> str:
        return _mode_tone(self._mode)


class DebtInsightBanner(QFrame):
    """Source-field banner for knowledge-debt summary, errors, and setup states."""

    clicked = Signal()
    action_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = "summary"
        self._summary = ""
        self._expanded = False
        self.setObjectName("DebtInsightTelemetryRail")
        self.setAccessibleName("知识负债遥测源场")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMaximumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#DebtInsightTelemetryRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 9)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)
        self._signal = _DebtInsightSignal()
        top.addWidget(self._signal)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self._title = QLabel("知识负债遥测")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        copy.addWidget(self._title)
        self._detail = QLabel("等待项目证据")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; line-height: 135%;")
        copy.addWidget(self._detail)
        top.addLayout(copy, 1)

        self._action = _DebtSettingsCommandButton("打开设置")
        self._action.clicked.connect(self.action_requested.emit)
        self._action.hide()
        top.addWidget(self._action, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        self._body = QLabel("")
        self._body.setTextFormat(Qt.TextFormat.RichText)
        self._body.setWordWrap(True)
        self._body.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,20); "
            "padding: 9px 0 0 12px; font-size: 12px; line-height: 145%;"
        )
        self._body.hide()
        root.addWidget(self._body)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = _mode_tone(self._mode)

        painter.setPen(Qt.PenStyle.NoPen)
        base = QColor(theme.BG_SURFACE)
        base.setAlpha(238 if self._expanded else 224)
        painter.setBrush(base)
        painter.drawRect(rect)
        _paint_telemetry_ticks(
            painter,
            rect,
            phase=self._signal._phase,
            tone=tone,
            active=self._mode == "generating",
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(22, 8, -22, -8),
            self._signal._phase + 0.36,
            density=18 if self._mode == "generating" else 10,
            tone=tone,
            signal_alpha=7 if self._mode == "generating" else 3,
        )

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 0))
        field.setColorAt(0.32, _alpha(tone, 7 if self._mode == "generating" else 4))
        field.setColorAt(0.70, _alpha(tone, 2))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(field))
        painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.28, QColor(255, 255, 255, 7))
        wash.setColorAt(0.74, QColor(255, 255, 255, 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(wash))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 18))
        rim.setColorAt(0.52, QColor(255, 255, 255, 5))
        rim.setColorAt(1.0, QColor(255, 255, 255, 12))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rim), 0.72))
        painter.drawRect(rect)
        _paint_source_scan_spine(painter, rect, signal_alpha=16 if self._mode == "generating" else 10)

        corner = 16.0
        painter.setPen(QPen(_alpha(tone, 56 if self._mode == "generating" else 35), 0.62))
        painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
        painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
        painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
        painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
        painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
        painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
        painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
        painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))
        if rect.width() > 360:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 76, rect.top() + 13, 28, 23),
                self._signal._phase + 0.22,
                tone=tone,
                alpha=7 if self._mode == "generating" else 4,
            )

        if self._expanded:
            split_y = rect.top() + 55.5
            section = QLinearGradient(QPointF(rect.left() + 18, split_y), QPointF(rect.right() - 18, split_y))
            section.setColorAt(0.0, QColor(255, 255, 255, 0))
            section.setColorAt(0.30, QColor(255, 255, 255, 15))
            section.setColorAt(0.72, _alpha(tone, 10))
            section.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(section), 0.62))
            painter.drawLine(QPointF(rect.left() + 18, split_y), QPointF(rect.right() - 18, split_y))
            _draw_pixel_text(
                painter,
                QPointF(rect.left() + 19, split_y + 8),
                "DEBT TELEMETRY / REVIEW ROUTE",
                scale=1,
                color=_alpha(theme.FG_FAINT, 138),
            )
        painter.end()

    def uses_source_ports(self) -> bool:
        return self._signal.uses_source_ports()

    def uses_debt_telemetry_rail(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_config_missing(self) -> None:
        self._apply(
            "config",
            "模型链路待接入",
            "保存 API Key 后，debrief 会把项目证据压缩成知识负债和复盘优先级。",
            action=True,
            expanded=False,
        )
        self.setToolTip("打开设置，保存 API Key 后启用知识负债洞察。")

    def set_generating(self) -> None:
        self._apply(
            "generating",
            "正在索引知识负债",
            "debrief 正在读取代码证据、聚合概念风险，并编排下一步复盘路线。",
            action=False,
            expanded=False,
        )
        self.setToolTip("知识负债洞察正在生成。")

    def set_error(self, message: str) -> None:
        detail = (message or "未知错误").strip()
        if len(detail) > 150:
            detail = detail[:149] + "..."
        self._apply(
            "error",
            "知识负债遥测中断",
            detail,
            action=False,
            expanded=False,
        )
        self.setToolTip(message or detail)

    def set_summary(self, summary: str, *, expanded: bool = False) -> None:
        self._summary = summary or ""
        first = _clean_summary_line(self._summary) or "知识负债摘要已生成"
        detail = f"{first} · 点击查看完整洞察" if not expanded else "完整洞察已展开 · 点击收起"
        self._apply("summary", "知识负债遥测", detail, action=False, expanded=expanded)
        self._body.setText(_mini_md_to_html(self._summary))
        self.setToolTip(self._summary)

    def set_expanded(self, expanded: bool) -> None:
        self.set_summary(self._summary, expanded=expanded)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def _apply(self, mode: str, title: str, detail: str, *, action: bool, expanded: bool) -> None:
        self._mode = mode
        self._expanded = bool(expanded)
        self._title.setText(title)
        self._detail.setText(detail)
        self._action.setVisible(action)
        self._body.setVisible(self._expanded and bool(self._summary))
        self._signal.set_mode(mode)
        self.setAccessibleName(f"知识负债遥测源场 ({'展开' if self._expanded else '折叠'})")
        self.setMaximumHeight(190 if self._expanded else 56)

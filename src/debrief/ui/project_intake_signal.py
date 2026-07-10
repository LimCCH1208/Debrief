"""Project intake signal shared by drag-and-drop entry surfaces."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame

from . import theme
from .visual_helpers import paint_black_field_lumen, paint_rotating_wire_geometry, paint_twinkling_star_specks


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_micro_source_mark(
    painter: QPainter,
    origin: QPointF,
    *,
    width: float = 42.0,
    alpha: int = 34,
) -> None:
    y = origin.y() + 8.0
    left = origin.x()
    right = origin.x() + width
    guide = QLinearGradient(QPointF(left, y), QPointF(right, y))
    guide.setColorAt(0.0, QColor(255, 255, 255, 0))
    guide.setColorAt(0.34, _alpha(theme.FG_FAINT, alpha))
    guide.setColorAt(0.66, _alpha("#D6E8EE", max(8, alpha - 10)))
    guide.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(guide), 0.30))
    painter.drawLine(QPointF(left + 2.0, y), QPointF(right - 2.0, y))

    for index, x in enumerate((left + 2.0, left + width * 0.50 - 3.0, right - 8.0)):
        port = QRectF(x, y - 3.0, 6.0 if index != 1 else 7.0, 6.0)
        port_alpha = alpha + 12 if index == 1 else alpha
        _paint_source_port(
            painter,
            port,
            active=index == 1,
            hovered=False,
            alpha=port_alpha,
        )


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    hovered: bool = False,
    alpha: int = 72,
) -> None:
    fill = QLinearGradient(port.topLeft(), port.bottomRight())
    fill.setColorAt(0.0, QColor(255, 255, 255, 3 if active else 1))
    fill.setColorAt(0.46, QColor(172, 183, 194, 5 if active else 2))
    fill.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fill))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, min(104, alpha + (22 if hovered else 0))), 0.48 if hovered else 0.38))
    corner = min(4.4, port.width() * 0.26, port.height() * 0.44)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

    lane = QLinearGradient(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.50, QColor(255, 255, 255, 14 if hovered else 6))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        1.8 if hovered else 1.3,
        QColor(248, 250, 252, 86 if hovered else (48 if active else 24)),
    )


class ProjectIntakeSignal(QFrame):
    """Subtle drop-target signal for project intake."""

    _ROUTE_STAGES = [
        ("代码", "本地项目代码"),
        ("AI痕迹", "Claude Code / AI 开发痕迹"),
        ("复盘", "可复盘证据路线"),
        ("课程", "下一节课与练习"),
    ]

    def __init__(self, *, compact: bool = True, active: bool = True, show_copy: bool = True, parent=None):
        super().__init__(parent)
        self._compact = compact
        self._active = active
        self._show_copy = show_copy
        self._phase = 0.0
        self._hover_index: int | None = None
        self._node_hitboxes: dict[int, QRectF] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(48)
        self._timer.timeout.connect(self._advance)
        self.setAccessibleName("项目拖入接入源场")
        self.setAccessibleDescription("项目文件夹接入后会依次进入本地代码、AI 开发痕迹、证据索引和复盘路径")
        self.setToolTip("把项目目录拖进来后，debrief 会把本地代码、AI 痕迹和证据索引接成复盘路径")
        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent;")
        if compact:
            self.setMinimumHeight(104)
            self.setMaximumHeight(118)
        else:
            self.setMinimumHeight(164)
            self.setMaximumHeight(192)

    def sizeHint(self) -> QSize:
        return QSize(760 if self._compact else 800, 110 if self._compact else 178)

    def uses_source_ports(self) -> bool:
        return True

    def uses_intake_spatial_field(self) -> bool:
        return not self._compact

    def uses_source_calibration_gate(self) -> bool:
        return not self._compact

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return not self._compact

    def uses_rotating_wire_geometry(self) -> bool:
        return not self._compact

    def uses_quiet_project_intake_runway(self) -> bool:
        return True

    def uses_minimal_project_intake_symbols(self) -> bool:
        return True

    def uses_compact_status_intake_bar(self) -> bool:
        return self._compact

    def uses_contextual_visual_language(self) -> bool:
        return True

    def uses_restrained_status_path(self) -> bool:
        return self._compact

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.setAccessibleDescription(
            "项目接入源场运行中: 本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径"
            if self._active
            else "项目接入源场静止: 本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径"
        )
        self._sync_timer()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        pos = event.position() if hasattr(event, "position") else event.pos()
        next_index = None
        for index, hitbox in self._node_hitboxes.items():
            if hitbox.contains(pos):
                next_index = index
                break
        if next_index != self._hover_index:
            self._hover_index = next_index
            self._sync_hover_feedback()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        if self._hover_index is not None:
            self._hover_index = None
            self._sync_hover_feedback()
            self.update()
        super().leaveEvent(event)

    def _sync_hover_feedback(self) -> None:
        if self._hover_index is None:
            self.unsetCursor()
            self.setToolTip("把项目目录拖进来后，debrief 会把本地代码、AI 痕迹和证据索引接成复盘路径")
            return
        label, detail = self._ROUTE_STAGES[self._hover_index]
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{label}接入点 · {detail}")

    def _sync_timer(self) -> None:
        should_animate = self._active and self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.008) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)
        self._paint_shell(painter, rect)
        if not self._compact:
            self._paint_intake_spatial_field(painter, rect)

        compact = self._compact or rect.width() < 660
        if compact:
            self._paint_compact(painter, rect)
        else:
            self._paint_full(painter, rect)
        painter.end()

    def _paint_shell(self, painter: QPainter, rect: QRectF) -> None:
        base = QColor(3, 4, 6, 82 if self._compact else 142)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(base)
        painter.drawRect(rect)

        source_field = QLinearGradient(rect.topLeft(), rect.topRight())
        source_field.setColorAt(0.0, QColor(255, 255, 255, 0))
        source_field.setColorAt(0.32, QColor(218, 226, 235, 2 if self._active else 1))
        source_field.setColorAt(0.68, QColor(218, 226, 235, 1 if self._active else 0))
        source_field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(source_field))
        painter.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))
        phase = 0.0 if theme.reduce_motion_enabled() or not self._active else self._phase
        paint_black_field_lumen(
            painter,
            rect.adjusted(1.4, 1.2, -1.4, -1.4),
            phase + 0.18,
            tone="#D6E8EE",
            intensity=0.08 if self._compact else 0.26,
            upper_bias=0.24,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 3 if self._compact else (6 if self._active else 3)), 0.32 if self._compact else 0.38))
        painter.drawRect(rect)
        if not self._compact:
            paint_twinkling_star_specks(
                painter,
                rect.adjusted(14, 9, -14, -9),
                self._phase + 0.19,
                density=8,
                tone="#D6E8EE",
                signal_alpha=3 if self._active else 1,
            )

        top_y = rect.top() + 1.2
        painter.setPen(QPen(QColor(255, 255, 255, 3 if self._compact else (5 if self._active else 2)), 0.28 if self._compact else 0.34))
        painter.drawLine(QPointF(rect.left() + 14, top_y), QPointF(rect.left() + rect.width() * 0.25, top_y))
        if not self._compact:
            painter.drawLine(QPointF(rect.right() - rect.width() * 0.20, top_y), QPointF(rect.right() - 14, top_y))
            painter.drawLine(QPointF(rect.left() + 14, rect.bottom() - 1.2), QPointF(rect.left() + rect.width() * 0.18, rect.bottom() - 1.2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 16 if self._active else 7))
            painter.drawRect(QRectF(rect.left() + 1.0, rect.top() + 15.0, 1.0, rect.height() - 30.0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(242, 245, 248, 22 if self._active else 9))
            _paint_signal_pixel(
                painter,
                QPointF(rect.left() + rect.width() * (0.34 + 0.32 * self._phase), top_y),
                1.7,
                QColor(242, 245, 248, 22 if self._active else 9),
            )

    def _paint_intake_spatial_field(self, painter: QPainter, rect: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() or not self._active else self._phase
        field = rect.adjusted(10, 8, -10, -10)
        span = field.width()
        depth_line = QLinearGradient(
            QPointF(field.left() + span * 0.20, field.top() + field.height() * 0.18),
            QPointF(field.right() - span * 0.08, field.bottom() - field.height() * 0.16),
        )
        depth_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        depth_line.setColorAt(0.48, QColor(214, 232, 238, 4 if self._active else 2))
        depth_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(depth_line), 0.28))
        for index in range(3):
            offset = index * field.height() * 0.14
            painter.drawLine(
                QPointF(field.left() + span * (0.22 + index * 0.04), field.top() + offset),
                QPointF(field.right() - span * (0.10 + index * 0.03), field.bottom() - offset * 0.55),
            )

        drift = int(phase * 53)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        for y in range(int(field.top()) + 7, int(field.bottom()) - 6, 17 if self._compact else 22):
            for x in range(int(field.left()) + 7, int(field.right()) - 6, 29 if self._compact else 37):
                checksum = (x * 11 + y * 19 + drift) % 113
                if checksum in {0, 31, 79}:
                    painter.setBrush(QColor(246, 248, 250, 2 + checksum % 3))
                    painter.drawRect(QRectF(x, y, 1.0, 1.0))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        scale = 22 if self._compact else 30
        center = QPointF(
            field.right() - span * (0.12 if self._compact else 0.10),
            field.top() + field.height() * (0.36 if self._compact else 0.32),
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(center.x() - scale * 0.82, center.y() - scale * 0.62, scale * 1.64, scale * 1.24),
            phase + 0.23,
            tone="#D6E8EE",
            alpha=4 if self._active else 2,
        )
        if field.width() > 360:
            paint_rotating_wire_geometry(
                painter,
                QRectF(field.left() + span * 0.14, field.bottom() - field.height() * 0.32, 28, 23),
                phase + 0.58,
                tone="#8CB7D2",
                alpha=3 if self._active else 1,
            )

    def _paint_compact(self, painter: QPainter, rect: QRectF) -> None:
        if not self._show_copy:
            self._paint_path(painter, rect.adjusted(24, 10, -24, -12))
            return
        copy_w = min(256.0, max(214.0, rect.width() * 0.28))
        copy = QRectF(rect.left() + 18, rect.top() + 13, copy_w, rect.height() - 26)
        self._paint_copy(painter, copy, title_size=9, value_size=14, compact=True)
        signal = QRectF(copy.right() + 24, rect.top() + 12, rect.right() - copy.right() - 42, rect.height() - 24)
        if signal.width() < 260:
            signal = rect.adjusted(18, 48, -18, -10)
        self._paint_path(painter, signal)

    def _paint_full(self, painter: QPainter, rect: QRectF) -> None:
        copy = QRectF(rect.left() + 24, rect.top() + 20, rect.width() * 0.34, rect.height() - 40)
        self._paint_copy(painter, copy, title_size=9, value_size=16, compact=False)
        signal = QRectF(copy.right() + 20, rect.top() + 22, rect.right() - copy.right() - 46, rect.height() - 44)
        self._paint_path(painter, signal)

    def _paint_copy(
        self,
        painter: QPainter,
        rect: QRectF,
        *,
        title_size: int,
        value_size: int,
        compact: bool,
    ) -> None:
        chip_size = 35.0 if compact else 40.0
        chip = QRectF(rect.left(), rect.top() + (5 if compact else 7), chip_size, chip_size * 0.76)
        self._paint_intake_chip(painter, chip)
        text_left = chip.right() + (10 if compact else 11)
        text_width = max(80.0, rect.right() - text_left)

        _paint_micro_source_mark(
            painter,
            QPointF(text_left, rect.top() - 1.0),
            width=42.0 if compact else 48.0,
            alpha=34 if compact else 42,
        )

        value_font = QFont()
        value_font.setPointSize(value_size)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(text_left, rect.top() + (16 if compact else 25), text_width, 24 if compact else 26),
            Qt.AlignmentFlag.AlignLeft,
            "接入项目记忆",
        )

        meta_font = QFont()
        meta_font.setPointSize(8)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        detail = (
            "本地代码 -> AI 痕迹 -> 复盘路径"
            if compact
            else "接入本地代码、AI 开发痕迹、证据索引和下一节课。"
        )
        painter.drawText(
            QRectF(
                text_left,
                rect.top() + (42 if compact else 58),
                text_width,
                16 if compact else rect.height() - 54,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            detail,
        )

        if not compact:
            command_y = rect.bottom() - 20
            line = QLinearGradient(QPointF(text_left, command_y + 6), QPointF(text_left + 82, command_y + 6))
            line.setColorAt(0.0, QColor(255, 255, 255, 72))
            line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.82))
            painter.drawLine(QPointF(text_left, command_y + 6), QPointF(text_left + 82, command_y + 6))

    def _paint_intake_chip(self, painter: QPainter, rect: QRectF) -> None:
        port = rect.adjusted(1.0, 2.0, -1.0, -2.0)
        center = port.center()
        intensity = 1.0 if self._active else 0.58

        plate = QLinearGradient(port.topLeft(), port.bottomRight())
        plate.setColorAt(0.0, QColor(255, 255, 255, 0))
        plate.setColorAt(0.36, QColor(204, 214, 224, 4 if self._active else 2))
        plate.setColorAt(0.72, QColor(255, 255, 255, 1 if self._active else 0))
        plate.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(plate))
        painter.drawRect(port.adjusted(-2.0, -1.0, 2.0, 1.0))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        border = QColor(255, 255, 255, int(8 + intensity * 18))
        painter.setPen(QPen(border, 0.42))
        corner = min(7.0, port.width() * 0.22)
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        for index, y in enumerate((port.top() + 7.0, port.center().y(), port.bottom() - 6.0)):
            lane = QLinearGradient(QPointF(port.left() + 5.0, y), QPointF(port.right() - 5.0, y))
            lane.setColorAt(0.0, QColor(255, 255, 255, 0))
            lane.setColorAt(0.46, QColor(255, 255, 255, int(4 + intensity * 7)))
            lane.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lane), 0.26 if index != 1 else 0.34))
            painter.drawLine(QPointF(port.left() + 5.0, y), QPointF(port.right() - 5.0, y))

        offsets = [
            (-0.26, -0.22),
            (0.0, -0.10),
            (0.22, 0.02),
            (-0.12, 0.20),
            (0.28, 0.24),
        ]
        nodes = [QPointF(center.x() + x * port.width(), center.y() + y * port.height()) for x, y in offsets]
        phase_node = int(self._phase * len(nodes)) % len(nodes)
        hot = QColor(246, 248, 250, 92 if self._active else 54)
        dim = QColor(246, 248, 250, 38 if self._active else 22)
        ghost = QColor(246, 248, 250, 12 if self._active else 7)
        painter.setPen(QPen(ghost, 0.26))
        for index, node in enumerate(nodes):
            painter.drawLine(center, node)
            if index < len(nodes) - 1:
                painter.drawLine(node, nodes[index + 1])
        painter.setPen(QPen(hot, 0.38))
        painter.drawLine(QPointF(center.x() - 2.1, center.y()), QPointF(center.x() + 2.1, center.y()))
        painter.drawLine(QPointF(center.x(), center.y() - 2.0), QPointF(center.x(), center.y() + 2.0))
        for index, node in enumerate(nodes):
            _paint_signal_pixel(
                painter,
                node,
                1.45 if index == phase_node and self._active else 1.0,
                hot if index == phase_node and self._active else dim,
            )

        sweep_t = self._phase if self._active else 0.22
        sweep_x = port.left() + 5.0 + (port.width() - 10.0) * sweep_t
        _paint_signal_pixel(
            painter,
            QPointF(sweep_x, port.center().y()),
            1.2,
            QColor(242, 245, 248, 48 if self._active else 24),
        )

        handoff = QLinearGradient(QPointF(port.right() + 2.0, center.y()), QPointF(rect.right(), center.y()))
        handoff.setColorAt(0.0, QColor(255, 255, 255, 12 if self._active else 5))
        handoff.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(handoff), 0.30))
        painter.drawLine(QPointF(port.right() + 1.8, center.y()), QPointF(rect.right(), center.y()))

    def _paint_path(self, painter: QPainter, rect: QRectF) -> None:
        self._node_hitboxes = {}
        if self._compact:
            self._paint_compact_status_path(painter, rect)
            return
        labels = [stage[0] for stage in self._ROUTE_STAGES]
        left = rect.left() + 18
        right = rect.right() - 18
        span = max(1.0, right - left)
        mid_y = rect.center().y() - (4 if self._compact else 1)
        amp = min(24.0, max(10.0, rect.height() * (0.24 if self._compact else 0.22)))
        phase = self._phase * math.tau

        _paint_micro_source_mark(
            painter,
            QPointF(rect.right() - 48.0, rect.top() - (5.0 if self._compact else 7.0)),
            width=46.0,
            alpha=24 if self._compact else 32,
        )

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 0))
        field.setColorAt(0.38, QColor(210, 218, 226, 3 if self._active else 1))
        field.setColorAt(0.64, QColor(210, 218, 226, 2 if self._active else 1))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect.adjusted(4, 10, -4, -13))
        paint_black_field_lumen(
            painter,
            rect.adjusted(6, 12, -6, -15),
            self._phase + 0.41,
            tone="#D6E8EE",
            intensity=0.09 if self._compact else 0.14,
            upper_bias=0.30,
        )
        self._paint_source_calibration_gate(painter, rect.adjusted(7, 13, -7, -17))

        floor = QRectF(left - 8, rect.bottom() - (18 if self._compact else 24), span + 16, 11 if self._compact else 16)
        floor_line = QLinearGradient(QPointF(floor.left(), floor.center().y()), QPointF(floor.right(), floor.center().y()))
        floor_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor_line.setColorAt(0.48, QColor(255, 255, 255, 7 if self._active else 3))
        floor_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(floor_line), 0.34))
        painter.drawLine(QPointF(floor.left(), floor.center().y()), QPointF(floor.right(), floor.center().y()))
        for idx in range(4):
            t = (idx + 1) / 5
            x = left + span * t
            painter.setPen(QPen(QColor(255, 255, 255, 3), 0.34))
            painter.drawLine(QPointF(x, floor.top() + 1), QPointF(x + (t - 0.5) * 18, floor.bottom() - 1))

        upper = QPainterPath()
        lower = QPainterPath()
        center_path: list[QPointF] = []
        rungs: list[tuple[QPointF, QPointF, float, int]] = []
        samples = 64
        for sample in range(samples + 1):
            t = sample / samples
            x = left + span * t
            taper = math.sin(math.pi * t)
            wave = math.sin(t * math.tau * 1.45 + phase)
            depth = 0.62 + 0.38 * taper
            y_a = mid_y + wave * amp * depth
            y_b = mid_y - wave * amp * depth
            point_a = QPointF(x, y_a)
            point_b = QPointF(x, y_b)
            center_path.append(QPointF(x, mid_y + math.sin(t * math.pi) * rect.height() * 0.035))
            rungs.append((point_a, point_b, taper, sample))
            if sample == 0:
                upper.moveTo(point_a)
                lower.moveTo(point_b)
            else:
                upper.lineTo(point_a)
                lower.lineTo(point_b)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 20), 1.4))
        painter.drawPath(upper)
        painter.drawPath(lower)

        painter.setPen(QPen(QColor(255, 255, 255, 16 if self._active else 8), 0.58))
        painter.drawPath(upper)
        painter.setPen(QPen(QColor(255, 255, 255, 9 if self._active else 5), 0.58))
        painter.drawPath(lower)

        for point_a, point_b, taper, sample in rungs[4:-4:8]:
            shimmer = 0.5 + 0.5 * math.sin(phase + sample * 0.22)
            painter.setPen(QPen(QColor(255, 255, 255, int(3 + taper * 6 + shimmer * 3)), 0.38))
            painter.drawLine(point_a, point_b)

        pulse_t = self._phase if self._active else 0.55
        pulse_sample = max(0, min(samples, int(round(pulse_t * samples))))
        pulse = center_path[pulse_sample]
        trail = QPointF(max(left, pulse.x() - span * 0.13), pulse.y())
        painter.setPen(QPen(QColor(255, 255, 255, 24 if self._active else 10), 0.62))
        painter.drawLine(trail, pulse)
        _paint_signal_pixel(painter, pulse, 2.6, QColor(242, 242, 247, 72 if self._active else 30))

        points = []
        for index in range(len(labels)):
            t = index / (len(labels) - 1)
            node_y = mid_y + math.sin(t * math.tau * 1.45 + phase) * amp * 0.34
            drift_y = math.sin(phase * 0.22 + index * 0.85) * (2.4 if not self._compact else 1.5)
            points.append(QPointF(left + span * t, node_y + drift_y))

        for index, (label, point) in enumerate(zip(labels, points)):
            hovered = index == self._hover_index
            width = 15.0 if index in {1, 2} else 13.0
            height = 11.0 if index in {1, 2} else 9.0
            if hovered:
                width += 5.0
                height += 3.0
            port = QRectF(point.x() - width / 2, point.y() - height / 2, width, height)
            alpha = 84 if hovered else (48 if index in {1, 2} else 28)
            _paint_source_port(painter, port, active=self._active, hovered=hovered, alpha=alpha)
            if hovered:
                painter.setPen(QPen(QColor(255, 255, 255, 42), 0.52))
                painter.drawRect(port.adjusted(-4.0, -3.0, 4.0, 3.0))
            self._node_hitboxes[index] = QRectF(
                point.x() - width / 2 - 10,
                point.y() - height / 2 - 10,
                width + 20,
                height + 34,
            )

            label_font = QFont()
            label_font.setPointSize(8 if not self._compact else 7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if hovered else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 32, rect.bottom() - 16, 64, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

    def _paint_compact_status_path(self, painter: QPainter, rect: QRectF) -> None:
        labels = [stage[0] for stage in self._ROUTE_STAGES]
        left = rect.left() + 2.0
        right = rect.right() - 2.0
        span = max(1.0, right - left)
        column_width = span / max(1, len(labels))
        mid_y = rect.center().y() - 4.0
        phase = 0.0 if theme.reduce_motion_enabled() or not self._active else self._phase

        first_center = left + column_width * 0.5
        last_center = right - column_width * 0.5
        base = QLinearGradient(QPointF(first_center, mid_y), QPointF(last_center, mid_y))
        base.setColorAt(0.0, QColor(255, 255, 255, 0))
        base.setColorAt(0.20, QColor(246, 248, 250, 8 if self._active else 3))
        base.setColorAt(0.50, QColor(214, 232, 238, 13 if self._active else 5))
        base.setColorAt(0.82, QColor(246, 248, 250, 8 if self._active else 3))
        base.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(base), 0.52))
        painter.drawLine(QPointF(first_center, mid_y), QPointF(last_center, mid_y))

        pulse_x = first_center + max(1.0, last_center - first_center) * phase
        trail_left = max(first_center, pulse_x - span * 0.12)
        trail = QLinearGradient(QPointF(trail_left, mid_y), QPointF(pulse_x, mid_y))
        trail.setColorAt(0.0, QColor(255, 255, 255, 0))
        trail.setColorAt(1.0, QColor(246, 248, 250, 32 if self._active else 10))
        painter.setPen(QPen(QBrush(trail), 0.72))
        painter.drawLine(QPointF(trail_left, mid_y), QPointF(pulse_x, mid_y))
        _paint_signal_pixel(
            painter,
            QPointF(pulse_x, mid_y),
            1.8,
            QColor(246, 248, 250, 54 if self._active else 18),
        )

        label_font = QFont()
        label_font.setPointSize(9)
        label_font.setWeight(QFont.Weight.Medium)
        painter.setFont(label_font)
        for index, label in enumerate(labels):
            column_left = left + column_width * index
            column_right = column_left + column_width
            x = column_left + column_width * 0.5
            hovered = index == self._hover_index
            width = 15.0 if index in {1, 2} else 13.0
            height = 10.0 if index in {1, 2} else 9.0
            if hovered:
                width += 4.0
                height += 2.0
            port = QRectF(x - width / 2, mid_y - height / 2, width, height)
            alpha = 74 if hovered else (48 if index in {1, 2} else 32)
            _paint_source_port(painter, port, active=self._active, hovered=hovered, alpha=alpha)
            self._node_hitboxes[index] = QRectF(
                column_left,
                rect.top(),
                column_width,
                rect.height(),
            )

            if index:
                separator = QLinearGradient(
                    QPointF(column_left, rect.top() + 8.0),
                    QPointF(column_left, rect.bottom() - 8.0),
                )
                separator.setColorAt(0.0, QColor(255, 255, 255, 0))
                separator.setColorAt(0.5, QColor(255, 255, 255, 8 if self._active else 3))
                separator.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.setPen(QPen(QBrush(separator), 0.42))
                painter.drawLine(
                    QPointF(column_left, rect.top() + 8.0),
                    QPointF(column_left, rect.bottom() - 8.0),
                )

            if hovered:
                painter.setPen(QPen(QColor(255, 255, 255, 24), 0.42))
                painter.drawRect(port.adjusted(-3.0, -2.0, 3.0, 2.0))
                text_color = QColor(theme.FG)
            else:
                text_color = QColor(theme.FG_DIM)
                text_color.setAlpha(142 if index in {1, 2} else 112)
            painter.setPen(text_color)
            painter.drawText(
                QRectF(column_left + 4.0, rect.bottom() - 22.0, column_width - 8.0, 18.0),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

    def _paint_source_calibration_gate(self, painter: QPainter, rect: QRectF) -> None:
        if rect.width() < 180 or rect.height() < 34:
            return
        phase = self._phase if self._active and not theme.reduce_motion_enabled() else 0.0
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        edge = QLinearGradient(rect.topLeft(), rect.topRight())
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.34, QColor(246, 248, 250, 6 if self._active else 3))
        edge.setColorAt(0.72, QColor(214, 232, 238, 3 if self._active else 1))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(edge), 0.34))
        painter.drawLine(QPointF(rect.left() + 4, rect.top() + 1), QPointF(rect.right() - 4, rect.top() + 1))
        painter.drawLine(QPointF(rect.left() + 4, rect.bottom() - 1), QPointF(rect.right() - 4, rect.bottom() - 1))

        columns = len(self._ROUTE_STAGES)
        painter.setPen(QPen(QColor(255, 255, 255, 2 if self._active else 1), 0.28))
        for index in range(columns):
            x = rect.left() + rect.width() * index / max(1, columns - 1)
            painter.drawLine(QPointF(x, rect.top() + 4), QPointF(x, rect.bottom() - 4))
            for step in range(3):
                y = rect.top() + 7 + step * max(4.0, rect.height() / 4)
                hot = index in {0, 1, 2} or (self._active and step == 1)
                pulse = (1 + math.sin(phase * math.tau + index * 0.74 + step * 0.51)) / 2
                _paint_signal_pixel(
                    painter,
                    QPointF(x, y),
                    1.2 if hot else 0.9,
                    QColor(246, 248, 250, (10 if hot else 4) + int(pulse * (8 if hot else 2))),
                )

        scan_x = rect.left() + rect.width() * phase
        scan = QLinearGradient(QPointF(scan_x, rect.top()), QPointF(scan_x, rect.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, QColor(246, 248, 250, 9 if self._active else 4))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.35))
        painter.drawLine(QPointF(scan_x, rect.top() + 3), QPointF(scan_x, rect.bottom() - 3))

        lane_y = rect.bottom() - 7
        lane = QLinearGradient(QPointF(rect.left() + 8, lane_y), QPointF(rect.right() - 8, lane_y))
        lane.setColorAt(0.0, QColor(255, 255, 255, 0))
        lane.setColorAt(0.44, QColor(255, 255, 255, 4 if self._active else 2))
        lane.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lane), 0.32))
        painter.drawLine(QPointF(rect.left() + 8, lane_y), QPointF(rect.right() - 8, lane_y))
        painter.restore()

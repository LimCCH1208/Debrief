"""Project import issue dialog."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"

def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, int(value))))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    failed: bool = False,
    alpha: int = 72,
) -> None:
    fill = QLinearGradient(port.topLeft(), port.bottomRight())
    fill.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    fill.setColorAt(0.48, _alpha(_NODE_HOT if failed else _NODE_MID, 10 if active else 5))
    fill.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fill))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    tone = _NODE_HOT if failed or active else _NODE_MID
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, alpha + (34 if failed else 0)), 0.68 if failed else 0.54))
    corner = min(4.8, port.width() * 0.25, port.height() * 0.48)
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
    lane.setColorAt(0.50, _alpha(tone, 26 if failed else 13))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.5 if failed else 1.7,
        _alpha(_NODE_HOT if failed else _NODE_MID, 136 if failed else (88 if active else 48)),
    )


def _paint_source_field_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 5,
    edge_alpha: int = 14,
    signal_alpha: int | None = None,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(min(168, 78 + fill_alpha * 7 + (34 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    field_wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    field_wash.setColorAt(0.0, QColor(255, 255, 255, min(22, fill_alpha + (10 if active else 3))))
    field_wash.setColorAt(0.52, QColor(255, 255, 255, max(2, fill_alpha // 2)))
    field_wash.setColorAt(1.0, QColor(0, 0, 0, 30 if active else 22))
    painter.setBrush(QBrush(field_wash))
    painter.drawRect(rect.adjusted(0.4, 0.4, -0.4, -0.4))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (10 if active else 0)), 0.74))
    painter.drawRect(rect)
    _paint_source_scan_spine(
        painter,
        rect,
        signal_alpha=(edge_alpha + (8 if active else 0)) if signal_alpha is None else signal_alpha,
    )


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


def _paint_import_black_field(painter: QPainter, rect: QRectF, phase: float) -> None:
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor(6, 7, 8, 255))
    base.setColorAt(0.44, QColor(1, 2, 3, 255))
    base.setColorAt(1.0, QColor(0, 0, 0, 255))
    painter.fillRect(rect, QBrush(base))

    upper = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.12, rect.top() + rect.height() * 0.07),
        QPointF(rect.left() + rect.width() * 0.82, rect.top() + rect.height() * 0.18),
    )
    upper.setColorAt(0.0, QColor(255, 255, 255, 0))
    upper.setColorAt(0.42, QColor(229, 240, 246, 8))
    upper.setColorAt(0.70, QColor(174, 231, 255, 3))
    upper.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(upper))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.10,
            rect.top() + rect.height() * 0.04,
            rect.width() * 0.78,
            rect.height() * 0.18,
        )
    )

    lower = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.05, rect.bottom() - rect.height() * 0.08),
        QPointF(rect.right() - rect.width() * 0.18, rect.bottom() - rect.height() * 0.18),
    )
    lower.setColorAt(0.0, QColor(255, 255, 255, 0))
    lower.setColorAt(0.50, QColor(180, 212, 224, 3))
    lower.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(lower))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.05,
            rect.bottom() - rect.height() * 0.20,
            rect.width() * 0.68,
            rect.height() * 0.14,
        )
    )

    scan_y = rect.top() + rect.height() * (0.20 + math.sin(phase * math.tau) * 0.014)
    signal = QLinearGradient(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, 11))
    signal.setColorAt(0.66, QColor(174, 231, 255, 4))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.60))
    painter.drawLine(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))

    fade = QLinearGradient(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
    fade.setColorAt(0.0, QColor(0, 0, 0, 0))
    fade.setColorAt(0.58, QColor(0, 0, 0, 70))
    fade.setColorAt(1.0, QColor(0, 0, 0, 218))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fade))
    painter.drawRect(rect)


def _paint_import_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: float = 1.0,
) -> None:
    marks = (
        (0.08, 0.12, 0.13),
        (0.18, 0.42, 0.56),
        (0.30, 0.19, 0.75),
        (0.43, 0.09, 0.34),
        (0.60, 0.24, 0.87),
        (0.73, 0.17, 0.47),
        (0.88, 0.33, 0.66),
        (0.12, 0.82, 0.28),
        (0.36, 0.70, 0.82),
        (0.54, 0.88, 0.38),
        (0.72, 0.74, 0.61),
        (0.92, 0.86, 0.05),
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    threshold = 0.18 + (1.0 - max(0.0, min(1.0, density))) * 0.22
    for index, (rx, ry, seed) in enumerate(marks):
        pulse = (1 + math.sin((phase + seed) * math.tau + index * 0.39)) / 2
        if pulse < threshold:
            continue
        x = rect.left() + rect.width() * rx + math.sin((phase + seed * 0.37) * math.tau) * 1.6
        y = rect.top() + rect.height() * ry + math.cos((phase + seed * 0.43) * math.tau) * 1.2
        alpha = 5 + int(pulse * 23 * max(0.35, min(1.0, density)))
        tone = QColor(214, 232, 238, alpha)
        if index in {4, 9}:
            tone = QColor(174, 231, 255, alpha + 4)
        size = 1.0 + (0.7 if pulse > 0.80 else 0.0)
        painter.setBrush(tone)
        painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        if pulse > 0.88:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, min(42, tone.alpha() + 10)), 0.36))
            painter.drawLine(QPointF(x - 2.4, y), QPointF(x + 2.4, y))
            painter.drawLine(QPointF(x, y - 2.4), QPointF(x, y + 2.4))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def _paint_import_wire_volume(painter: QPainter, center: QPointF, scale: float, phase: float) -> None:
    ax = phase * math.tau
    ay = phase * math.tau * 0.54 + 0.55
    cax = math.cos(ax)
    sax = math.sin(ax)
    cay = math.cos(ay)
    say = math.sin(ay)
    raw_points = (
        (-0.86, -0.50, -0.66),
        (0.86, -0.50, -0.66),
        (-0.86, 0.50, -0.66),
        (0.86, 0.50, -0.66),
        (-0.58, -0.34, 0.66),
        (0.58, -0.34, 0.66),
        (-0.58, 0.34, 0.66),
        (0.58, 0.34, 0.66),
    )
    projected: list[tuple[QPointF, float]] = []
    for x, y, z in raw_points:
        yz = y * cax - z * sax
        zz = y * sax + z * cax
        xx = x * cay + zz * say
        depth = -x * say + zz * cay
        projected.append((
            QPointF(center.x() + xx * scale, center.y() + (yz * 0.84 - depth * 0.24) * scale),
            depth,
        ))
    edges = (
        (0, 1),
        (1, 3),
        (3, 2),
        (2, 0),
        (4, 5),
        (5, 7),
        (7, 6),
        (6, 4),
        (0, 4),
        (1, 5),
        (2, 6),
        (3, 7),
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for start, end in edges:
        point_a, depth_a = projected[start]
        point_b, depth_b = projected[end]
        depth = (depth_a + depth_b) / 2
        alpha = 7 + int((depth + 1.0) * 9)
        painter.setPen(QPen(QColor(214, 232, 238, max(6, min(alpha, 30))), 0.46))
        painter.drawLine(point_a, point_b)
    painter.setPen(Qt.PenStyle.NoPen)
    for point, depth in projected:
        alpha = 9 + int((depth + 1.0) * 8)
        painter.setBrush(QColor(246, 248, 250, max(8, min(alpha, 29))))
        painter.drawRect(QRectF(point.x() - 0.75, point.y() - 0.75, 1.5, 1.5))


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = _NODE_MID,
    alpha: int = 76,
    span: float = 16.0,
    inset: float = 7.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_alpha(color, alpha), 0.66)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    painter.setPen(pen)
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


class _ImportReturnButton(QPushButton):
    """Cold black return command for the project intake dialog."""

    def __init__(self, text: str = "回到项目入口", parent=None):
        super().__init__(text, parent)
        self.setObjectName("ImportReturnButton")
        self.setAccessibleName("回到项目入口")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(190, 38)
        self.setStyleSheet("QPushButton#ImportReturnButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=10 if enabled else 4,
            edge_alpha=22 if enabled else 9,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 11))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 7.2, node.y() - 5.4, 14.4, 10.8),
            active=enabled,
            failed=False,
            alpha=82 if engaged else 56,
        )
        self._paint_return_arrow(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_width = max(64, int(rect.width() - 46))
        label = painter.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, text_width)
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 8, text_width, rect.height() - 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_return_arrow(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 138 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 3.5, center.y()), QPointF(center.x() + 3.5, center.y()))
        path = QPainterPath()
        path.moveTo(center.x() - 0.2, center.y() - 3.6)
        path.lineTo(center.x() - 4.3, center.y())
        path.lineTo(center.x() - 0.2, center.y() + 3.6)
        painter.drawPath(path)
        painter.restore()


class _ImportIssueRail(QFrame):
    """Source-port diagnostic rail for a failed project intake path."""

    _STEPS = ("文件夹", "代码证据", "复盘路径")
    _FAILED_LABELS = ("文件夹不可读", "代码证据缺失", "复盘路径未建立")

    def __init__(self, failed_step: int = 1, parent: QWidget | None = None):
        super().__init__(parent)
        self._failed_step = self._clamp_step(failed_step)
        self._phase = 0.18
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(46)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumSize(330, 184)
        self.setMaximumHeight(210)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("项目接入问题信号")
        self.setAccessibleDescription("项目接入 source-port 诊断: 文件夹、代码证据、复盘路径")
        self.setToolTip("文件夹、代码证据、复盘路径的接入失败定位")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(372, 194)

    def uses_source_ports(self) -> bool:
        return True

    def uses_evidence_lattice(self) -> bool:
        return True

    def uses_motion_accents(self) -> bool:
        return True

    def set_failed_step(self, failed_step: int) -> None:
        self._failed_step = self._clamp_step(failed_step)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audits."""
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        self._reduced_motion = theme.reduce_motion_enabled()
        should_run = self.isVisible() and not self._reduced_motion
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def _advance_phase(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def _clamp_step(self, failed_step: int) -> int:
        return max(0, min(len(self._STEPS) - 1, int(failed_step or 0)))

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        self._paint_source_field(painter, rect)
        self._paint_header(painter, rect)

        signal = rect.adjusted(14, 32, -14, -50)
        self._paint_route_grid(painter, signal)
        self._paint_issue_core(painter, signal)
        self._paint_scan_beam(painter, signal)
        self._paint_stage_path(painter, rect.adjusted(16, rect.height() - 47, -16, -8))
        painter.end()

    def _paint_source_field(self, painter: QPainter, rect: QRectF) -> None:
        _paint_source_field_surface(painter, rect, fill_alpha=3, edge_alpha=8)
        _paint_corner_brackets(painter, rect, alpha=58, span=18, inset=7)
        phase = 0.0 if self._reduced_motion else self._phase
        _paint_import_signal_specks(painter, rect.adjusted(12, 10, -12, -10), phase, density=0.64)
        if rect.width() > 330:
            _paint_import_wire_volume(
                painter,
                QPointF(rect.right() - 48, rect.top() + 54),
                11,
                (phase + 0.40) % 1.0,
            )

    def _paint_header(self, painter: QPainter, rect: QRectF) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 14, rect.top() + 10),
            "INTAKE CHECK",
            scale=1,
            color=_alpha(_NODE_DIM, 170),
        )
        failed = self._FAILED_LABELS[self._failed_step]
        status = f"NODE {self._failed_step}"
        status_size = _pixel_text_size(status, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - status_size.width() - 14, rect.top() + 10),
            status,
            scale=1,
            color=_alpha(_NODE_HOT, 170),
        )
        status_font = QFont()
        status_font.setPointSize(7)
        painter.setFont(status_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.right() - 164, rect.top() + 22, 150, 13),
            Qt.AlignmentFlag.AlignRight,
            failed,
        )

    def _paint_route_grid(self, painter: QPainter, rect: QRectF) -> None:
        floor = QRectF(rect.left() + 6, rect.bottom() - 46, rect.width() - 12, 42)
        field_wash = QLinearGradient(floor.topLeft(), floor.topRight())
        field_wash.setColorAt(0.0, QColor(255, 255, 255, 10))
        field_wash.setColorAt(0.46, _alpha(_NODE_MID, 10))
        field_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field_wash))
        painter.drawRect(floor)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.7))
        painter.drawLine(QPointF(floor.left() + 18, floor.top()), QPointF(floor.right() - 18, floor.top()))
        painter.drawLine(QPointF(floor.left(), floor.bottom()), QPointF(floor.right(), floor.bottom()))

        for row in range(3):
            t = (row + 1) / 4
            y = floor.top() + floor.height() * t
            inset = 28 * (1 - t)
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 5), 0.7))
            painter.drawLine(QPointF(floor.left() + inset, y), QPointF(floor.right() - inset, y))

        for index in range(7):
            t = index / 8
            x_top = floor.left() + 32 + (floor.width() - 64) * t
            x_bottom = floor.left() + floor.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
            painter.drawLine(QPointF(x_top, floor.top()), QPointF(x_bottom, floor.bottom()))

    def _paint_issue_core(self, painter: QPainter, rect: QRectF) -> None:
        center = QPointF(rect.center().x(), rect.top() + rect.height() * 0.45)
        phase = self._phase * math.pi * 2

        field = QRectF(
            rect.left() + rect.width() * 0.12,
            center.y() - rect.height() * 0.33,
            rect.width() * 0.76,
            rect.height() * 0.62,
        )
        wash = QLinearGradient(field.topLeft(), field.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.42, _alpha(_NODE_MID, 12))
        wash.setColorAt(0.68, _alpha(_NODE_HOT, 5))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(field)
        _paint_corner_brackets(painter, field, color=_NODE_HOT, alpha=54, span=16, inset=5)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_DIM, 24), 0.48))
        for index in range(1, 5):
            x = field.left() + field.width() * index / 5
            painter.drawLine(QPointF(x, field.top() + 4), QPointF(x, field.bottom() - 4))
        for index in range(1, 4):
            y = field.top() + field.height() * index / 4
            painter.drawLine(QPointF(field.left() + 4, y), QPointF(field.right() - 4, y))

        for index in range(3):
            pulse = (1 + math.sin(phase + index * 0.72)) / 2
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(_NODE_MID, 12 + int(pulse * 12)), 0.6))
            track = field.adjusted(14 + index * 18, 8 + index * 7, -14 - index * 18, -8 - index * 7)
            painter.drawRect(track)

        self._paint_signal_particles(painter, field, phase)
        self._paint_evidence_lattice(painter, field, phase)

        core = QRectF(center.x() - 28, center.y() - 12, 56, 24)
        _paint_source_port(painter, core, active=True, failed=True, alpha=128)
        painter.setPen(QPen(_alpha(_NODE_HOT, 92), 0.66))
        painter.drawLine(QPointF(field.left() + 16, center.y()), QPointF(core.left() - 3, center.y()))
        painter.drawLine(QPointF(core.right() + 3, center.y()), QPointF(field.right() - 16, center.y()))

    def _paint_signal_particles(self, painter: QPainter, field: QRectF, phase: float) -> None:
        painter.save()
        for index in range(8):
            t = index / 7
            depth = (1 + math.sin(phase + index * 0.74)) / 2
            point = QPointF(
                field.left() + field.width() * (0.09 + t * 0.82),
                field.center().y() + math.sin(phase * 0.36 + index * 1.38) * field.height() * 0.34,
            )
            tail = QPointF(point.x() - 7.0 - depth * 5.0, point.y())
            tone = _NODE_HOT if index in {1, 5} else _NODE_MID
            painter.setPen(QPen(_alpha(tone, 24 + int(depth * 42)), 0.9 + depth * 0.7))
            painter.drawLine(tail, point)
            _paint_signal_pixel(painter, point, 1.6 + depth * 1.8, _alpha(tone, 52 + int(depth * 68)))
        painter.restore()

    def _paint_evidence_lattice(self, painter: QPainter, field: QRectF, phase: float) -> None:
        labels = ("LOCAL", "EVIDENCE", "ROUTE")
        y = field.center().y()
        points = [
            QPointF(field.left() + field.width() * 0.18, y - field.height() * 0.18),
            QPointF(field.left() + field.width() * 0.50, y),
            QPointF(field.left() + field.width() * 0.82, y + field.height() * 0.16),
        ]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for index, point in enumerate(points):
            failed = index == self._failed_step
            port = QRectF(point.x() - (17 if failed else 14), point.y() - (10 if failed else 8), 34 if failed else 28, 20 if failed else 16)
            _paint_source_port(painter, port, active=index <= self._failed_step, failed=failed, alpha=120 if failed else 68)
            _draw_pixel_text(
                painter,
                QPointF(port.center().x() - _pixel_text_size(labels[index], scale=1).width() / 2, port.bottom() + 8),
                labels[index],
                scale=1,
                color=_alpha(_NODE_HOT if failed else _NODE_DIM, 116 if failed else 78),
            )
        for index in range(len(points) - 1):
            start = points[index]
            end = points[index + 1]
            active = index < self._failed_step
            shimmer = (1 + math.sin(phase + index * 0.72)) / 2
            painter.setPen(QPen(_alpha(_NODE_HOT if active else _NODE_DIM, 42 + int(shimmer * 28) if active else 28), 0.72))
            painter.drawLine(start, QPointF((start.x() + end.x()) / 2, start.y()))
            painter.drawLine(QPointF((start.x() + end.x()) / 2, start.y()), QPointF((start.x() + end.x()) / 2, end.y()))
            painter.drawLine(QPointF((start.x() + end.x()) / 2, end.y()), end)

    def _paint_scan_beam(self, painter: QPainter, rect: QRectF) -> None:
        phase = self._phase
        x = rect.left() + rect.width() * phase
        beam_width = max(28.0, rect.width() * 0.13)
        beam = QRectF(x - beam_width / 2, rect.top() + 6, beam_width, rect.height() - 18)
        gradient = QLinearGradient(beam.topLeft(), beam.topRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 0))
        gradient.setColorAt(0.5, _alpha(_NODE_HOT, 34))
        gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawRect(beam)

    def _paint_stage_path(self, painter: QPainter, rect: QRectF) -> None:
        left = rect.left() + 14
        right = rect.right() - 14
        span = max(1.0, right - left)
        mid_y = rect.top() + 13
        points = [
            QPointF(left + span * index / max(1, len(self._STEPS) - 1), mid_y + math.sin(index * 1.25) * 3.6)
            for index in range(len(self._STEPS))
        ]

        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 54), 3.2))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawPath(path)

        active_path = QPainterPath(points[0])
        for point in points[1:self._failed_step + 1]:
            active_path.lineTo(point)
        painter.setPen(QPen(_alpha(_NODE_HOT, 100), 1.7))
        painter.drawPath(active_path)

        if self._failed_step > 0:
            pulse_t = self._phase
            start = points[0]
            end = points[self._failed_step]
            pulse = QPointF(
                start.x() + (end.x() - start.x()) * pulse_t,
                start.y() + (end.y() - start.y()) * pulse_t,
            )
            painter.setPen(QPen(_alpha(_NODE_HOT, 76), 1.3))
            painter.drawLine(QPointF(max(start.x(), pulse.x() - span * 0.10), pulse.y()), pulse)

        label_font = QFont()
        label_font.setPointSize(7)
        painter.setFont(label_font)
        for index, (label, point) in enumerate(zip(self._STEPS, points)):
            ready = index < self._failed_step
            failed = index == self._failed_step
            tone = _NODE_MID if ready else (_NODE_HOT if failed else theme.FG_FAINT)
            port = QRectF(point.x() - (8.0 if failed else 6.4), point.y() - (5.5 if failed else 4.4), 16.0 if failed else 12.8, 11.0 if failed else 8.8)
            _paint_source_port(painter, port, active=ready or failed, failed=failed, alpha=112 if failed else 70)

            label_font.setBold(failed)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if failed else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 42, rect.bottom() - 13, 84, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class _ImportPanelFrame(QFrame):
    """Thin source frame used by the import issue dialog."""

    def __init__(
        self,
        *,
        fill_alpha: int = 5,
        frame_alpha: int = 18,
        signal_alpha: int = 24,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._fill_alpha = fill_alpha
        self._frame_alpha = frame_alpha
        self._signal_alpha = signal_alpha
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet("background: transparent; border: none; QLabel { background: transparent; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_field_surface(
            painter,
            rect,
            fill_alpha=max(1, self._fill_alpha),
            edge_alpha=max(6, min(18, self._frame_alpha)),
            signal_alpha=max(5, min(32, self._signal_alpha)),
        )
        _paint_corner_brackets(painter, rect, alpha=max(42, min(84, self._frame_alpha * 3)), span=16, inset=7)
        painter.end()


class ProjectImportIssueDialog(QDialog):
    """A source-field dialog for project intake validation/import failures."""

    _FAILED_LABELS = _ImportIssueRail._FAILED_LABELS

    def __init__(
        self,
        title: str,
        detail: str,
        *,
        path_text: str = "",
        recovery: str = "拖入包含代码的项目文件夹，或回到 agent 列表选择另一条项目记忆。",
        failed_step: int = 1,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        failed_step = max(0, min(len(self._FAILED_LABELS) - 1, int(failed_step or 0)))
        self.setWindowTitle(title)
        self.setAccessibleName("项目接入问题")
        self.setMinimumWidth(720)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            f"QDialog {{ background: {theme.BG}; color: {theme.FG}; }}"
            "QLabel { background: transparent; }"
        )
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(72)
        self._ambient_timer.timeout.connect(self._advance_ambient)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 16)
        layout.setSpacing(12)

        hero = _ImportPanelFrame(fill_alpha=7, frame_alpha=22, signal_alpha=28)
        hero.setObjectName("ImportIssueHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(16, 15, 16, 16)
        hero_layout.setSpacing(16)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(9)

        copy.addWidget(_PixelLabel("INTAKE INTERRUPT", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignLeft)

        self._title = QLabel(title)
        self._title.setWordWrap(True)
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 22px; font-weight: 760;")
        copy.addWidget(self._title)

        self._detail = QLabel(detail)
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; line-height: 145%;")
        copy.addWidget(self._detail)

        self._stage = QLabel(f"失败定位 · {self._FAILED_LABELS[failed_step]}")
        self._stage.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,20); "
            "border-bottom: 1px solid rgba(255,255,255,8); "
            "padding: 8px 10px; font-size: 12px; font-weight: 650;"
        )
        copy.addWidget(self._stage)
        copy.addStretch(1)
        hero_layout.addLayout(copy, 4)

        self._rail = _ImportIssueRail(failed_step)
        hero_layout.addWidget(self._rail, 5)
        layout.addWidget(hero)

        path_box = _ImportPanelFrame(fill_alpha=4, frame_alpha=15, signal_alpha=16)
        path_box.setObjectName("ImportIssuePath")
        path_layout = QVBoxLayout(path_box)
        path_layout.setContentsMargins(12, 10, 12, 10)
        path_layout.setSpacing(4)
        path_layout.addWidget(_PixelLabel("LOCAL PATH", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignLeft)
        self._path = QLabel(path_text)
        self._path.setWordWrap(True)
        self._path.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; font-family: {theme.FONT_MONO};")
        path_layout.addWidget(self._path)
        if path_text:
            layout.addWidget(path_box)
        else:
            path_box.hide()

        recovery_box = _ImportPanelFrame(fill_alpha=5, frame_alpha=17, signal_alpha=20)
        recovery_box.setObjectName("ImportIssueRecovery")
        recovery_layout = QHBoxLayout(recovery_box)
        recovery_layout.setContentsMargins(12, 10, 12, 10)
        recovery_layout.setSpacing(10)
        recovery_marker = QLabel()
        recovery_marker.setFixedSize(8, 8)
        recovery_marker.setStyleSheet(
            "background: rgba(242,245,248,150); border: 1px solid rgba(255,255,255,64);"
        )
        recovery_layout.addWidget(recovery_marker, 0, Qt.AlignmentFlag.AlignTop)
        recovery_text = QVBoxLayout()
        recovery_text.setContentsMargins(0, 0, 0, 0)
        recovery_text.setSpacing(3)
        recovery_text.addWidget(_PixelLabel("RECOVERY PATH", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignLeft)
        self._recovery = QLabel(recovery)
        self._recovery.setWordWrap(True)
        self._recovery.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; line-height: 140%;")
        recovery_text.addWidget(self._recovery)
        recovery_layout.addLayout(recovery_text, 1)
        layout.addWidget(recovery_box)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addStretch(1)
        self._ok = _ImportReturnButton("回到项目入口")
        self._ok.clicked.connect(self.accept)
        actions.addWidget(self._ok)
        layout.addLayout(actions)

    def uses_import_black_field(self) -> bool:
        return True

    def uses_import_motion_accents(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = float(phase or 0.0) % 1.0
        if hasattr(self, "_rail"):
            self._rail.set_animation_phase(self._ambient_phase)
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self.set_animation_phase(self._ambient_phase + 0.006)

    def _sync_ambient_timer(self) -> None:
        active = self.isVisible() and not theme.reduce_motion_enabled()
        if active and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not active and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        _paint_import_black_field(painter, rect, phase)

        field = rect.adjusted(16, 16, -16, -16)
        _paint_import_signal_specks(painter, field, phase, density=0.82)
        if field.width() > 540 and field.height() > 360:
            _paint_import_wire_volume(
                painter,
                QPointF(field.right() - 42, field.bottom() - 48),
                15,
                (phase + 0.62) % 1.0,
            )

        drift = int(phase * 32)
        for x in range(int(field.left()) - 32 + drift, int(field.right()), 32):
            for y in range(int(field.top()), int(field.bottom()), 32):
                pulse = (1 + math.sin(phase * math.tau + x * 0.017 + y * 0.021)) / 2
                if (x * 5 + y * 7) % 23 == 0:
                    painter.setPen(QPen(QColor(255, 255, 255, 4 + int(pulse * 6)), 1))
                    painter.drawPoint(QPointF(x, y))

        top_trace = QLinearGradient(QPointF(field.left() + 10, field.top()), QPointF(field.right() - 10, field.top()))
        top_trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_trace.setColorAt(0.32, QColor(255, 255, 255, 11))
        top_trace.setColorAt(0.72, QColor(183, 191, 200, 8))
        top_trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(top_trace), 0.6))
        painter.drawLine(QPointF(field.left() + 10, field.top()), QPointF(field.right() - 10, field.top()))

        start = QPointF(field.left() + 18, field.bottom() - 28)
        elbow_a = QPointF(field.left() + field.width() * 0.34, field.bottom() - 28)
        elbow_b = QPointF(field.left() + field.width() * 0.34, field.top() + 38)
        end = QPointF(field.right() - 18, field.top() + 38)
        route = QPainterPath(start)
        route.lineTo(elbow_a)
        route.lineTo(elbow_b)
        route.lineTo(end)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 6), 0.7))
        painter.drawPath(route)
        painter.end()

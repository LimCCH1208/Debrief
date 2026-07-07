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
    QPolygonF,
    QRadialGradient,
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


def _paint_product_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 5,
    edge_alpha: int = 14,
    radius: float = 8.0,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(min(168, 78 + fill_alpha * 7 + (34 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRoundedRect(rect, radius, radius)

    material = QLinearGradient(rect.topLeft(), rect.bottomRight())
    material.setColorAt(0.0, QColor(255, 255, 255, min(22, fill_alpha + (10 if active else 3))))
    material.setColorAt(0.52, QColor(255, 255, 255, max(2, fill_alpha // 2)))
    material.setColorAt(1.0, QColor(0, 0, 0, 30 if active else 22))
    painter.setBrush(QBrush(material))
    painter.drawRoundedRect(rect.adjusted(0.4, 0.4, -0.4, -0.4), radius, radius)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (10 if active else 0)), 0.74))
    painter.drawRoundedRect(rect, radius, radius)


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

        _paint_product_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=10 if enabled else 4,
            edge_alpha=22 if enabled else 9,
            radius=8.0,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 11))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 7, 7)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 70 if engaged else 32 if enabled else 12))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 11, 1.1, rect.height() - 22), 0.55, 0.55)

        node = QPointF(rect.left() + 17, rect.center().y())
        painter.setPen(QPen(_alpha(_NODE_HOT, 72 if enabled else 28), 0.9))
        painter.setBrush(_alpha(_NODE_HOT, 15 if engaged else 8 if enabled else 4))
        painter.drawEllipse(node, 7.0, 7.0)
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
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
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
    """Spatial signal for a failed project intake path."""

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
        self.setToolTip("文件夹、代码证据、复盘路径的接入失败定位")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(372, 194)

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

        self._paint_material(painter, rect)
        self._paint_header(painter, rect)

        signal = rect.adjusted(14, 32, -14, -50)
        self._paint_projection_floor(painter, signal)
        self._paint_issue_core(painter, signal)
        self._paint_scan_beam(painter, signal)
        self._paint_stage_path(painter, rect.adjusted(16, rect.height() - 47, -16, -8))
        painter.end()

    def _paint_material(self, painter: QPainter, rect: QRectF) -> None:
        _paint_product_surface(painter, rect, fill_alpha=3, edge_alpha=8, radius=8.0)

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

    def _paint_projection_floor(self, painter: QPainter, rect: QRectF) -> None:
        floor = QRectF(rect.left() + 6, rect.bottom() - 46, rect.width() - 12, 42)
        deck = QPolygonF([
            QPointF(floor.left() + 32, floor.top()),
            QPointF(floor.right() - 32, floor.top()),
            QPointF(floor.right(), floor.bottom()),
            QPointF(floor.left(), floor.bottom()),
        ])
        material = QLinearGradient(floor.topLeft(), floor.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.46, _alpha(_NODE_MID, 16))
        material.setColorAt(1.0, QColor(0, 0, 0, 24))
        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawPolygon(deck)

        for row in range(3):
            t = (row + 1) / 4
            y = floor.top() + floor.height() * t
            inset = 28 * (1 - t)
            painter.setPen(QPen(QColor(255, 255, 255, 8 + row * 5), 0.7))
            painter.drawLine(QPointF(floor.left() + inset, y), QPointF(floor.right() - inset, y))

        for index in range(9):
            t = index / 8
            x_top = floor.left() + 32 + (floor.width() - 64) * t
            x_bottom = floor.left() + floor.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
            painter.drawLine(QPointF(x_top, floor.top()), QPointF(x_bottom, floor.bottom()))

    def _paint_issue_core(self, painter: QPainter, rect: QRectF) -> None:
        center = QPointF(rect.center().x(), rect.top() + rect.height() * 0.45)
        radius = min(rect.width() * 0.26, rect.height() * 0.50)
        radius = max(42.0, radius)
        phase = self._phase * math.pi * 2

        glow = QRadialGradient(center, radius * 1.82)
        glow.setColorAt(0.0, _alpha(_NODE_MID, 42))
        glow.setColorAt(0.48, _alpha(_NODE_HOT, 18))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, radius * 1.82, radius * 1.10)

        for index, scale in enumerate((1.34, 1.02, 0.72)):
            pulse = (1 + math.sin(phase + index * 0.72)) / 2
            painter.save()
            painter.translate(center)
            painter.rotate(-12 + index * 9)
            painter.scale(1.0, 0.46)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(_NODE_MID, 16 + int(pulse * 20)), 0.9))
            painter.drawEllipse(QPointF(0, 0), radius * scale, radius * scale)
            painter.restore()

        self._paint_orbit_particles(painter, center, radius, phase)

        points: list[QPointF] = []
        for index in range(5):
            angle = -math.pi / 2 + index * math.pi * 2 / 5 + math.sin(phase) * 0.025
            point_radius = radius * (0.86 if index % 2 else 0.98)
            points.append(
                QPointF(
                    center.x() + math.cos(angle) * point_radius,
                    center.y() + math.sin(angle) * point_radius * 0.78,
                )
            )
        prism = QPainterPath(points[0])
        for point in points[1:]:
            prism.lineTo(point)
        prism.closeSubpath()

        shadow = QPainterPath()
        shadow.addPath(prism)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 44))
        painter.translate(2.2, 3.0)
        painter.drawPath(shadow)
        painter.translate(-2.2, -3.0)

        prism_material = QLinearGradient(
            QPointF(center.x() - radius, center.y() - radius),
            QPointF(center.x() + radius, center.y() + radius),
        )
        prism_material.setColorAt(0.0, QColor(255, 255, 255, 30))
        prism_material.setColorAt(0.46, QColor(9, 10, 12, 218))
        prism_material.setColorAt(0.78, _alpha(_NODE_MID, 34))
        prism_material.setColorAt(1.0, QColor(0, 0, 0, 50))
        painter.setBrush(QBrush(prism_material))
        painter.setPen(QPen(QColor(255, 255, 255, 38), 1))
        painter.drawPath(prism)

        for index, point in enumerate(points):
            target = points[(index + 2) % len(points)]
            shimmer = (1 + math.sin(phase + index * 0.64)) / 2
            painter.setPen(QPen(_alpha(_NODE_MID, 18 + int(shimmer * 18)), 0.8))
            painter.drawLine(point, target)

        self._paint_dna_helix(painter, center, radius, phase)

        core = QRadialGradient(center, radius * 0.42)
        core.setColorAt(0.0, QColor(255, 255, 255, 74))
        core.setColorAt(0.40, _alpha(_NODE_HOT, 118))
        core.setColorAt(1.0, QColor(0, 0, 0, 72))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(core))
        painter.drawEllipse(center, radius * 0.18, radius * 0.18)
        painter.setPen(QPen(_alpha(_NODE_HOT, 138), 1.1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius * 0.23, radius * 0.23)

    def _paint_orbit_particles(self, painter: QPainter, center: QPointF, radius: float, phase: float) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(8):
            angle = phase * (0.58 + index * 0.025) + index * (math.pi * 2 / 8)
            depth = (1 + math.sin(angle + math.pi / 5)) / 2
            rx = radius * (1.23 + 0.06 * math.sin(index))
            ry = radius * 0.55
            point = QPointF(
                center.x() + math.cos(angle) * rx,
                center.y() + math.sin(angle) * ry + math.sin(angle * 2.0) * radius * 0.03,
            )
            tail = QPointF(
                point.x() - math.sin(angle) * (5.0 + depth * 4.0),
                point.y() + math.cos(angle) * (5.0 + depth * 4.0),
            )
            tone = _NODE_HOT if index in {1, 5} else _NODE_MID
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(tone, 24 + int(depth * 42)), 0.9 + depth * 0.7))
            painter.drawLine(tail, point)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone, 32 + int(depth * 46)))
            size = 1.5 + depth * 1.8
            painter.drawEllipse(point, size * 1.45, size * 1.45)
            painter.setBrush(_alpha(theme.FG, 38 + int(depth * 50)))
            painter.drawEllipse(point, size, size)
        painter.restore()

    def _paint_dna_helix(self, painter: QPainter, center: QPointF, radius: float, phase: float) -> None:
        height = radius * 1.56
        amplitude = radius * 0.33
        samples = 58
        turns = 1.64
        top = center.y() - height / 2
        left_path = QPainterPath()
        right_path = QPainterPath()
        left_points: list[QPointF] = []
        right_points: list[QPointF] = []

        for index in range(samples + 1):
            t = index / samples
            y = top + height * t
            taper = math.sin(math.pi * t)
            wave = math.sin(t * math.pi * 2 * turns + phase)
            depth = 0.70 + taper * 0.30
            offset = wave * amplitude * depth
            perspective = math.cos(t * math.pi * 2 * turns + phase)
            lift = perspective * radius * 0.018
            left = QPointF(center.x() + offset, y + lift)
            right = QPointF(center.x() - offset, y - lift)
            left_points.append(left)
            right_points.append(right)
            if index == 0:
                left_path.moveTo(left)
                right_path.moveTo(right)
            else:
                left_path.lineTo(left)
                right_path.lineTo(right)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 58), 3.2))
        painter.drawPath(left_path)
        painter.drawPath(right_path)
        painter.setPen(QPen(_alpha(_NODE_MID, 112), 1.75))
        painter.drawPath(left_path)
        painter.setPen(QPen(_alpha(_NODE_DIM, 84), 1.55))
        painter.drawPath(right_path)

        for index in range(4, samples, 6):
            point_a = left_points[index]
            point_b = right_points[index]
            energy = (1 + math.sin(phase + index * 0.38)) / 2
            tone = _NODE_HOT if index in (16, 34) else _NODE_MID
            painter.setPen(QPen(_alpha(tone, 24 + int(energy * 42)), 0.9))
            painter.drawLine(point_a, point_b)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(tone, 58 + int(energy * 36)))
            painter.drawEllipse(point_a, 1.9, 1.9)
            painter.drawEllipse(point_b, 1.9, 1.9)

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
            radius = 6.9 if failed else 5.6
            material = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            material.setColorAt(0.0, QColor(255, 255, 255, 50 if failed else 30))
            material.setColorAt(0.50, _alpha(tone, 126 if failed else 82))
            material.setColorAt(1.0, QColor(0, 0, 0, 74))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 50))
            painter.drawEllipse(QPointF(point.x() + 1.5, point.y() + 2.0), radius + 3.0, radius + 3.0)
            painter.setBrush(QBrush(material))
            painter.setPen(QPen(_alpha(tone, 126), 1))
            painter.drawEllipse(point, radius, radius)

            label_font.setBold(failed)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if failed else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 42, rect.bottom() - 13, 84, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class _ImportPanelFrame(QFrame):
    """Thin dematerialized frame used by the import issue dialog."""

    def __init__(
        self,
        *,
        fill_alpha: int = 5,
        frame_alpha: int = 18,
        signal_alpha: int = 24,
        left_signal: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._fill_alpha = fill_alpha
        self._frame_alpha = frame_alpha
        self._signal_alpha = signal_alpha
        self._left_signal = left_signal
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet("background: transparent; border: none; QLabel { background: transparent; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _ = self._signal_alpha
        _paint_product_surface(
            painter,
            rect,
            fill_alpha=max(1, self._fill_alpha),
            edge_alpha=max(6, min(18, self._frame_alpha)),
            radius=8.0,
        )
        if self._left_signal:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(_NODE_HOT, 54))
            painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 14, 1.1, rect.height() - 28), 0.55, 0.55)
        painter.end()


class ProjectImportIssueDialog(QDialog):
    """A material dialog for project intake validation/import failures."""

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
            f"QDialog {{ background: #000000; color: {theme.FG}; }}"
            "QLabel { background: transparent; }"
        )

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
            "border-left: 1px solid rgba(255,255,255,48); "
            "padding: 8px 10px; font-size: 12px; font-weight: 650;"
        )
        copy.addWidget(self._stage)
        copy.addStretch(1)
        hero_layout.addLayout(copy, 4)

        self._rail = _ImportIssueRail(failed_step)
        hero_layout.addWidget(self._rail, 5)
        layout.addWidget(hero)

        path_box = _ImportPanelFrame(fill_alpha=4, frame_alpha=15, signal_alpha=16, left_signal=True)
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
            f"background: rgba(242,245,248,150); border: 1px solid rgba(255,255,255,64); border-radius: 4px;"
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

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(0, 0, 0))

        field = rect.adjusted(16, 16, -16, -16)
        drift = int((self._rail._phase if hasattr(self, "_rail") else 0.0) * 18)
        painter.setPen(QPen(QColor(255, 255, 255, 9), 1))
        for x in range(int(field.left()), int(field.right()), 32):
            for y in range(int(field.top()), int(field.bottom()), 32):
                if (x * 5 + y * 7 + drift) % 23 == 0:
                    painter.drawPoint(QPointF(x, y))

        top_trace = QLinearGradient(QPointF(field.left() + 10, field.top()), QPointF(field.right() - 10, field.top()))
        top_trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_trace.setColorAt(0.32, QColor(255, 255, 255, 11))
        top_trace.setColorAt(0.72, QColor(183, 191, 200, 8))
        top_trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_trace), 0.6))
        painter.drawLine(QPointF(field.left() + 10, field.top()), QPointF(field.right() - 10, field.top()))

        route = QPainterPath(QPointF(field.left() + 18, field.bottom() - 28))
        route.cubicTo(
            field.left() + field.width() * 0.30,
            field.bottom() - 58,
            field.left() + field.width() * 0.62,
            field.top() + 40,
            field.right() - 18,
            field.top() + 38,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 6), 0.7))
        painter.drawPath(route)
        painter.end()

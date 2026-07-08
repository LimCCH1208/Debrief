"""Step 2h: 首次进课程页的引导蒙层 — 3 步告诉用户怎么用.

效果:
- 黑色半透明遮罩盖在 CurriculumView 上
- 当前 step 高亮一个"目标区域"(挖洞 + 描边)
- 旁边浮一个 tooltip 框说明 + [下一步 → / 跳过] 按钮
- 关掉一次后写入 %APPDATA%/debrief/onboarding_seen.json, 后续不再弹
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import math

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import paint_black_field_lumen, paint_rotating_wire_geometry, paint_twinkling_star_specks


_FLAG_NAME = "curriculum_v1"
_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_SEGMENT_ACTIVE = _NODE_HOT
_SEGMENT_IDLE = "rgba(255,255,255,18)"

def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 78))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_alpha(_NODE_HOT, min(126, color.alpha() + 24)), 0.55))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_source_port(
    painter: QPainter,
    center: QPointF,
    size: float,
    tone: str | QColor,
    *,
    active: bool = False,
) -> None:
    qtone = QColor(tone)
    rect = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    body = QLinearGradient(rect.topLeft(), rect.bottomRight())
    body.setColorAt(0.0, QColor(255, 255, 255, 18 if active else 8))
    body.setColorAt(0.50, _alpha(qtone, 34 if active else 16))
    body.setColorAt(1.0, QColor(0, 0, 0, 124))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 72))
    painter.drawRect(rect.translated(1.0, 1.4).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_alpha(qtone, 128 if active else 70), 0.86))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.6)
    painter.setPen(QPen(_alpha(_NODE_HOT if active else qtone, 164 if active else 74), 0.72))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.20), _alpha(_NODE_HOT, 176))


def _paint_source_field(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 6,
    edge_alpha: int = 14,
    phase: float = 0.0,
) -> None:
    base = QColor(theme.BG_PANEL)
    base.setAlpha(min(150, 62 + fill_alpha * 6 + (16 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    source_layer = QLinearGradient(rect.topLeft(), rect.bottomRight())
    source_layer.setColorAt(0.0, QColor(255, 255, 255, min(18, fill_alpha + (7 if active else 3))))
    source_layer.setColorAt(0.48, QColor(255, 255, 255, max(1, fill_alpha // 3)))
    source_layer.setColorAt(1.0, QColor(0, 0, 0, 34 if active else 24))
    painter.setBrush(QBrush(source_layer))
    painter.drawRect(rect.adjusted(0.35, 0.35, -0.35, -0.35))
    paint_black_field_lumen(
        painter,
        rect.adjusted(1.2, 1.2, -1.2, -1.2),
        phase,
        tone="#D6E8EE",
        intensity=0.42 if active else 0.28,
        upper_bias=0.25,
    )

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (7 if active else 0)), 0.72))
    painter.drawRect(rect)
    _paint_source_scan_spine(painter, rect, signal_alpha=edge_alpha + (8 if active else 0))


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


def _paint_guide_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: float = 1.0,
) -> None:
    marks = (
        (0.08, 0.14, 0.11),
        (0.18, 0.42, 0.54),
        (0.30, 0.20, 0.73),
        (0.43, 0.10, 0.36),
        (0.59, 0.26, 0.88),
        (0.72, 0.16, 0.48),
        (0.88, 0.34, 0.68),
        (0.12, 0.82, 0.27),
        (0.35, 0.72, 0.80),
        (0.53, 0.88, 0.39),
        (0.70, 0.76, 0.62),
        (0.92, 0.86, 0.04),
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    threshold = 0.18 + (1.0 - max(0.0, min(1.0, density))) * 0.22
    for index, (rx, ry, seed) in enumerate(marks):
        pulse = (1 + math.sin((phase + seed) * math.tau + index * 0.41)) / 2
        if pulse < threshold:
            continue
        x = rect.left() + rect.width() * rx + math.sin((phase + seed * 0.37) * math.tau) * 1.6
        y = rect.top() + rect.height() * ry + math.cos((phase + seed * 0.43) * math.tau) * 1.2
        alpha = 5 + int(pulse * 22 * max(0.35, min(1.0, density)))
        tone = QColor(214, 232, 238, alpha)
        if index in {4, 9}:
            tone = QColor(174, 231, 255, alpha + 4)
        size = 1.0 + (0.7 if pulse > 0.80 else 0.0)
        painter.setBrush(tone)
        painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        if pulse > 0.88:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, min(40, tone.alpha() + 10)), 0.36))
            painter.drawLine(QPointF(x - 2.4, y), QPointF(x + 2.4, y))
            painter.drawLine(QPointF(x, y - 2.4), QPointF(x, y + 2.4))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def _paint_guide_wire_volume(painter: QPainter, center: QPointF, scale: float, phase: float) -> None:
    ax = phase * math.tau
    ay = phase * math.tau * 0.54 + 0.5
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
    alpha: int = 88,
    span: float = 18.0,
    inset: float = 7.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_alpha(color, alpha), 0.78)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    painter.setPen(pen)
    left = rect.left() + inset
    right = rect.right() - inset
    top = rect.top() + inset
    bottom = rect.bottom() - inset
    for sx, ex, y in ((left, left + span, top), (right, right - span, top), (left, left + span, bottom), (right, right - span, bottom)):
        painter.drawLine(QPointF(sx, y), QPointF(ex, y))
    for x, sy, ey in ((left, top, top + span), (right, top, top + span), (left, bottom, bottom - span), (right, bottom, bottom - span)):
        painter.drawLine(QPointF(x, sy), QPointF(x, ey))
    painter.restore()


class _GuideGlyph(QFrame):
    """Small vector beacon for the onboarding guide."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.setAccessibleName("导览信标")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        source_layer = QLinearGradient(rect.topLeft(), rect.bottomRight())
        source_layer.setColorAt(0.0, QColor(255, 255, 255, 16))
        source_layer.setColorAt(0.58, QColor(0, 0, 0, 10))
        source_layer.setColorAt(1.0, QColor(0, 0, 0, 56))
        painter.setPen(QPen(_alpha(_NODE_MID, 68), 0.82))
        painter.setBrush(QBrush(source_layer))
        painter.drawRect(rect)
        paint_black_field_lumen(
            painter,
            rect.adjusted(1.0, 1.0, -1.0, -1.0),
            0.18,
            tone="#D6E8EE",
            intensity=0.34,
            upper_bias=0.25,
        )
        _paint_corner_brackets(painter, rect, alpha=76, span=7, inset=4)

        center = rect.center()
        points = [
            QPointF(rect.left() + 9, rect.bottom() - 10),
            QPointF(center.x(), rect.top() + 9),
            QPointF(rect.right() - 9, rect.bottom() - 10),
        ]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_HOT, 104), 0.92))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])
        painter.drawLine(points[2], points[0])
        painter.setPen(QPen(_alpha(_NODE_DIM, 54), 0.68))
        painter.drawLine(QPointF(rect.left() + 6, center.y()), QPointF(rect.right() - 6, center.y()))
        painter.drawLine(QPointF(center.x(), rect.top() + 6), QPointF(center.x(), rect.bottom() - 6))
        for index, point in enumerate(points):
            _paint_signal_pixel(
                painter,
                point,
                3.8 if index == 1 else 3.2,
                _alpha(_NODE_HOT if index == 1 else _NODE_MID, 170 if index == 1 else 112),
            )
        painter.end()


class _GuidePrimaryButton(QPushButton):
    """Black path-advance button for the onboarding guide."""

    def __init__(self, text: str = "下一步", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("下一步新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(38)
        self.setMinimumWidth(116)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field(
            painter,
            rect,
            active=engaged,
            fill_alpha=14 if pressed else 11 if enabled else 4,
            edge_alpha=28 if engaged else 17 if enabled else 8,
        )

        node = QPointF(rect.left() + 18, rect.center().y())
        _paint_source_port(painter, node, 13.0, _NODE_HOT, active=engaged)
        self._paint_arrow(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 11, rect.width() - 44, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_arrow(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 138 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 3.5, center.y()), QPointF(center.x() + 3.5, center.y()))
        path = QPainterPath()
        path.moveTo(center.x() + 0.2, center.y() - 3.6)
        path.lineTo(center.x() + 4.3, center.y())
        path.lineTo(center.x() + 0.2, center.y() + 3.6)
        painter.drawPath(path)
        painter.restore()


class _GuideSkipCommandButton(QPushButton):
    """Quiet exit command for dismissing the onboarding guide."""

    def __init__(self, text: str = "跳过", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName("跳过新手引导")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumHeight(38)
        self.setMinimumWidth(96)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field(
            painter,
            rect,
            active=engaged,
            fill_alpha=8 if pressed else 5 if enabled else 2,
            edge_alpha=18 if engaged else 10 if enabled else 5,
        )

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(painter, node, 12.0, _NODE_MID, active=engaged)
        self._paint_exit_glyph(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 33, rect.top() + 11, rect.width() - 42, rect.height() - 12),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_exit_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_MID, 128 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 3.6, center.y() - 3.6),
            QPointF(center.x() + 3.6, center.y() + 3.6),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() - 3.6),
            QPointF(center.x() - 3.6, center.y() + 3.6),
        )
        painter.restore()


def _flag_path() -> Path:
    root = Path(os.environ.get("APPDATA") or Path.home()) / "debrief"
    root.mkdir(parents=True, exist_ok=True)
    return root / "onboarding_seen.json"


def has_seen() -> bool:
    p = _flag_path()
    if not p.exists():
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return bool(data.get(_FLAG_NAME))
    except (OSError, json.JSONDecodeError):
        return False


def mark_seen() -> None:
    p = _flag_path()
    try:
        data = {}
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        data[_FLAG_NAME] = True
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class _TooltipBox(QFrame):
    """蒙层上浮起来的解说气泡."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("OnboardingTooltip")
        self.setAccessibleName("课程页新手引导")
        self.setFixedWidth(424)
        self.setStyleSheet("QFrame#OnboardingTooltip { background: transparent; border: none; }")
        self._current = 1
        self._total = 3
        self._phase = 0.0
        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(22, 18, 22, 17)
        self._v.setSpacing(11)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        top.addWidget(_GuideGlyph())

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        self._scope_label = QLabel("课程导览")
        self._scope_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 700; "
            "background: transparent;"
        )
        title_box.addWidget(self._scope_label)
        self._step_label = _PixelLabel("", scale=1, color=_NODE_DIM)
        self._step_label.setStyleSheet(
            "background: transparent; border: none;"
        )
        title_box.addWidget(self._step_label)
        top.addLayout(title_box, 1)
        self._route_label = _PixelLabel("LOCAL CODE -> AI TRACE -> REVIEW ROUTE", scale=1, color=_NODE_DIM)
        top.addWidget(self._route_label, 0, Qt.AlignmentFlag.AlignTop)
        self._v.addLayout(top)

        self._rail = QHBoxLayout()
        self._rail.setContentsMargins(0, 0, 0, 0)
        self._rail.setSpacing(6)
        self._segments: list[QFrame] = []
        for _ in range(3):
            segment = QFrame()
            segment.setFixedHeight(2)
            segment.setStyleSheet(
                f"background: {_SEGMENT_IDLE}; border: none;"
            )
            self._rail.addWidget(segment, 1)
            self._segments.append(segment)
        self._v.addLayout(self._rail)

        self._title_label = QLabel("")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 16px; font-weight: 750; "
            "background: transparent;"
        )
        self._title_label.setWordWrap(True)
        self._v.addWidget(self._title_label)

        self._desc_label = QLabel("")
        self._desc_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 13px; line-height: 150%; "
            "background: transparent;"
        )
        self._desc_label.setWordWrap(True)
        self._v.addWidget(self._desc_label)

        btn_row = QHBoxLayout()
        self._skip_btn = _GuideSkipCommandButton("跳过")
        btn_row.addWidget(self._skip_btn)
        btn_row.addStretch(1)
        self._next_btn = _GuidePrimaryButton("下一步")
        self._next_btn.setAccessibleName("下一步新手引导")
        btn_row.addWidget(self._next_btn)
        self._v.addLayout(btn_row)

    def uses_source_ports(self) -> bool:
        return True

    def uses_route_aperture(self) -> bool:
        return True

    def uses_motion_accents(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        _paint_source_field(painter, rect, active=True, fill_alpha=11, edge_alpha=20, phase=phase + 0.24)
        _paint_corner_brackets(painter, rect, color=_NODE_HOT, alpha=82, span=24, inset=8)
        _paint_guide_signal_specks(painter, rect.adjusted(14, 12, -14, -12), phase, density=0.54)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 16.0, -18.0, -16.0),
            phase + 0.13,
            density=18,
            tone="#D6E8EE",
            signal_alpha=6,
        )
        if rect.width() > 360:
            _paint_guide_wire_volume(
                painter,
                QPointF(rect.right() - 50, rect.top() + 50),
                10,
                (phase + 0.42) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 84.0, rect.bottom() - 58.0, 38.0, 30.0),
                phase + 0.27,
                tone="#D6E8EE",
                alpha=5,
            )

        painter.save()
        painter.setPen(QPen(_alpha(_NODE_DIM, 32), 0.52))
        grid_top = rect.top() + 64
        grid_bottom = rect.bottom() - 36
        for x in range(int(rect.left()) + 34, int(rect.right()) - 30, 43):
            painter.drawLine(QPointF(x, grid_top), QPointF(x, grid_bottom))
        for y in range(int(grid_top) + 28, int(grid_bottom), 31):
            painter.drawLine(QPointF(rect.left() + 18, y), QPointF(rect.right() - 18, y))
        painter.restore()

        signal = QLinearGradient(rect.topLeft(), rect.topRight())
        signal.setColorAt(0.0, _alpha(_NODE_HOT, 0))
        signal.setColorAt(0.18, _alpha(_NODE_MID, 12))
        signal.setColorAt(0.58, _alpha(_NODE_HOT, 16))
        signal.setColorAt(1.0, _alpha(_NODE_HOT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(signal))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.66))
        painter.drawLine(QPointF(rect.left() + 20, rect.top() + 58), QPointF(rect.right() - 20, rect.top() + 58))
        painter.setPen(QPen(_alpha(_NODE_DIM, 48), 0.64))
        painter.drawLine(QPointF(rect.left() + 20, rect.bottom() - 28), QPointF(rect.right() - 20, rect.bottom() - 28))

        painter.setPen(Qt.PenStyle.NoPen)
        route = rect.adjusted(22, rect.height() - 18, -22, -12)
        if self._total > 1:
            painter.setPen(QPen(_alpha(_NODE_DIM, 56), 0.72))
            painter.drawLine(QPointF(route.left(), route.center().y()), QPointF(route.right(), route.center().y()))
            step_gap = route.width() / max(1, self._total - 1)
            for index in range(self._total):
                x = route.left() + step_gap * index
                active = index < self._current
                if index > 0:
                    painter.setPen(QPen(_alpha(_NODE_DIM, 30 if active else 18), 0.52))
                    painter.drawLine(QPointF(x, route.center().y() - 9), QPointF(x, route.center().y() + 8))
                _paint_signal_pixel(
                    painter,
                    QPointF(x, route.center().y()),
                    3.8 if active else 3.0,
                    _alpha(_NODE_HOT if active else _NODE_DIM, 118 if active else 54),
                )
        painter.end()

    def set_step(self, current: int, total: int, title: str, desc: str,
                 is_last: bool) -> None:
        total = max(1, int(total or 1))
        self._current = max(1, min(int(current or 1), total))
        self._total = total
        while len(self._segments) < total:
            segment = QFrame()
            segment.setFixedHeight(2)
            self._rail.addWidget(segment, 1)
            self._segments.append(segment)
        while len(self._segments) > total:
            segment = self._segments.pop()
            self._rail.removeWidget(segment)
            segment.setParent(None)
            segment.deleteLater()
        self._step_label.set_text(f"STEP {current}/{total}")
        self._title_label.setText(title)
        self._desc_label.setText(desc)
        self._next_btn.setText("开始复盘" if is_last else "继续")
        for index, segment in enumerate(self._segments):
            active = index < self._current
            color = _SEGMENT_ACTIVE if active else _SEGMENT_IDLE
            segment.setStyleSheet(
                f"background: {color}; border: none;"
            )
        self.update()


class OnboardingOverlay(QWidget):
    """覆盖 parent 的 onboarding 蒙层. 用 set_steps([{title,desc,target_fn}]) 配步骤."""

    finished = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAutoFillBackground(False)
        self._steps: list[dict] = []
        self._current = 0
        self._target_rect: QRect | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(68)
        self._timer.timeout.connect(self._advance)

        self._tooltip = _TooltipBox(self)
        self._tooltip._skip_btn.clicked.connect(self._on_skip)
        self._tooltip._next_btn.clicked.connect(self._on_next)
        self._tooltip.adjustSize()
        self._step_anim: QPropertyAnimation | None = None

        self._reposition()

    def uses_source_ports(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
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

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic phase for UI audit screenshots."""
        self._phase = phase % 1.0
        if hasattr(self, "_tooltip"):
            self._tooltip.set_animation_phase(self._phase)
        self.update()

    def _sync_timer(self) -> None:
        if self.isVisible() and not theme.reduce_motion_enabled():
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self.set_animation_phase(self._phase + 0.012)

    def set_steps(self, steps: list[dict]) -> None:
        """steps = [{title, desc, target_fn: callable -> QWidget|None}, ...].
        target_fn 返回 None 时, 当前 step 不挖洞, tooltip 居中."""
        self._steps = steps
        self._current = 0
        self._show_current()

    def _show_current(self) -> None:
        if not self._steps or self._current >= len(self._steps):
            self._finish()
            return
        step = self._steps[self._current]
        self._tooltip.set_step(
            current=self._current + 1, total=len(self._steps),
            title=step.get("title", ""), desc=step.get("desc", ""),
            is_last=(self._current == len(self._steps) - 1),
        )
        self._tooltip.adjustSize()
        target_fn = step.get("target_fn")
        if target_fn:
            try:
                target = target_fn()
            except Exception:
                target = None
        else:
            target = None
        if target is not None and target.isVisible():
            # Overlay covers the parent, so parent coordinates and overlay
            # coordinates match even when the target is a sibling widget.
            parent_widget = self.parent() if isinstance(self.parent(), QWidget) else None
            top_left = target.mapTo(parent_widget, QPoint(0, 0)) if parent_widget else QPoint(0, 0)
            self._target_rect = QRect(top_left, target.size())
        else:
            self._target_rect = None
        self._reposition()
        self._animate_tooltip()
        self.update()

    def _reposition(self) -> None:
        parent = self.parent()
        if isinstance(parent, QWidget):
            self.setGeometry(parent.rect())
        # tooltip 位置: 紧贴 target 右侧, 没有 target 时居中
        margin = 24
        if self._target_rect is not None:
            tw = self._tooltip.width()
            th = self._tooltip.height()
            # 优先放在 target 右边
            x = self._target_rect.right() + margin
            y = self._target_rect.top()
            # 右边放不下 → 放下边
            if x + tw > self.width() - margin:
                x = max(margin, self._target_rect.left())
                y = self._target_rect.bottom() + margin
                if y + th > self.height() - margin:
                    y = max(margin, self._target_rect.top() - th - margin)
            x = max(margin, min(x, self.width() - tw - margin))
            y = max(margin, min(y, self.height() - th - margin))
            self._tooltip.move(x, y)
        else:
            x = (self.width() - self._tooltip.width()) // 2
            y = (self.height() - self._tooltip.height()) // 2
            self._tooltip.move(max(0, x), max(0, y))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        # 重新计算 target 在新尺寸下的位置 + 重新放 tooltip
        if self._steps and self._current < len(self._steps):
            self._show_current()

    def paintEvent(self, ev) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        full = self.rect()
        overlay = QLinearGradient(full.topLeft(), full.bottomRight())
        overlay.setColorAt(0.0, QColor(0, 0, 0, 222))
        overlay.setColorAt(0.52, QColor(2, 3, 5, 204))
        overlay.setColorAt(1.0, QColor(0, 0, 0, 226))
        if self._target_rect is None:
            painter.fillRect(full, QBrush(overlay))
            self._paint_field(painter, QRectF(full))
            return
        path = QPainterPath()
        path.addRect(full)
        cutout = QPainterPath()
        pad = 10
        hole = QRectF(self._target_rect.adjusted(-pad, -pad, pad, pad))
        cutout.addRect(hole)
        path = path.subtracted(cutout)
        painter.fillPath(path, QBrush(overlay))
        painter.save()
        painter.setClipPath(path)
        self._paint_field(painter, QRectF(full))
        painter.restore()
        self._paint_guide_relation(painter, hole, QRectF(self._tooltip.geometry()))
        self._paint_focus_frame(painter, hole)

    def _paint_field(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        drift = int(self._phase * 18)
        for y in range(int(rect.top()) + 16, int(rect.bottom()) - 16, 22):
            for x in range(int(rect.left()) + 16, int(rect.right()) - 16, 26):
                if ((x * 3 + y + drift) // 17) % 10 == 0:
                    alpha = 7 + ((x + y + drift) % 11)
                    painter.setBrush(_alpha(_NODE_MID, alpha))
                    painter.drawRect(x + drift % 4, y, 1, 1)

        width = rect.width()
        paint_black_field_lumen(
            painter,
            rect.adjusted(12.0, 10.0, -12.0, -10.0),
            self._phase + 0.09,
            tone="#D6E8EE",
            intensity=0.52,
            upper_bias=0.21,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_DIM, 26), 0.48))
        for x_factor in (0.16, 0.36, 0.58, 0.82):
            x = rect.left() + rect.width() * x_factor + math.sin(self._phase * math.tau + x_factor * 3) * 2
            painter.drawLine(QPointF(x, rect.top() + 32), QPointF(x, rect.bottom() - 34))
        for y_factor in (0.20, 0.40, 0.66, 0.86):
            y = rect.top() + rect.height() * y_factor
            painter.drawLine(QPointF(rect.left() + 32, y), QPointF(rect.right() - 32, y))

        for index, y_factor in enumerate((0.22, 0.58, 0.80)):
            y = rect.top() + rect.height() * y_factor + math.sin(self._phase * math.tau + index) * 3
            beam = QLinearGradient(QPointF(rect.left(), y), QPointF(rect.right(), y))
            beam.setColorAt(0.0, QColor(255, 255, 255, 0))
            beam.setColorAt((self._phase + index * 0.19) % 1.0, _alpha(_NODE_HOT, 11))
            beam.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(beam))
            painter.drawRect(QRectF(rect.left() + width * 0.12, y, width * 0.76, 0.8))

        _paint_guide_signal_specks(painter, rect.adjusted(24, 24, -24, -24), self._phase, density=0.46)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(32.0, 28.0, -32.0, -28.0),
            self._phase + 0.05,
            density=36,
            tone="#D6E8EE",
            signal_alpha=7,
        )
        if rect.width() > 520 and rect.height() > 340:
            _paint_guide_wire_volume(
                painter,
                QPointF(rect.right() - 52, rect.bottom() - 54),
                15,
                (self._phase + 0.66) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(
                    rect.left() + rect.width() * 0.62,
                    rect.top() + rect.height() * 0.70,
                    42.0,
                    34.0,
                ),
                self._phase + 0.31,
                tone="#D6E8EE",
                alpha=6,
            )

        rail_rect = QRectF(rect.left() + 18, rect.top() + 18, min(268, rect.width() * 0.42), 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_DIM, 34), 0.56))
        painter.drawRect(rail_rect)
        for index, label in enumerate(("LESSON PATH", "MEM", "FIX", "LESSON")):
            _draw_pixel_text(
                painter,
                QPointF(rail_rect.left() + 10 + index * 68, rail_rect.top() + 8),
                label,
                scale=1,
                color=_alpha(_NODE_DIM, 74 if index == self._current else 44),
            )
        painter.restore()

    def _paint_guide_relation(self, painter: QPainter, hole: QRectF, tooltip: QRectF) -> None:
        painter.save()
        if tooltip.left() > hole.right():
            start = QPointF(hole.right(), hole.center().y())
            end = QPointF(tooltip.left(), tooltip.center().y())
        elif tooltip.right() < hole.left():
            start = QPointF(hole.left(), hole.center().y())
            end = QPointF(tooltip.right(), tooltip.center().y())
        elif tooltip.top() > hole.bottom():
            start = QPointF(hole.center().x(), hole.bottom())
            end = QPointF(tooltip.center().x(), tooltip.top())
        else:
            start = QPointF(hole.center().x(), hole.top())
            end = QPointF(tooltip.center().x(), tooltip.bottom())

        mid = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        elbow_a = QPointF(mid.x(), start.y())
        elbow_b = QPointF(mid.x(), end.y())
        guide = QPainterPath(start)
        guide.lineTo(elbow_a)
        guide.lineTo(elbow_b)
        guide.lineTo(end)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        hot_pen = QPen(_alpha(_NODE_HOT, 42), 0.76)
        hot_pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        hot_pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(hot_pen)
        painter.drawPath(guide)
        dim_pen = QPen(_alpha(_NODE_DIM, 52), 0.56)
        dim_pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        painter.setPen(dim_pen)
        painter.drawLine(start, elbow_a)
        painter.drawLine(elbow_b, end)

        t = self._phase
        if t < 0.34:
            ratio = t / 0.34
            pulse = QPointF(start.x() + (elbow_a.x() - start.x()) * ratio, start.y())
        elif t < 0.67:
            ratio = (t - 0.34) / 0.33
            pulse = QPointF(elbow_a.x(), elbow_a.y() + (elbow_b.y() - elbow_a.y()) * ratio)
        else:
            ratio = (t - 0.67) / 0.33
            pulse = QPointF(elbow_b.x() + (end.x() - elbow_b.x()) * ratio, end.y())
        for point, size, alpha in ((start, 4.0, 72), (end, 4.0, 72), (pulse, 5.0, 106)):
            _paint_signal_pixel(painter, point, size, _alpha(_NODE_HOT, alpha))
        painter.restore()

    def _paint_focus_frame(self, painter: QPainter, hole: QRectF) -> None:
        painter.save()
        frame_band = QLinearGradient(hole.topLeft(), hole.bottomRight())
        frame_band.setColorAt(0.0, _alpha(_NODE_HOT, 0))
        frame_band.setColorAt(0.42, _alpha(_NODE_MID, 24))
        frame_band.setColorAt(1.0, _alpha(_NODE_HOT, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(frame_band))
        painter.drawRect(hole.adjusted(-10, -10, 10, 10))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 58), 0.78))
        painter.drawRect(hole)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.58))
        painter.drawRect(hole.adjusted(5, 5, -5, -5))
        _paint_corner_brackets(painter, hole, color=_NODE_HOT, alpha=116, span=26, inset=7)

        painter.setPen(Qt.PenStyle.NoPen)
        for point in (hole.topLeft(), hole.topRight(), hole.bottomLeft(), hole.bottomRight()):
            _paint_signal_pixel(painter, point, 3.8, _alpha(_NODE_HOT, 86))

        label = "TARGET NODE"
        label_size = _pixel_text_size(label, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(hole.right() - label_size.width() - 9, hole.top() + 8),
            label,
            scale=1,
            color=_alpha(_NODE_DIM, 118),
        )
        painter.restore()

    def _animate_tooltip(self) -> None:
        if theme.reduce_motion_enabled():
            self._tooltip.setGraphicsEffect(None)
            return
        effect = QGraphicsOpacityEffect(self._tooltip)
        effect.setOpacity(0.34)
        self._tooltip.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(160)
        anim.setStartValue(0.34)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self._tooltip.setGraphicsEffect(None))
        self._step_anim = anim
        anim.start()

    def _on_next(self) -> None:
        self._current += 1
        if self._current >= len(self._steps):
            self._finish()
        else:
            self._show_current()

    def _on_skip(self) -> None:
        self._finish()

    def _finish(self) -> None:
        mark_seen()
        self.finished.emit()
        self.hide()
        self.deleteLater()

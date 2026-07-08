"""Small shared visual helpers for UI sections."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from . import theme


def section_title_qss(accent: str | None = None, *, font_size: int = 13) -> str:
    """Return the common source-line section title style."""
    accent = accent or theme.ACCENT
    return (
        f"color: {theme.FG}; font-size: {font_size}px; font-weight: 600; "
        f"background: transparent; border: none; border-top: 1px solid {accent}; "
        "border-bottom: 1px solid rgba(255,255,255,18); "
        "padding: 4px 10px 4px 0;"
    )


def paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def paint_ambient_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: int = 24,
    tone: str | QColor = "#B7BFC8",
    signal_alpha: int = 18,
) -> None:
    """Paint deterministic low-power spark pixels for black-field surfaces."""
    if rect.width() < 8 or rect.height() < 8:
        return
    painter.setPen(Qt.PenStyle.NoPen)
    count = max(6, int(density))
    for index in range(count):
        x_ratio = ((index * 41 + 7) % 109) / 108
        y_ratio = ((index * 59 + 19) % 107) / 106
        wave = (math.sin(phase * math.tau * 1.15 + index * 0.91) + 1.0) / 2.0
        drift = math.sin(phase * math.tau + index * 0.47)
        point = QPointF(
            rect.left() + rect.width() * x_ratio + drift * 1.9,
            rect.top() + rect.height() * y_ratio + math.cos(phase * math.tau + index * 0.31) * 0.9,
        )
        base = QColor(tone if index % 5 == 0 else "#F7FAFC")
        base.setAlpha(int(4 + wave * (signal_alpha if index % 5 == 0 else max(8, signal_alpha - 6))))
        size = 0.72 + (index % 3) * 0.25 + wave * 0.42
        painter.setBrush(base)
        painter.drawRect(QRectF(point.x(), point.y(), size, size))


def paint_wire_prism(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#B7BFC8",
    alpha: int = 18,
) -> None:
    """Paint a tiny rotating wireframe prism without allocating scene objects."""
    if rect.width() < 16 or rect.height() < 14:
        return
    center = rect.center()
    span = min(rect.width(), rect.height()) * 0.58
    angle_y = phase * math.tau
    angle_x = phase * math.tau * 0.48 + 0.37
    cos_y, sin_y = math.cos(angle_y), math.sin(angle_y)
    cos_x, sin_x = math.cos(angle_x), math.sin(angle_x)

    points: list[tuple[QPointF, float]] = []
    for x, y, z in (
        (-1, -1, -1),
        (1, -1, -1),
        (1, 1, -1),
        (-1, 1, -1),
        (-1, -1, 1),
        (1, -1, 1),
        (1, 1, 1),
        (-1, 1, 1),
    ):
        xz = x * cos_y + z * sin_y
        zz = -x * sin_y + z * cos_y
        yy = y * cos_x - zz * sin_x
        depth = max(1.8, 2.9 + (y * sin_x + zz * cos_x) * 0.32)
        points.append((
            QPointF(center.x() + xz * span / depth, center.y() + yy * span / depth),
            depth,
        ))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    for edge_index, (start, end) in enumerate((
        (0, 1),
        (1, 2),
        (2, 3),
        (3, 0),
        (4, 5),
        (5, 6),
        (6, 7),
        (7, 4),
        (0, 4),
        (1, 5),
        (2, 6),
        (3, 7),
        (0, 6),
        (1, 7),
    )):
        start_point, start_depth = points[start]
        end_point, end_depth = points[end]
        depth_mix = min(1.0, max(0.0, (start_depth + end_depth - 3.4) / 3.2))
        edge = QColor(tone)
        edge.setAlpha(int(alpha * (0.45 + depth_mix * 0.55)))
        painter.setPen(QPen(edge, 0.46 + (edge_index % 3) * 0.06))
        painter.drawLine(start_point, end_point)

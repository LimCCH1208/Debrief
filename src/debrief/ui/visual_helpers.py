"""Small shared visual helpers for UI sections."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen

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


def paint_twinkling_star_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: int = 18,
    tone: str | QColor = "#D6E8EE",
    signal_alpha: int = 28,
) -> None:
    """Paint sparse deterministic star pixels for black-field motion."""
    if rect.width() < 18 or rect.height() < 12:
        return

    painter.save()
    count = max(4, int(density))
    local_phase = float(phase or 0.0) % 1.0
    for index in range(count):
        x_ratio = ((index * 73 + 17) % 131) / 130
        y_ratio = ((index * 47 + 29) % 113) / 112
        wave = (
            math.sin(local_phase * math.tau * (1.28 + (index % 4) * 0.09) + index * 1.37)
            + 1.0
        ) / 2.0
        drift = math.cos(local_phase * math.tau * 0.82 + index * 0.71)
        point = QPointF(
            rect.left() + rect.width() * x_ratio + drift * 1.45,
            rect.top() + rect.height() * y_ratio + math.sin(local_phase * math.tau + index * 0.53) * 0.72,
        )
        color = QColor(tone if index % 5 == 0 else "#F7FAFC")
        color.setAlpha(int(3 + wave * signal_alpha))
        size = 0.72 + (index % 3) * 0.18 + wave * 0.54
        paint_signal_pixel(painter, point, size, color)

        if index % 7 == 0 and wave > 0.54:
            flare = QColor(color)
            flare.setAlpha(max(3, int(color.alpha() * 0.54)))
            span = 1.8 + wave * 2.4
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(flare, 0.38))
            painter.drawLine(QPointF(point.x() - span, point.y()), QPointF(point.x() + span, point.y()))
            painter.drawLine(QPointF(point.x(), point.y() - span), QPointF(point.x(), point.y() + span))
    painter.restore()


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


def paint_rotating_wire_geometry(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    alpha: int = 20,
) -> None:
    """Paint a tiny projected wire form for restrained spatial depth."""
    if rect.width() < 12 or rect.height() < 12:
        return

    center = rect.center()
    span = min(rect.width(), rect.height()) * 0.58
    local_phase = float(phase or 0.0) % 1.0
    angle_y = local_phase * math.tau
    angle_x = local_phase * math.tau * 0.42 + 0.61
    cos_y, sin_y = math.cos(angle_y), math.sin(angle_y)
    cos_x, sin_x = math.cos(angle_x), math.sin(angle_x)

    vertices = (
        (0.0, -1.12, 0.0),
        (-0.92, 0.44, -0.76),
        (0.92, 0.44, -0.76),
        (0.0, 0.44, 0.92),
        (0.0, 0.98, 0.0),
    )
    projected: list[tuple[QPointF, float]] = []
    for x, y, z in vertices:
        turn_x = x * cos_y + z * sin_y
        turn_z = -x * sin_y + z * cos_y
        tilt_y = y * cos_x - turn_z * sin_x
        tilt_z = y * sin_x + turn_z * cos_x
        depth = max(1.7, 2.78 + tilt_z * 0.38)
        projected.append(
            (QPointF(center.x() + turn_x * span / depth, center.y() + tilt_y * span / depth), depth)
        )

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    edges = ((0, 1), (0, 2), (0, 3), (1, 2), (2, 3), (3, 1), (4, 1), (4, 2), (4, 3))
    for edge_index, (start, end) in enumerate(edges):
        start_point, start_depth = projected[start]
        end_point, end_depth = projected[end]
        depth_mix = min(1.0, max(0.0, (start_depth + end_depth - 3.6) / 2.8))
        edge = QColor(tone)
        edge.setAlpha(int(alpha * (0.38 + depth_mix * 0.76)))
        painter.setPen(QPen(edge, 0.42 + (edge_index % 4) * 0.05))
        painter.drawLine(start_point, end_point)

    hot_index = int(local_phase * len(projected)) % len(projected)
    hot_point, _depth = projected[hot_index]
    hot = QColor(tone)
    hot.setAlpha(min(180, alpha * 5))
    paint_signal_pixel(painter, hot_point, 1.6, hot)
    painter.restore()


def paint_micro_scene_accents(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#B7BFC8",
    density: int = 18,
    signal_alpha: int = 12,
    prism: bool = True,
    scan: bool = True,
) -> None:
    """Paint shared low-power specks, sweep light, and optional wire volume."""
    if rect.width() < 24 or rect.height() < 18:
        return

    local_phase = float(phase or 0.0) % 1.0
    paint_ambient_specks(
        painter,
        rect.adjusted(4, 3, -4, -3),
        local_phase,
        density=density,
        tone=tone,
        signal_alpha=signal_alpha,
    )

    if scan and rect.width() > 110:
        sweep_x = rect.left() + rect.width() * ((local_phase * 0.72 + 0.14) % 1.0)
        sweep = QLinearGradient(
            QPointF(sweep_x - rect.width() * 0.16, rect.top() + 1.0),
            QPointF(sweep_x + rect.width() * 0.16, rect.bottom() - 1.0),
        )
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.50, QColor(214, 232, 238, max(4, signal_alpha + 6)))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(sweep), 0.48))
        painter.drawLine(
            QPointF(sweep_x - rect.width() * 0.13, rect.top() + 5.0),
            QPointF(sweep_x + rect.width() * 0.13, rect.bottom() - 5.0),
        )

    if prism and rect.width() > 150 and rect.height() > 72:
        prism_span = min(34.0, max(18.0, min(rect.width(), rect.height()) * 0.16))
        paint_wire_prism(
            painter,
            QRectF(
                rect.right() - prism_span - 14.0,
                rect.top() + 11.0,
                prism_span,
                prism_span * 0.82,
            ),
            local_phase + 0.23,
            tone=tone,
            alpha=max(7, signal_alpha),
        )

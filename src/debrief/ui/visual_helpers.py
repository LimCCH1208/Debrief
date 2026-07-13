"""Small shared visual helpers for UI sections."""
from __future__ import annotations

import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import theme


_FONT_SIZE_PATTERN = re.compile(r"(font-size\s*:\s*)(\d+)(px)", re.IGNORECASE)


def bump_explicit_font_sizes(root: QWidget, pixels: int) -> None:
    """Increase explicit QSS font sizes once within one readability scope."""
    delta = max(0, int(pixels))
    if delta <= 0:
        return
    for widget in (root, *root.findChildren(QWidget)):
        style = widget.styleSheet()
        matches = tuple(_FONT_SIZE_PATTERN.finditer(style)) if style else ()
        if not matches:
            continue

        current_sizes = ",".join(match.group(2) for match in matches)
        previous_delta = widget.property("debriefFontBump")
        previous_result = widget.property("debriefFontBumpResult")
        previous_sizes = widget.property("debriefFontBumpResultSizes")
        if previous_delta == delta and (
            style == previous_result or current_sizes == previous_sizes
        ):
            widget.setProperty("debriefFontBumpResult", style)
            continue

        bumped = _FONT_SIZE_PATTERN.sub(
            lambda match: f"{match.group(1)}{int(match.group(2)) + delta}{match.group(3)}",
            style,
        )
        widget.setStyleSheet(bumped)
        widget.setProperty("debriefFontBump", delta)
        widget.setProperty("debriefFontBumpResult", bumped)
        widget.setProperty(
            "debriefFontBumpResultSizes",
            ",".join(
                match.group(2)
                for match in _FONT_SIZE_PATTERN.finditer(bumped)
            )
        )


def draw_pixmap_cover(
    painter: QPainter,
    target: QRectF,
    pixmap: QPixmap,
    *,
    vertical_focus: float = 0.12,
) -> None:
    """Fill a portrait target without stretching faces."""
    if pixmap.isNull() or target.isEmpty():
        return
    source = QRectF(pixmap.rect())
    target_ratio = target.width() / target.height()
    source_ratio = source.width() / source.height()
    if source_ratio > target_ratio:
        crop_width = source.height() * target_ratio
        source.setLeft(source.left() + (source.width() - crop_width) * 0.5)
        source.setWidth(crop_width)
    else:
        crop_height = source.width() / target_ratio
        spare = max(0.0, source.height() - crop_height)
        source.setTop(source.top() + spare * max(0.0, min(1.0, vertical_focus)))
        source.setHeight(crop_height)
    painter.drawPixmap(target, pixmap, source)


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


def paint_black_field_lumen(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    intensity: float = 1.0,
    upper_bias: float = 0.20,
) -> None:
    """Paint restrained grazing light for deep black UI fields."""
    if rect.width() < 48 or rect.height() < 32:
        return

    local_phase = float(phase or 0.0) % 1.0
    strength = max(0.0, min(1.0, float(intensity)))
    band_y = max(0.10, min(0.44, float(upper_bias)))
    tone_color = QColor(tone)
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)

    drift = math.sin(local_phase * math.tau * 0.22 + 0.31) * rect.width() * 0.018
    upper_sheet = QPainterPath()
    upper_sheet.moveTo(rect.left() + rect.width() * 0.02 + drift, rect.top() + rect.height() * 0.05)
    upper_sheet.lineTo(rect.left() + rect.width() * 0.78 + drift, rect.top() + rect.height() * (band_y - 0.04))
    upper_sheet.lineTo(rect.left() + rect.width() * 0.66 + drift, rect.top() + rect.height() * (band_y + 0.16))
    upper_sheet.lineTo(rect.left() + rect.width() * 0.06 + drift, rect.top() + rect.height() * (band_y + 0.04))
    upper_sheet.closeSubpath()

    upper_light = QLinearGradient(
        QPointF(rect.left(), rect.top() + rect.height() * 0.02),
        QPointF(rect.right(), rect.top() + rect.height() * (band_y + 0.18)),
    )
    upper_light.setColorAt(0.0, QColor(255, 255, 255, 0))
    upper_light.setColorAt(0.34, QColor(246, 248, 250, int(9 * strength)))
    upper_light.setColorAt(
        0.58,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(7 * strength)),
    )
    upper_light.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(upper_light))
    painter.drawPath(upper_sheet)

    side_shift = math.cos(local_phase * math.tau * 0.18 + 0.74) * rect.width() * 0.014
    side_sheet = QPainterPath()
    side_sheet.moveTo(rect.right() - rect.width() * 0.34 + side_shift, rect.top() + rect.height() * 0.14)
    side_sheet.lineTo(rect.right() - rect.width() * 0.03 + side_shift, rect.top() + rect.height() * 0.04)
    side_sheet.lineTo(rect.right() - rect.width() * 0.01 + side_shift, rect.top() + rect.height() * 0.55)
    side_sheet.lineTo(rect.right() - rect.width() * 0.22 + side_shift, rect.top() + rect.height() * 0.48)
    side_sheet.closeSubpath()

    side_light = QLinearGradient(
        QPointF(rect.right() - rect.width() * 0.36, rect.top()),
        QPointF(rect.right(), rect.top() + rect.height() * 0.58),
    )
    side_light.setColorAt(0.0, QColor(255, 255, 255, 0))
    side_light.setColorAt(0.46, QColor(246, 248, 250, int(6 * strength)))
    side_light.setColorAt(
        0.70,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(5 * strength)),
    )
    side_light.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(side_light))
    painter.drawPath(side_sheet)

    horizon_y = rect.top() + rect.height() * (0.58 + math.sin(local_phase * math.tau * 0.16) * 0.012)
    horizon = QLinearGradient(QPointF(rect.left() + 18, horizon_y), QPointF(rect.right() - 18, horizon_y))
    horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
    horizon.setColorAt(0.36, QColor(246, 248, 250, int(7 * strength)))
    horizon.setColorAt(
        0.68,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(8 * strength)),
    )
    horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(horizon), 0.50))
    painter.drawLine(QPointF(rect.left() + 18, horizon_y), QPointF(rect.right() - 18, horizon_y))

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    for index in range(18):
        pulse = (1 + math.sin(local_phase * math.tau * 0.72 + index * 0.69)) / 2
        if pulse < 0.38 and index % 3:
            continue
        x = rect.left() + 14.0 + ((index * 83 + 19) % max(1, int(rect.width() - 28.0)))
        y = rect.top() + 10.0 + ((index * 47 + 31) % max(1, int(rect.height() - 20.0)))
        painter.setBrush(QColor(246, 248, 250, int((2 + pulse * 7) * strength)))
        painter.drawRect(QRectF(x, y, 1.0, 1.0))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.restore()


def paint_source_caret_emitter(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    lane_extent: float = 82.0,
    edge_inset: float = 6.0,
    alpha_scale: float = 1.0,
) -> None:
    """Paint a restrained source signal around the active code caret."""
    if not caret.isValid() or not rect.contains(caret.center()):
        return

    x = caret.left() + max(1.0, caret.width() / 2)
    top = max(rect.top() + edge_inset, caret.top() + 2.0)
    bottom = min(rect.bottom() - edge_inset, caret.bottom() - 2.0)
    if bottom <= top:
        return

    local_phase = float(phase or 0.0) % 1.0
    breath = 0.5 + 0.5 * math.sin((local_phase * 1.16 + 0.10) * math.tau)
    tone_color = QColor(tone)

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    shaft = QLinearGradient(QPointF(x, top - 8.0), QPointF(x, bottom + 8.0))
    shaft.setColorAt(0.0, QColor(255, 255, 255, 0))
    shaft_mid = QColor(tone_color)
    shaft_mid.setAlpha(int((26 + 18 * breath) * alpha_scale))
    shaft_hot = QColor(246, 248, 250)
    shaft_hot.setAlpha(int((40 + 24 * breath) * alpha_scale))
    shaft.setColorAt(0.40, shaft_mid)
    shaft.setColorAt(0.56, shaft_hot)
    shaft.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(shaft), 0.64))
    painter.drawLine(QPointF(x, top), QPointF(x, bottom))

    tick = QColor(246, 248, 250, int((66 + 34 * breath) * alpha_scale))
    painter.setPen(QPen(tick, 0.44))
    painter.drawLine(QPointF(x - 5.4, top + 1.0), QPointF(x + 4.1, top + 1.0))
    painter.drawLine(QPointF(x - 4.1, bottom - 1.0), QPointF(x + 5.4, bottom - 1.0))

    lane_right = min(rect.right() - 18.0, x + lane_extent)
    if lane_right - x > 20.0:
        lane = QLinearGradient(QPointF(x + 3.0, caret.center().y()), QPointF(lane_right, caret.center().y()))
        lane_start = QColor(tone_color)
        lane_start.setAlpha(int((26 + 22 * breath) * alpha_scale))
        lane.setColorAt(0.0, lane_start)
        lane.setColorAt(0.48, QColor(246, 248, 250, int(8 * alpha_scale)))
        lane.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lane), 0.40))
        painter.drawLine(QPointF(x + 3.0, caret.center().y()), QPointF(lane_right, caret.center().y()))

        packet_x = x + 5.0 + (lane_right - x - 7.0) * ((local_phase * 0.70 + 0.22) % 1.0)
        packet = QColor(tone_color)
        packet.setAlpha(int(60 * alpha_scale))
        paint_signal_pixel(painter, QPointF(packet_x, caret.center().y()), 1.16, packet)

    hot = QColor(246, 248, 250, int((112 + 24 * breath) * alpha_scale))
    paint_signal_pixel(painter, QPointF(x, caret.center().y()), 1.84, hot)
    painter.restore()


def paint_code_reading_beam(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    alpha_scale: float = 1.0,
    right_inset: float = 18.0,
) -> None:
    """Paint a restrained active-line read signal for code surfaces."""
    if not caret.isValid() or not rect.contains(caret.center()) or rect.width() < 160:
        return

    local_phase = float(phase or 0.0) % 1.0
    line_y = caret.center().y()
    tone_color = QColor(tone)
    field = QRectF(rect.left() + 6.0, line_y - 15.0, rect.width() - 18.0, 30.0)
    if field.width() < 80 or field.bottom() < rect.top() or field.top() > rect.bottom():
        return

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    row_wash = QLinearGradient(field.topLeft(), field.topRight())
    row_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash_mid = QColor(tone_color)
    wash_mid.setAlpha(int(4 * alpha_scale))
    row_wash.setColorAt(0.16, wash_mid)
    row_wash.setColorAt(0.48, QColor(246, 248, 250, int(4 * alpha_scale)))
    row_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(row_wash))
    painter.drawRect(field)

    top_line = QLinearGradient(field.topLeft(), field.topRight())
    top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
    top_line.setColorAt(0.22, QColor(246, 248, 250, int(12 * alpha_scale)))
    edge_tone = QColor(tone_color)
    edge_tone.setAlpha(int(18 * alpha_scale))
    top_line.setColorAt(0.50, edge_tone)
    top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(top_line), 0.42))
    painter.drawLine(QPointF(field.left(), field.top()), QPointF(field.right(), field.top()))

    bottom_line = QLinearGradient(field.bottomLeft(), field.bottomRight())
    bottom_line.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom_line.setColorAt(0.34, QColor(246, 248, 250, int(9 * alpha_scale)))
    bottom_line.setColorAt(0.72, edge_tone)
    bottom_line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom_line), 0.34))
    painter.drawLine(QPointF(field.left() + 6.0, field.bottom()), QPointF(field.right(), field.bottom()))

    source_x = max(rect.left() + 8.0, min(rect.right() - right_inset, caret.left() + max(1.0, caret.width() / 2)))
    target_x = rect.right() - right_inset
    lane = QLinearGradient(QPointF(source_x, line_y), QPointF(target_x, line_y))
    lane_start = QColor(246, 248, 250, int(32 * alpha_scale))
    lane_tone = QColor(tone_color)
    lane_tone.setAlpha(int(20 * alpha_scale))
    lane.setColorAt(0.0, lane_start)
    lane.setColorAt(0.12, lane_tone)
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.46))
    painter.drawLine(QPointF(source_x, line_y), QPointF(target_x, line_y))

    sweep_x = field.left() + field.width() * ((local_phase * 0.74 + 0.11) % 1.0)
    sweep = QLinearGradient(QPointF(sweep_x - 32.0, field.top()), QPointF(sweep_x + 28.0, field.bottom()))
    sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
    sweep_hot = QColor(tone_color)
    sweep_hot.setAlpha(int(24 * alpha_scale))
    sweep.setColorAt(0.52, sweep_hot)
    sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(sweep), 0.40))
    painter.drawLine(QPointF(sweep_x - 18.0, field.top() + 2.0), QPointF(sweep_x + 18.0, field.bottom() - 2.0))

    hot = QColor(246, 248, 250, int(96 * alpha_scale))
    tone_dot = QColor(tone_color)
    tone_dot.setAlpha(int(72 * alpha_scale))
    paint_signal_pixel(painter, QPointF(source_x, line_y), 1.8, hot)
    paint_signal_pixel(painter, QPointF(sweep_x, line_y), 1.2, tone_dot)
    for offset in (0.18, 0.50, 0.82):
        tick_x = field.left() + field.width() * offset
        painter.setPen(QPen(QColor(246, 248, 250, int(15 * alpha_scale)), 0.34))
        painter.drawLine(QPointF(tick_x, line_y - 4.0), QPointF(tick_x, line_y + 4.0))
    painter.restore()


def paint_code_depth_field(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    alpha_scale: float = 1.0,
) -> None:
    """Paint a quiet spatial field behind code without competing with text."""
    if rect.width() < 180 or rect.height() < 110:
        return

    local_phase = float(phase or 0.0) % 1.0
    tone_color = QColor(tone)
    strength = max(0.0, min(1.0, float(alpha_scale)))
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    field = QRectF(
        rect.left() + rect.width() * 0.24,
        rect.top() + rect.height() * 0.08,
        rect.width() * 0.66,
        rect.height() * 0.78,
    )
    drift = math.sin(local_phase * math.tau * 0.18 + 0.42) * field.width() * 0.018

    pane = QPainterPath()
    pane.moveTo(field.left() + field.width() * 0.08 + drift, field.top() + field.height() * 0.08)
    pane.lineTo(field.right() - field.width() * 0.04 + drift, field.top() + field.height() * 0.02)
    pane.lineTo(field.right() - field.width() * 0.14 + drift, field.bottom() - field.height() * 0.10)
    pane.lineTo(field.left() + field.width() * 0.18 + drift, field.bottom() - field.height() * 0.04)
    pane.closeSubpath()

    pane_wash = QLinearGradient(field.topLeft(), field.bottomRight())
    pane_wash.setColorAt(0.0, QColor(246, 248, 250, int(3 * strength)))
    pane_wash.setColorAt(
        0.46,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(5 * strength)),
    )
    pane_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(pane_wash))
    painter.drawPath(pane)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    for index, ratio in enumerate((0.16, 0.33, 0.50, 0.67, 0.84)):
        x_top = field.left() + field.width() * ratio + drift * (0.4 + index * 0.07)
        x_bottom = field.left() + field.width() * (ratio - 0.05) - drift * 0.34
        alpha = int((3 + (index % 2) * 3) * strength)
        rail = QColor(tone_color)
        rail.setAlpha(alpha)
        painter.setPen(QPen(rail, 0.34))
        painter.drawLine(QPointF(x_top, field.top() + 8.0), QPointF(x_bottom, field.bottom() - 12.0))

    for index, ratio in enumerate((0.24, 0.43, 0.62, 0.81)):
        y = field.top() + field.height() * ratio
        line = QLinearGradient(QPointF(field.left(), y), QPointF(field.right(), y))
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.44, QColor(246, 248, 250, int((4 + index) * strength)))
        line.setColorAt(
            0.72,
            QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int((3 + index) * strength)),
        )
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.34))
        painter.drawLine(QPointF(field.left() + 12.0, y), QPointF(field.right() - 12.0, y))

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    for index in range(10):
        pulse = (1 + math.sin(local_phase * math.tau * 0.66 + index * 0.91)) / 2
        if pulse < 0.42 and index % 3:
            continue
        x = field.left() + ((index * 79 + 31) % max(1, int(field.width())))
        y = field.top() + ((index * 53 + 17) % max(1, int(field.height())))
        alpha = int((2 + pulse * 7) * strength)
        painter.setBrush(QColor(246, 248, 250, alpha))
        painter.drawRect(QRectF(x, y, 1.0, 1.0))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.restore()


def paint_focus_coordinate_slice(
    painter: QPainter,
    rect: QRectF,
    caret: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    alpha_scale: float = 1.0,
    right_inset: float = 18.0,
) -> None:
    """Paint the current code line as a precise coordinate slice."""
    if not caret.isValid() or not rect.contains(caret.center()) or rect.width() < 180:
        return

    local_phase = float(phase or 0.0) % 1.0
    tone_color = QColor(tone)
    strength = max(0.0, min(1.0, float(alpha_scale)))
    line_y = caret.center().y()
    field = QRectF(rect.left() + 8.0, line_y - 13.0, rect.width() - right_inset - 8.0, 26.0)
    if field.width() < 120 or field.bottom() < rect.top() or field.top() > rect.bottom():
        return

    source_x = max(field.left() + 3.0, min(field.right() - 10.0, caret.left() + max(1.0, caret.width() / 2)))
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)

    veil = QLinearGradient(field.topLeft(), field.topRight())
    veil.setColorAt(0.0, QColor(255, 255, 255, 0))
    veil.setColorAt(
        0.10,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(5 * strength)),
    )
    veil.setColorAt(0.62, QColor(246, 248, 250, int(3 * strength)))
    veil.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(veil))
    painter.drawRect(field)

    for edge_y, weight in ((field.top(), 0.48), (field.bottom(), 0.34)):
        edge = QLinearGradient(QPointF(field.left(), edge_y), QPointF(field.right(), edge_y))
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(
            0.16,
            QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(14 * strength)),
        )
        edge.setColorAt(0.70, QColor(246, 248, 250, int(5 * strength)))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(edge), weight))
        painter.drawLine(QPointF(field.left(), edge_y), QPointF(field.right(), edge_y))

    column = QLinearGradient(QPointF(source_x, field.top() - 18.0), QPointF(source_x, field.bottom() + 18.0))
    column.setColorAt(0.0, QColor(255, 255, 255, 0))
    column.setColorAt(
        0.50,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(30 * strength)),
    )
    column.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(column), 0.52))
    painter.drawLine(QPointF(source_x, field.top() - 18.0), QPointF(source_x, field.bottom() + 18.0))

    lane = QLinearGradient(QPointF(source_x, line_y), QPointF(field.right(), line_y))
    lane.setColorAt(0.0, QColor(246, 248, 250, int(28 * strength)))
    lane.setColorAt(
        0.18,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(18 * strength)),
    )
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.46))
    painter.drawLine(QPointF(source_x, line_y), QPointF(field.right(), line_y))

    packet_x = field.left() + field.width() * ((local_phase * 0.62 + 0.19) % 1.0)
    packet = QLinearGradient(QPointF(packet_x - 24.0, line_y), QPointF(packet_x + 9.0, line_y))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(
        0.72,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(36 * strength)),
    )
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.48))
    painter.drawLine(QPointF(max(field.left(), packet_x - 24.0), line_y), QPointF(min(field.right(), packet_x + 9.0), line_y))
    paint_signal_pixel(painter, QPointF(source_x, line_y), 1.72, QColor(246, 248, 250, int(116 * strength)))
    paint_signal_pixel(
        painter,
        QPointF(packet_x, line_y),
        1.12,
        QColor(tone_color.red(), tone_color.green(), tone_color.blue(), int(82 * strength)),
    )
    painter.restore()


def paint_cursor_codex_reading_surface(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#D6E8EE",
    active: bool = True,
) -> None:
    """Paint the quiet cool-black tool plane used by code reading surfaces."""
    if rect.width() < 120 or rect.height() < 80:
        return

    local_phase = float(phase or 0.0) % 1.0
    tone_color = QColor(tone)
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)

    canvas = QLinearGradient(rect.topLeft(), rect.bottomRight())
    canvas.setColorAt(0.0, QColor(255, 255, 255, 3 if active else 2))
    canvas.setColorAt(0.22, QColor(190, 210, 218, 4 if active else 2))
    canvas.setColorAt(0.58, QColor(214, 232, 238, 2 if active else 1))
    canvas.setColorAt(1.0, QColor(0, 0, 0, 18))
    painter.setBrush(QBrush(canvas))
    painter.drawRect(rect)

    top_band = QRectF(rect.left(), rect.top(), rect.width(), min(32.0, max(20.0, rect.height() * 0.10)))
    band = QLinearGradient(top_band.topLeft(), top_band.bottomLeft())
    band.setColorAt(0.0, QColor(255, 255, 255, 9 if active else 5))
    band.setColorAt(0.44, QColor(255, 255, 255, 3))
    band.setColorAt(1.0, QColor(0, 0, 0, 0))
    painter.setBrush(QBrush(band))
    painter.drawRect(top_band)

    hair = QLinearGradient(QPointF(rect.left() + 12.0, top_band.bottom()), QPointF(rect.right() - 12.0, top_band.bottom()))
    hair.setColorAt(0.0, QColor(255, 255, 255, 0))
    hair.setColorAt(0.28, QColor(246, 248, 250, 10 if active else 6))
    hair.setColorAt(0.58, QColor(tone_color.red(), tone_color.green(), tone_color.blue(), 13 if active else 8))
    hair.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(hair), 0.50))
    painter.drawLine(QPointF(rect.left() + 12.0, top_band.bottom()), QPointF(rect.right() - 12.0, top_band.bottom()))

    light_x = rect.left() + rect.width() * (0.16 + 0.56 * ((local_phase * 0.22 + 0.18) % 1.0))
    sweep = QLinearGradient(
        QPointF(light_x - rect.width() * 0.22, rect.top()),
        QPointF(light_x + rect.width() * 0.18, rect.bottom()),
    )
    sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
    sweep.setColorAt(0.48, QColor(246, 248, 250, 4 if active else 2))
    sweep.setColorAt(0.58, QColor(tone_color.red(), tone_color.green(), tone_color.blue(), 3 if active else 1))
    sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(sweep), 0.62))
    painter.drawLine(
        QPointF(light_x - rect.width() * 0.18, rect.top() + 4.0),
        QPointF(light_x + rect.width() * 0.12, rect.bottom() - 4.0),
    )

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    for index, x_ratio in enumerate((0.10, 0.26, 0.44, 0.63, 0.82)):
        x = rect.left() + rect.width() * x_ratio
        alpha = 3 + (index % 2) * 2
        painter.setBrush(QColor(246, 248, 250, alpha))
        painter.drawRect(QRectF(x, top_band.top() + 8.0, 1.0, max(2.0, rect.height() - 26.0)))

    for index in range(18):
        x = rect.left() + 18.0 + ((index * 61 + 17) % max(1, int(rect.width() - 36.0)))
        y = rect.top() + top_band.height() + 14.0 + ((index * 43 + 29) % max(1, int(rect.height() - top_band.height() - 28.0)))
        pulse = (1 + math.sin(local_phase * math.tau * 0.72 + index * 0.77)) / 2
        if pulse < 0.56 and index % 4:
            continue
        painter.setBrush(QColor(246, 248, 250, int(2 + pulse * 8)))
        painter.drawRect(QRectF(x, y, 1.0, 1.0))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    floor_y = rect.bottom() - 19.0
    floor = QLinearGradient(QPointF(rect.left() + rect.width() * 0.18, floor_y), QPointF(rect.right() - rect.width() * 0.12, floor_y))
    floor.setColorAt(0.0, QColor(255, 255, 255, 0))
    floor.setColorAt(0.36, QColor(246, 248, 250, 7 if active else 4))
    floor.setColorAt(0.64, QColor(tone_color.red(), tone_color.green(), tone_color.blue(), 8 if active else 4))
    floor.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(floor), 0.46))
    painter.drawLine(QPointF(rect.left() + rect.width() * 0.18, floor_y), QPointF(rect.right() - rect.width() * 0.12, floor_y))
    painter.restore()


def paint_micro_scene_accents(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    tone: str | QColor = "#B7BFC8",
    density: int = 18,
    signal_alpha: int = 12,
    wire_volume: bool = True,
    scan: bool = True,
) -> None:
    """Paint shared low-power star specks, sweep light, and optional wire volume."""
    if rect.width() < 24 or rect.height() < 18:
        return

    local_phase = float(phase or 0.0) % 1.0
    paint_twinkling_star_specks(
        painter,
        rect.adjusted(4, 3, -4, -3),
        local_phase,
        density=density,
        tone=tone,
        signal_alpha=max(10, signal_alpha + 4),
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

    if wire_volume and rect.width() > 150 and rect.height() > 72:
        volume_span = min(34.0, max(18.0, min(rect.width(), rect.height()) * 0.16))
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                rect.right() - volume_span - 14.0,
                rect.top() + 11.0,
                volume_span,
                volume_span * 0.82,
            ),
            local_phase + 0.23,
            tone=tone,
            alpha=max(9, int(signal_alpha * 1.15)),
        )

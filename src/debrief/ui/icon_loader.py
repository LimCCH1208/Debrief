"""Icon loading helpers.

The Windows snapshot referenced Lucide SVG assets, but the migration package did
not include the assets directory. This loader first tries real SVG files and then
falls back to small Qt-drawn glyphs so the Mac app remains fully usable.
"""
from __future__ import annotations

import math
import re
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from . import theme


def load_icon(name: str, size: int = 16, color: str = theme.FG) -> QIcon:
    """Return a QIcon for ``name`` with the requested size/color."""
    return QIcon(load_pixmap(name, size, color))


@lru_cache(maxsize=512)
def load_pixmap(name: str, size: int = 16, color: str = theme.FG) -> QPixmap:
    """Return a pixmap from SVG assets or a drawn fallback glyph."""
    clean_name = _clean_name(name)
    size = max(8, int(size or 16))
    svg_path = _find_svg(clean_name)
    if svg_path is not None:
        pix = _render_svg(svg_path, size, color)
        if not pix.isNull():
            return pix
    return _draw_fallback(clean_name, size, color)


def _clean_name(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (name or "circle").strip().lower()).strip("-") or "circle"


def _find_svg(name: str) -> Path | None:
    candidates: list[Path] = []
    here = Path(__file__).resolve()
    repo_root = here.parents[3] if len(here.parents) > 3 else here.parent
    candidates.extend([
        repo_root / "assets" / "icons" / f"{name}.svg",
        here.parents[1] / "assets" / "icons" / f"{name}.svg",
    ])
    frozen_base = getattr(sys, "_MEIPASS", None)
    if frozen_base:
        base = Path(frozen_base)
        candidates.extend([
            base / "assets" / "icons" / f"{name}.svg",
            base / "debrief" / "assets" / "icons" / f"{name}.svg",
        ])
    for path in candidates:
        if path.exists():
            return path
    return None


def _render_svg(path: Path, size: int, color: str) -> QPixmap:
    try:
        from PySide6.QtCore import QByteArray
        from PySide6.QtSvg import QSvgRenderer
    except Exception:
        return QPixmap()
    try:
        svg = path.read_text(encoding="utf-8")
    except OSError:
        return QPixmap()
    qcolor = _qcolor(color)
    svg = svg.replace("currentColor", qcolor.name())
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not renderer.isValid():
        return QPixmap()
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pix


def _qcolor(color: str) -> QColor:
    qcolor = QColor(color)
    if qcolor.isValid():
        return qcolor
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*(\d+))?\)", color or "")
    if m:
        r, g, b = (int(m.group(i)) for i in range(1, 4))
        a = int(m.group(4) or 255)
        return QColor(r, g, b, a)
    return QColor(theme.FG)


def _draw_fallback(name: str, size: int, color: str) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    qcolor = _qcolor(color)
    stroke = max(1.4, size / 12)
    pen = QPen(qcolor, stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    pad = stroke + 1
    r = QRectF(pad, pad, size - pad * 2, size - pad * 2)

    if name in {"check-circle", "circle-check"}:
        painter.drawEllipse(r)
        _polyline(painter, [(0.30, 0.53), (0.44, 0.67), (0.72, 0.35)], size)
    elif name in {"check-square", "square-check"}:
        painter.drawRoundedRect(r, 2, 2)
        _polyline(painter, [(0.30, 0.53), (0.44, 0.67), (0.72, 0.35)], size)
    elif name in {"play-circle", "circle-play"}:
        painter.drawEllipse(r)
        _triangle(painter, [(0.42, 0.32), (0.42, 0.68), (0.70, 0.50)], size, qcolor)
    elif name == "play":
        _triangle(painter, [(0.32, 0.22), (0.32, 0.78), (0.78, 0.50)], size, qcolor)
    elif name == "square":
        painter.drawRoundedRect(r, 2, 2)
    elif name == "refresh-cw":
        painter.drawArc(r, 30 * 16, 285 * 16)
        _polyline(painter, [(0.72, 0.17), (0.84, 0.21), (0.76, 0.34)], size)
    elif name == "arrow-left":
        painter.drawLine(QPointF(size * 0.24, size * 0.50), QPointF(size * 0.78, size * 0.50))
        _polyline(painter, [(0.42, 0.30), (0.24, 0.50), (0.42, 0.70)], size)
    elif name == "settings":
        painter.drawEllipse(QRectF(size * 0.38, size * 0.38, size * 0.24, size * 0.24))
        for angle in range(0, 360, 60):
            rad = math.radians(angle)
            inner = QPointF(size * (0.50 + 0.28 * math.cos(rad)), size * (0.50 + 0.28 * math.sin(rad)))
            outer = QPointF(size * (0.50 + 0.40 * math.cos(rad)), size * (0.50 + 0.40 * math.sin(rad)))
            painter.drawLine(inner, outer)
    elif name == "message-circle":
        bubble = QRectF(size * 0.18, size * 0.20, size * 0.64, size * 0.50)
        painter.drawRoundedRect(bubble, size * 0.12, size * 0.12)
        _polyline(painter, [(0.38, 0.70), (0.28, 0.82), (0.50, 0.72)], size)
    elif name == "light-bulb":
        painter.drawEllipse(QRectF(size * 0.30, size * 0.14, size * 0.40, size * 0.48))
        _polyline(painter, [(0.40, 0.66), (0.60, 0.66)], size)
        _polyline(painter, [(0.42, 0.78), (0.58, 0.78)], size)
    elif name == "robot":
        painter.drawRoundedRect(QRectF(size * 0.20, size * 0.28, size * 0.60, size * 0.46), 3, 3)
        painter.drawLine(QPointF(size * 0.50, size * 0.28), QPointF(size * 0.50, size * 0.16))
        painter.drawPoint(QPointF(size * 0.40, size * 0.48))
        painter.drawPoint(QPointF(size * 0.60, size * 0.48))
        _polyline(painter, [(0.38, 0.62), (0.62, 0.62)], size)
    elif name == "book":
        painter.drawRoundedRect(QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64), 2, 2)
        painter.drawLine(QPointF(size * 0.50, size * 0.20), QPointF(size * 0.50, size * 0.80))
    elif name == "clock-3":
        painter.drawEllipse(r)
        painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.50, size * 0.30))
        painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.68, size * 0.50))
    elif name == "hourglass":
        painter.drawRoundedRect(QRectF(size * 0.28, size * 0.16, size * 0.44, size * 0.68), 2, 2)
        _polyline(painter, [(0.32, 0.22), (0.68, 0.22), (0.50, 0.48), (0.68, 0.78), (0.32, 0.78), (0.50, 0.52), (0.32, 0.22)], size)
    elif name == "git-compare":
        painter.drawLine(QPointF(size * 0.32, size * 0.24), QPointF(size * 0.32, size * 0.76))
        painter.drawLine(QPointF(size * 0.68, size * 0.24), QPointF(size * 0.68, size * 0.76))
        painter.drawEllipse(QRectF(size * 0.24, size * 0.16, size * 0.16, size * 0.16))
        painter.drawEllipse(QRectF(size * 0.60, size * 0.68, size * 0.16, size * 0.16))
    elif name == "alert-triangle":
        _triangle(painter, [(0.50, 0.15), (0.86, 0.80), (0.14, 0.80)], size, None)
        painter.drawLine(QPointF(size * 0.50, size * 0.38), QPointF(size * 0.50, size * 0.58))
        painter.drawPoint(QPointF(size * 0.50, size * 0.68))
    else:
        painter.drawEllipse(r)

    painter.end()
    return pix


def _polyline(painter: QPainter, points: list[tuple[float, float]], size: int) -> None:
    if len(points) < 2:
        return
    path = QPainterPath(QPointF(points[0][0] * size, points[0][1] * size))
    for x, y in points[1:]:
        path.lineTo(QPointF(x * size, y * size))
    painter.drawPath(path)


def _triangle(
    painter: QPainter,
    points: list[tuple[float, float]],
    size: int,
    fill: QColor | None,
) -> None:
    poly = QPolygonF([QPointF(x * size, y * size) for x, y in points])
    if fill is not None:
        old_brush = painter.brush()
        painter.setBrush(fill)
        painter.drawPolygon(poly)
        painter.setBrush(old_brush)
    else:
        painter.drawPolygon(poly)

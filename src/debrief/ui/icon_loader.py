"""Icon loading helpers.

The Windows snapshot referenced Lucide SVG assets, but the migration package did
not include the assets directory. This loader first tries real SVG files and then
falls back to small Qt-drawn source-port glyphs so the Mac app remains usable
without reintroducing generic rounded app icons.
"""
from __future__ import annotations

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
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    pad = stroke + 1
    r = QRectF(pad, pad, size - pad * 2, size - pad * 2)

    if name in {"check-circle", "circle-check"}:
        _source_frame(painter, r)
        _polyline(painter, [(0.30, 0.53), (0.44, 0.67), (0.72, 0.35)], size)
    elif name in {"check-square", "square-check"}:
        _source_frame(painter, r)
        _polyline(painter, [(0.30, 0.53), (0.44, 0.67), (0.72, 0.35)], size)
    elif name in {"play-circle", "circle-play"}:
        _source_frame(painter, r)
        _triangle(painter, [(0.42, 0.32), (0.42, 0.68), (0.70, 0.50)], size, qcolor)
    elif name == "play":
        _triangle(painter, [(0.32, 0.22), (0.32, 0.78), (0.78, 0.50)], size, qcolor)
    elif name == "square":
        _source_frame(painter, r)
    elif name == "refresh-cw":
        _source_frame(painter, r)
        _polyline(painter, [(0.30, 0.34), (0.70, 0.34), (0.70, 0.58), (0.42, 0.58)], size)
        _polyline(painter, [(0.54, 0.46), (0.42, 0.58), (0.55, 0.70)], size)
    elif name == "arrow-left":
        painter.drawLine(QPointF(size * 0.24, size * 0.50), QPointF(size * 0.78, size * 0.50))
        _polyline(painter, [(0.42, 0.30), (0.24, 0.50), (0.42, 0.70)], size)
    elif name == "settings":
        _source_frame(painter, r)
        painter.drawRect(QRectF(size * 0.40, size * 0.40, size * 0.20, size * 0.20))
        for a, b in (
            ((0.50, 0.16), (0.50, 0.30)),
            ((0.50, 0.70), (0.50, 0.84)),
            ((0.16, 0.50), (0.30, 0.50)),
            ((0.70, 0.50), (0.84, 0.50)),
            ((0.26, 0.26), (0.35, 0.35)),
            ((0.74, 0.26), (0.65, 0.35)),
            ((0.26, 0.74), (0.35, 0.65)),
            ((0.74, 0.74), (0.65, 0.65)),
        ):
            painter.drawLine(QPointF(size * a[0], size * a[1]), QPointF(size * b[0], size * b[1]))
    elif name == "message-circle":
        bubble = QRectF(size * 0.18, size * 0.20, size * 0.64, size * 0.50)
        _source_frame(painter, bubble)
        _polyline(painter, [(0.38, 0.70), (0.28, 0.82), (0.50, 0.72)], size)
    elif name == "light-bulb":
        _source_frame(painter, QRectF(size * 0.30, size * 0.16, size * 0.40, size * 0.46))
        _polyline(painter, [(0.50, 0.24), (0.50, 0.54)], size)
        _polyline(painter, [(0.38, 0.68), (0.62, 0.68)], size)
        _polyline(painter, [(0.42, 0.78), (0.58, 0.78)], size)
    elif name == "robot":
        _source_frame(painter, QRectF(size * 0.20, size * 0.28, size * 0.60, size * 0.46))
        painter.drawLine(QPointF(size * 0.50, size * 0.28), QPointF(size * 0.50, size * 0.16))
        painter.drawPoint(QPointF(size * 0.40, size * 0.48))
        painter.drawPoint(QPointF(size * 0.60, size * 0.48))
        _polyline(painter, [(0.38, 0.62), (0.62, 0.62)], size)
    elif name == "book":
        _source_frame(painter, QRectF(size * 0.18, size * 0.18, size * 0.64, size * 0.64))
        painter.drawLine(QPointF(size * 0.50, size * 0.20), QPointF(size * 0.50, size * 0.80))
    elif name == "clock-3":
        _source_frame(painter, r)
        painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.50, size * 0.30))
        painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.68, size * 0.50))
    elif name == "hourglass":
        _source_frame(painter, QRectF(size * 0.28, size * 0.16, size * 0.44, size * 0.68))
        _polyline(painter, [(0.32, 0.22), (0.68, 0.22), (0.50, 0.48), (0.68, 0.78), (0.32, 0.78), (0.50, 0.52), (0.32, 0.22)], size)
    elif name == "git-compare":
        painter.drawLine(QPointF(size * 0.32, size * 0.24), QPointF(size * 0.32, size * 0.76))
        painter.drawLine(QPointF(size * 0.68, size * 0.24), QPointF(size * 0.68, size * 0.76))
        painter.drawRect(QRectF(size * 0.24, size * 0.16, size * 0.16, size * 0.16))
        painter.drawRect(QRectF(size * 0.60, size * 0.68, size * 0.16, size * 0.16))
    elif name == "alert-triangle":
        _triangle(painter, [(0.50, 0.15), (0.86, 0.80), (0.14, 0.80)], size, None)
        painter.drawLine(QPointF(size * 0.50, size * 0.38), QPointF(size * 0.50, size * 0.58))
        painter.drawPoint(QPointF(size * 0.50, size * 0.68))
    else:
        _source_frame(painter, r)
        painter.drawLine(QPointF(r.left() + r.width() * 0.28, r.center().y()), QPointF(r.right() - r.width() * 0.28, r.center().y()))
        painter.drawLine(QPointF(r.center().x(), r.top() + r.height() * 0.28), QPointF(r.center().x(), r.bottom() - r.height() * 0.28))

    painter.end()
    return pix


def _source_frame(painter: QPainter, rect: QRectF) -> None:
    """Draw a small square source-port frame instead of a generic app circle."""
    painter.drawRect(rect)
    inset = max(1.2, min(rect.width(), rect.height()) * 0.18)
    inner = rect.adjusted(inset, inset, -inset, -inset)
    if inner.width() > 2 and inner.height() > 2:
        painter.drawLine(inner.topLeft(), QPointF(inner.left() + inner.width() * 0.38, inner.top()))
        painter.drawLine(inner.topLeft(), QPointF(inner.left(), inner.top() + inner.height() * 0.38))
        painter.drawLine(inner.bottomRight(), QPointF(inner.right() - inner.width() * 0.38, inner.bottom()))
        painter.drawLine(inner.bottomRight(), QPointF(inner.right(), inner.bottom() - inner.height() * 0.38))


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

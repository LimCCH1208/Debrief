"""概念复盘账本。状态标记 + 源索引。"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QStyle,
    QPushButton, QSizePolicy, QStyledItemDelegate, QStyleOptionViewItem,
    QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text
from .visual_helpers import (
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_STATUS_LABEL = {"pending": "待学", "learning": "学习中", "mastered": "已掌握"}
_STATUS_COLOR = {
    "pending": theme.FG_DIM,
    "learning": theme.STATUS_LEARNING,
    "mastered": theme.STATUS_MASTERED,
}

_ROLE_NAME = Qt.ItemDataRole.UserRole + 1
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 2
_ROLE_KIND = Qt.ItemDataRole.UserRole + 3
_ROLE_LOCATION = Qt.ItemDataRole.UserRole + 4
_ROLE_SOURCE_INDEX = Qt.ItemDataRole.UserRole + 5
_ROLE_EVIDENCE_COUNT = Qt.ItemDataRole.UserRole + 6

_CONCEPT_BLACK = theme.BG
_CONCEPT_EDGE_SOFT = "rgba(255,255,255,10)"
_CONCEPT_BATCH_SIZE = 200


class _ConceptListWidget(QListWidget):
    """Keep mouse double-click and keyboard activation as distinct actions."""

    keyboard_activated = Signal(QListWidgetItem)

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            item = self.currentItem()
            if item is not None:
                self.keyboard_activated.emit(item)
                event.accept()
                return
        super().keyPressEvent(event)


def _group_concepts_for_display(concepts: list[dict]) -> list[dict]:
    """Collapse repeated code occurrences while retaining their evidence count."""
    status_rank = {"pending": 0, "learning": 1, "mastered": 2}
    grouped: dict[str, dict] = {}
    for concept in concepts:
        name = str(concept.get("name") or "").strip()
        if not name:
            continue
        current = grouped.get(name)
        if current is None:
            current = dict(concept)
            current["name"] = name
            current["evidence_count"] = 1
            grouped[name] = current
            continue
        current["evidence_count"] = int(current.get("evidence_count") or 1) + 1
        incoming_status = str(concept.get("status") or "pending")
        current_status = str(current.get("status") or "pending")
        if status_rank.get(incoming_status, 0) > status_rank.get(current_status, 0):
            current["status"] = incoming_status
        if not current.get("kind") and concept.get("kind"):
            current["kind"] = concept["kind"]
        if not current.get("file_path") and concept.get("file_path"):
            current["file_path"] = concept["file_path"]
            current["line"] = concept.get("line")
    return list(grouped.values())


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
    painter.setPen(QPen(_alpha(theme.FG, min(126, color.alpha() + 24)), 0.52))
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
    body.setColorAt(0.48, _alpha(qtone, 36 if active else 18))
    body.setColorAt(1.0, QColor(0, 0, 0, 132))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 72))
    painter.drawRect(rect.translated(1.0, 1.5).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_alpha(qtone, 134 if active else 74), 0.86))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.8)
    painter.setPen(QPen(_alpha(theme.FG if active else qtone, 160 if active else 74), 0.72))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.0, size * 0.20), _alpha(theme.FG, 174))


def _short_location(path: str, line: object) -> str:
    if not path:
        return ""
    name = str(path).replace("\\", "/").rstrip("/").split("/")[-1]
    return f"{name}:{line}" if line else name


def _status_source_code(status: str) -> str:
    return {
        "pending": "TODO",
        "learning": "LIVE",
        "mastered": "READ",
    }.get(status, "NODE")


def _mono_family() -> str:
    families = [name.strip().strip('"') for name in theme.FONT_MONO.split(",")]
    return families[0] if families and families[0] else "Menlo"


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 18,
    corner: float = 12.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, max(5, alpha)))
    rim.setColorAt(0.45, QColor(255, 255, 255, max(2, alpha // 3)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(4, alpha - 4)))
    painter.setPen(QPen(QBrush(rim), 0.66))
    painter.drawRect(rect)
    mark = min(corner, rect.width() * 0.15, rect.height() * 0.34)
    painter.setPen(QPen(QColor(255, 255, 255, max(6, alpha + 7)), 0.54))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + mark, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + mark))
    painter.drawLine(QPointF(rect.right() - mark, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + mark))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - mark), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + mark, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - mark, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - mark))


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 22) -> None:
    signal = QLinearGradient(QPointF(rect.left() + 18, rect.top() + 1.1), QPointF(rect.right() - 18, rect.top() + 1.1))
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.38, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.1), QPointF(rect.right() - 18, rect.top() + 1.1))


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


def _paint_panel_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 4,
    frame_alpha: int = 15,
    signal_alpha: int = 18,
    corner: float = 12.0,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_SURFACE)
    base.setAlpha(min(244, 196 + fill_alpha * 8))
    painter.setBrush(base)
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.30, QColor(255, 255, 255, min(11, fill_alpha + 4)))
    wash.setColorAt(0.72, QColor(255, 255, 255, max(1, fill_alpha // 2)))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    field_sweep = QLinearGradient(rect.topLeft(), rect.topRight())
    field_sweep.setColorAt(0.0, _alpha(theme.STATUS_MASTERED, 0))
    field_sweep.setColorAt(0.58, _alpha(theme.STATUS_MASTERED, max(2, signal_alpha // 4)))
    field_sweep.setColorAt(0.82, _alpha(theme.DEBT_PRIMARY, max(1, signal_alpha // 10)))
    field_sweep.setColorAt(1.0, _alpha(theme.DEBT_PRIMARY, 0))
    painter.setBrush(QBrush(field_sweep))
    painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

    _paint_corner_frame(painter, rect, alpha=frame_alpha, corner=corner)
    _paint_top_signal(painter, rect, alpha=signal_alpha)
    _paint_source_scan_spine(painter, rect, signal_alpha=signal_alpha)


def _paint_concept_wire_cell(
    painter: QPainter,
    center: QPointF,
    scale: float,
    phase: float,
    tone: str | QColor,
) -> None:
    if scale < 4:
        return
    qtone = QColor(tone)
    ax = float(phase or 0.0) * math.tau
    ay = ax * 0.62 + 0.45
    cax, sax = math.cos(ax), math.sin(ax)
    cay, say = math.cos(ay), math.sin(ay)
    points: list[tuple[QPointF, float]] = []
    for x, y, z in (
        (-0.84, -0.56, -0.58),
        (0.84, -0.56, -0.58),
        (-0.84, 0.56, -0.58),
        (0.84, 0.56, -0.58),
        (-0.58, -0.38, 0.58),
        (0.58, -0.38, 0.58),
        (-0.58, 0.38, 0.58),
        (0.58, 0.38, 0.58),
    ):
        yz = y * cax - z * sax
        zz = y * sax + z * cax
        xx = x * cay + zz * say
        depth = -x * say + zz * cay
        points.append((
            QPointF(center.x() + xx * scale, center.y() + (yz * 0.86 - depth * 0.22) * scale),
            depth,
        ))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    for start, end in (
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
    ):
        point_a, depth_a = points[start]
        point_b, depth_b = points[end]
        depth = (depth_a + depth_b) / 2
        alpha = 7 + int((depth + 1.0) * 11)
        painter.setPen(QPen(_alpha(qtone, max(6, min(alpha, 34))), 0.46))
        painter.drawLine(point_a, point_b)
    painter.setPen(Qt.PenStyle.NoPen)
    for point, depth in points:
        alpha = 9 + int((depth + 1.0) * 10)
        painter.setBrush(_alpha(theme.FG, max(8, min(alpha, 31))))
        painter.drawRect(QRectF(point.x() - 0.75, point.y() - 0.75, 1.5, 1.5))


def _paint_concept_coordinate_lattice(
    painter: QPainter,
    rect: QRectF,
    *,
    phase: float,
    node_count: int,
) -> None:
    if rect.width() < 90 or rect.height() < 80:
        return
    phase = float(phase or 0.0) % 1.0
    count = max(1, min(12, node_count or 1))
    plane = rect.adjusted(14, 16, -14, -14)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, 4), 0.46))
    for index in range(1, 4):
        y = plane.top() + plane.height() * index / 4
        painter.drawLine(QPointF(plane.left() + 4, y), QPointF(plane.right() - 4, y))

    painter.setPen(QPen(QColor(255, 255, 255, 6), 0.46))
    for index in range(1, 5):
        x = plane.left() + plane.width() * index / 5
        drift = math.sin(phase * math.tau + index * 0.7) * 5.0
        painter.drawLine(QPointF(x, plane.top() + drift), QPointF(x + drift * 0.35, plane.bottom()))

    scan_y = plane.top() + plane.height() * (0.18 + 0.64 * phase)
    scan = QLinearGradient(QPointF(plane.left() + 24, scan_y), QPointF(plane.right() - 24, scan_y))
    scan.setColorAt(0.0, QColor(255, 255, 255, 0))
    scan.setColorAt(0.44, _alpha(theme.ACCENT_CYAN, 17))
    scan.setColorAt(0.54, QColor(255, 255, 255, 24))
    scan.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(scan), 0.72))
    painter.drawLine(QPointF(plane.left() + 24, scan_y), QPointF(plane.right() - 24, scan_y))

    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    tones = (theme.FG_DIM, theme.STATUS_LEARNING, theme.STATUS_MASTERED, theme.ACCENT_CYAN)
    for index in range(count):
        rx = ((index * 37 + 11) % 101) / 100
        ry = ((index * 53 + 17) % 97) / 96
        pulse = (1 + math.sin(phase * math.tau + index * 0.83)) / 2
        point = QPointF(
            plane.left() + plane.width() * rx + math.sin(phase * math.tau + index) * 1.8,
            plane.top() + plane.height() * ry + math.cos(phase * math.tau + index * 0.37) * 1.2,
        )
        tone = QColor(tones[index % len(tones)])
        tone.setAlpha(18 + int(pulse * 48))
        painter.setBrush(tone)
        size = 1.4 + (0.8 if pulse > 0.74 else 0.0)
        painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
        if pulse > 0.82:
            painter.setPen(QPen(_alpha(theme.FG, 18), 0.4))
            painter.drawLine(QPointF(point.x() - 4.0, point.y()), QPointF(point.x() + 4.0, point.y()))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if plane.width() > 230 and plane.height() > 150:
        _paint_concept_wire_cell(
            painter,
            QPointF(plane.right() - 32, plane.top() + 30),
            12,
            phase + 0.18,
            theme.ACCENT_CYAN,
        )


class _ConceptMasteryRail(QWidget):
    """Spatial count rail for pending, learning, and mastered concepts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pending = 0
        self._learning = 0
        self._mastered = 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(42)
        self.setMaximumHeight(46)
        self.setAccessibleName("概念掌握复盘源线")
        self.setToolTip("待学、学习中、已掌握概念的复盘路径")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def sizeHint(self) -> QSize:
        return QSize(360, 44)

    def set_counts(self, pending: int, learning: int, mastered: int) -> None:
        self._pending = max(0, pending)
        self._learning = max(0, learning)
        self._mastered = max(0, mastered)
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        left = rect.left() + rect.width() * 0.16
        right = rect.right() - rect.width() * 0.16
        y = rect.center().y() + 1
        nodes = [
            ("待学", self._pending, theme.FG_DIM),
            ("学习中", self._learning, theme.STATUS_LEARNING),
            ("已掌握", self._mastered, theme.STATUS_MASTERED),
        ]
        total = max(1, self._pending + self._learning + self._mastered)
        active_index = 2 if self._mastered >= max(self._pending, self._learning) and self._mastered else (1 if self._learning else 0)
        points = [QPointF(left + (right - left) * i / 2, y) for i in range(3)]
        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        progress = min(1.0, (self._mastered + self._learning * 0.45) / total)
        painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 74), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(left + (right - left) * progress, y))

        for index, (label, count, tone) in enumerate(nodes):
            point = points[index]
            active = index == active_index
            marker = QColor(theme.ACCENT if active else tone)
            marker.setAlpha(188 if active else 90)
            _paint_signal_pixel(painter, point, 4.8 if active else 3.4, marker)

            font = QFont()
            font.setPointSize(9)
            font.setBold(active)
            painter.setFont(font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(point.x() - 38, point.y() + 8, 76, 12),
                Qt.AlignmentFlag.AlignCenter,
                f"{label} {count}",
            )
        painter.end()


class _ConceptMetric(QFrame):
    def __init__(self, label: str, value: str = "0", tone: str | QColor = theme.FG_DIM, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptMetric")
        self._tone = QColor(tone)
        self.setMinimumHeight(42)
        self.setMaximumHeight(46)
        self.setStyleSheet(
            "QFrame#ConceptMetric { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(1)
        self._value = QLabel(value)
        self._value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._value.setStyleSheet(f"color: {theme.FG}; font-size: 14px; font-weight: 700;")
        self._label = QLabel(label)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 10px;")
        layout.addWidget(self._value)
        layout.addWidget(self._label)

    def uses_source_ports(self) -> bool:
        return True

    def uses_unframed_metric(self) -> bool:
        return True

    def set_value(self, value: str) -> None:
        self._value.setText(value)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.0)
        tone = QColor(self._tone)
        _paint_signal_pixel(painter, QPointF(rect.left() + 9, rect.center().y()), 3.2, _alpha(tone, 110))
        rail = QLinearGradient(QPointF(rect.left() + 13, rect.bottom() - 3), QPointF(rect.right() - 13, rect.bottom() - 3))
        rail.setColorAt(0.0, _alpha(tone, 0))
        rail.setColorAt(0.46, _alpha(tone, 42))
        rail.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(QPen(QBrush(rail), 0.9))
        painter.drawLine(QPointF(rect.left() + 13, rect.bottom() - 3), QPointF(rect.right() - 13, rect.bottom() - 3))
        painter.end()


class _ConceptSeedTrace(QWidget):
    """Open concept-intake route for the empty mastery ledger."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setMinimumHeight(82)
        self.setMaximumHeight(92)
        self.setAccessibleName("概念证据接入源场")
        self.setToolTip("代码证据、复盘路线和复习索引的接入状态")
        self.setStyleSheet("background: transparent;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def sizeHint(self) -> QSize:
        return QSize(280, 70)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 6.5, -0.5, -6.5)
        labels = ["代码证据", "复盘路线", "概念索引"]
        left = rect.left() + rect.width() * 0.10
        right = rect.right() - rect.width() * 0.10
        center_y = rect.center().y() - 5
        points = [QPointF(left + (right - left) * index / 2, center_y) for index in range(3)]

        painter.setBrush(Qt.BrushStyle.NoBrush)
        line = QLinearGradient(QPointF(left, center_y), QPointF(right, center_y))
        line.setColorAt(0.0, _alpha(theme.ACCENT, 72))
        line.setColorAt(0.34, QColor(255, 255, 255, 24))
        line.setColorAt(1.0, QColor(255, 255, 255, 8))
        painter.setPen(QPen(QBrush(line), 0.72))
        painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))

        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)
        for index, point in enumerate(points):
            active = index == 0
            tone = theme.ACCENT if active else theme.FG_FAINT
            _paint_signal_pixel(
                painter,
                point,
                4.0 if active else 2.2,
                _alpha(tone, 180 if active else 54),
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 24, rect.bottom() - 16, 48, 12),
                Qt.AlignmentFlag.AlignCenter,
                labels[index],
            )

        painter.end()


class _ConceptEmptyState(QFrame):
    """Open empty canvas before the first concept has been extracted."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptEmptyState")
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("概念索引空状态")
        self.setStyleSheet(
            "QFrame#ConceptEmptyState { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 18, 14, 20)
        root.setSpacing(10)
        root.addStretch(1)

        eyebrow = QLabel("概念索引")
        eyebrow.setStyleSheet(f"color: {theme.ACCENT}; font-size: 11px; font-weight: 700;")
        root.addWidget(eyebrow)

        self._title = QLabel("等待第一条概念证据")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        root.addWidget(self._title)

        self._body = QLabel("选中代码证据并生成复盘线索，术语会按待学、学习中、已掌握进入这里。")
        self._body.setWordWrap(True)
        self._body.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        root.addWidget(self._body)

        self._trace = _ConceptSeedTrace()
        root.addWidget(self._trace)

        self._detail = QLabel("代码证据 → 复盘路线 → 可复习索引")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 11px; border: none; padding-top: 2px;"
        )
        root.addWidget(self._detail)
        root.addStretch(2)

    def uses_source_ports(self) -> bool:
        return False

    def uses_open_empty_canvas(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_concept_replay_route_copy(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._trace.set_animation_phase(float(phase or 0.0) % 1.0)

class _ConceptListItemDelegate(QStyledItemDelegate):
    """Draw a quiet source-row state for the concept ledger list."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802 - Qt override
        base = super().sizeHint(option, index)
        return QSize(base.width(), 58)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(opt.state & QStyle.StateFlag.State_HasFocus)
        name = str(index.data(_ROLE_NAME) or index.data(Qt.ItemDataRole.DisplayRole) or "")
        status = str(index.data(_ROLE_STATUS) or "pending")
        kind = str(index.data(_ROLE_KIND) or "")
        loc = str(index.data(_ROLE_LOCATION) or "")
        source_index = int(index.data(_ROLE_SOURCE_INDEX) or 0)
        status_label = _STATUS_LABEL.get(status, "待学")
        tone = QColor(_STATUS_COLOR.get(status, theme.FG_DIM))
        engaged = selected or hovered or focused

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(option.rect).adjusted(2.0, 3.0, -2.0, -3.0)

        if engaged:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 7 if selected else 4))
            painter.drawRect(rect)
            painter.setBrush(_alpha(tone, 118 if selected else 64))
            painter.drawRect(QRectF(rect.left(), rect.top() + 7, 1.5, rect.height() - 14))
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.54))
        painter.drawLine(QPointF(rect.left() + 8, rect.bottom() - 0.8), QPointF(rect.right() - 8, rect.bottom() - 0.8))

        marker_tone = QColor(theme.ACCENT if selected else tone)
        marker_tone.setAlpha(194 if selected else 110)
        _paint_signal_pixel(painter, QPointF(rect.left() + 13, rect.center().y() - 2), 3.4, marker_tone)
        index_text = f"{source_index + 1:02d}"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 20, rect.top() + 12),
            index_text,
            scale=1,
            color=marker_tone,
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 20, rect.bottom() - 14),
            _status_source_code(status),
            scale=1,
            color=_alpha(tone, 150 if selected else 94),
        )

        text_left = rect.left() + 52
        right_width = 50
        title_rect = QRectF(text_left, rect.top() + 9, rect.width() - 64 - right_width, 18)
        meta_rect = QRectF(text_left, rect.top() + 29, rect.width() - 64 - right_width, 14)

        display_name = name if len(name) <= 14 else f"{name[:13]}…"
        title_font = QFont(theme.FONT_UI.split(",")[0].strip(' "'), 11)
        title_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG if selected else "#E4E6EB"))
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            display_name,
        )

        evidence_count = max(1, int(index.data(_ROLE_EVIDENCE_COUNT) or 1))
        evidence_label = f"{evidence_count} 处证据"
        meta = " · ".join(part for part in (kind, evidence_label, loc) if part)
        meta_font = QFont()
        meta_font.setFamily(_mono_family())
        meta_font.setStyleHint(QFont.StyleHint.Monospace)
        meta_font.setPointSize(10)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        meta_text = painter.fontMetrics().elidedText(meta, Qt.TextElideMode.ElideMiddle, int(meta_rect.width()))
        painter.drawText(meta_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta_text)

        status_rect = QRectF(rect.right() - right_width - 8, rect.top() + 9, right_width, 17)
        painter.setPen(QPen(_alpha(tone, 82 if selected else 52), 0.7))
        painter.drawLine(status_rect.topLeft(), status_rect.topRight())
        painter.drawLine(status_rect.bottomLeft(), status_rect.bottomRight())
        status_font = QFont()
        status_font.setPointSize(9)
        status_font.setBold(True)
        painter.setFont(status_font)
        painter.setPen(_alpha(tone, 230 if selected else 214))
        painter.drawText(status_rect, Qt.AlignmentFlag.AlignCenter, status_label)

        rail_left = text_left
        rail_right = rect.right() - 18
        rail_y = rect.bottom() - 8.5
        rail = QLinearGradient(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        rail.setColorAt(0.0, _alpha(tone, 0))
        rail.setColorAt(0.28, _alpha(tone, 28 if engaged else 14))
        rail.setColorAt(0.72, QColor(255, 255, 255, 14 if engaged else 6))
        rail.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(QPen(QBrush(rail), 0.7))
        painter.drawLine(QPointF(rail_left, rail_y), QPointF(rail_right, rail_y))
        steps = 3 if status == "pending" else 4 if status == "learning" else 5
        active_steps = 1 if status == "pending" else 3 if status == "learning" else 5
        for step in range(steps):
            x = rail_left + (rail_right - rail_left) * step / max(1, steps - 1)
            hot = step < active_steps
            pixel_tone = tone if hot else QColor(theme.FG_FAINT)
            _paint_signal_pixel(
                painter,
                QPointF(x, rail_y),
                3.2 if hot else 2.4,
                _alpha(pixel_tone, 76 if hot and selected else 42 if hot else 22),
            )

        if focused:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
        painter.restore()


class _ConceptLedgerShell(QFrame):
    """Black-field shell for the concept list so the ledger is not a gray slab."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ConceptLedgerShell")
        self.setAccessibleName("概念黑场索引")
        self._phase = 0.0
        self._node_count = 0
        self._quiet_segment_mode = True
        self.setStyleSheet(
            "QFrame#ConceptLedgerShell { background: transparent; border: none; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 7)
        layout.setSpacing(0)

    def addWidget(self, widget: QWidget) -> None:  # noqa: N802 - Qt helper
        layout = self.layout()
        if isinstance(layout, QVBoxLayout):
            layout.addWidget(widget)

    def uses_source_ports(self) -> bool:
        return True

    def uses_coordinate_lattice(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def set_node_count(self, count: int) -> None:
        self._node_count = max(0, int(count or 0))
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self._quiet_segment_mode:
            painter.fillRect(rect, QColor(theme.WORKSPACE_PANEL))
            painter.setPen(QPen(QColor(255, 255, 255, 10), 0.58))
            painter.drawLine(QPointF(rect.left() + 8, rect.top()), QPointF(rect.right() - 8, rect.top()))
            painter.drawLine(QPointF(rect.left() + 8, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))
            painter.end()
            return
        _paint_panel_field(painter, rect, fill_alpha=1, frame_alpha=11, signal_alpha=10, corner=10.0)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 14.0, -18.0, -14.0),
            phase + 0.07,
            density=18,
            tone=theme.ACCENT_CYAN,
            signal_alpha=9,
        )

        field = rect.adjusted(16, 14, -16, -14)
        painter.setPen(QPen(QColor(255, 255, 255, 5), 0.54))
        for index in range(1, 4):
            x = field.left() + field.width() * index / 4
            painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))
        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.58))
        painter.drawLine(QPointF(field.left(), field.top() + 36), QPointF(field.right(), field.top() + 36))
        painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 20), 0.72))
        painter.drawLine(QPointF(field.left() + 8, field.bottom() - 1.2), QPointF(field.right() - 8, field.bottom() - 1.2))
        _paint_concept_coordinate_lattice(
            painter,
            rect.adjusted(8, 7, -8, -7),
            phase=phase,
            node_count=self._node_count,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 58.0, rect.bottom() - 62.0, 34.0, 28.0),
            phase + 0.31,
            tone=theme.ACCENT_CYAN,
            alpha=7,
        )
        painter.end()


class ConceptPanel(QWidget):
    concept_clicked = Signal(int, str)         # 单击: 跳代码出处
    concept_ask_ai = Signal(int, str)          # 双击: 让右边生成这条概念的复盘线索

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("概念掌握账本")
        self._phase = 0.0
        self._quiet_segment_mode = True
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(88)
        self._ambient_timer.timeout.connect(self._advance_ambient)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        self._title_label = _PixelLabel("CONCEPT REPLAY", scale=2, color=theme.FG)
        self._title_label.set_lit(True)
        self._title_label.setToolTip(
            "复盘代码时，提到的关键术语会出现在这里。\n"
            "待学：还缺稳定复盘\n"
            "学习中：已形成复盘线索\n"
            "已掌握：能独立说清并复现"
        )
        self._subtitle_label = QLabel("代码概念索引 · 同名证据已合并")
        self._subtitle_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        title_box.addWidget(self._title_label)
        title_box.addWidget(self._subtitle_label)
        header.addLayout(title_box, 1)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        self._count_label.setToolTip("不同概念数量 / 代码证据出现次数")
        self._count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._count_label.setMinimumWidth(126)
        header.addWidget(self._count_label)
        layout.addLayout(header)

        hint = QLabel("单击跳到代码证据，双击把线索接成复盘路线")
        hint.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self._metrics_host = QWidget(self)
        metrics = QHBoxLayout(self._metrics_host)
        metrics.setContentsMargins(0, 0, 0, 0)
        metrics.setSpacing(6)
        self._pending_metric = _ConceptMetric("待学", tone=theme.FG_DIM)
        self._learning_metric = _ConceptMetric("学习中", tone=theme.STATUS_LEARNING)
        self._mastered_metric = _ConceptMetric("已掌握", tone=theme.STATUS_MASTERED)
        for metric in (self._pending_metric, self._learning_metric, self._mastered_metric):
            metrics.addWidget(metric, 1)
        self._metrics_host.hide()

        self._mastery_rail = _ConceptMasteryRail()
        layout.addWidget(self._mastery_rail)

        self._empty_state = _ConceptEmptyState()
        layout.addWidget(self._empty_state, 1)

        self._list_shell = _ConceptLedgerShell()
        self._list = _ConceptListWidget()
        self._list.setAccessibleName("概念列表")
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setStyleSheet(
            "QListWidget { background: transparent; border: none; "
            "padding: 7px; outline: 0; }"
            f"QListWidget::item {{ color: {theme.FG}; padding: 8px 8px; }}"
            "QListWidget::item:hover { background: transparent; }"
            "QListWidget::item:selected { background: transparent; }"
            "QListView { show-decoration-selected: 0; }"
        )
        self._list.setItemDelegate(_ConceptListItemDelegate(self._list))
        self._list.itemClicked.connect(self._on_clicked)
        self._list.itemDoubleClicked.connect(self._on_double_clicked)
        self._list.keyboard_activated.connect(self._on_clicked)
        self._list_shell.addWidget(self._list)
        layout.addWidget(self._list_shell, 1)

        self._load_more = QPushButton("继续显示 200 个")
        self._load_more.setAccessibleName("继续显示概念")
        self._load_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self._load_more.setStyleSheet(
            "QPushButton { color: rgba(174,231,255,172); background: transparent; "
            "border: none; border-top: 1px solid rgba(174,231,255,22); "
            "padding: 8px 12px; font-size: 12px; }"
            "QPushButton:hover { color: rgba(232,247,255,230); "
            "border-top-color: rgba(174,231,255,52); }"
        )
        self._load_more.clicked.connect(self._append_next_batch)
        self._load_more.hide()
        layout.addWidget(self._load_more, 0, Qt.AlignmentFlag.AlignHCenter)

        self._items_by_id: dict[int, QListWidgetItem] = {}
        self._display_concepts: list[dict] = []
        self._displayed_count = 0
        self._status_counts = (0, 0, 0)
        self._evidence_total = 0

    def uses_source_ports(self) -> bool:
        return True

    def uses_shared_micro_scene_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_pixel_replay_title(self) -> bool:
        return (
            isinstance(self._title_label, _PixelLabel)
            and self._title_label.text() == "CONCEPT REPLAY"
            and self._title_label.uses_ide_lit_pixel_title()
        )

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        for child_name in ("_mastery_rail", "_empty_state", "_list_shell"):
            child = getattr(self, child_name, None)
            if child is not None and hasattr(child, "set_animation_phase"):
                child.set_animation_phase(self._phase)
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self.set_animation_phase(self._phase + 0.006)

    def _sync_ambient_timer(self) -> None:
        live = False
        if live and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not live and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.WORKSPACE_PANEL))

        if self._quiet_segment_mode:
            painter.setPen(QPen(QColor(255, 255, 255, 10), 0.58))
            painter.drawLine(QPointF(rect.left() + 8, rect.top()), QPointF(rect.right() - 8, rect.top()))
            painter.end()
            return

        inset = rect.adjusted(6, 8, -6, -8)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_micro_scene_accents(
            painter,
            inset,
            phase + 0.18,
            density=18,
            tone=theme.ACCENT_CYAN,
            signal_alpha=9,
            wire_volume=True,
            scan=True,
        )
        paint_twinkling_star_specks(
            painter,
            inset.adjusted(16.0, 16.0, -16.0, -16.0),
            phase + 0.04,
            density=24,
            tone=theme.ACCENT_CYAN,
            signal_alpha=8,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                inset.right() - inset.width() * 0.22,
                inset.top() + inset.height() * 0.24,
                42.0,
                34.0,
            ),
            phase + 0.17,
            tone=theme.ACCENT_CYAN,
            alpha=8,
        )
        horizon = inset.top() + inset.height() * 0.47
        vanishing = QPointF(inset.left() + inset.width() * (0.46 + math.sin(phase * math.pi * 2) * 0.015), horizon)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 7), 1))
        for index in range(6):
            y = horizon + index * inset.height() * 0.095
            painter.drawLine(QPointF(inset.left(), y), vanishing)
            painter.drawLine(vanishing, QPointF(inset.right(), y + index * 1.5))

        rail_top = inset.bottom() - 92
        path = QPainterPath()
        path.moveTo(inset.left() + 18, rail_top + 42)
        samples = 28
        for index in range(1, samples + 1):
            t = index / samples
            x = inset.left() + 18 + (inset.width() - 36) * t
            wave = math.sin((t * 1.4 + phase) * math.pi * 2)
            y = rail_top + 42 + wave * 9.0 * math.sin(math.pi * t)
            path.lineTo(QPointF(x, y))
        painter.setPen(QPen(_alpha(theme.DEBT_SECONDARY, 23), 1.0))
        painter.drawPath(path)

        for index, tone in enumerate((theme.FG_DIM, theme.STATUS_LEARNING, theme.STATUS_MASTERED)):
            t = ((phase * 0.38) + index * 0.31) % 1.0
            x = inset.left() + 18 + (inset.width() - 36) * t
            wave = math.sin((t * 1.4 + phase) * math.pi * 2)
            y = rail_top + 42 + wave * 9.0 * math.sin(math.pi * t)
            _paint_signal_pixel(painter, QPointF(x, y), 4.2 + index * 0.5, _alpha(tone, 56))

        painter.end()
        super().paintEvent(event)

    def set_concepts(self, concepts: list[dict]) -> None:
        self._list.clear()
        self._items_by_id.clear()
        self._evidence_total = len(concepts)
        display_concepts = _group_concepts_for_display(concepts)
        # 排序：状态 pending → learning → mastered，组内按 name
        order = {"pending": 0, "learning": 1, "mastered": 2}
        self._display_concepts = sorted(
            display_concepts,
            key=lambda c: (order.get(c.get("status", "pending"), 0), c.get("name", "")),
        )
        self._displayed_count = 0
        pending = sum(1 for c in self._display_concepts if c.get("status") == "pending")
        learning = sum(1 for c in self._display_concepts if c.get("status") == "learning")
        mastered = sum(1 for c in self._display_concepts if c.get("status") == "mastered")
        self._status_counts = (pending, learning, mastered)
        self._append_next_batch()
        self._apply_counts(pending, learning, mastered)
        self._mastery_rail.set_counts(pending, learning, mastered)
        self._list_shell.set_node_count(len(self._display_concepts))
        has_concepts = bool(self._display_concepts)
        self._count_label.setVisible(has_concepts)
        self._mastery_rail.setVisible(has_concepts)
        self._empty_state.setVisible(not self._display_concepts)
        self._list.setVisible(has_concepts)
        self._list_shell.setVisible(has_concepts)
        # 避免默认选中第一项
        self._list.clearSelection()
        self._list.setCurrentRow(-1)

    def _append_next_batch(self) -> None:
        start = self._displayed_count
        end = min(start + _CONCEPT_BATCH_SIZE, len(self._display_concepts))
        self._list.setUpdatesEnabled(False)
        for source_index in range(start, end):
            c = self._display_concepts[source_index]
            status = c.get("status", "pending")
            name = str(c["name"])
            kind = c.get("kind") or ""
            loc = _short_location(str(c.get("file_path", "")), c.get("line"))
            evidence_count = max(1, int(c.get("evidence_count") or 1))
            full_loc = f"{c.get('file_path', '?')}:{c.get('line', '?')}" if c.get("file_path") else ""
            evidence_label = f"{evidence_count} 处证据"
            descriptor = " · ".join(part for part in (name, kind, evidence_label) if part)
            tooltip = f"{evidence_label} · 代表位置 {full_loc or loc}\n状态: {_STATUS_LABEL.get(status)}"
            item = QListWidgetItem(descriptor or name)
            item.setSizeHint(QSize(0, 58))
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setData(_ROLE_NAME, name)
            item.setData(_ROLE_STATUS, status)
            item.setData(_ROLE_KIND, kind)
            item.setData(_ROLE_LOCATION, loc)
            item.setData(_ROLE_SOURCE_INDEX, source_index)
            item.setData(_ROLE_EVIDENCE_COUNT, evidence_count)
            item.setToolTip(tooltip)
            self._list.addItem(item)
            self._items_by_id[c["id"]] = item
        self._displayed_count = end
        self._list.setUpdatesEnabled(True)
        remaining = len(self._display_concepts) - self._displayed_count
        self._load_more.setVisible(remaining > 0)
        if remaining > 0:
            next_count = min(_CONCEPT_BATCH_SIZE, remaining)
            self._load_more.setText(f"继续显示 {next_count} 个")
            self._load_more.setAccessibleDescription(
                f"当前显示 {self._displayed_count} 个，共 {len(self._display_concepts)} 个概念"
            )
        self._apply_counts(*self._status_counts)

    def update_status_by_name(self, name: str, status: str) -> None:
        """name 命中时更新状态标记并刷新计数。"""
        changed = False
        for concept in self._display_concepts:
            if str(concept.get("name") or "") == name and concept.get("status") != status:
                concept["status"] = status
                changed = True
        for cid, item in self._items_by_id.items():
            current_name = str(item.data(_ROLE_NAME) or item.text())
            current_status = str(item.data(_ROLE_STATUS) or "pending")
            if current_name == name and current_status != status:
                item.setData(_ROLE_STATUS, status)
        if changed:
            self._recount_status_index()
            self._list.viewport().update()

    def _recount_status_index(self) -> None:
        pending = learning = mastered = 0
        for concept in self._display_concepts:
            status = str(concept.get("status") or "pending")
            if status == "learning":
                learning += 1
            elif status == "mastered":
                mastered += 1
            else:
                pending += 1
        self._status_counts = (pending, learning, mastered)
        self._apply_counts(pending, learning, mastered)
        self._mastery_rail.set_counts(pending, learning, mastered)

    def _apply_counts(self, pending: int, learning: int, mastered: int) -> None:
        total = pending + learning + mastered
        text = f"{total} 个概念 · {self._evidence_total} 处证据"
        if self._displayed_count < total:
            text += f" · 已显示 {self._displayed_count}"
        self._count_label.setText(text)
        self._pending_metric.set_value(str(pending))
        self._learning_metric.set_value(str(learning))
        self._mastered_metric.set_value(str(mastered))

    def _on_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = str(item.data(_ROLE_NAME) or item.text())
        self.concept_clicked.emit(int(cid), name)

    def _on_double_clicked(self, item: QListWidgetItem):
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid is None:
            return
        name = str(item.data(_ROLE_NAME) or item.text())
        self.concept_ask_ai.emit(int(cid), name)

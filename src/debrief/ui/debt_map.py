"""Knowledge debt map widgets.

The widget keeps the existing knowledge-debt semantics, but renders them as a
quiet debt-vector source field so shared review surfaces stay in the same
future-lab visual system as the Agent entry screen.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import QFrame

from . import theme
from .visual_helpers import paint_ambient_specks, paint_wire_prism


_SIGNAL_DIM = "#747C86"
_SIGNAL_LOW = "#919AA4"
_SIGNAL_MID = "#B9C1CA"
_SIGNAL_HOT = "#F2F5F8"

_CATEGORIES = [
    ("路径", "path", _SIGNAL_HOT),
    ("概念", "concept", _SIGNAL_MID),
    ("测试", "test", _SIGNAL_LOW),
    ("架构", "arch", _SIGNAL_DIM),
    ("依赖", "dep", _SIGNAL_LOW),
]

_ORDER_LABELS = {
    "path": "先修路径",
    "concept": "再补概念",
    "test": "补测试",
    "arch": "看架构",
    "dep": "理依赖",
}

_CATEGORY_LABELS = {key: label for label, key, _color in _CATEGORIES}


def _clamp_score(value: int | float | None) -> int:
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(5, n))


def _with_alpha(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def score_from_project_index(index: dict) -> dict[str, int]:
    cues = [str(x).lower() for x in (index.get("cues") or [])]
    tech = [str(x).lower() for x in (index.get("tech") or [])]
    joined = " ".join(cues + tech)
    return {
        "path": _clamp_score(1 + len(cues)),
        "concept": _clamp_score(1 + len(tech)),
        "test": 2 if "test" in joined else 4,
        "arch": 4 if any(x in joined for x in ("src", "app", "main", "debrief")) else 2,
        "dep": _clamp_score(1 + len([t for t in tech if t not in {"tests"}])),
    }


def score_from_lesson(spec, detail, exercise_count: int = 0) -> dict[str, int]:
    refs = list(getattr(detail, "user_code_refs", []) or getattr(spec, "user_code_refs", []) or [])
    concepts = list(getattr(spec, "concept_refs", []) or [])
    ref_text = " ".join(getattr(r, "file", "") for r in refs).lower()
    concept_text = " ".join(map(str, concepts)).lower()
    return {
        "path": _clamp_score(2 + len(refs)),
        "concept": _clamp_score(1 + len(concepts)),
        "test": 2 if "test" in ref_text or exercise_count else 4,
        "arch": 4 if any(x in ref_text for x in ("engine", "controller", "src")) else 2,
        "dep": 3 if any(x in concept_text for x in ("api", "json", "cache", "依赖")) else 2,
    }


def _repair_order_items(scores: dict[str, int], limit: int = 3) -> list[tuple[str, str, int]]:
    ranked = sorted(
        ((key, _clamp_score(scores.get(key))) for _label, key, _color in _CATEGORIES),
        key=lambda item: item[1],
        reverse=True,
    )
    return [(_ORDER_LABELS[key], key, score) for key, score in ranked if score > 0][:limit]


def repair_order(scores: dict[str, int], limit: int = 3) -> list[str]:
    return [label for label, _key, _score in _repair_order_items(scores, limit)]


def _tone_for_key(key: str, score: int = 0) -> QColor:
    base = _SIGNAL_HOT if score >= 4 else _SIGNAL_MID
    if score <= 1:
        base = _SIGNAL_DIM
    elif score == 2:
        base = _SIGNAL_LOW
    return QColor(base)


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool = False,
    engaged: bool = False,
    tone: str | QColor = _SIGNAL_HOT,
) -> None:
    tone_color = QColor(tone)
    if active or engaged:
        wash = QLinearGradient(port.topLeft(), port.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 12 if active else 7))
        wash.setColorAt(0.48, _with_alpha(tone_color, 8 if active else 4))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(5.0, max(2.4, port.width() * 0.24))
    frame_alpha = 114 if engaged else 84 if active else 44
    cross_alpha = 54 if engaged else 34 if active else 15
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_with_alpha(tone_color, frame_alpha), 0.72))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(_with_alpha(tone_color, cross_alpha), 0.52))
    painter.drawLine(
        QPointF(port.left() + corner, port.center().y()),
        QPointF(port.right() - corner, port.center().y()),
    )
    painter.drawLine(
        QPointF(port.center().x(), port.top() + corner),
        QPointF(port.center().x(), port.bottom() - corner),
    )


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))


def _paint_priority_rangefinder(
    painter: QPainter,
    rect: QRectF,
    *,
    phase: float,
    scores: dict[str, int],
    hero: bool,
) -> None:
    if rect.width() < 62 or rect.height() < 34:
        return
    phase_t = (float(phase or 0.0) / math.tau) % 1.0
    painter.setBrush(Qt.BrushStyle.NoBrush)

    edge = QLinearGradient(rect.topLeft(), rect.topRight())
    edge.setColorAt(0.0, QColor(255, 255, 255, 0))
    edge.setColorAt(0.32, _with_alpha(_SIGNAL_HOT, 26 if hero else 18))
    edge.setColorAt(0.76, _with_alpha(_SIGNAL_MID, 13 if hero else 9))
    edge.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(edge), 0.62))
    painter.drawLine(QPointF(rect.left() + 4, rect.top()), QPointF(rect.right() - 4, rect.top()))
    painter.drawLine(QPointF(rect.left() + 4, rect.bottom()), QPointF(rect.right() - 4, rect.bottom()))

    painter.setPen(QPen(QColor(255, 255, 255, 7 if hero else 5), 0.46))
    for index in range(1, 4):
        y = rect.top() + rect.height() * index / 4
        painter.drawLine(QPointF(rect.left() + 6, y), QPointF(rect.right() - 6, y))

    scan_x = rect.left() + rect.width() * phase_t
    vertical = QLinearGradient(QPointF(scan_x, rect.top()), QPointF(scan_x, rect.bottom()))
    vertical.setColorAt(0.0, QColor(255, 255, 255, 0))
    vertical.setColorAt(0.48, _with_alpha(_SIGNAL_HOT, 34 if hero else 22))
    vertical.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(vertical), 0.7))
    painter.drawLine(QPointF(scan_x, rect.top() + 3), QPointF(scan_x, rect.bottom() - 3))

    order = _repair_order_items(scores, limit=3)
    if not order:
        return
    row_gap = rect.height() / max(3, len(order))
    for row, (_label, key, score) in enumerate(order):
        y = rect.top() + row_gap * (row + 0.56)
        span = max(18.0, (rect.width() - 22) * (_clamp_score(score) / 5))
        tone = _tone_for_key(key, score)
        rail = QLinearGradient(QPointF(rect.left() + 11, y), QPointF(rect.left() + 11 + span, y))
        rail.setColorAt(0.0, _with_alpha(tone, 0))
        rail.setColorAt(0.42, _with_alpha(tone, 58 if hero else 42))
        rail.setColorAt(1.0, QColor(255, 255, 255, 12 if hero else 8))
        painter.setPen(QPen(QBrush(rail), 0.92 if hero else 0.72))
        painter.drawLine(QPointF(rect.left() + 11, y), QPointF(rect.left() + 11 + span, y))
        for step in range(5):
            x = rect.left() + 11 + (rect.width() - 22) * step / 4
            active = step < score
            alpha = 56 if active else 16
            if active and row == 0:
                alpha += int(((1 + math.sin(phase_t * math.tau + step * 0.65)) / 2) * 22)
            _paint_signal_pixel(
                painter,
                QPointF(x, y),
                2.8 if active else 2.0,
                _with_alpha(tone if active else _SIGNAL_DIM, alpha),
            )


class DebtMapWidget(QFrame):
    """Compact five-dimension map for knowledge debt."""

    def __init__(self, scores: dict[str, int], *, compact: bool = False,
                 hero: bool = False, parent=None):
        super().__init__(parent)
        self._scores = {k: _clamp_score(v) for k, v in scores.items()}
        self._compact = compact
        self._hero = hero
        self._phase = 0.0
        self._hover_key: str | None = None
        self._node_hitboxes: dict[str, QRectF] = {}
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(56 if hero else (72 if compact else 64))
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumHeight(50 if compact else (220 if hero else 156))
        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent;")
        self.setToolTip("知识负债修复图谱: 路径 / 概念 / 测试 / 架构 / 依赖")
        self.setAccessibleName("知识负债修复图谱")
        self._sync_accessibility()

    def sizeHint(self) -> QSize:
        return QSize(520 if self._hero else 360, 54 if self._compact else (226 if self._hero else 166))

    def uses_source_ports(self) -> bool:
        return True

    def uses_ambient_speck_field(self) -> bool:
        return True

    def uses_rotating_wire_prism(self) -> bool:
        return True

    def uses_priority_rangefinder(self) -> bool:
        return True

    def set_scores(self, scores: dict[str, int]) -> None:
        self._scores = {k: _clamp_score(v) for k, v in scores.items()}
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        order = " -> ".join(repair_order(self._scores, limit=3)) or "等待项目线索"
        self.setAccessibleDescription(f"修复优先级: {order}")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        h = self.height()
        if self._compact:
            self._paint_compact_graph(painter, w, h)
        else:
            self._paint_full_graph(painter, w, h)
        painter.end()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._reduced_motion = theme.reduce_motion_enabled()
        self._sync_timer()

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt override
        pos = event.position() if hasattr(event, "position") else event.pos()
        next_key = None
        for key, hitbox in self._node_hitboxes.items():
            if hitbox.contains(pos):
                next_key = key
                break
        if next_key != self._hover_key:
            self._hover_key = next_key
            self._sync_hover_feedback()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        if self._hover_key is not None:
            self._hover_key = None
            self._sync_hover_feedback()
            self.update()
        super().leaveEvent(event)

    def _sync_timer(self) -> None:
        should_animate = self.isVisible() and not self._reduced_motion
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if self._reduced_motion:
            self._sync_timer()
            return
        self._phase = (self._phase + (0.032 if self._hero else 0.025)) % (math.tau * 256)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set the animation phase for deterministic visual audits."""
        self._phase = float(phase or 0.0)
        self.update()

    def _sync_hover_feedback(self) -> None:
        if self._hover_key:
            label = _CATEGORY_LABELS.get(self._hover_key, self._hover_key)
            score = self._scores.get(self._hover_key, 0)
            order = _ORDER_LABELS.get(self._hover_key, "复盘节点")
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(f"{label}端口 · {score}/5 · {order}")
        else:
            self.unsetCursor()
            self.setToolTip("知识负债修复图谱: 路径 / 概念 / 测试 / 架构 / 依赖")

    def _vector_position(
        self,
        center: QPointF,
        outer_r: float,
        index: int,
        score: int,
        *,
        compact: bool = False,
    ) -> tuple[QPointF, float, float]:
        slots = (
            (-0.58, -0.34),
            (0.44, -0.40),
            (0.62, 0.18),
            (-0.42, 0.34),
            (0.06, 0.55),
        )
        px, py = slots[index % len(slots)]
        if compact:
            px = -0.42 + index * 0.22
            py = 0.02 * (-1 if index % 2 else 1)
        drift = 0.0 if self._reduced_motion else math.sin(self._phase * 0.32 + index * 0.73) * (1.2 + score * 0.22)
        point = QPointF(
            center.x() + outer_r * px + drift,
            center.y() + outer_r * py + math.cos(self._phase * 0.24 + index * 0.51) * (0.8 if compact else 1.8),
        )
        angle = math.atan2(point.y() - center.y(), point.x() - center.x())
        depth = 0.34 + index * 0.10
        return point, angle, depth

    def _paint_compact_graph(self, painter: QPainter, w: int, h: int) -> None:
        self._node_hitboxes = {}
        center = QPointF(34, h / 2)
        core = QRectF(center.x() - 15, center.y() - 12, 30, 24)
        _paint_source_port(painter, core, active=True, engaged=True, tone=_SIGNAL_HOT)
        painter.setPen(QPen(QColor(theme.FG_DIM), 1.2))
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(center.x() - 14, center.y() - 8, 28, 16), Qt.AlignmentFlag.AlignCenter, "复盘")

        start_x = 76
        max_w = max(34, (w - start_x - 4) / len(_CATEGORIES))
        font.setBold(False)
        painter.setFont(font)
        top_path = QPainterPath()
        bottom_path = QPainterPath()
        for i, (label, key, color) in enumerate(_CATEGORIES):
            score = self._scores.get(key, 0)
            node_x = start_x + i * max_w + max_w / 2
            wave = math.sin(i * 0.92 + self._phase * 0.16)
            node_y = h / 2 + wave * 5.5
            pair_y = h / 2 - wave * 5.5
            if i == 0:
                top_path.moveTo(node_x, node_y)
                bottom_path.moveTo(node_x, pair_y)
            else:
                top_path.lineTo(node_x, node_y)
                bottom_path.lineTo(node_x, pair_y)
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.drawLine(center, QPointF(start_x + 6, h / 2))
        painter.setPen(QPen(_with_alpha(_SIGNAL_HOT, 62), 1.2))
        painter.drawPath(top_path)
        painter.setPen(QPen(_with_alpha(_SIGNAL_MID, 44), 1.2))
        painter.drawPath(bottom_path)

        for i, (label, key, color) in enumerate(_CATEGORIES):
            score = self._scores.get(key, 0)
            node_x = start_x + i * max_w + max_w / 2
            wave = math.sin(i * 0.92 + self._phase * 0.16)
            node_y = h / 2 + wave * 5.5
            pair_y = h / 2 - wave * 5.5
            hover = key == self._hover_key
            size = 8.0 + score * 0.9 + (2.4 if hover else 0.0)
            qcolor = _tone_for_key(key, score)
            qcolor.setAlpha(76 + score * 14)
            painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
            painter.drawLine(QPointF(node_x, node_y), QPointF(node_x, pair_y))
            point = QPointF(node_x, node_y)
            _paint_source_port(
                painter,
                QRectF(point.x() - size / 2, point.y() - size / 2, size, size),
                active=score >= 3,
                engaged=hover,
                tone=qcolor,
            )
            if hover:
                painter.setPen(QPen(QColor(255, 255, 255, 80), 0.8))
                painter.drawRect(QRectF(point.x() - size / 2 - 4, point.y() - size / 2 - 3, size + 8, size + 6))
            self._node_hitboxes[key] = QRectF(
                point.x() - size / 2 - 8,
                point.y() - size / 2 - 8,
                size + 16,
                size + 26,
            )
            painter.setPen(QPen(QColor(theme.FG if hover else theme.FG_DIM)))
            painter.drawText(QRectF(node_x - max_w / 2, node_y + 10, max_w, 12), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_full_graph(self, painter: QPainter, w: int, h: int) -> None:
        self._node_hitboxes = {}
        center = QPointF(w * (0.37 if self._hero else 0.34), h * (0.54 if self._hero else 0.48))
        outer_r = min(h * (0.38 if self._hero else 0.31), w * (0.24 if self._hero else 0.16))
        center_r = 34 if self._hero else 24

        node_points: list[tuple[str, str, QColor, QPointF, int, float, float]] = []
        for i, (label, key, color) in enumerate(_CATEGORIES):
            score = self._scores.get(key, 0)
            qcolor = QColor(color)
            p, angle, depth = self._vector_position(center, outer_r, i, score)
            node_points.append((label, key, qcolor, p, score, depth, angle))

        self._paint_depth_field(painter, center, outer_r, w, h)
        self._paint_repair_lattice(painter, center, node_points, outer_r)
        self._paint_dna_helix(painter, center, outer_r)
        self._paint_repair_pulses(painter, center, outer_r)

        for idx in range(len(node_points)):
            p1 = node_points[idx][3]
            p2 = node_points[(idx + 1) % len(node_points)][3]
            painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
            painter.drawLine(p1, p2)

        for idx, (label, key, _qcolor, point, score, depth, angle) in enumerate(node_points):
            pulse = (1 + math.sin(self._phase + score * 0.45)) / 2
            hover = key == self._hover_key
            lift = 3.2 if hover else 0.0
            point = QPointF(
                point.x() + math.cos(angle) * lift,
                point.y() + math.sin(angle) * lift * 0.52 - lift * 0.28,
            )
            connector = _tone_for_key(key, score)
            connector.setAlpha(34 + score * 8 if hover else 18 + score * 5)
            painter.setPen(QPen(connector, 1.25 if hover else 0.9))
            painter.drawLine(center, point)
            size = (20 if self._hero else 17) + score * (1.8 if self._hero else 1.35) + (4.0 if hover else 0.0)
            node_tone = _tone_for_key(key, score)
            node_tone.setAlpha(66 + score * 13 + int(depth * 22) if hover else 46 + score * 11 + int(depth * 18))
            port = QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
            _paint_source_port(
                painter,
                port,
                active=score >= 3,
                engaged=hover,
                tone=node_tone,
            )
            if hover:
                painter.setPen(QPen(QColor(255, 255, 255, 86), 0.9))
                painter.drawRect(port.adjusted(-8, -4, 8, 4))
                painter.drawRect(port.adjusted(4, -8, -4, 8))
            qcolor = _tone_for_key(key, score)
            qcolor.setAlpha(96 + score * 10)
            _paint_signal_pixel(painter, point, 3.0 + score * 0.3 + pulse * 0.5, qcolor)
            _paint_signal_pixel(
                painter,
                QPointF(point.x() - size * 0.24, point.y() - size * 0.28),
                1.8 if self._hero else 1.4,
                QColor(255, 255, 255, 38 + int(depth * 24)),
            )
            self._node_hitboxes[key] = QRectF(
                point.x() - size / 2 - 12,
                point.y() - size / 2 - 12,
                size + 24,
                size + 38,
            )
            label_y = point.y() + size / 2 + 5
            if point.y() < center.y() - outer_r * 0.24:
                label_y = point.y() - size / 2 - 19
            label_y = max(2, min(label_y, h - 27))
            painter.setPen(QPen(QColor(theme.FG if hover else theme.FG_DIM)))
            font = QFont()
            font.setPointSize(8)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(point.x() - 30, label_y, 60, 13), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            font.setBold(False)
            painter.setFont(font)
            painter.drawText(QRectF(point.x() - 24, label_y + 13, 48, 12), Qt.AlignmentFlag.AlignCenter, f"{score}/5")

        core_rect = QRectF(center.x() - center_r, center.y() - center_r * 0.78, center_r * 2, center_r * 1.56)
        field = core_rect.adjusted(-center_r * 0.82, -center_r * 0.42, center_r * 0.82, center_r * 0.42)
        core_wash = QLinearGradient(field.topLeft(), field.bottomRight())
        core_wash.setColorAt(0.0, _with_alpha(_SIGNAL_HOT, 8))
        core_wash.setColorAt(0.48, QColor(255, 255, 255, 2))
        core_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(core_wash))
        painter.drawRect(field)
        core = QColor(theme.BG_SURFACE)
        core.setAlpha(202)
        painter.setBrush(core)
        painter.drawRect(core_rect.adjusted(3, 3, -3, -3))
        _paint_source_port(painter, core_rect, active=True, engaged=True, tone=_SIGNAL_HOT)
        painter.setPen(QPen(QColor(theme.FG)))
        font = QFont()
        font.setPointSize(10 if self._hero else 9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(center.x() - 38, center.y() - 18, 76, 20), Qt.AlignmentFlag.AlignCenter, "修复向量")
        font.setPointSize(8 if self._hero else 8)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        painter.drawText(QRectF(center.x() - 32, center.y() + 1, 64, 16), Qt.AlignmentFlag.AlignCenter, "debrief")

        order = _repair_order_items(self._scores, limit=3)
        text_x = w * (0.67 if self._hero else 0.62)
        range_rect = QRectF(text_x - 8, 38 if self._hero else 34, w - text_x - 8, 91 if self._hero else 74)
        _paint_priority_rangefinder(
            painter,
            range_rect,
            phase=self._phase,
            scores=self._scores,
            hero=self._hero,
        )
        painter.setPen(QPen(QColor(theme.FG)))
        font.setPointSize(10 if self._hero else 9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(text_x, 16, w - text_x - 8, 18), Qt.AlignmentFlag.AlignLeft, "学习路径")
        font.setBold(False)
        painter.setFont(font)
        for i, (label, key, score) in enumerate(order):
            y = (46 if self._hero else 42) + i * (30 if self._hero else 24)
            painter.setPen(Qt.PenStyle.NoPen)
            node_color = _tone_for_key(key, score)
            node_color.setAlpha(92 if score < 4 else 126)
            _paint_signal_pixel(painter, QPointF(text_x + 6, y + 8), 5.0, node_color)
            if i < len(order) - 1:
                painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
                painter.drawLine(QPointF(text_x + 6, y + 13), QPointF(text_x + 6, y + 26))
            painter.setPen(QPen(QColor(theme.FG_DIM)))
            painter.drawText(
                QRectF(text_x + 18, y + (1 if self._hero else 0), w - text_x - 32, 16),
                Qt.AlignmentFlag.AlignLeft,
                label,
            )

    def _paint_depth_field(self, painter: QPainter, center: QPointF, outer_r: float, w: int, h: int) -> None:
        painter.save()
        phase = self._phase / math.tau
        paint_ambient_specks(
            painter,
            QRectF(0, 0, w, h).adjusted(12, 10, -12, -10),
            phase + 0.04,
            density=42 if self._hero else 26,
            tone=_SIGNAL_MID,
            signal_alpha=16 if self._hero else 11,
        )
        plane = QRectF(
            max(6, center.x() - outer_r * 1.34),
            max(8, center.y() - outer_r * 0.98),
            min(w - 12, outer_r * 2.68),
            min(h - 16, outer_r * 1.96),
        )
        source_field = QLinearGradient(plane.topLeft(), plane.bottomRight())
        source_field.setColorAt(0.0, QColor(255, 255, 255, 3))
        source_field.setColorAt(0.42, _with_alpha(_SIGNAL_MID, 7 if self._hero else 5))
        source_field.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(source_field), 0.9))
        painter.drawRect(plane)
        painter.setPen(QPen(QColor(255, 255, 255, 5 if self._hero else 3), 0.55))
        for offset in (0.24, 0.50, 0.76):
            x = plane.left() + plane.width() * offset
            painter.drawLine(QPointF(x, plane.top() + 8), QPointF(x + plane.width() * 0.08, plane.bottom() - 8))

        if plane.width() > 140:
            paint_wire_prism(
                painter,
                QRectF(plane.right() - 46, plane.top() + 13, 34, 28),
                phase + 0.12,
                tone=_SIGNAL_HOT,
                alpha=24 if self._hero else 16,
            )

        for layer in range(3):
            stretch = 0.47 + layer * 0.22
            lift = -outer_r * (0.11 - layer * 0.035)
            alpha = 18 - layer * 4
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.75))
            painter.drawRect(
                QRectF(
                    center.x() - outer_r * (0.72 + layer * 0.18),
                    center.y() + lift - outer_r * stretch,
                    outer_r * (1.44 + layer * 0.36),
                    outer_r * stretch * 2,
                )
            )

        scan = QPainterPath()
        scan.moveTo(center.x() - outer_r * 0.86, center.y() + outer_r * 0.38)
        scan.cubicTo(
            center.x() - outer_r * 0.30,
            center.y() + outer_r * 0.52,
            center.x() + outer_r * 0.34,
            center.y() + outer_r * 0.22,
            center.x() + outer_r * 0.92,
            center.y() + outer_r * 0.36,
        )
        shimmer = (1 + math.sin(self._phase * 0.84)) / 2
        painter.setPen(QPen(_with_alpha(_SIGNAL_HOT, 14 + int(shimmer * 18)), 1.1))
        painter.drawPath(scan)
        painter.restore()

    def _paint_repair_lattice(
        self,
        painter: QPainter,
        center: QPointF,
        node_points: list[tuple[str, str, QColor, QPointF, int, float, float]],
        outer_r: float,
    ) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        field_r = outer_r
        for layer, scale in enumerate((0.56, 0.78, 1.0)):
            alpha = 8 + layer * 4
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawRect(
                QRectF(
                    center.x() - field_r * scale,
                    center.y() - field_r * (0.48 + layer * 0.15),
                    field_r * scale * 2,
                    field_r * (0.96 + layer * 0.30),
                )
            )

        repair_keys = [key for _label, key, _score in _repair_order_items(self._scores, limit=4)]
        ordered_points = [
            (label, key, point, score)
            for label, key, _color, point, score, _depth, _angle in node_points
            if key in repair_keys
        ]
        ordered_points.sort(key=lambda item: repair_keys.index(item[1]))

        path_points = [center] + [point for _label, _key, point, _score in ordered_points]
        if len(path_points) > 1:
            path = QPainterPath(path_points[0])
            for idx, point in enumerate(path_points[1:], start=1):
                previous = path_points[idx - 1]
                curve_bias = -0.28 if point.y() < center.y() else 0.26
                c1 = QPointF(
                    previous.x() + (point.x() - previous.x()) * 0.36,
                    previous.y() + (center.y() - previous.y()) * 0.24 + field_r * curve_bias,
                )
                c2 = QPointF(
                    previous.x() + (point.x() - previous.x()) * 0.72,
                    point.y() + (center.y() - point.y()) * 0.18 - field_r * curve_bias * 0.52,
                )
                path.cubicTo(c1, c2, point)
            painter.setPen(QPen(QColor(0, 0, 0, 44), 3.0))
            painter.drawPath(path)
            path_grad = QLinearGradient(
                QPointF(min(p.x() for p in path_points), center.y()),
                QPointF(max(p.x() for p in path_points), center.y()),
            )
            path_grad.setColorAt(0.0, _with_alpha(_SIGNAL_DIM, 36))
            path_grad.setColorAt(0.45, _with_alpha(_SIGNAL_HOT, 108))
            path_grad.setColorAt(1.0, _with_alpha(_SIGNAL_MID, 54))
            painter.setPen(QPen(QBrush(path_grad), 1.45))
            painter.drawPath(path)

            pulse_t = (self._phase / math.tau) % 1.0
            pulse_index = min(len(path_points) - 2, int(pulse_t * (len(path_points) - 1)))
            start = path_points[pulse_index]
            end = path_points[pulse_index + 1]
            local = (pulse_t * (len(path_points) - 1)) - pulse_index
            pulse = QPointF(start.x() + (end.x() - start.x()) * local, start.y() + (end.y() - start.y()) * local)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_with_alpha(_SIGNAL_HOT, 22))
            painter.drawRect(QRectF(pulse.x() - 8.0, pulse.y() - 0.8, 16.0, 1.6))
            _paint_signal_pixel(painter, pulse, 4.8 if self._hero else 4.0, QColor(255, 255, 255, 96))

        for idx, (_label, key, _qcolor, point, score, _depth, _angle) in enumerate(node_points):
            qcolor = _tone_for_key(key, score)
            phase = (1 + math.sin(self._phase * 0.72 + idx * 0.74)) / 2
            qcolor.setAlpha(24 + score * 6 + int(phase * 10))
            painter.setPen(QPen(QColor(0, 0, 0, 34), 1.8))
            painter.drawLine(QPointF(center.x() + 1.2, center.y() + 1.6), QPointF(point.x() + 1.2, point.y() + 1.6))
            painter.setPen(QPen(qcolor, 0.95))
            painter.drawLine(center, point)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawRect(
            QRectF(center.x() - field_r, center.y() - field_r * 0.66, field_r * 2, field_r * 1.32),
        )

    def _paint_dna_helix(self, painter: QPainter, center: QPointF, outer_r: float) -> None:
        height = outer_r * 1.36
        amplitude = outer_r * (0.23 if self._hero else 0.20)
        samples = 56
        turns = 1.55
        y0 = center.y() - height / 2
        left_path = QPainterPath()
        right_path = QPainterPath()
        left_points: list[QPointF] = []
        right_points: list[QPointF] = []

        for index in range(samples + 1):
            t = index / samples
            y = y0 + height * t
            wave = math.sin(t * math.pi * 2 * turns + self._phase)
            taper = math.sin(math.pi * t)
            offset = wave * amplitude * (0.56 + taper * 0.44)
            left = QPointF(center.x() + offset, y)
            right = QPointF(center.x() - offset, y)
            left_points.append(left)
            right_points.append(right)
            if index == 0:
                left_path.moveTo(left)
                right_path.moveTo(right)
            else:
                left_path.lineTo(left)
                right_path.lineTo(right)

        shadow = QColor(0, 0, 0, 24)
        painter.setPen(QPen(shadow, 3.0 if self._hero else 2.4))
        painter.drawPath(left_path)
        painter.drawPath(right_path)

        primary = QColor(_SIGNAL_HOT)
        primary.setAlpha(26)
        secondary = QColor(_SIGNAL_MID)
        secondary.setAlpha(20)
        painter.setPen(QPen(primary, 1.6 if self._hero else 1.3))
        painter.drawPath(left_path)
        painter.setPen(QPen(secondary, 1.6 if self._hero else 1.3))
        painter.drawPath(right_path)

        for index in range(4, samples, 6):
            point_a = left_points[index]
            point_b = right_points[index]
            energy = (1 + math.cos(self._phase + index * 0.21)) / 2
            rung = QColor(_SIGNAL_HOT if index % 18 == 0 else _SIGNAL_MID)
            rung.setAlpha(8 + int(energy * 18))
            painter.setPen(QPen(rung, 1))
            painter.drawLine(point_a, point_b)
            painter.setPen(Qt.PenStyle.NoPen)
            _paint_signal_pixel(painter, point_a, 2.4, rung)
            _paint_signal_pixel(painter, point_b, 2.4, rung)

    def _paint_repair_pulses(self, painter: QPainter, center: QPointF, outer_r: float) -> None:
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        count = 9 if self._hero else 7
        for i in range(count):
            angle = self._phase * (0.62 + i * 0.015) + i * (math.pi * 2 / count)
            depth = (1 + math.sin(angle + math.pi / 3)) / 2
            radius_x = outer_r * (0.82 + 0.04 * math.sin(i))
            radius_y = outer_r * (0.43 if self._hero else 0.38)
            point = QPointF(
                center.x() + math.cos(angle) * radius_x,
                center.y() + math.sin(angle) * radius_y + math.sin(angle * 2.0) * outer_r * 0.035,
            )
            size = (1.5 if self._hero else 1.2) + depth * (2.2 if self._hero else 1.7)
            tail = QPointF(
                point.x() - math.sin(angle) * size * 2.9,
                point.y() + math.cos(angle) * size * 2.9,
            )
            trace = _with_alpha(_SIGNAL_MID if i % 3 else _SIGNAL_HOT, 10 + int(depth * 22))
            core = _with_alpha(theme.FG, 28 + int(depth * 38))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(trace, 0.9 + depth * 1.0))
            painter.drawLine(tail, point)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(trace)
            painter.drawRect(QRectF(point.x() - size * 1.45 / 2, point.y() - size * 1.45 / 2, size * 1.45, size * 1.45))
            _paint_signal_pixel(painter, point, size, core)
        painter.restore()

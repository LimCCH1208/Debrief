"""Knowledge debt map widgets.

The map is intentionally lightweight: it gives the UI a consistent visual model
for where knowledge debt lives before the deeper debt engine is wired into every
screen.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame

from . import theme


_CATEGORIES = [
    ("路径", "path", theme.DEBT_RISK),
    ("概念", "concept", theme.DEBT_PRIMARY),
    ("测试", "test", theme.DEBT_SECONDARY),
    ("架构", "arch", theme.DEBT_MUTED),
    ("依赖", "dep", theme.DEBT_SECONDARY),
]

_ORDER_LABELS = {
    "path": "先修路径",
    "concept": "再补概念",
    "test": "补测试",
    "arch": "看架构",
    "dep": "理依赖",
}


def _clamp_score(value: int | float | None) -> int:
    try:
        n = int(value or 0)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(5, n))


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
    base = theme.DEBT_RISK if score >= 4 and key in {"path", "dep"} else theme.DEBT_PRIMARY
    if score <= 1:
        base = theme.DEBT_MUTED
    elif score == 2:
        base = theme.DEBT_SECONDARY
    return QColor(base)


class DebtMapWidget(QFrame):
    """Compact five-dimension map for knowledge debt."""

    def __init__(self, scores: dict[str, int], *, compact: bool = False,
                 hero: bool = False, parent=None):
        super().__init__(parent)
        self._scores = {k: _clamp_score(v) for k, v in scores.items()}
        self._compact = compact
        self._hero = hero
        self._phase = 0.0
        self._reduced_motion = theme.reduce_motion_enabled()
        self._timer = QTimer(self)
        self._timer.setInterval(34 if hero else 48)
        self._timer.timeout.connect(self._advance_phase)
        self.setMinimumHeight(50 if compact else (220 if hero else 156))
        self.setStyleSheet("background: transparent;")
        self.setToolTip("知识负债修复星图: 路径 / 概念 / 测试 / 架构 / 依赖")
        self.setAccessibleName("知识负债修复星图")

    def sizeHint(self) -> QSize:
        return QSize(520 if self._hero else 360, 54 if self._compact else (226 if self._hero else 166))

    def set_scores(self, scores: dict[str, int]) -> None:
        self._scores = {k: _clamp_score(v) for k, v in scores.items()}
        self.update()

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
        if self._reduced_motion and self._timer.isActive():
            self._timer.stop()
            return
        if not self._compact and not self._reduced_motion and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance_phase(self) -> None:
        if self._reduced_motion:
            return
        self._phase = (self._phase + 0.055) % (math.pi * 2)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set the animation phase for deterministic visual audits."""
        self._phase = phase % (math.pi * 2)
        self.update()

    def _paint_compact_graph(self, painter: QPainter, w: int, h: int) -> None:
        center = QPointF(34, h / 2)
        center_r = 12
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 14))
        painter.drawEllipse(center, center_r, center_r)
        painter.setPen(QPen(QColor(255, 255, 255, 38), 1))
        painter.drawEllipse(center, center_r, center_r)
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
            wave = math.sin(i * 0.92 + self._phase * 0.25)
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
        painter.setPen(QPen(QColor(theme.DEBT_PRIMARY), 1.2))
        painter.drawPath(top_path)
        painter.setPen(QPen(QColor(theme.DEBT_SECONDARY), 1.2))
        painter.drawPath(bottom_path)

        for i, (label, key, color) in enumerate(_CATEGORIES):
            score = self._scores.get(key, 0)
            node_x = start_x + i * max_w + max_w / 2
            wave = math.sin(i * 0.92 + self._phase * 0.25)
            node_y = h / 2 + wave * 5.5
            pair_y = h / 2 - wave * 5.5
            radius = 3.5 + score * 0.85
            qcolor = _tone_for_key(key, score)
            qcolor.setAlpha(76 + score * 14)
            painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
            painter.drawLine(QPointF(node_x, node_y), QPointF(node_x, pair_y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 18))
            painter.drawEllipse(QPointF(node_x, node_y), radius, radius)
            painter.setPen(QPen(qcolor, 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(node_x, node_y), radius, radius)
            painter.setPen(QPen(QColor(theme.FG_DIM)))
            painter.drawText(QRectF(node_x - max_w / 2, node_y + 10, max_w, 12), Qt.AlignmentFlag.AlignCenter, label)

    def _paint_full_graph(self, painter: QPainter, w: int, h: int) -> None:
        center = QPointF(w * (0.37 if self._hero else 0.34), h * (0.52 if self._hero else 0.48))
        outer_r = min(h * (0.43 if self._hero else 0.31), w * (0.24 if self._hero else 0.16))
        center_r = 34 if self._hero else 24

        node_points: list[tuple[str, str, QColor, QPointF, int]] = []
        for i, (label, key, color) in enumerate(_CATEGORIES):
            angle = -math.pi / 2 + i * (2 * math.pi / len(_CATEGORIES))
            score = self._scores.get(key, 0)
            qcolor = QColor(color)
            p = QPointF(center.x() + math.cos(angle) * outer_r, center.y() + math.sin(angle) * outer_r)
            node_points.append((label, key, qcolor, p, score))

        self._paint_star_lattice(painter, center, node_points)
        self._paint_dna_helix(painter, center, outer_r)

        for idx in range(len(node_points)):
            p1 = node_points[idx][3]
            p2 = node_points[(idx + 1) % len(node_points)][3]
            painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
            painter.drawLine(p1, p2)

        for label, key, _qcolor, point, score in node_points:
            pulse = (1 + math.sin(self._phase + score * 0.45)) / 2
            painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
            painter.drawLine(center, point)
            radius = (12 if self._hero else 10) + score * (1.2 if self._hero else 0.95)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 14 + int(pulse * 8)))
            painter.drawEllipse(point, radius, radius)
            qcolor = _tone_for_key(key, score)
            qcolor.setAlpha(76 + score * 14)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(qcolor, 1.4 + pulse * 0.6))
            painter.drawEllipse(point, radius, radius)
            painter.setPen(Qt.PenStyle.NoPen)
            qcolor = _tone_for_key(key, score)
            qcolor.setAlpha(96 + score * 10)
            painter.setBrush(qcolor)
            painter.drawEllipse(point, 2.2 + score * 0.35, 2.2 + score * 0.35)
            label_y = point.y() + radius + 5
            if point.y() < center.y() - outer_r * 0.24:
                label_y = point.y() - radius - 19
            label_y = max(2, min(label_y, h - 27))
            painter.setPen(QPen(QColor(theme.FG_DIM)))
            font = QFont()
            font.setPointSize(8)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(point.x() - 30, label_y, 60, 13), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(QPen(QColor(theme.FG_FAINT)))
            font.setBold(False)
            painter.setFont(font)
            painter.drawText(QRectF(point.x() - 24, label_y + 13, 48, 12), Qt.AlignmentFlag.AlignCenter, f"{score}/5")

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 18))
        painter.drawEllipse(center, center_r + 8, center_r + 8)
        painter.setBrush(QColor(theme.BG_ELEVATED))
        painter.drawEllipse(center, center_r, center_r)
        painter.setPen(QPen(QColor(255, 255, 255, 42), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, center_r, center_r)
        painter.setPen(QPen(QColor(theme.FG)))
        font = QFont()
        font.setPointSize(10 if self._hero else 9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(center.x() - 36, center.y() - 18, 72, 20), Qt.AlignmentFlag.AlignCenter, "概念修复")
        font.setPointSize(8 if self._hero else 8)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        painter.drawText(QRectF(center.x() - 32, center.y() + 1, 64, 16), Qt.AlignmentFlag.AlignCenter, "debrief")

        order = _repair_order_items(self._scores, limit=3)
        text_x = w * (0.67 if self._hero else 0.62)
        painter.setPen(QPen(QColor(theme.FG)))
        font.setPointSize(10 if self._hero else 9)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(text_x, 16, w - text_x - 8, 18), Qt.AlignmentFlag.AlignLeft, "修复路径")
        font.setBold(False)
        painter.setFont(font)
        for i, (label, key, score) in enumerate(order):
            y = (46 if self._hero else 42) + i * (30 if self._hero else 24)
            painter.setPen(Qt.PenStyle.NoPen)
            node_color = _tone_for_key(key, score)
            node_color.setAlpha(92 if score < 4 else 126)
            painter.setBrush(node_color)
            painter.drawEllipse(QPointF(text_x + 6, y + 8), 3, 3)
            if i < len(order) - 1:
                painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
                painter.drawLine(QPointF(text_x + 6, y + 13), QPointF(text_x + 6, y + 26))
            painter.setPen(QPen(QColor(theme.FG_DIM)))
            painter.drawText(
                QRectF(text_x + 18, y + (1 if self._hero else 0), w - text_x - 32, 16),
                Qt.AlignmentFlag.AlignLeft,
                label,
            )

    def _paint_star_lattice(
        self,
        painter: QPainter,
        center: QPointF,
        node_points: list[tuple[str, str, QColor, QPointF, int]],
    ) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for idx, (_label, _key, qcolor, point, score) in enumerate(node_points):
            qcolor = _tone_for_key(_key, score)
            qcolor.setAlpha(12 + score * 5)
            painter.setPen(QPen(qcolor, 1))
            painter.drawLine(center, point)

            star_target = node_points[(idx + 2) % len(node_points)][3]
            phase = (1 + math.sin(self._phase + idx * 0.72)) / 2
            painter.setPen(QPen(QColor(255, 255, 255, 14 + int(phase * 14)), 1))
            painter.drawLine(point, star_target)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        painter.drawEllipse(center, abs(node_points[0][3].y() - center.y()), abs(node_points[0][3].y() - center.y()))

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

        primary = QColor(theme.DEBT_PRIMARY)
        primary.setAlpha(78)
        secondary = QColor(theme.DEBT_SECONDARY)
        secondary.setAlpha(58)
        painter.setPen(QPen(primary, 1.6 if self._hero else 1.3))
        painter.drawPath(left_path)
        painter.setPen(QPen(secondary, 1.6 if self._hero else 1.3))
        painter.drawPath(right_path)

        for index in range(4, samples, 6):
            point_a = left_points[index]
            point_b = right_points[index]
            energy = (1 + math.cos(self._phase + index * 0.21)) / 2
            rung = QColor(theme.DEBT_RISK if index % 18 == 0 else theme.DEBT_PRIMARY)
            rung.setAlpha(24 + int(energy * 34))
            painter.setPen(QPen(rung, 1))
            painter.drawLine(point_a, point_b)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rung)
            painter.drawEllipse(point_a, 1.8, 1.8)
            painter.drawEllipse(point_b, 1.8, 1.8)

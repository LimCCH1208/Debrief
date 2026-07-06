"""通用「AI 思考中」指示器 — 生成链路 + 计时 + 阶段性提示.

用于慢调用场景 (DeepSeek v4-pro 推理一次要几十秒到几分钟):
- 课程骨架生成 (~3-5 min)
- 单节课详情生成 (~1-2 min)
- 例题判分 (~30-60s)

体验设计:
- 顶部修复图谱 + 生成链路, 让用户知道 AI 正在推进哪一步
- elapsed 秒数, 让用户对耗时有数
- 每个阶段都有短提示, 防止长等待变成黑箱
- 超过 typical 时间, 切到"可能要久一点"语气
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"
_PANEL_SURFACE = "#111318"
_PANEL_EDGE = "rgba(255,255,255,26)"

_SIGNAL_AXES = (
    ("path", "路径", "PATH"),
    ("concept", "概念", "CONCEPT"),
    ("test", "测试", "TEST"),
    ("arch", "架构", "ARCH"),
    ("dep", "依赖", "DEP"),
)


# 每个场景的文案 + 预期耗时
PRESETS = {
    "skeleton": {
        "emoji": "",
        "title": "AI 老师正在为你设计课程大纲",
        "subtitle": "扫你的项目, 按教学需要排课 — 每一步够细, 让你能真的看懂. 走 v4-flash, 大约 30-90 秒.",
        "scores": {"path": 5, "concept": 4, "test": 2, "arch": 4, "dep": 3},
        "stages": ["读项目", "排概念", "成课表", "校验"],
        "tips": [
            (0,  "正在读你项目的文件树和入口代码..."),
            (15, "在算每节课的概念依赖, 排出可学路径..."),
            (40, "在拼依赖图, 按你项目用到的概念展开..."),
            (80, "复杂项目偶尔会到 1-2 分钟; 如果 flash 解不出, 会自动 fallback 到 v4-pro 兜底"),
            (150, "已经 2.5 分钟, 在尝试 v4-pro fallback..."),
        ],
    },
    "lesson_detail": {
        "emoji": "",
        "title": "AI 正在准备这一节课的内容",
        "subtitle": "v4-pro 在深推理 — 写讲解 + 出例题 + 检查概念没越级. 大约 1-2 分钟.",
        "scores": {"path": 3, "concept": 5, "test": 4, "arch": 3, "dep": 2},
        "stages": ["读证据", "写讲解", "出练习", "校验"],
        "tips": [
            (0,   "正在读本课的概念和你项目里的相关代码..."),
            (20,  "在写讲解 + 类比 + 3 个递进例子..."),
            (60,  "在出例题 — 要保证答案能从讲解推出来, 不能让你瞎猜"),
            (120, "这节课内容厚, 再耐心一下"),
            (180, "已经 3 分钟了, 如果再卡可以重试"),
        ],
    },
    "grade": {
        "emoji": "",
        "title": "AI 正在判你的答案",
        "subtitle": "对比你的回答和预期, 想清楚怎么给反馈. 走 flash, 通常 5-15 秒.",
        "scores": {"path": 1, "concept": 3, "test": 5, "arch": 1, "dep": 1},
        "stages": ["读答案", "对预期", "给反馈"],
        "tips": [
            (0,  "在看你的答案..."),
            (10, "在对比预期输出..."),
            (20, "在想怎么给你反馈"),
        ],
    },
}


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _stage_index_for_elapsed(elapsed: int, stages: list[str], tips: list[tuple[int, str]]) -> int:
    if not stages:
        return 0
    thresholds = [threshold for threshold, _tip in tips] or [0]
    target = 0
    for index, threshold in enumerate(thresholds):
        if elapsed >= threshold:
            target = min(index, len(stages) - 1)
    return max(0, min(len(stages) - 1, target))


class _GenerationStageRail(QFrame):
    """Compact stage rail for AI generation progress."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stages: list[str] = []
        self._active_index = 0
        self._phase = 0.0
        self._elapsed = 0
        self.setMinimumHeight(78)
        self.setMaximumHeight(92)
        self.setAccessibleName("AI 生成链路")
        self.setToolTip("AI 生成的当前阶段: 读证据、排概念、生成内容、校验")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(640, 86)

    def set_state(self, stages: list[str], active_index: int, elapsed: int) -> None:
        self._stages = list(stages)
        self._active_index = max(0, min(max(0, len(self._stages) - 1), int(active_index or 0)))
        self._elapsed = max(0, int(elapsed or 0))
        self.update()

    def set_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9))
        material.setColorAt(0.46, _alpha(_NODE_MID, 12))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 23), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12, rect.top() + 9),
            "GENERATION PATH",
            scale=1,
            color=_alpha(_NODE_DIM, 170),
        )
        active_code = f"NODE {self._active_index + 1}"
        active_size = _pixel_text_size(active_code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - active_size.width() - 12, rect.top() + 9),
            active_code,
            scale=1,
            color=_alpha(_NODE_HOT, 170),
        )

        meta_font = QFont()
        meta_font.setPointSize(7)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 24, rect.width() - 24, 14),
            Qt.AlignmentFlag.AlignLeft,
            f"{len(self._stages) or 0} 阶段 · 已等待 {self._elapsed} 秒",
        )

        plot = rect.adjusted(15, 43, -15, -11)
        self._paint_stage_path(painter, plot)
        painter.end()

    def _paint_stage_path(self, painter: QPainter, rect: QRectF) -> None:
        stages = self._stages or ["等待"]
        left = rect.left() + 8
        right = rect.right() - 8
        span = max(1.0, right - left)
        y = rect.center().y() - 2
        points = [
            QPointF(left + span * index / max(1, len(stages) - 1), y)
            for index in range(len(stages))
        ]

        self._paint_signal_floor(painter, rect, points)

        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.2))
        painter.drawLine(QPointF(left, y + 1.8), QPointF(right, y + 1.8))
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        progress_right = points[self._active_index].x()
        painter.setPen(QPen(_alpha(_NODE_HOT, 90), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(progress_right, y))

        if len(points) > 1:
            pulse_x = left + (progress_right - left) * self._phase
            painter.setPen(QPen(_alpha(_NODE_HOT, 78), 1.5))
            painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.08), y), QPointF(pulse_x, y))

        for index, (label, point) in enumerate(zip(stages, points)):
            if index < self._active_index:
                tone = _NODE_MID
            elif index == self._active_index:
                tone = _NODE_HOT
            else:
                tone = theme.FG_FAINT
            active = index == self._active_index
            radius = 6.6 if active else 5.4
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 44 if active else 26))
            node.setColorAt(0.5, _alpha(tone, 124 if active else 76))
            node.setColorAt(1.0, QColor(0, 0, 0, 70))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 46))
            painter.drawEllipse(QPointF(point.x() + 1.4, point.y() + 2.0), radius + 2.8, radius + 2.8)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(tone, 130), 1))
            painter.drawEllipse(point, radius, radius)

            label_font = QFont()
            label_font.setPointSize(7)
            label_font.setBold(active)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 14, 68, 13),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

    def _paint_signal_floor(self, painter: QPainter, rect: QRectF, points: list[QPointF]) -> None:
        if not points:
            return

        floor = rect.adjusted(0, -5, 0, 7)
        deck = QPolygonF([
            QPointF(floor.left() + 18, floor.top()),
            QPointF(floor.right() - 18, floor.top()),
            QPointF(floor.right(), floor.bottom()),
            QPointF(floor.left(), floor.bottom()),
        ])
        material = QLinearGradient(floor.topLeft(), floor.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 10))
        material.setColorAt(0.42, _alpha(_NODE_MID, 18))
        material.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawPolygon(deck)

        for row in range(3):
            t = (row + 1) / 4
            y = floor.top() + floor.height() * t
            inset = 14 * (1 - t)
            painter.setPen(QPen(QColor(255, 255, 255, 10 + row * 4), 0.7))
            painter.drawLine(QPointF(floor.left() + inset, y), QPointF(floor.right() - inset, y))

        columns = max(4, len(points) * 2)
        for index in range(columns + 1):
            t = index / columns
            x_top = floor.left() + 18 + (floor.width() - 36) * t
            x_bottom = floor.left() + floor.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.7))
            painter.drawLine(QPointF(x_top, floor.top()), QPointF(x_bottom, floor.bottom()))

        active_point = points[self._active_index]
        beam_width = max(54.0, floor.width() / max(3, len(points)))
        beam = QRectF(active_point.x() - beam_width / 2, floor.top(), beam_width, floor.height())
        glow = QLinearGradient(beam.topLeft(), beam.bottomRight())
        glow.setColorAt(0.0, QColor(255, 255, 255, 0))
        glow.setColorAt(0.5, _alpha(_NODE_HOT, 30))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRoundedRect(beam, theme.RADIUS_LG, theme.RADIUS_LG)


class _GenerationSignalCore(QFrame):
    """Quiet pixel/DNA signal for AI waiting states."""

    def __init__(self, *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._scores: dict[str, int] = {}
        self._phase = 0.0
        self._compact = bool(compact)
        self.setAccessibleName("AI 生成信号核心")
        self.setToolTip("用灰阶信号图显示 AI 当前正在处理的知识路径、概念、测试、架构与依赖")
        self.setStyleSheet("background: transparent; border: none;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._sync_height()

    def sizeHint(self) -> QSize:
        return QSize(620, 80 if self._compact else 150)

    def set_scores(self, scores: dict[str, int]) -> None:
        self._scores = {
            key: max(0, min(5, int(value or 0)))
            for key, value in (scores or {}).items()
        }
        self.update()

    def set_compact(self, compact: bool) -> None:
        next_compact = bool(compact)
        if self._compact == next_compact:
            return
        self._compact = next_compact
        self._sync_height()
        self.updateGeometry()
        self.update()

    def set_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def _sync_height(self) -> None:
        if self._compact:
            self.setMinimumHeight(70)
            self.setMaximumHeight(86)
        else:
            self.setMinimumHeight(142)
            self.setMaximumHeight(166)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if rect.width() < 460 or self._compact:
            self._paint_compact(painter, rect)
        else:
            self._paint_full(painter, rect)
        painter.end()

    def _paint_full(self, painter: QPainter, rect: QRectF) -> None:
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 18, rect.top() + 4),
            "SIGNAL CORE",
            scale=1,
            color=_alpha(_NODE_DIM, 178),
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - _pixel_text_size("KNOWLEDGE DNA", 1).width() - 18, rect.top() + 4),
            "KNOWLEDGE DNA",
            scale=1,
            color=_alpha(_NODE_DIM, 150),
        )

        graph = QRectF(rect.left() + 18, rect.top() + 24, rect.width() * 0.62, rect.height() - 34)
        side = QRectF(graph.right() + 24, rect.top() + 28, rect.right() - graph.right() - 42, rect.height() - 42)
        center = QPointF(graph.center().x(), graph.center().y() + 2)
        top = graph.top() + 4
        bottom = graph.bottom() - 8
        amp = min(70.0, max(36.0, graph.width() * 0.18))

        deck = QPolygonF([
            QPointF(graph.left() + 30, bottom - 5),
            QPointF(graph.right() - 24, bottom - 5),
            QPointF(graph.right() - 2, graph.bottom() + 10),
            QPointF(graph.left() + 8, graph.bottom() + 10),
        ])
        material = QLinearGradient(graph.topLeft(), graph.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 0))
        material.setColorAt(0.62, _alpha(_NODE_MID, 13))
        material.setColorAt(1.0, QColor(255, 255, 255, 5))
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.8))
        painter.setBrush(QBrush(material))
        painter.drawPolygon(deck)

        helix_a: list[QPointF] = []
        helix_b: list[QPointF] = []
        steps = 38
        for index in range(steps):
            t = index / max(1, steps - 1)
            y = top + (bottom - top) * t
            angle = t * math.tau * 1.42 + self._phase * math.tau
            envelope = 0.68 + 0.32 * math.sin(t * math.pi)
            offset = math.cos(angle) * amp * envelope
            helix_a.append(QPointF(center.x() + offset, y))
            helix_b.append(QPointF(center.x() - offset, y))

        for strand, alpha, width in ((helix_a, 82, 1.3), (helix_b, 46, 1.1)):
            painter.setPen(QPen(_alpha(_NODE_HOT, alpha), width))
            for start, end in zip(strand, strand[1:]):
                painter.drawLine(start, end)

        for index in range(3, steps, 6):
            painter.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
            painter.drawLine(helix_a[index], helix_b[index])

        scan_x = center.x() - amp + (amp * 2) * self._phase
        scan = QLinearGradient(QPointF(scan_x, top), QPointF(scan_x + 26, bottom))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.5, _alpha(_NODE_HOT, 24))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(scan))
        painter.drawRoundedRect(QRectF(scan_x - 13, top - 4, 26, bottom - top + 8), 12, 12)

        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.8))
        painter.drawLine(QPointF(center.x(), top - 4), QPointF(center.x(), bottom + 5))

        for index, (key, cn_label, code) in enumerate(_SIGNAL_AXES):
            score = self._scores.get(key, 0)
            t = (index + 0.5) / len(_SIGNAL_AXES)
            y = top + (bottom - top) * t
            side_left = index % 2 == 0
            anchor_x = center.x() - amp - 34 if side_left else center.x() + amp + 34
            node_x = center.x() - amp * 0.82 if side_left else center.x() + amp * 0.82
            point = QPointF(node_x, y)
            anchor = QPointF(anchor_x, y - 5)
            painter.setPen(QPen(_alpha(_NODE_MID if score else _NODE_DIM, 72), 0.9))
            painter.drawLine(point, anchor)
            self._paint_node(painter, point, score, active=score >= 4)
            self._paint_axis_label(painter, anchor, cn_label, code, score, side_left)

        self._paint_side_queue(painter, side)

    def _paint_compact(self, painter: QPainter, rect: QRectF) -> None:
        code = "ANSWER CHECK" if self._compact else "SIGNAL"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 10, rect.top() + 5),
            code,
            scale=1,
            color=_alpha(_NODE_DIM, 178),
        )

        axis = rect.adjusted(44, 22, -16, -18)
        points: list[QPointF] = []
        for index, (_key, _cn_label, _code) in enumerate(_SIGNAL_AXES):
            x = axis.left() + axis.width() * index / max(1, len(_SIGNAL_AXES) - 1)
            pulse = math.sin(self._phase * math.tau + index * 0.9) * 4
            points.append(QPointF(x, axis.center().y() + pulse))

        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)
        painter.setPen(QPen(_alpha(_NODE_HOT, 72), 1.2))
        for start, end in zip(points[:3], points[1:4]):
            painter.drawLine(QPointF(start.x(), start.y() - 3), QPointF(end.x(), end.y() - 3))

        for index, ((key, cn_label, _code), point) in enumerate(zip(_SIGNAL_AXES, points)):
            score = self._scores.get(key, 0)
            self._paint_node(painter, point, score, active=index == 2 or score >= 4, compact=True)
            label_font = QFont()
            label_font.setPointSize(7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 26, axis.bottom() + 2, 52, 12),
                Qt.AlignmentFlag.AlignCenter,
                cn_label,
            )

        self._paint_node(
            painter,
            QPointF(rect.left() + 22, axis.center().y()),
            max(self._scores.values(), default=3),
            active=True,
            compact=True,
        )

    def _paint_node(
        self,
        painter: QPainter,
        point: QPointF,
        score: int,
        *,
        active: bool = False,
        compact: bool = False,
    ) -> None:
        radius = 6.8 if active and not compact else 5.6
        halo_radius = radius + (5.4 if active else 3.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 18 if active else 8))
        painter.drawEllipse(point, halo_radius, halo_radius)

        node = QLinearGradient(
            QPointF(point.x() - radius, point.y() - radius),
            QPointF(point.x() + radius, point.y() + radius),
        )
        node.setColorAt(0.0, QColor(255, 255, 255, 58 if active else 36))
        node.setColorAt(0.48, _alpha(_NODE_HOT if active else _NODE_MID, 116 if active else 72))
        node.setColorAt(1.0, QColor(0, 0, 0, 84))
        painter.setBrush(QBrush(node))
        painter.setPen(QPen(_alpha(_NODE_HOT if active else _NODE_MID, 128), 0.9))
        painter.drawEllipse(point, radius, radius)

        dot_count = max(1, score)
        painter.setPen(Qt.PenStyle.NoPen)
        for dot in range(5):
            x = point.x() - 6 + dot * 3
            y = point.y() + radius + 5
            painter.setBrush(_alpha(_NODE_HOT if dot < dot_count else _NODE_DIM, 150 if dot < dot_count else 55))
            painter.drawRect(QRectF(x, y, 1.8, 1.8))

    def _paint_axis_label(
        self,
        painter: QPainter,
        anchor: QPointF,
        cn_label: str,
        code: str,
        score: int,
        side_left: bool,
    ) -> None:
        text_width = 72
        left = anchor.x() - text_width if side_left else anchor.x()
        _draw_pixel_text(
            painter,
            QPointF(left, anchor.y() - 7),
            code,
            scale=1,
            color=_alpha(_NODE_DIM, 158),
        )
        label_font = QFont()
        label_font.setPointSize(8)
        label_font.setBold(score >= 4)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG if score >= 4 else theme.FG_DIM))
        painter.drawText(
            QRectF(left, anchor.y() + 5, text_width, 14),
            Qt.AlignmentFlag.AlignLeft,
            f"{cn_label} {score}/5",
        )

    def _paint_side_queue(self, painter: QPainter, rect: QRectF) -> None:
        if rect.width() < 130:
            return
        _draw_pixel_text(
            painter,
            QPointF(rect.left(), rect.top()),
            "REPAIR QUEUE",
            scale=1,
            color=_alpha(_NODE_DIM, 170),
        )

        rows = (
            ("01", "读取证据"),
            ("02", "连接概念"),
            ("03", "校验输出"),
        )
        line_x = rect.left() + 8
        top = rect.top() + 25
        bottom = rect.top() + 25 + (len(rows) - 1) * 26
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawLine(QPointF(line_x, top), QPointF(line_x, bottom))

        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)
        for index, (code, label) in enumerate(rows):
            y = top + index * 26
            active = index == 1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(_NODE_HOT if active else _NODE_DIM, 128 if active else 70))
            painter.drawEllipse(QPointF(line_x, y), 3.2, 3.2)
            _draw_pixel_text(
                painter,
                QPointF(line_x + 15, y - 8),
                code,
                scale=1,
                color=_alpha(_NODE_HOT if active else _NODE_DIM, 170),
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(QRectF(line_x + 38, y - 10, rect.width() - 42, 18), Qt.AlignmentFlag.AlignLeft, label)

        total = sum(self._scores.get(key, 0) for key, _cn, _code in _SIGNAL_AXES)
        _draw_pixel_text(
            painter,
            QPointF(rect.left(), rect.bottom() - 14),
            f"VECTOR {total:02d}/25",
            scale=1,
            color=_alpha(_NODE_MID, 150),
        )


class ThinkingIndicator(QFrame):
    """一个可复用的「思考中」指示器. 调 start(preset) 开始, stop() 结束."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._elapsed = 0
        # start_ts: 若给了 worker.start_ts, elapsed 跟着 worker 真实 start 走;
        # 否则按 widget 创建时间起 (老逻辑兜底)
        self._start_ts: float | None = None
        self._dots = 0
        self._phase = 0.0
        self._preset = "skeleton"
        self._tips: list[tuple[int, str]] = []
        self._stages: list[str] = []
        self._current_tip_idx = -1

        self.setStyleSheet(
            f"ThinkingIndicator {{ background: {_PANEL_SURFACE}; "
            f"border: 1px solid {_PANEL_EDGE}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
        # Expanding+Preferred: 横向拉满父宽, 纵向按内容自适应
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(280)  # 防被 splitter 挤太窄, 但能继续 wrap

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        # **不要在 layout 上 AlignCenter** — 那会让 child 用 sizeHint 收窄成一列
        # 每个 child 通过自己的 setAlignment(AlignCenter) 居中文字, 同时拉满父宽

        # helper: 让 label 真的拉满父宽 + 自身居中
        def _full_width(label: QLabel) -> QLabel:
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            return label

        self._signal_core = _GenerationSignalCore()
        v.addWidget(self._signal_core)

        self._stage_rail = _GenerationStageRail()
        v.addWidget(self._stage_rail)

        v.addWidget(_PixelLabel("AI GENERATION", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignCenter)

        # 兼容旧 emoji preset, 通常隐藏; 主视觉由生成信号核心承担.
        self._emoji_label = _full_width(QLabel(""))
        self._emoji_label.setStyleSheet(
            f"background: transparent; padding: 2px;"
        )
        self._emoji_label.hide()
        v.addWidget(self._emoji_label)

        self._title_label = _full_width(QLabel("AI 思考中"))
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 600; background: transparent;"
        )
        v.addWidget(self._title_label)

        self._dots_label = _full_width(QLabel("."))
        self._dots_label.setStyleSheet(
            f"color: {_NODE_HOT}; font-size: 16px; font-weight: 700; "
            f"letter-spacing: 6px; min-height: 24px; background: transparent;"
        )
        self._dots_label.hide()
        v.addWidget(self._dots_label)

        self._subtitle_label = _full_width(QLabel(""))
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;"
        )
        v.addWidget(self._subtitle_label)

        # tip 用一个 container 给蓝底, 内部 label 拉满
        tip_container = QFrame()
        tip_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tip_container.setStyleSheet(
            "QFrame { background: rgba(255,255,255,7); "
            f"border: 1px solid {_PANEL_EDGE}; "
            f"border-left: 3px solid {_NODE_HOT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
        tip_lay = QHBoxLayout(tip_container)
        tip_lay.setContentsMargins(12, 8, 12, 8)
        self._tip_label = _full_width(QLabel(""))
        self._tip_label.setWordWrap(True)
        self._tip_label.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 13px; background: transparent;"
        )
        tip_lay.addWidget(self._tip_label)
        v.addWidget(tip_container)

        self._elapsed_label = _full_width(QLabel("已等待: 0 秒"))
        self._elapsed_label.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; padding-top: 2px; background: transparent;"
        )
        v.addWidget(self._elapsed_label)

        # 动画 timer (点循环) — 250ms
        self._dots_timer = QTimer(self)
        self._dots_timer.setInterval(250)
        self._dots_timer.timeout.connect(self._tick_dots)

        # 计时 timer (秒) — 1000ms
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)

    def start(self, preset: str = "skeleton", start_ts: float | None = None) -> None:
        """开始动画, preset 决定文案.

        start_ts: 若给了 (一般是 worker.start_ts), elapsed = now - start_ts,
        widget 重建时也能显示真实已耗时; 否则从 0 开始累加 (老逻辑).
        """
        self._preset = preset
        spec = PRESETS.get(preset, PRESETS["skeleton"])
        scores = spec.get("scores", {})
        self._signal_core.set_compact(preset == "grade")
        self._signal_core.set_scores(scores)
        emoji = spec.get("emoji", "")
        if emoji:
            # 老路径兼容: 如果 preset 显式给 emoji 文字, 显示在信号核心下方.
            self._emoji_label.clear()
            self._emoji_label.setText(emoji)
            self._emoji_label.show()
        else:
            self._emoji_label.hide()
        self._title_label.setText(spec["title"])
        self._subtitle_label.setText(spec["subtitle"])
        self._tips = list(spec["tips"])
        self._stages = list(spec.get("stages", []))
        self._start_ts = start_ts
        if start_ts is not None:
            self._elapsed = max(0, int(time.time() - start_ts))
        else:
            self._elapsed = 0
        self._dots = 0
        self._phase = 0.0
        self._current_tip_idx = -1
        self._dots_label.setText(".")
        self._update_elapsed_label()
        self._update_stage_rail()
        self._apply_tip()
        if not theme.reduce_motion_enabled() and not self._dots_timer.isActive():
            self._dots_timer.start()
        if not self._elapsed_timer.isActive():
            self._elapsed_timer.start()

    def stop(self) -> None:
        """停止动画 (生成完成 / 出错时调)."""
        if self._dots_timer.isActive():
            self._dots_timer.stop()
        if self._elapsed_timer.isActive():
            self._elapsed_timer.stop()

    def _tick_dots(self) -> None:
        self._dots = (self._dots + 1) % 4
        self._phase = (self._phase + 0.08) % 1.0
        self._stage_rail.set_phase(self._phase)
        self._signal_core.set_phase(self._phase)

    def _tick_elapsed(self) -> None:
        if self._start_ts is not None:
            # 实时算: 跨 widget 重建也能拿到真实已耗时
            self._elapsed = max(0, int(time.time() - self._start_ts))
        else:
            self._elapsed += 1
        self._update_elapsed_label()
        self._update_stage_rail()
        # 切换提示
        self._apply_tip()

    def _update_elapsed_label(self) -> None:
        # 格式化为 mm:ss
        if self._elapsed >= 60:
            m, s = divmod(self._elapsed, 60)
            text = f"已等待: {m}分{s:02d}秒"
        else:
            text = f"已等待: {self._elapsed} 秒"
        self._elapsed_label.setText(text)

    def _update_stage_rail(self) -> None:
        active = _stage_index_for_elapsed(self._elapsed, self._stages, self._tips)
        self._stage_rail.set_state(self._stages, active, self._elapsed)

    def _apply_tip(self) -> None:
        """根据 elapsed 找到当前应该显示的 tip."""
        target = -1
        for i, (threshold, _) in enumerate(self._tips):
            if self._elapsed >= threshold:
                target = i
        if target != self._current_tip_idx and target >= 0:
            self._current_tip_idx = target
            self._tip_label.setText(self._tips[target][1])

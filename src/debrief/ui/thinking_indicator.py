"""通用「AI 思考中」指示器 — 生成链路 + 计时 + 阶段性提示.

用于慢调用场景 (DeepSeek v4-pro 推理一次要几十秒到几分钟):
- 课程骨架生成 (~3-5 min)
- 单节课详情生成 (~1-2 min)
- 例题判分 (~30-60s)

体验设计:
- 顶部复盘图谱 + 生成链路, 让用户知道 AI 正在推进哪一步
- elapsed 秒数, 让用户对耗时有数
- 每个阶段都有短提示, 防止长等待变成黑箱
- 超过 typical 时间, 切到"可能要久一点"语气
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import (
    paint_black_field_lumen,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_NODE_DIM = theme.FG_FAINT
_NODE_MID = theme.FG_DIM
_NODE_HOT = theme.FG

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
        "title": "debrief 正在编排复盘路线",
        "subtitle": "扫描项目证据，按概念依赖、代码入口和练习验证组织路线。走 v4-flash，约 30-90 秒。",
        "scores": {"path": 5, "concept": 4, "test": 2, "arch": 4, "dep": 3},
        "stages": ["读项目", "排概念", "成路线", "校验"],
        "tips": [
            (0,  "正在读取项目文件树和入口代码证据..."),
            (15, "在计算每个复盘节点的概念依赖，排出可回看的顺序..."),
            (40, "在拼依赖图, 按你项目用到的概念展开..."),
            (80, "复杂项目偶尔会到 1-2 分钟; 如果 flash 解不出, 会自动 fallback 到 v4-pro 兜底"),
            (150, "已经 2.5 分钟, 在尝试 v4-pro fallback..."),
        ],
    },
    "lesson_detail": {
        "title": "debrief 正在生成复盘节点",
        "subtitle": "v4-pro 在深推理 — 生成复盘节点说明 + 出例题 + 检查概念没越级. 大约 1-2 分钟.",
        "scores": {"path": 3, "concept": 5, "test": 4, "arch": 3, "dep": 2},
        "stages": ["读证据", "成节点", "出练习", "校验"],
        "tips": [
            (0,   "正在读取当前节点对应的代码证据..."),
            (20,  "在整理复盘路线、类比和 3 个递进例子..."),
            (60,  "在出例题 — 要保证答案能从复盘内容里推出来, 不能让你瞎猜"),
            (120, "当前节点的证据较多，再耐心一下"),
            (180, "已经 3 分钟了, 如果再卡可以重试"),
        ],
    },
    "grade": {
        "title": "debrief 正在校验你的答案",
        "subtitle": "对照你的回答和预期结果，生成可复盘的反馈。走 flash，通常 5-15 秒。",
        "scores": {"path": 1, "concept": 3, "test": 5, "arch": 1, "dep": 1},
        "stages": ["读答案", "对预期", "给反馈"],
        "tips": [
            (0,  "在看你的答案..."),
            (10, "在对比预期输出..."),
            (20, "在生成反馈线索"),
        ],
    },
}


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_black_field(
    painter: QPainter,
    rect: QRectF,
    *,
    fill_alpha: int = 5,
    frame_alpha: int = 18,
    signal_alpha: int = 18,
) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(theme.BG_SURFACE)
    base.setAlpha(min(224, 150 + fill_alpha * 6))
    painter.setBrush(base)
    painter.drawRect(rect)

    wash = QLinearGradient(rect.topLeft(), rect.topRight())
    wash.setColorAt(0.0, QColor(255, 255, 255, 0))
    wash.setColorAt(0.38, QColor(255, 255, 255, max(1, fill_alpha)))
    wash.setColorAt(0.74, _alpha(_NODE_MID, max(1, fill_alpha // 2)))
    wash.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(wash))
    painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0.0, QColor(255, 255, 255, max(3, int(frame_alpha * 0.68))))
    rim.setColorAt(0.54, QColor(255, 255, 255, max(1, frame_alpha // 5)))
    rim.setColorAt(1.0, QColor(255, 255, 255, max(2, int(frame_alpha * 0.42))))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QBrush(rim), 0.50))
    painter.drawRect(rect)

    scan = QLinearGradient(
        QPointF(rect.left() + 20, rect.top() + 1.2),
        QPointF(rect.right() - 20, rect.top() + 1.2),
    )
    scan.setColorAt(0.0, QColor(255, 255, 255, 0))
    scan.setColorAt(0.44, _alpha(_NODE_HOT, max(1, int(signal_alpha * 0.54))))
    scan.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(scan), 0.48))
    painter.drawLine(QPointF(rect.left() + 20, rect.top() + 1.2), QPointF(rect.right() - 20, rect.top() + 1.2))

    lower = QLinearGradient(QPointF(rect.left() + 14, rect.bottom() - 2.0), QPointF(rect.right() - 14, rect.bottom() - 2.0))
    lower.setColorAt(0.0, QColor(255, 255, 255, 0))
    lower.setColorAt(0.22, QColor(255, 255, 255, max(1, signal_alpha // 5)))
    lower.setColorAt(0.74, _alpha(_NODE_HOT, max(2, signal_alpha // 4)))
    lower.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lower), 0.44))
    painter.drawLine(QPointF(rect.left() + 14, rect.bottom() - 2.0), QPointF(rect.right() - 14, rect.bottom() - 2.0))

    painter.setPen(QPen(QColor(255, 255, 255, max(1, signal_alpha // 7)), 0.36))
    painter.drawLine(QPointF(rect.left() + 5.0, rect.top() + 12.0), QPointF(rect.left() + 5.0, rect.bottom() - 12.0))

    corner = min(11.0, rect.width() * 0.08, rect.height() * 0.24)
    painter.setPen(QPen(QColor(255, 255, 255, max(2, frame_alpha // 5)), 0.40))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))


def _paint_motion_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: int = 18,
    tone: str | QColor = _NODE_HOT,
    alpha: int = 28,
) -> None:
    if rect.width() <= 8 or rect.height() <= 8:
        return
    count = max(4, int(density))
    painter.setPen(Qt.PenStyle.NoPen)
    for index in range(count):
        x_ratio = ((index * 37 + 11) % 101) / 100
        y_ratio = ((index * 61 + 23) % 103) / 102
        pulse = (math.sin(phase * math.tau * 1.4 + index * 1.17) + 1) / 2
        drift = math.sin(phase * math.tau + index * 0.71)
        x = rect.left() + rect.width() * x_ratio + drift * 1.8
        y = rect.top() + rect.height() * y_ratio + math.cos(phase * math.tau + index * 0.53) * 1.1
        size = 0.7 + (index % 3) * 0.24 + pulse * 0.5
        color = tone if index % 4 == 0 else QColor(255, 255, 255)
        painter.setBrush(_alpha(color, int(5 + alpha * pulse)))
        painter.drawRect(QRectF(x, y, size, size))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = _NODE_HOT,
    alpha: int = 78,
) -> None:
    field = QLinearGradient(port.topLeft(), port.bottomRight())
    field.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    field.setColorAt(0.48, _alpha(tone, 11 if active else 4))
    field.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(field))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, min(150, alpha + (26 if emphasis else 0))), 0.66 if emphasis else 0.54))
    corner = min(4.2, port.width() * 0.26, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

    lane = QLinearGradient(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.5, _alpha(tone, 24 if emphasis else 12))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7, port.center().y()), QPointF(port.right() + 7, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.6 if emphasis else 1.8,
        _alpha(tone, 134 if emphasis else (86 if active else 42)),
    )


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
        self.setMinimumHeight(46)
        self.setMaximumHeight(56)
        self.setAccessibleName("AI 生成链路")
        self.setToolTip("AI 生成的当前阶段: 读证据、排概念、生成内容、校验")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(640, 50)

    def set_state(self, stages: list[str], active_index: int, elapsed: int) -> None:
        self._stages = list(stages)
        self._active_index = max(0, min(max(0, len(self._stages) - 1), int(active_index or 0)))
        self._elapsed = max(0, int(elapsed or 0))
        self.update()

    def set_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)

        _paint_black_field(painter, rect, fill_alpha=0, frame_alpha=5, signal_alpha=5)
        _paint_motion_specks(painter, rect.adjusted(12, 9, -12, -9), self._phase + 0.12, density=3, alpha=5)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(14.0, 12.0, -14.0, -12.0),
            self._phase + 0.09,
            density=4,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        if rect.width() > 520:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 48.0, rect.top() + 12.0, 18.0, 15.0),
                self._phase + 0.31,
                tone="#D6E8EE",
                alpha=1,
            )

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12, rect.top() + 9),
            "PREP FLOW",
            scale=1,
            color=_alpha(_NODE_DIM, 138),
        )
        active_code = f"NODE {self._active_index + 1}"
        active_size = _pixel_text_size(active_code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - active_size.width() - 12, rect.top() + 9),
            active_code,
            scale=1,
            color=_alpha(_NODE_HOT, 138),
        )

        meta_font = QFont()
        meta_font.setPointSize(7)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 92, rect.top() + 8, rect.width() - 184, 14),
            Qt.AlignmentFlag.AlignLeft,
            f"{len(self._stages) or 0} 阶段 · 已等待 {self._elapsed} 秒",
        )

        plot = rect.adjusted(18, 27, -18, -7)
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

        painter.setPen(QPen(QColor(0, 0, 0, 34), 2.2))
        painter.drawLine(QPointF(left, y + 1.3), QPointF(right, y + 1.3))
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.70))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        progress_right = points[self._active_index].x()
        painter.setPen(QPen(_alpha(_NODE_HOT, 48), 0.86))
        painter.drawLine(QPointF(left, y), QPointF(progress_right, y))

        if len(points) > 1:
            pulse_x = left + (progress_right - left) * self._phase
            painter.setPen(QPen(_alpha(_NODE_HOT, 38), 0.78))
            painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.08), y), QPointF(pulse_x, y))

        for index, (label, point) in enumerate(zip(stages, points)):
            if index < self._active_index:
                tone = _NODE_MID
            elif index == self._active_index:
                tone = _NODE_HOT
            else:
                tone = theme.FG_FAINT
            active = index == self._active_index
            port_width = 12.6 if active else 10.6
            port_height = 8.6 if active else 7.4
            _paint_source_port(
                painter,
                QRectF(point.x() - port_width / 2, point.y() - port_height / 2, port_width, port_height),
                active=index <= self._active_index,
                emphasis=active,
                tone=tone,
                alpha=74 if active else 38,
            )

            label_font = QFont()
            label_font.setPointSize(7)
            label_font.setBold(active)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM))
            painter.drawText(
                QRectF(point.x() - 34, rect.bottom() - 12, 68, 12),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )

    def _paint_signal_floor(self, painter: QPainter, rect: QRectF, points: list[QPointF]) -> None:
        if not points:
            return

        floor = rect.adjusted(0, -2, 0, 5)
        base = QLinearGradient(floor.topLeft(), floor.topRight())
        base.setColorAt(0.0, QColor(255, 255, 255, 0))
        base.setColorAt(0.36, QColor(255, 255, 255, 2))
        base.setColorAt(0.70, _alpha(_NODE_MID, 2))
        base.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(base))
        painter.drawRect(floor)

        for row in range(2):
            t = (row + 1) / 3
            y = floor.top() + floor.height() * t
            painter.setPen(QPen(QColor(255, 255, 255, 2 + row), 0.34))
            painter.drawLine(QPointF(floor.left() + 12, y), QPointF(floor.right() - 12, y))

        active_point = points[self._active_index]
        beam_width = max(54.0, floor.width() / max(3, len(points)))
        beam = QRectF(active_point.x() - beam_width / 2, floor.top(), beam_width, floor.height())
        beam_wash = QLinearGradient(beam.topLeft(), beam.bottomRight())
        beam_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        beam_wash.setColorAt(0.5, _alpha(_NODE_HOT, 8))
        beam_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(beam_wash))
        painter.drawRect(beam)


class _GenerationSignalCore(QFrame):
    """Quiet pixel signal for AI waiting states."""

    def __init__(self, *, compact: bool = False, parent=None):
        super().__init__(parent)
        self._scores: dict[str, int] = {}
        self._queue_rows: list[dict[str, str]] = []
        self._queue_revision = 0
        self._queue_active_code = ""
        self._queue_chars = 0
        self._phase = 0.0
        self._compact = bool(compact)
        self.setAccessibleName("AI 生成信号核心")
        self.setToolTip("用灰阶信号图显示 AI 当前正在处理的知识路径、概念、测试、架构与依赖")
        self.setStyleSheet("background: transparent; border: none;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._sync_height()

    def sizeHint(self) -> QSize:
        return QSize(620, 68 if self._compact else 104)

    def set_scores(self, scores: dict[str, int]) -> None:
        self._scores = {
            key: max(0, min(5, int(value or 0)))
            for key, value in (scores or {}).items()
        }
        self.update()

    def set_realtime_queue(self, rows: list[dict] | tuple[dict, ...], *, chars: int | None = None) -> None:
        normalized: list[dict[str, str]] = []
        for index, row in enumerate(list(rows or [])[:5]):
            if not isinstance(row, dict):
                continue
            label = str(row.get("label") or row.get("title") or "").strip()
            if not label:
                continue
            state = str(row.get("state") or "pending").strip().lower()
            if state not in {"done", "active", "pending", "error"}:
                state = "pending"
            normalized.append({
                "code": str(row.get("code") or f"{index + 1:02d}")[:4],
                "label": label,
                "state": state,
            })
        if chars is not None:
            self._queue_chars = max(0, int(chars or 0))
        if normalized != self._queue_rows:
            self._queue_revision += 1
        self._queue_rows = normalized
        active = next((row for row in normalized if row["state"] == "active"), None)
        if active is None:
            done_rows = [row for row in normalized if row["state"] == "done"]
            active = done_rows[-1] if done_rows else (normalized[0] if normalized else None)
        self._queue_active_code = active["code"] if active else ""
        if normalized:
            label = active["label"] if active else normalized[0]["label"]
            self.setAccessibleDescription(
                f"DeepSeek 实时队列: {label}; {self._queue_chars} chars; event {self._queue_revision:02d}"
            )
        self.update()

    def set_realtime_chars(self, chars: int | None) -> None:
        if chars is None:
            return
        self._queue_chars = max(0, int(chars or 0))
        self.update()

    def queue_snapshot(self) -> list[dict[str, str]]:
        return [dict(row) for row in self._queue_rows]

    def queue_event_clock(self) -> dict[str, int | str]:
        return {
            "revision": self._queue_revision,
            "active_code": self._queue_active_code,
            "chars": self._queue_chars,
        }

    def uses_realtime_queue(self) -> bool:
        return True

    def uses_realtime_queue_motion(self) -> bool:
        return True

    def uses_backend_event_clock(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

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

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _sync_height(self) -> None:
        if self._compact:
            self.setMinimumHeight(60)
            self.setMaximumHeight(72)
        else:
            self.setMinimumHeight(94)
            self.setMaximumHeight(112)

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
            "PREP SIGNAL",
            scale=1,
            color=_alpha(_NODE_DIM, 142),
        )
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - _pixel_text_size("SOURCE VECTOR", 1).width() - 18, rect.top() + 4),
            "SOURCE VECTOR",
            scale=1,
            color=_alpha(_NODE_DIM, 118),
        )

        graph = QRectF(rect.left() + 18, rect.top() + 22, rect.width() * 0.60, rect.height() - 32)
        side = QRectF(graph.right() + 22, rect.top() + 24, rect.right() - graph.right() - 40, rect.height() - 36)
        center = QPointF(graph.center().x(), graph.center().y() + 2)
        top = graph.top() + 4
        bottom = graph.bottom() - 8
        amp = min(50.0, max(28.0, graph.width() * 0.14))

        field = graph.adjusted(8, 12, -8, 10)
        _paint_black_field(painter, field, fill_alpha=0, frame_alpha=5, signal_alpha=4)
        paint_black_field_lumen(
            painter,
            field.adjusted(2.0, 2.0, -2.0, -2.0),
            self._phase + (self._queue_revision % 7) * 0.037,
            tone="#D6E8EE",
            intensity=0.18,
            upper_bias=0.24,
        )
        _paint_motion_specks(painter, field.adjusted(8, 8, -8, -8), self._phase + 0.35, density=4, alpha=5)
        paint_twinkling_star_specks(
            painter,
            field.adjusted(12.0, 10.0, -12.0, -10.0),
            self._phase + 0.14,
            density=5,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(field.right() - 56, field.top() + 13, 30, 24),
            self._phase + 0.18,
            tone=_NODE_MID,
            alpha=2,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(field.left() + 18.0, field.bottom() - 34.0, 28.0, 22.0),
            self._phase + 0.47,
            tone="#D6E8EE",
            alpha=1,
        )
        for index in range(4):
            t = index / 3
            x = field.left() + field.width() * t
            painter.setPen(QPen(QColor(255, 255, 255, 2), 0.34))
            painter.drawLine(QPointF(x, field.top()), QPointF(x, field.bottom()))

        trace_a: list[QPointF] = []
        trace_b: list[QPointF] = []
        steps = 38
        for index in range(steps):
            t = index / max(1, steps - 1)
            y = top + (bottom - top) * t
            angle = t * math.tau * 1.42 + self._phase * math.tau
            envelope = 0.68 + 0.32 * math.sin(t * math.pi)
            offset = math.cos(angle) * amp * envelope
            trace_a.append(QPointF(center.x() + offset, y))
            trace_b.append(QPointF(center.x() - offset, y))

        for strand, alpha, width in ((trace_a, 42, 0.72), (trace_b, 22, 0.62)):
            painter.setPen(QPen(_alpha(_NODE_HOT, alpha), width))
            for start, end in zip(strand, strand[1:]):
                painter.drawLine(start, end)

        for index in range(3, steps, 6):
            painter.setPen(QPen(QColor(255, 255, 255, 10), 0.42))
            painter.drawLine(trace_a[index], trace_b[index])

        scan_x = center.x() - amp + (amp * 2) * self._phase
        scan = QLinearGradient(QPointF(scan_x - 4, top), QPointF(scan_x + 4, bottom))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.5, _alpha(_NODE_HOT, 8))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(scan))
        scan_rect = QRectF(scan_x - 4, top - 4, 8, bottom - top + 8)
        painter.drawRect(scan_rect)
        painter.setPen(QPen(_alpha(_NODE_HOT, 34), 0.36))
        painter.drawLine(QPointF(scan_x, top - 6), QPointF(scan_x, bottom + 7))
        _paint_signal_pixel(painter, QPointF(scan_x, top - 5), 1.3, _alpha(_NODE_HOT, 62))
        _paint_signal_pixel(painter, QPointF(scan_x, bottom + 6), 1.3, _alpha(_NODE_HOT, 52))

        painter.setPen(QPen(QColor(255, 255, 255, 7), 0.36))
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
            painter.setPen(QPen(_alpha(_NODE_MID if score else _NODE_DIM, 30), 0.42))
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
        _paint_motion_specks(painter, axis.adjusted(-14, -12, 8, 8), self._phase + 0.21, density=5, alpha=7)
        paint_twinkling_star_specks(
            painter,
            axis.adjusted(-18.0, -14.0, 12.0, 8.0),
            self._phase + 0.18,
            density=6,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        if rect.width() > 260:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 46.0, rect.top() + 10.0, 20.0, 16.0),
                self._phase + 0.39,
                tone="#D6E8EE",
                alpha=1,
            )
        points: list[QPointF] = []
        for index, (_key, _cn_label, _code) in enumerate(_SIGNAL_AXES):
            x = axis.left() + axis.width() * index / max(1, len(_SIGNAL_AXES) - 1)
            pulse = math.sin(self._phase * math.tau + index * 0.9) * 4
            points.append(QPointF(x, axis.center().y() + pulse))

        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.72))
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)
        painter.setPen(QPen(_alpha(_NODE_HOT, 46), 0.86))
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
        port_width = 13.4 if active and not compact else 11.4
        port_height = 9.2 if active and not compact else 8.0
        tone = _NODE_HOT if active else (_NODE_MID if score else _NODE_DIM)
        _paint_source_port(
            painter,
            QRectF(point.x() - port_width / 2, point.y() - port_height / 2, port_width, port_height),
            active=score > 0,
            emphasis=active,
            tone=tone,
            alpha=86 if active else 48,
        )

        dot_count = max(1, score)
        painter.setPen(Qt.PenStyle.NoPen)
        for dot in range(5):
            x = point.x() - 6 + dot * 3
            y = point.y() + port_height / 2 + 5
            painter.setBrush(_alpha(_NODE_HOT if dot < dot_count else _NODE_DIM, 112 if dot < dot_count else 38))
            painter.drawRect(QRectF(x, y, 1.4, 1.4))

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
            "DEBRIEF QUEUE",
            scale=1,
            color=_alpha(_NODE_DIM, 132),
        )
        clock_text = f"EVT {self._queue_revision:02d}"
        if self._queue_active_code:
            clock_text = f"{clock_text} / {self._queue_active_code}"
        clock_size = _pixel_text_size(clock_text, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - clock_size.width(), rect.top()),
            clock_text,
            scale=1,
            color=_alpha(_NODE_MID, 122),
        )

        row_dicts = self._queue_rows or [
            {"code": "01", "label": "读取证据", "state": "done"},
            {"code": "02", "label": "连接概念", "state": "active"},
            {"code": "03", "label": "校验输出", "state": "pending"},
        ]
        rows = [
            (str(row.get("code", "")), str(row.get("label", "")), str(row.get("state", "pending")))
            for row in row_dicts
        ]
        if self._queue_chars:
            chars_rect = QRectF(rect.left(), rect.top() + 17.0, rect.width(), 8.0)
            chars_ratio = min(1.0, self._queue_chars / 2400.0)
            chars_line = QLinearGradient(chars_rect.topLeft(), chars_rect.topRight())
            chars_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            chars_line.setColorAt(0.32, _alpha(_NODE_MID, 10))
            chars_line.setColorAt(0.68, _alpha(_NODE_HOT, 13))
            chars_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(chars_line), 0.50))
            chars_y = chars_rect.center().y()
            painter.drawLine(QPointF(chars_rect.left(), chars_y), QPointF(chars_rect.right(), chars_y))
            hot_x = chars_rect.left() + chars_rect.width() * chars_ratio
            painter.setPen(QPen(_alpha(_NODE_HOT, 36), 0.44))
            painter.drawLine(QPointF(chars_rect.left(), chars_y), QPointF(hot_x, chars_y))
            _paint_signal_pixel(painter, QPointF(hot_x, chars_y), 1.1, _alpha(_NODE_HOT, 58))
            _draw_pixel_text(
                painter,
                QPointF(rect.left(), rect.top() + 27),
                f"{self._queue_chars} CHARS",
                scale=1,
                color=_alpha(_NODE_DIM, 108),
            )
        line_x = rect.left() + 8
        compact_rows = rect.height() < 86
        top = rect.top() + (38 if self._queue_chars else 23)
        if compact_rows:
            row_step = min(14.0, max(10.5, (rect.height() - (48 if self._queue_chars else 30)) / max(1, len(rows) - 1)))
        else:
            row_step = min(24.0, max(16.0, (rect.height() - (58 if self._queue_chars else 36)) / max(1, len(rows) - 1)))
        bottom = top + (len(rows) - 1) * row_step
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.48))
        painter.drawLine(QPointF(line_x, top), QPointF(line_x, bottom))
        paint_black_field_lumen(
            painter,
            QRectF(rect.left(), rect.top() + 16.0, rect.width(), max(42.0, rect.height() - 34.0)),
            self._phase + (self._queue_revision % 5) * 0.071,
            tone="#D6E8EE",
            intensity=0.10,
            upper_bias=0.34,
        )

        font = QFont()
        font.setPointSize(7 if compact_rows else 9)
        painter.setFont(font)
        for index, (code, label, state) in enumerate(rows):
            y = top + index * row_step
            active = state == "active"
            done = state == "done"
            error = state == "error"
            tone = theme.ACCENT_CORAL if error else (_NODE_HOT if active else (_NODE_MID if done else _NODE_DIM))
            if active:
                active_field = QRectF(line_x + 10.0, y - (8.0 if compact_rows else 12.0), rect.width() - 12.0, 15.0 if compact_rows else 21.0)
                active_wash = QLinearGradient(active_field.topLeft(), active_field.topRight())
                active_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
                active_wash.setColorAt(0.32, _alpha(tone, 5))
                active_wash.setColorAt(0.72, QColor(246, 248, 250, 1))
                active_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(active_wash))
                painter.drawRect(active_field)
            if active:
                lane_left = line_x + (28 if compact_rows else 34)
                lane_right = rect.right() - 4
                lane_y = y + (7 if compact_rows else 10)
                event_phase = (self._phase + (self._queue_revision % 9) * 0.041) % 1.0
                sweep_x = lane_left + max(0, lane_right - lane_left) * event_phase
                painter.setPen(QPen(_alpha(tone, 10), 0.34))
                painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
                painter.setPen(QPen(_alpha(tone, 38), 0.46))
                painter.drawLine(QPointF(max(lane_left, sweep_x - 28), lane_y), QPointF(sweep_x, lane_y))
                _paint_signal_pixel(painter, QPointF(sweep_x, lane_y), 1.2, _alpha(tone, 62))
            _paint_signal_pixel(
                painter,
                QPointF(line_x, y),
                2.4 if active else 1.8,
                _alpha(tone, 74 if active else 48 if done else 32),
            )
            _draw_pixel_text(
                painter,
                QPointF(line_x + 13, y - 7),
                code,
                scale=1,
                color=_alpha(tone, 138),
            )
            painter.setPen(QColor(theme.FG if active else theme.FG_DIM if done else theme.FG_FAINT))
            painter.drawText(QRectF(line_x + (32 if compact_rows else 38), y - 8, rect.width() - 42, 14 if compact_rows else 18), Qt.AlignmentFlag.AlignLeft, label)

        total = sum(self._scores.get(key, 0) for key, _cn, _code in _SIGNAL_AXES)
        if bottom <= rect.bottom() - 18:
            _draw_pixel_text(
                painter,
                QPointF(rect.left(), rect.bottom() - 14),
                f"VECTOR {total:02d}/25",
                scale=1,
                color=_alpha(_NODE_MID, 116),
            )


class _TipSourceField(QFrame):
    """Current generation note rendered as a source field."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("AI 生成当前提示")
        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(0)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        layout.addWidget(self.label)

    def uses_source_ports(self) -> bool:
        return True

    def setText(self, text: str) -> None:  # noqa: N802 - Qt compatibility naming
        self.label.setText(text)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        field = QLinearGradient(rect.topLeft(), rect.topRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 0))
        field.setColorAt(0.34, QColor(255, 255, 255, 2))
        field.setColorAt(0.68, _alpha(_NODE_MID, 2))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12.0, rect.top() + 9.0),
            "TIP",
            scale=1,
            color=_alpha(_NODE_DIM, 118),
        )
        painter.setPen(QPen(_alpha(_NODE_HOT, 10), 0.32))
        y = rect.center().y()
        painter.drawLine(QPointF(rect.left() + 10.0, y), QPointF(rect.left() + 30.0, y))
        painter.drawLine(QPointF(rect.right() - 30.0, y), QPointF(rect.right() - 10.0, y))
        painter.end()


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
        self._manual_stage_index: int | None = None
        self._live_tip = ""
        self._last_progress_event: dict = {}

        self.setStyleSheet("ThinkingIndicator { background: transparent; border: none; }")
        # Expanding+Preferred: 横向拉满父宽, 纵向按内容自适应
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(280)  # 防被 splitter 挤太窄, 但能继续 wrap
        self.setMaximumWidth(860)

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 18)
        v.setSpacing(7)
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

        v.addWidget(_PixelLabel("DEBRIEF PREP", scale=1, color=_NODE_DIM), 0, Qt.AlignmentFlag.AlignCenter)

        self._title_label = _full_width(QLabel("AI 思考中"))
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 640; background: transparent;"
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
            f"color: {theme.FG_DIM}; font-size: 11px; background: transparent;"
        )
        v.addWidget(self._subtitle_label)

        self._tip_field = _TipSourceField()
        self._tip_label = self._tip_field.label
        v.addWidget(self._tip_field)

        self._elapsed_label = _full_width(QLabel("已等待: 0 秒"))
        self._elapsed_label.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; padding-top: 2px; background: transparent;"
        )
        v.addWidget(self._elapsed_label)

        # 动画 timer (点循环) — 250ms
        self._dots_timer = QTimer(self)
        self._dots_timer.setInterval(420)
        self._dots_timer.timeout.connect(self._tick_dots)

        # 计时 timer (秒) — 1000ms
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._tick_elapsed)

    def uses_source_ports(self) -> bool:
        return True

    def uses_generation_black_field(self) -> bool:
        return True

    def uses_generation_motion_accents(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_quiet_focus_field(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_black_field(painter, rect, fill_alpha=0, frame_alpha=5, signal_alpha=5)
        paint_black_field_lumen(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            self._phase + 0.19,
            tone="#D6E8EE",
            intensity=0.16,
            upper_bias=0.18,
        )
        field = rect.adjusted(10, 10, -10, -10)
        _paint_motion_specks(painter, field, self._phase, density=6, alpha=5)
        paint_twinkling_star_specks(
            painter,
            field.adjusted(16.0, 14.0, -16.0, -14.0),
            self._phase + 0.05,
            density=8,
            tone="#D6E8EE",
            signal_alpha=2,
        )
        if rect.width() >= 420 and rect.height() >= 240:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 92, rect.top() + 26, 36, 28),
                self._phase + 0.08,
                tone=_NODE_MID,
                alpha=2,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.left() + 42, rect.bottom() - 64, 28, 22),
                1.0 - self._phase * 0.72,
                tone=_NODE_DIM,
                alpha=1,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(
                    rect.left() + rect.width() * 0.62,
                    rect.top() + rect.height() * 0.69,
                    20.0,
                    16.0,
                ),
                self._phase + 0.36,
                tone="#D6E8EE",
                alpha=1,
            )
        painter.end()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._stage_rail.set_phase(self._phase)
        self._signal_core.set_phase(self._phase)
        self.update()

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
        self._title_label.setText(spec["title"])
        self._subtitle_label.setText(spec["subtitle"])
        self._tips = list(spec["tips"])
        self._stages = list(spec.get("stages", []))
        self._manual_stage_index = None
        self._live_tip = ""
        self._last_progress_event = {}
        self._start_ts = start_ts
        if start_ts is not None:
            self._elapsed = max(0, int(time.time() - start_ts))
        else:
            self._elapsed = 0
        self._dots = 0
        self.set_animation_phase(0.0)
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

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        self._last_progress_event = dict(event)
        title = str(event.get("title") or "").strip()
        message = str(event.get("message") or "").strip()
        model = str(event.get("model") or "").strip()
        chars = event.get("chars")
        queue = event.get("queue")
        if title:
            self._title_label.setText(title)
        if model:
            suffix = f" · {chars} chars" if isinstance(chars, int) and chars > 0 else ""
            self._subtitle_label.setText(f"{model}{suffix}")
        if message:
            self._live_tip = message
            self._tip_label.setText(message)
        if isinstance(queue, (list, tuple)):
            self._signal_core.set_realtime_queue(
                queue,
                chars=chars if isinstance(chars, int) else None,
            )
            labels = [
                str(row.get("label") or "").strip()
                for row in queue
                if isinstance(row, dict) and str(row.get("label") or "").strip()
            ]
            if labels:
                self._stages = labels
        elif isinstance(chars, int):
            self._signal_core.set_realtime_chars(chars)
        if isinstance(event.get("scores"), dict):
            self._signal_core.set_scores(event["scores"])
        if event.get("active_index") is not None:
            try:
                self._manual_stage_index = int(event["active_index"])
            except (TypeError, ValueError):
                self._manual_stage_index = None
        self._update_stage_rail()
        self.update()
        accessible = title or "DeepSeek 后台进度"
        if message:
            accessible = f"{accessible}; {message}"
        self.setAccessibleDescription(accessible)

    def current_generation_progress(self) -> dict:
        return dict(self._last_progress_event)

    def _tick_dots(self) -> None:
        self._dots = (self._dots + 1) % 4
        self.set_animation_phase(self._phase + 0.035)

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
        if self._manual_stage_index is None:
            active = _stage_index_for_elapsed(self._elapsed, self._stages, self._tips)
        else:
            active = max(0, min(max(0, len(self._stages) - 1), self._manual_stage_index))
        self._stage_rail.set_state(self._stages, active, self._elapsed)

    def _apply_tip(self) -> None:
        """根据 elapsed 找到当前应该显示的 tip."""
        if self._live_tip:
            self._tip_label.setText(self._live_tip)
            return
        target = -1
        for i, (threshold, _) in enumerate(self._tips):
            if self._elapsed >= threshold:
                target = i
        if target != self._current_tip_idx and target >= 0:
            self._current_tip_idx = target
            self._tip_label.setText(self._tips[target][1])

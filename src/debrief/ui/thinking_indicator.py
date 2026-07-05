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

import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme
from .debt_map import DebtMapWidget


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
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.46, _alpha(theme.DEBT_PRIMARY, 17))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 23), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        title_font = QFont()
        title_font.setPointSize(8)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 8, rect.width() - 24, 14),
            Qt.AlignmentFlag.AlignLeft,
            "生成链路",
        )

        meta_font = QFont()
        meta_font.setPointSize(7)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 22, rect.width() - 24, 14),
            Qt.AlignmentFlag.AlignLeft,
            f"{len(self._stages) or 0} 阶段 · 已等待 {self._elapsed} 秒",
        )

        plot = rect.adjusted(15, 42, -15, -11)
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
        painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 86), 1.8))
        painter.drawLine(QPointF(left, y), QPointF(progress_right, y))

        if len(points) > 1:
            pulse_x = left + (progress_right - left) * self._phase
            painter.setPen(QPen(_alpha(theme.ACCENT, 78), 1.5))
            painter.drawLine(QPointF(max(left, pulse_x - rect.width() * 0.08), y), QPointF(pulse_x, y))

        for index, (label, point) in enumerate(zip(stages, points)):
            if index < self._active_index:
                tone = theme.STATUS_MASTERED
            elif index == self._active_index:
                tone = theme.ACCENT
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
        material.setColorAt(0.42, _alpha(theme.DEBT_PRIMARY, 24))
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
        glow.setColorAt(0.5, _alpha(theme.ACCENT, 32))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRoundedRect(beam, theme.RADIUS_LG, theme.RADIUS_LG)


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
            f"ThinkingIndicator {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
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

        self._repair_map = DebtMapWidget({}, compact=False)
        self._repair_map.setMinimumHeight(156)
        v.addWidget(self._repair_map)

        self._repair_map_compact = DebtMapWidget({}, compact=True)
        v.addWidget(self._repair_map_compact)

        self._stage_rail = _GenerationStageRail()
        v.addWidget(self._stage_rail)

        # 兼容旧 emoji preset, 通常隐藏; 主视觉由修复图谱承担.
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
            f"color: {theme.ACCENT}; font-size: 16px; font-weight: 700; "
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
            f"QFrame {{ background: {theme.BG_ELEVATED}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-left: 3px solid {theme.ACCENT}; "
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
        if preset == "grade":
            self._repair_map.hide()
            self._repair_map_compact.set_scores(scores)
            self._repair_map_compact.show()
        else:
            self._repair_map.set_scores(scores)
            self._repair_map.show()
            self._repair_map_compact.hide()
        emoji = spec.get("emoji", "")
        if emoji:
            # 老路径兼容: 如果 preset 显式给 emoji 文字, 显示在图谱下方.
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

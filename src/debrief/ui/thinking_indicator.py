"""通用「AI 思考中」指示器 — 带动画点 + 计时 + 阶段性提示.

用于慢调用场景 (DeepSeek v4-pro 推理一次要几十秒到几分钟):
- 课程骨架生成 (~3-5 min)
- 单节课详情生成 (~1-2 min)
- 例题判分 (~30-60s)

体验设计:
- 顶部 emoji + 主标题, 让用户知道在干啥
- 动画 3 点循环 . .. ..., 看见"心跳"就知道软件没死
- elapsed 秒数, 让用户对耗时有数
- 每 30s / 60s / 120s 切换不同的"安心话术", 防止焦虑
- 超过 typical 时间, 切到"可能要久一点"语气
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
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
        "tips": [
            (0,  "在看你的答案..."),
            (10, "在对比预期输出..."),
            (20, "在想怎么给你反馈"),
        ],
    },
}


class ThinkingIndicator(QFrame):
    """一个可复用的「思考中」指示器. 调 start(preset) 开始, stop() 结束."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._elapsed = 0
        # start_ts: 若给了 worker.start_ts, elapsed 跟着 worker 真实 start 走;
        # 否则按 widget 创建时间起 (老逻辑兜底)
        self._start_ts: float | None = None
        self._dots = 0
        self._preset = "skeleton"
        self._tips: list[tuple[int, str]] = []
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

        # 兼容旧 emoji preset, 通常隐藏; 主视觉由修复星图承担.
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
            # 老路径兼容: 如果 preset 显式给 emoji 文字, 显示在星图下方.
            self._emoji_label.clear()
            self._emoji_label.setText(emoji)
            self._emoji_label.show()
        else:
            self._emoji_label.hide()
        self._title_label.setText(spec["title"])
        self._subtitle_label.setText(spec["subtitle"])
        self._tips = list(spec["tips"])
        self._start_ts = start_ts
        if start_ts is not None:
            self._elapsed = max(0, int(time.time() - start_ts))
        else:
            self._elapsed = 0
        self._dots = 0
        self._current_tip_idx = -1
        self._dots_label.setText(".")
        self._update_elapsed_label()
        self._apply_tip()
        if not self._dots_timer.isActive():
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
        self._dots_label.setText("." * max(1, self._dots))

    def _tick_elapsed(self) -> None:
        if self._start_ts is not None:
            # 实时算: 跨 widget 重建也能拿到真实已耗时
            self._elapsed = max(0, int(time.time() - self._start_ts))
        else:
            self._elapsed += 1
        self._update_elapsed_label()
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

    def _apply_tip(self) -> None:
        """根据 elapsed 找到当前应该显示的 tip."""
        target = -1
        for i, (threshold, _) in enumerate(self._tips):
            if self._elapsed >= threshold:
                target = i
        if target != self._current_tip_idx and target >= 0:
            self._current_tip_idx = target
            self._tip_label.setText(self._tips[target][1])

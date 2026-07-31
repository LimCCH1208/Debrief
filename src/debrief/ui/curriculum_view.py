"""Step 2f: 项目复盘路线 view — 左 sidebar (lesson list) + 主区 (LessonPage)."""
from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Callable
from weakref import ref

from PySide6.QtCore import (
    QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QAccessible, QAccessibleAnnouncementEvent, QAccessibleEvent, QBrush, QColor,
    QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
    QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from ..engine.curriculum_planner import Curriculum, LessonSpec
from ..engine.project_language import course_part_title
from ..engine.gameful_learning import (
    checkpoint_block_message,
    checkpoint_progress,
    current_quest_brief,
    daily_quest_signal,
    lesson_concept_label,
    lesson_settlement_beat,
    lesson_story_beat,
    micro_goal_for,
    quest_beat_for_grade,
    review_settlement_beat,
)
from ..core.model_catalog import model_display_name
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .icon_loader import load_icon
from .lesson_page import LessonPage
from .onboarding_overlay import OnboardingOverlay, has_seen
from .pixel_title import apply_pixel_title
from .visual_helpers import (
    bump_explicit_font_sizes,
    paint_black_field_lumen,
    paint_micro_scene_accents,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_NODE_STATE_STYLE = {
    "locked-risk": ("待解锁", "LOCK", "#626A70"),
    "available": ("可开始", "OPEN", "#8A918D"),
    "observing": ("观察中", "OBS", "#9CAAA8"),
    "predicting": ("预测中", "PRE", "#BAC2BF"),
    "validating": ("验证中", "RUN", "#E2E9EC"),
    "repairing": ("修复中", "FIX", "#FFB45C"),
    "verified": ("已验证", "PASS", "#89B4A5"),
    "archived": ("已归档", "DONE", "#93AAA6"),
    "review_due": ("待复习", "REV", "#9FB8C7"),
}

_QUEST_CHAPTER_PALETTES = {
    1: ("#9CAAA8", "#29312F", "#B7AA84"),
    2: ("#89B4A5", "#29413D", "#B89B92"),
    3: ("#B7AA84", "#4B4037", "#9FB8C7"),
    4: ("#AAA4BC", "#3D3A48", "#B7AA84"),
}

_COURSE_ACCENT = "#A6AAA3"
_CURRICULUM_AMBIENT_INTERVAL_MS = 800
_TEACHING_COMPLETE_BEATS = frozenset({
    "checkpoint_ready",
    "waiting_model_grade",
    "validating",
    "grading_interrupted",
    "checkpoint_clear",
    "repairing",
    "lesson_complete",
})


def _tone(color: str | QColor, alpha: int) -> QColor:
    value = QColor(color)
    value.setAlpha(max(0, min(255, int(alpha))))
    return value


def _quest_chapter_palette(part: int) -> tuple[str, str, str]:
    return _QUEST_CHAPTER_PALETTES.get(
        max(1, int(part or 1)),
        _QUEST_CHAPTER_PALETTES[((max(1, int(part or 1)) - 1) % 4) + 1],
    )


def _quest_beat_palette(tone: str) -> tuple[str, str, str]:
    return {
        "success": ("#A8B3AD", "#252925", "#B7AA84"),
        "bright": ("#B8C0BC", "#292C29", "#B7AA84"),
        "repair": ("#B7AA84", "#2B2924", "#9EA7A2"),
        "focus": ("#A6AAA3", "#252725", "#B7AA84"),
    }.get(str(tone or "focus"), ("#A6AAA3", "#252725", "#B7AA84"))


def _quest_eyebrow_text(value: str) -> str:
    text = str(value or "").strip()
    if text.startswith("MISSION ") and "/" in text:
        position, total = text.removeprefix("MISSION ").split("/", 1)
        try:
            return f"第 {int(position)} / {int(total)} 关"
        except ValueError:
            return text
    return {
        "MISSION COMPLETE": "本关完成",
        "EVIDENCE LOCKED": "证据已确认",
        "REVIEW COMPLETE": "复习完成",
    }.get(text, text)


class _PathElideLabel(QLabel):
    """Keep both ends of a project path visible without expanding the top bar."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def fullText(self) -> str:
        return self._full_text

    def setText(self, text: str) -> None:
        self._full_text = str(text or "")
        self.setToolTip(self._full_text)
        self.setAccessibleDescription(self._full_text)
        self._refresh_elision()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh_elision()

    def _refresh_elision(self) -> None:
        available = max(0, self.contentsRect().width())
        rendered = self._full_text
        if available:
            rendered = QFontMetrics(self.font()).elidedText(
                self._full_text,
                Qt.TextElideMode.ElideMiddle,
                available,
            )
        QLabel.setText(self, rendered)


def _quest_stage_label(value: str) -> str:
    return {
        "OBSERVE": "观察",
        "PREDICT": "预测",
        "VERIFY": "验证",
        "EVIDENCE": "代码证据",
        "CONCEPT": "概念理解",
        "MASTERY": "掌握结果",
        "TRANSFER": "迁移验证",
        "NEXT ROUTE": "下一关",
        "RECALL": "主动回忆",
        "NEXT REVIEW": "下次复习",
    }.get(str(value or ""), str(value or ""))


def _exercise_chain_complete(exercises: list) -> bool:
    return checkpoint_progress(exercises).complete


class _LearningGuideCue(QFrame):
    """Low-power teaching signal driven by real lesson events."""

    _EXPRESSION_LABELS = {
        "focused": "专注",
        "calm": "已保存",
        "thinking": "思考中",
        "curious": "找证据",
        "steady": "继续",
        "bright": "正确",
        "proud": "已掌握",
        "synced": "已同步",
        "celebrate": "已完成",
    }

    _EVENT_MOTION = {
        "lesson_opened": "observe",
        "answer_submitted": "challenge",
        "answer_wrong": "reframe",
        "answer_partial": "reframe",
        "answer_correct": "confirm",
        "repair_completed": "confirm",
        "part_completed": "part_complete",
        "surprise_praise": "part_complete",
        "model_updated": "confirm",
        "model_applying": "challenge",
        "model_applied": "confirm",
        "model_apply_error": "reframe",
        "model_waiting": "observe",
        "source_refreshed": "confirm",
    }

    _EVENT_EXPRESSION = {
        "lesson_opened": "focused",
        "answer_submitted": "thinking",
        "answer_wrong": "curious",
        "answer_partial": "steady",
        "answer_correct": "bright",
        "repair_completed": "proud",
        "part_completed": "celebrate",
        "surprise_praise": "celebrate",
        "model_updated": "calm",
        "model_applying": "thinking",
        "model_applied": "synced",
        "model_apply_error": "steady",
        "model_waiting": "calm",
        "source_refreshed": "synced",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._compact = False
        self._motion = "idle"
        self._expression = "focused"
        self._message = "从当前代码证据开始：先理解行为，再亲手验证。"
        self._progress = 1.0
        self._ambient_phase = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(1800)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._set_progress)
        self.setMinimumHeight(124)
        self.setMaximumHeight(124)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("debrief 教学提示")
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        return QSize(720, 52 if self._compact else 124)

    def set_compact(self, compact: bool) -> None:
        next_compact = bool(compact)
        if next_compact == self._compact:
            return
        self._compact = next_compact
        height = 52 if self._compact else 124
        self.setMinimumHeight(height)
        self.setMaximumHeight(height)
        self.updateGeometry()
        self.update()

    def is_compact(self) -> bool:
        return self._compact

    def play_event(self, event: str, message: str = "") -> None:
        self._motion = self._EVENT_MOTION.get(event, "observe")
        self._expression = self._EVENT_EXPRESSION.get(event, "focused")
        self._message = (message or self._default_message(event)).strip()
        self._animation.stop()
        if theme.reduce_motion_enabled():
            self._progress = 1.0
        else:
            self._progress = 0.0
            self._animation.setStartValue(0.0)
            self._animation.setEndValue(1.0)
            self._animation.start()
        expression = self._EXPRESSION_LABELS.get(self._expression, "FOCUS")
        self.setAccessibleDescription(f"{expression}; {self._message}")
        self.setToolTip(self._message)
        if QAccessible.isActive():
            announcement = QAccessibleAnnouncementEvent(
                self, self._message,
            )
            announcement.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
            QAccessible.updateAccessibility(announcement)
        self.update()

    def _default_message(self, event: str) -> str:
        return {
            "lesson_opened": "这一关只解决一个问题。先看真实代码，再预测它会发生什么。",
            "answer_submitted": "答案已绑定到当前证据，正在核对行为与原因。",
            "answer_wrong": "先别重来。找到第一个不一致的证据，把问题缩小一半。",
            "answer_partial": "方向已经对了。补上因果关系，再用一次最小验证收口。",
            "answer_correct": "验证通过。你不只是记住了答案，而是能从证据推出它。",
            "repair_completed": "修复完成，这个断点已经变成可复用的理解。",
            "part_completed": "这一段路线已完成，新的知识分支已经解锁。",
            "surprise_praise": "这次推理非常漂亮：证据、解释和验证完全对齐。",
            "model_updated": "新模型已接入；现有课程保持不变，应用后才会重新编排整条路线。",
            "model_applying": "正在用新模型重新编排课程，项目证据和学习记录不会丢失。",
            "model_applied": "新模型已经完成课程编排，接下来从当前可用关卡继续。",
            "model_apply_error": "新模型暂时没有完成编排。课程仍然保留，可以直接重试。",
            "model_waiting": "当前进度已经保存。选择复盘模型后，会从这里继续。",
            "source_refreshed": "项目代码已经更新，课程路线已按最新证据重新编排。",
        }.get(event, "沿当前证据继续，下一步只做一件事。")

    def _set_progress(self, value) -> None:
        self._progress = max(0.0, min(1.0, float(value or 0.0)))
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._ambient_phase) < 0.001:
            return
        self._ambient_phase = next_phase
        self.update()

    def uses_event_driven_motion(self) -> bool:
        return True

    def uses_continuous_animation(self) -> bool:
        return True

    def uses_shared_low_power_clock(self) -> bool:
        return True

    def stop_animation(self) -> None:
        self._animation.stop()
        self._progress = 1.0
        self.update()

    def uses_expression_states(self) -> bool:
        return True

    def shows_complete_dialogue(self) -> bool:
        return True

    def dialogue_text_rect(self) -> QRectF:
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        dialogue = QRectF(rect.left() + 104, rect.top() + 5, rect.width() - 108, rect.height() - 10)
        return QRectF(
            dialogue.left() + 10,
            dialogue.top() + 20,
            dialogue.width() - 20,
            dialogue.height() - 22,
        )

    def _motion_pose(self) -> tuple[float, float, float, float]:
        """Return one-shot deltas for the current learning event."""
        progress = max(0.0, min(1.0, self._progress))
        pulse = math.sin(progress * math.pi)
        settle = math.sin(progress * math.tau) * (1.0 - progress)
        direction = -1.0 if self._motion in {"observe", "challenge", "reframe"} else 1.0

        ambient = 0.0 if theme.reduce_motion_enabled() else math.sin(self._ambient_phase * math.tau)
        breath = 0.0 if theme.reduce_motion_enabled() else (1.0 - math.cos(self._ambient_phase * math.tau)) * 0.5
        ambient_shift = ambient * 2.2
        ambient_lift = -2.4 * breath
        ambient_scale = 1.0 + breath * 0.026
        ambient_angle = ambient * 0.65

        if self._motion in {"confirm", "part_complete"}:
            event_pose = (
                direction * (5.0 * pulse + 4.0 * settle),
                -7.0 * pulse,
                1.0 + 0.12 * pulse,
                direction * (2.8 * pulse + 2.2 * settle),
            )
        elif self._motion in {"reframe", "compress"}:
            event_pose = (
                direction * (14.0 * pulse + 7.0 * settle),
                -5.0 * pulse,
                1.0 + 0.075 * pulse,
                direction * (7.0 * settle + 1.5 * pulse),
            )
        elif self._motion in {"challenge", "next_step"}:
            event_pose = (
                direction * (12.0 * pulse + 4.0 * settle),
                -8.0 * pulse,
                1.0 + 0.12 * pulse,
                direction * (4.5 * settle + 1.2 * pulse),
            )
        elif self._motion in {"observe", "inspect"}:
            event_pose = (
                direction * (8.0 * pulse + 3.0 * settle),
                -4.0 * pulse,
                1.0 + 0.065 * pulse,
                direction * (5.5 * settle + 0.8 * pulse),
            )
        else:
            event_pose = (0.0, 0.0, 1.0, 0.0)
        return (
            event_pose[0] + ambient_shift,
            event_pose[1] + ambient_lift,
            event_pose[2] * ambient_scale,
            event_pose[3] + ambient_angle,
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor(_COURSE_ACCENT)
        pulse = math.sin(self._progress * math.pi)
        shift, lift, scale, angle = self._motion_pose()

        dialogue = QRectF(rect.left() + 104, rect.top() + 5, rect.width() - 108, rect.height() - 10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.WORKSPACE_PANEL))
        painter.drawRect(dialogue)
        field = QLinearGradient(dialogue.topLeft(), dialogue.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 8))
        field.setColorAt(0.55, QColor(accent.red(), accent.green(), accent.blue(), 8))
        field.setColorAt(1.0, QColor(0, 0, 0, 18))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.7))
        painter.setBrush(QBrush(field))
        painter.drawRect(dialogue)
        signal_rect = QRectF(rect.left() + 6, rect.top() + 8, 88, rect.height() - 16)
        center = signal_rect.center() + QPointF(shift * 0.18, lift * 0.15)
        painter.save()
        painter.translate(center)
        painter.rotate(angle * 0.35)
        painter.scale(scale, scale)
        points = (
            QPointF(-30, 24), QPointF(-21, -18), QPointF(-2, 8),
            QPointF(14, -28), QPointF(31, 18), QPointF(35, -8),
        )
        links = ((0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (2, 4), (2, 5), (3, 5), (4, 5))
        for start, end in links:
            path = QPainterPath(points[start])
            control = (points[start] + points[end]) * 0.5 + QPointF(0, (start - end) * 2.5)
            path.quadTo(control, points[end])
            painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 50), 0.7))
            painter.drawPath(path)
        for index, point in enumerate(points):
            active = index <= int(self._progress * (len(points) - 1))
            tone = QColor(accent if active else QColor(theme.FG_FAINT))
            tone.setAlpha(210 if active else 54)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            size = 4.5 if active else 3.0
            painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
        painter.restore()

        if 0.0 < self._progress < 1.0:
            sweep_x = dialogue.left() + dialogue.width() * self._progress
            sweep = QLinearGradient(sweep_x - 72.0, 0.0, sweep_x + 72.0, 0.0)
            sweep.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            sweep.setColorAt(0.5, QColor(accent.red(), accent.green(), accent.blue(), int(42 * pulse)))
            sweep.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            painter.fillRect(QRectF(dialogue.left(), dialogue.top(), dialogue.width(), 1.2), sweep)

        painter.setFont(_ui_font(9, QFont.Weight.DemiBold))
        painter.setPen(accent)
        painter.drawText(
            QRectF(dialogue.left() + 10, dialogue.top() + 5, 88, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "本关目标",
        )
        expression_label = self._EXPRESSION_LABELS.get(self._expression, "专注")
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(dialogue.right() - 58, dialogue.top() + 5, 48, 16),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            expression_label,
        )
        font = painter.font()
        font.setPointSize(12)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG))
        painter.drawText(
            self.dialogue_text_rect(),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self._message,
        )
        painter.end()


def _path_name(path: Path | None) -> str:
    if path is None:
        return "等待项目"
    return path.name or str(path)


def _elide_middle(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    keep = max(4, (limit - 1) // 2)
    return f"{text[:keep]}…{text[-keep:]}"


class _ProjectHandoffRail(QFrame):
    """Persistent project-switching path in the replay route view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_path: Path | None = None
        self._previous_path: Path | None = None
        self._next_step = "等待路线"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(84)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(340, 60)
        self.setMaximumHeight(64)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.setAccessibleName("项目复盘路线交接源线")
        self.setToolTip("上一项目、当前复盘路线和学习视图的交接状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(540, 62)

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def set_paths(self, current_path: Path | str | None, previous_path: Path | str | None = None) -> None:
        current = Path(current_path) if current_path else None
        previous = Path(previous_path) if previous_path else None
        if previous is None and self._current_path and current and self._current_path != current:
            previous = self._current_path
        elif previous is None and self._current_path == current:
            previous = self._previous_path
        self._current_path = current
        self._previous_path = previous
        self._sync_accessible_copy()
        self.update()

    def set_next_step(self, next_step: str) -> None:
        self._next_step = (next_step or "等待路线").strip()
        self._sync_accessible_copy()
        self.update()

    def _sync_accessible_copy(self) -> None:
        current = self._current_path
        previous = self._previous_path
        current_name = _path_name(current)
        previous_name = _path_name(previous) if previous else "项目记忆"
        self.setAccessibleDescription(
            f"上一项目 {previous_name}；当前课程 {current_name}；下一步 {self._next_step}"
        )
        self.setToolTip(
            f"上一项目: {previous_name}\n当前课程: {current_name}\n下一步: {self._next_step}"
        )

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            return
        self._phase = (self._phase + 0.032) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    @staticmethod
    def _display_value(
        value: str,
        *,
        available_width: float,
        active: bool,
    ) -> tuple[str, float]:
        value_width = (
            min(220.0, max(160.0, available_width * 0.46))
            if active
            else min(112.0, max(96.0, available_width * 0.24))
        )
        value_font = _mono_font(
            10,
            QFont.Weight.DemiBold if active else QFont.Weight.Normal,
        )
        return (
            QFontMetrics(value_font).elidedText(
                value,
                Qt.TextElideMode.ElideMiddle,
                max(1, int(value_width)),
            ),
            value_width,
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        _paint_source_route_surface(painter, rect, fill_alpha=3, edge_alpha=10)

        left = QPointF(rect.left() + rect.width() * 0.18, rect.center().y() + 2)
        mid = QPointF(rect.center().x(), rect.center().y() + 2)
        right = QPointF(rect.right() - rect.width() * 0.18, rect.center().y() + 2)
        nodes = [
            ("项目", _path_name(self._previous_path) if self._previous_path else "项目记忆", left),
            ("当前课程", _path_name(self._current_path), mid),
            ("下一步", self._next_step, right),
        ]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.72))
        painter.drawLine(left, right)
        painter.setPen(QPen(QColor(243, 241, 234, 74), 0.92))
        painter.drawLine(left, mid)
        route_tone = QColor(_COURSE_ACCENT)
        route_tone.setAlpha(42)
        painter.setPen(QPen(route_tone, 0.92))
        painter.drawLine(QPointF(mid.x() + 1.5, mid.y()), right)

        for idx, (code, value, point) in enumerate(nodes):
            active = idx == 1
            size = 6.0 if active else 4.0
            node_rect = QRectF(point.x() - size / 2, point.y() - size / 2, size, size)
            painter.setBrush(QColor(_COURSE_ACCENT if active else theme.FG))
            painter.setPen(QPen(QColor(214, 232, 238, 112 if active else 58), 0.7))
            painter.drawRect(node_rect)

            painter.setFont(_ui_font(8, QFont.Weight.DemiBold if active else QFont.Weight.Normal))
            painter.setPen(QColor(255, 255, 255, 128 if active else 72))
            painter.drawText(
                QRectF(point.x() - 42, rect.top() + 2, 84, 16),
                Qt.AlignmentFlag.AlignCenter,
                code,
            )
            value_font = _mono_font(
                10,
                QFont.Weight.DemiBold if active else QFont.Weight.Normal,
            )
            painter.setFont(value_font)
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            value_text, value_width = self._display_value(
                value,
                available_width=rect.width(),
                active=active,
            )
            painter.drawText(
                QRectF(
                    point.x() - value_width / 2,
                    point.y() + 8,
                    value_width,
                    14,
                ),
                Qt.AlignmentFlag.AlignCenter,
                value_text,
            )
        painter.end()


def _color(color: str | QColor, alpha: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, alpha)))
    return qcolor


def _mono_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(list(theme.FONT_MONO_FAMILIES))
    font.setPointSize(point_size)
    font.setWeight(weight)
    return font


def _ui_font(point_size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    families = [name.strip().strip('"') for name in theme.FONT_UI.split(",")]
    if families and families[0]:
        font.setFamily(families[0])
    font.setPointSize(point_size)
    font.setWeight(weight)
    return font


def _paint_source_route_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 7,
    edge_alpha: int = 15,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(108 if active else 58)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    source_layer = QLinearGradient(rect.topLeft(), rect.bottomRight())
    source_layer.setColorAt(0.0, QColor(255, 255, 255, min(7, fill_alpha + (2 if active else 1))))
    source_layer.setColorAt(0.48, QColor(255, 255, 255, max(1, fill_alpha // 4)))
    source_layer.setColorAt(1.0, QColor(0, 0, 0, 18 if active else 10))
    painter.setBrush(QBrush(source_layer))
    painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (3 if active else 0)), 0.46))
    painter.drawRect(rect)
    _paint_source_scan_spine(painter, rect, signal_alpha=max(2, edge_alpha - 4 + (3 if active else 0)))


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
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(1, signal_alpha // 4)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 5)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.38))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(2, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(1, signal_alpha // 3)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 0.56, max(1.0, rect.height() - 26))
    )


def _paint_signal_pixel(painter: QPainter, center: QPointF, size: float, color: QColor) -> None:
    pixel = QRectF(center.x() - size / 2, center.y() - size / 2, size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 44))
    painter.drawRect(pixel.translated(0.8, 1.1))
    painter.setBrush(color)
    painter.drawRect(pixel)
    painter.setPen(QPen(_color(theme.FG, min(86, color.alpha() + 14)), 0.38))
    painter.drawLine(pixel.topLeft(), pixel.topRight())
    painter.drawLine(pixel.bottomLeft(), pixel.bottomRight())


def _paint_corner_brackets(
    painter: QPainter,
    rect: QRectF,
    *,
    color: str | QColor = theme.FG_DIM,
    alpha: int = 74,
    span: float = 16.0,
    inset: float = 6.0,
) -> None:
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(_color(color, alpha), 0.66)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    painter.setPen(pen)
    left = rect.left() + inset
    right = rect.right() - inset
    top = rect.top() + inset
    bottom = rect.bottom() - inset
    for sx, ex, y in (
        (left, left + span, top),
        (right, right - span, top),
        (left, left + span, bottom),
        (right, right - span, bottom),
    ):
        painter.drawLine(QPointF(sx, y), QPointF(ex, y))
    for x, sy, ey in (
        (left, top, top + span),
        (right, top, top + span),
        (left, bottom, bottom - span),
        (right, bottom, bottom - span),
    ):
        painter.drawLine(QPointF(x, sy), QPointF(x, ey))
    painter.restore()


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
    body.setColorAt(0.0, QColor(255, 255, 255, 20 if active else 8))
    body.setColorAt(0.50, _color(qtone, 38 if active else 18))
    body.setColorAt(1.0, QColor(0, 0, 0, 132))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, 74))
    painter.drawRect(rect.translated(1.0, 1.5).adjusted(-1.8, -1.8, 1.8, 1.8))
    painter.setBrush(QBrush(body))
    painter.setPen(QPen(_color(qtone, 136 if active else 72), 0.86))
    painter.drawRect(rect)

    corner = min(size * 0.34, 4.8)
    painter.setPen(QPen(_color(theme.FG if active else qtone, 164 if active else 76), 0.72))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(corner, 0))
    painter.drawLine(rect.topLeft(), rect.topLeft() + QPointF(0, corner))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(-corner, 0))
    painter.drawLine(rect.topRight(), rect.topRight() + QPointF(0, corner))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(corner, 0))
    painter.drawLine(rect.bottomLeft(), rect.bottomLeft() + QPointF(0, -corner))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(-corner, 0))
    painter.drawLine(rect.bottomRight(), rect.bottomRight() + QPointF(0, -corner))

    if active:
        _paint_signal_pixel(painter, center, max(2.2, size * 0.20), _color(theme.FG, 176))


def _paint_lesson_waypoint_lane(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    active: bool,
    concept_count: int,
    evidence_count: int,
) -> None:
    if rect.width() < 210 or rect.height() < 40:
        return
    lane_left = rect.left() + 82.0
    lane_right = rect.right() - 82.0
    if lane_right - lane_left < 94:
        return
    lane_y = rect.bottom() - 27.0

    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    line = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    line.setColorAt(0.0, QColor(255, 255, 255, 0))
    line.setColorAt(0.24, QColor(246, 248, 250, 14 if active else 4))
    line.setColorAt(0.66, QColor(186, 224, 244, 14 if active else 3))
    line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(line), 0.46))
    painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
    if not active:
        painter.restore()
        return

    labels = ("证据", "概念", "验证")
    weights = (max(1, evidence_count), max(1, concept_count), 1)
    font = _mono_font(7, QFont.Weight.DemiBold)
    painter.setFont(font)
    for index, label in enumerate(labels):
        x = lane_left + (lane_right - lane_left) * (index + 1) / (len(labels) + 1)
        pulse = (1 + math.sin(phase * math.tau + index * 0.82)) / 2
        hot = active or weights[index] > 1
        alpha = int((42 if hot else 24) + pulse * (28 if active else 10))
        painter.setPen(QPen(QColor(246, 248, 250, 28 if active else 14), 0.36))
        painter.drawLine(QPointF(x, lane_y - 4.5), QPointF(x, lane_y + 4.5))
        _paint_signal_pixel(painter, QPointF(x, lane_y), 1.9 if hot else 1.5, QColor(246, 248, 250, alpha))
        painter.setPen(QColor(246, 248, 250, 60 if active else 34))
        painter.drawText(
            QRectF(x - 18.0, lane_y + 3.2, 36.0, 11.0),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )

    packet_x = lane_left + (lane_right - lane_left) * ((phase * 0.72 + 0.18) % 1.0)
    packet = QLinearGradient(QPointF(packet_x - 24.0, lane_y), QPointF(packet_x + 9.0, lane_y))
    packet.setColorAt(0.0, QColor(255, 255, 255, 0))
    packet.setColorAt(0.72, QColor(214, 232, 238, 34 if active else 16))
    packet.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(packet), 0.50))
    painter.drawLine(QPointF(max(lane_left, packet_x - 24.0), lane_y), QPointF(min(lane_right, packet_x + 9.0), lane_y))
    painter.restore()


def _paint_progress_waypoint_lattice(
    painter: QPainter,
    rect: QRectF,
    ratio: float,
    phase: float,
) -> None:
    lane = QRectF(rect.left() + 16.0, rect.bottom() - 18.0, rect.width() - 32.0, 9.0)
    if lane.width() < 80:
        return
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    base = QLinearGradient(QPointF(lane.left(), lane.center().y()), QPointF(lane.right(), lane.center().y()))
    base.setColorAt(0.0, QColor(255, 255, 255, 0))
    base.setColorAt(0.28, QColor(246, 248, 250, 12))
    base.setColorAt(0.70, QColor(186, 224, 244, 10))
    base.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(base), 0.42))
    painter.drawLine(QPointF(lane.left(), lane.center().y()), QPointF(lane.right(), lane.center().y()))

    for index in range(5):
        t = index / 4
        x = lane.left() + lane.width() * t
        completed = t <= ratio + 0.001
        pulse = (1 + math.sin(phase * math.tau + index * 0.58)) / 2
        size = 2.8 if completed else 1.8
        alpha = int((82 if completed else 28) + pulse * (22 if completed else 8))
        _paint_signal_pixel(painter, QPointF(x, lane.center().y()), size, QColor(246, 248, 250, alpha))
    painter.restore()


def _status_code(status: str) -> str:
    return {
        "completed": "READ",
        "current": "LIVE",
        "pending": "TODO",
    }.get(status, "NODE")


class _LessonProgressRail(QFrame):
    """Source-route progress rail for the always-visible curriculum top bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._minimum = 0
        self._maximum = 100
        self._value = 0
        self._format = "0/0"
        self._state_code = ""
        self._phase = 0.0
        self.setMinimumSize(192, 44)
        self.setMaximumWidth(232)
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        return QSize(218, 46)

    def minimum(self) -> int:
        return self._minimum

    def maximum(self) -> int:
        return self._maximum

    def value(self) -> int:
        return self._value

    def format(self) -> str:
        return self._format

    def setMaximum(self, value: int) -> None:  # noqa: N802 - Qt-compatible local API
        self._maximum = max(self._minimum + 1, int(value or 1))
        self._value = max(self._minimum, min(self._maximum, self._value))
        self.update()

    def setValue(self, value: int) -> None:  # noqa: N802 - Qt-compatible local API
        self._value = max(self._minimum, min(self._maximum, int(value or 0)))
        self.update()

    def setFormat(self, text: str) -> None:  # noqa: N802 - Qt-compatible local API
        self._format = str(text or "")
        self.update()

    def set_state_code(self, text: str) -> None:
        self._state_code = str(text or "")
        self.update()

    def state_code(self) -> str:
        return self._state_code

    def uses_source_ports(self) -> bool:
        return True

    def uses_segment_endpoint_language(self) -> bool:
        return True

    def uses_graphite_progress_bow(self) -> bool:
        return False

    def uses_breathing_progress_signal(self) -> bool:
        return False

    def uses_progress_waypoint_lattice(self) -> bool:
        return False

    def uses_curriculum_progress_aperture(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        minimum = self.minimum()
        maximum = self.maximum()
        span = max(1, maximum - minimum)
        ratio = max(0.0, min(1.0, (self.value() - minimum) / span))
        left = rect.left() + 12.0
        right = rect.right() - 12.0
        y = rect.bottom() - 10.0
        width = max(1.0, right - left)
        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.72))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(_COURSE_ACCENT), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(left + width * ratio, y))

        count = maximum if maximum <= 8 else 4
        for idx in range(max(2, count)):
            t = idx / max(1, count - 1)
            x = left + width * t
            completed = t < ratio - 0.001
            current = abs(t - ratio) <= 0.18 / max(1, count - 1)
            tone = QColor(theme.FG if completed else _COURSE_ACCENT if current else theme.FG_FAINT)
            tone.setAlpha(170 if completed else 190 if current else 72)
            size = 4.2 if current else 3.2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))

        text = self.format() or f"{self.value()}/{maximum}"
        painter.setFont(_ui_font(9, QFont.Weight.DemiBold))
        painter.setPen(QColor(255, 255, 255, 106))
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 1, 74, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "课程进度",
        )
        painter.setFont(_mono_font(10, QFont.Weight.DemiBold))
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 76, rect.top() + 2, rect.width() - 88, 14),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            text,
        )
        painter.end()

    def _paint_progress_aperture_signal(
        self,
        painter: QPainter,
        rect: QRectF,
        ratio: float,
        phase: float,
    ) -> None:
        aperture = QRectF(rect.right() - 57.0, rect.top() + 14.0, 42.0, 17.0)
        if aperture.width() < 30.0 or aperture.height() < 12.0:
            return

        painter.save()
        breath = 0.58 + 0.42 * math.sin(phase * math.tau + ratio * 0.7) ** 2
        field = QLinearGradient(aperture.topLeft(), aperture.bottomRight())
        field.setColorAt(0.0, QColor(246, 248, 250, 2 + int(breath * 2)))
        field.setColorAt(0.50, QColor(214, 232, 238, 4 + int(breath * 2)))
        field.setColorAt(1.0, QColor(0, 0, 0, 32))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(aperture)

        frame = aperture.adjusted(4.0, 3.0, -4.0, -3.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 26 + int(breath * 14)), 0.44))
        corner = 4.0
        painter.drawLine(frame.topLeft(), QPointF(frame.left() + corner, frame.top()))
        painter.drawLine(frame.topLeft(), QPointF(frame.left(), frame.top() + corner))
        painter.drawLine(QPointF(frame.right() - corner, frame.top()), frame.topRight())
        painter.drawLine(frame.topRight(), QPointF(frame.right(), frame.top() + corner))
        painter.drawLine(QPointF(frame.left(), frame.bottom() - corner), frame.bottomLeft())
        painter.drawLine(frame.bottomLeft(), QPointF(frame.left() + corner, frame.bottom()))
        painter.drawLine(QPointF(frame.right() - corner, frame.bottom()), frame.bottomRight())
        painter.drawLine(frame.bottomRight(), QPointF(frame.right(), frame.bottom() - corner))

        painter.setPen(QPen(QColor(246, 248, 250, 13), 0.36))
        painter.drawLine(QPointF(frame.left(), frame.center().y()), QPointF(frame.right(), frame.center().y()))
        painter.drawLine(QPointF(frame.center().x(), frame.top()), QPointF(frame.center().x(), frame.bottom()))

        active = QColor(246, 248, 250, 58 + int(42 * breath))
        painter.setPen(QPen(active, 0.82))
        top_ratio = min(1.0, ratio / 0.36)
        if top_ratio > 0:
            painter.drawLine(frame.topLeft(), QPointF(frame.left() + frame.width() * top_ratio, frame.top()))
        right_ratio = min(1.0, max(0.0, (ratio - 0.36) / 0.22))
        if right_ratio > 0:
            painter.drawLine(frame.topRight(), QPointF(frame.right(), frame.top() + frame.height() * right_ratio))
        bottom_ratio = min(1.0, max(0.0, (ratio - 0.58) / 0.32))
        if bottom_ratio > 0:
            painter.drawLine(frame.bottomRight(), QPointF(frame.right() - frame.width() * bottom_ratio, frame.bottom()))
        left_ratio = min(1.0, max(0.0, (ratio - 0.90) / 0.10))
        if left_ratio > 0:
            painter.drawLine(frame.bottomLeft(), QPointF(frame.left(), frame.bottom() - frame.height() * left_ratio))

        if ratio > 0:
            scan_t = min(ratio, max(0.0, ratio * ((phase * 1.7) % 1.0)))
            if scan_t <= 0.36:
                point = QPointF(frame.left() + frame.width() * (scan_t / 0.36), frame.top())
            elif scan_t <= 0.58:
                point = QPointF(frame.right(), frame.top() + frame.height() * ((scan_t - 0.36) / 0.22))
            elif scan_t <= 0.90:
                point = QPointF(frame.right() - frame.width() * ((scan_t - 0.58) / 0.32), frame.bottom())
            else:
                point = QPointF(frame.left(), frame.bottom() - frame.height() * ((scan_t - 0.90) / 0.10))
            _paint_signal_pixel(painter, point, 1.45 + breath * 0.28, QColor(214, 232, 238, 76 + int(breath * 28)))

        percent = f"{int(round(ratio * 100)):02d}"
        size = _pixel_text_size(percent, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(aperture.center().x() - size.width() / 2, aperture.center().y() - size.height() / 2),
            percent,
            scale=1,
            color=QColor(246, 248, 250, 86),
        )
        painter.restore()


_STATUS_ROW_SPEC = {
    "completed": ("已读", "#C7CDD2"),
    "current": ("当前", theme.FG),
    "pending": ("待修", theme.FG_DIM),
}


def _lesson_meta(spec: LessonSpec) -> str:
    concepts = len(getattr(spec, "concept_refs", []) or [])
    refs = len(getattr(spec, "user_code_refs", []) or [])
    minutes = max(1, int(getattr(spec, "estimated_minutes", 5) or 5))
    bits = [f"第 {getattr(spec, 'part', 1)} 部分", f"{minutes} 分钟"]
    if concepts:
        bits.append(f"{concepts} 个概念")
    if refs:
        bits.append(f"{refs} 处证据")
    return " · ".join(bits)


def _lesson_sidebar_meta(spec: LessonSpec) -> str:
    """Keep dense lesson facts readable inside the fixed-width route rail."""
    bits = _lesson_meta(spec).split(" · ")
    if len(bits) <= 2:
        return " · ".join(bits)
    return f"{' · '.join(bits[:2])}\n{' · '.join(bits[2:])}"


def _lesson_signature(spec: LessonSpec) -> tuple[str, str]:
    refs = " ".join(str(item) for item in (getattr(spec, "concept_refs", []) or []))
    text = f"{getattr(spec, 'title', '')} {refs}".lower()
    if any(token in text for token in ("class", "类", "object", "对象")):
        return ("CLS", "类结构")
    if any(token in text for token in ("loop", "for", "while", "循环", "迭代")):
        return ("LOP", "循环")
    if any(token in text for token in ("def", "function", "函数", "方法")):
        return ("FN", "函数")
    if any(token in text for token in ("route", "path", "call", "入口", "路径", "调用")):
        return ("RTE", "路径")
    if any(token in text for token in ("import", "module", "依赖", "导入")):
        return ("IMP", "导入")
    if any(token in text for token in ("test", "assert", "验证", "测试")):
        return ("TST", "测试")
    if any(token in text for token in ("review", "复盘", "archive", "归档")):
        return ("REV", "复盘")
    if any(token in text for token in ("variable", "assignment", "变量", "赋值")):
        return ("VAR", "变量")
    return ("SRC", "源码")


class _LessonNodeGlyph(QFrame):
    """Compact source-port node for one lesson in the replay route list."""

    def __init__(self, spec: LessonSpec, index: int, parent=None):
        super().__init__(parent)
        self.spec = spec
        self._index = index
        self._active = False
        self._hover = False
        self._phase = 0.0
        self._game_state = (
            "archived" if spec.status == "completed"
            else "available" if spec.status == "current"
            else "locked-risk"
        )
        self._signature_code, self._signature_label = _lesson_signature(spec)
        self.setFixedSize(54, 60)
        self.setAccessibleName(f"复盘节点 {index + 1:02d}")
        self.setAccessibleDescription(
            f"复盘节点状态: {_status_code(spec.status)}; "
            f"概念签名 {self._signature_label}; 像素状态标记; {_lesson_meta(spec)}"
        )
        self.setStyleSheet("background: transparent;")

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def set_hover(self, hover: bool) -> None:
        if self._hover != hover:
            self._hover = hover
            self.update()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def set_game_state(self, state: str) -> None:
        self._game_state = state if state in _NODE_STATE_STYLE else "available"
        self.setAccessibleDescription(
            f"复盘节点状态: {_NODE_STATE_STYLE[self._game_state][1]}; "
            f"概念签名 {self._signature_label}; 像素状态标记; {_lesson_meta(self.spec)}"
        )
        self.update()

    def uses_source_port(self) -> bool:
        return True

    def uses_lesson_signature_glyph(self) -> bool:
        return True

    def uses_lesson_route_scanner(self) -> bool:
        return False

    def uses_pixel_status_marker(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        self._paint_pixel_status_marker(painter, rect)
        painter.end()
        return

        # Legacy instrument glyph retained below for compatibility while the
        # active visual language uses the compact pixel status marker.
        status_label, tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        _ = status_label
        tone_color = QColor(tone)

        engaged = self._active or self._hover
        port = QRectF(rect.left() + 4.0, rect.top() + 4.0, rect.width() - 8.0, 40.0)
        if engaged:
            wash = QLinearGradient(port.topLeft(), port.bottomRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, 14 if self._active else 7))
            wash.setColorAt(0.42, QColor(174, 231, 255, 8 if self._active else 3))
            wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        if engaged:
            paint_twinkling_star_specks(
                painter,
                port.adjusted(7.0, 6.0, -7.0, -7.0),
                phase + self._index * 0.07,
                density=4,
                tone=tone_color,
                signal_alpha=7 if self._active else 5,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(port.right() - 19.0, port.bottom() - 19.0, 13.0, 13.0),
                phase + self._index * 0.13,
                tone=tone_color,
                alpha=6 if self._active else 4,
            )

        corner = 5.2
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 82 if self._active else 44 if self._hover else 20), 0.66))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        bus_alpha = 40 if self._active else 22 if self._hover else 11
        painter.setPen(QPen(QColor(255, 255, 255, bus_alpha), 0.54))
        painter.drawLine(QPointF(port.left() + 6.0, port.top() + 5.0), QPointF(port.right() - 6.0, port.top() + 5.0))
        painter.drawLine(QPointF(port.left() + 5.0, port.bottom() - 5.0), QPointF(port.right() - 5.0, port.bottom() - 5.0))
        if engaged:
            self._paint_route_scanner(painter, port, True, tone_color)

        concepts = min(4, len(getattr(self.spec, "concept_refs", []) or []))
        refs = min(3, len(getattr(self.spec, "user_code_refs", []) or []))
        ladder_count = max(2, min(5, concepts + refs))
        left = port.left() + 6.0
        right = port.right() - 6.0
        top = port.top() + 8.0
        bottom = port.bottom() - 8.0
        center = port.center()
        if engaged:
            painter.setPen(QPen(QColor(255, 255, 255, 18), 0.5))
            painter.drawLine(QPointF(center.x(), top - 2.0), QPointF(center.x(), bottom + 2.0))
            painter.drawLine(QPointF(left, center.y()), QPointF(right, center.y()))
            for i in range(ladder_count):
                t = i / max(1, ladder_count - 1)
                x = left + (right - left) * t
                y = top + (bottom - top) * (0.18 + 0.64 * ((i + self._index) % 2))
                painter.setPen(QPen(QColor(255, 255, 255, 22), 0.46))
                painter.drawLine(QPointF(x, top), QPointF(x, bottom))
                hot = i < max(1, concepts)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(246, 248, 250, 92 if hot and self._active else 44 if hot else 22))
                size = 2.2 if hot else 1.6
                painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        else:
            faint = QLinearGradient(QPointF(left, top), QPointF(right, bottom))
            faint.setColorAt(0.0, QColor(255, 255, 255, 0))
            faint.setColorAt(0.50, QColor(246, 248, 250, 13))
            faint.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(faint), 0.42))
            painter.drawLine(QPointF(left, bottom - 1.0), QPointF(center.x(), top + 1.5))
            painter.drawLine(QPointF(center.x(), top + 1.5), QPointF(right, bottom - 1.0))

        node_text = f"{self._index + 1:02d}"
        node_size = _pixel_text_size(node_text, scale=2)
        node_color = QColor(theme.FG if self._active else theme.FG_DIM)
        node_color.setAlpha(188 if self._active else 116 if self._hover else 82)
        _draw_pixel_text(
            painter,
            QPointF(center.x() - node_size.width() / 2, center.y() - node_size.height() / 2),
            node_text,
            scale=2,
            color=node_color,
        )
        self._paint_signature_glyph(painter, port, engaged)

        dock = QRectF(rect.center().x() - 13, rect.bottom() - 6.2, 26, 3.8)
        painter.setPen(Qt.PenStyle.NoPen)
        dock_alpha = 70 if self._active else 26 if self._hover else 10
        painter.setBrush(QColor(255, 255, 255, dock_alpha))
        painter.drawRect(dock)
        if engaged:
            painter.setPen(QPen(_color(tone_color, 24 if self._active else 12), 0.58))
            painter.drawLine(QPointF(dock.left() + 3, dock.center().y()), QPointF(dock.right() - 3, dock.center().y()))
        painter.end()

    def _paint_pixel_status_marker(self, painter: QPainter, rect: QRectF) -> None:
        current = self._active
        tone = QColor(_NODE_STATE_STYLE[self._game_state][2])
        if current:
            alpha = 214
        elif self._game_state in {"verified", "archived"}:
            alpha = 176
        else:
            alpha = 108 if self._hover else 82
        tone.setAlpha(alpha)

        center_x = rect.center().x()
        point_size = 5.0 if current else 3.8
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tone)
        painter.drawRect(QRectF(center_x - point_size / 2, rect.top() + 4, point_size, point_size))

        node_text = f"{self._index + 1:02d}"
        node_size = _pixel_text_size(node_text, scale=2)
        _draw_pixel_text(
            painter,
            QPointF(center_x - node_size.width() / 2, rect.top() + 15),
            node_text,
            scale=2,
            color=tone,
        )
        painter.setPen(QPen(QColor(255, 255, 255, max(18, alpha - 118)), 0.7))
        painter.drawLine(
            QPointF(center_x - 7, rect.bottom() - 7),
            QPointF(center_x + 7, rect.bottom() - 7),
        )

    def _paint_route_scanner(self, painter: QPainter, port: QRectF, engaged: bool, tone: QColor) -> None:
        frame = port.adjusted(6.0, 6.0, -6.0, -6.0)
        if frame.width() <= 0 or frame.height() <= 0:
            return
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        scan_x = frame.left() + frame.width() * ((self._phase + self._index * 0.11) % 1.0)
        scan = QLinearGradient(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, _color(tone, 20 if engaged else 9))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.42))
        painter.drawLine(QPointF(scan_x, frame.top()), QPointF(scan_x, frame.bottom()))

        painter.setPen(QPen(QColor(246, 248, 250, 26 if engaged else 10), 0.38))
        for ratio in (0.24, 0.50, 0.76):
            y = frame.top() + frame.height() * ratio
            painter.drawLine(QPointF(frame.left() + 2.0, y), QPointF(frame.left() + 6.2, y))
            painter.drawLine(QPointF(frame.right() - 6.2, y), QPointF(frame.right() - 2.0, y))

        pulse = (1 + math.sin(self._phase * math.tau + self._index * 0.7)) / 2
        point = QPointF(scan_x, frame.bottom() - 2.0)
        _paint_signal_pixel(
            painter,
            point,
            1.25 + pulse * 0.55,
            _color(tone, int(26 + pulse * 34) if engaged else int(11 + pulse * 18)),
        )
        painter.restore()

    def _paint_signature_glyph(self, painter: QPainter, port: QRectF, engaged: bool) -> None:
        code = self._signature_code
        alpha = 112 if self._active else 74 if engaged else 30
        hot = QColor(246, 248, 250, alpha)
        dim = QColor(186, 224, 244, 44 if self._active else 24)
        mark = QRectF(port.right() - 16.0, port.top() + 7.0, 9.5, 9.5)
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 0.58))
        if code == "VAR":
            painter.drawLine(QPointF(mark.left(), mark.top() + 2.0), QPointF(mark.right(), mark.top() + 2.0))
            painter.drawLine(QPointF(mark.left(), mark.bottom() - 2.0), QPointF(mark.right(), mark.bottom() - 2.0))
            painter.setPen(QPen(dim, 0.48))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.center().y()), QPointF(mark.right() - 2.0, mark.center().y()))
        elif code == "FN":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top()), QPointF(mark.left() + 4.0, mark.center().y()))
            painter.drawLine(QPointF(mark.left() + 4.0, mark.center().y()), QPointF(mark.left() + 1.0, mark.bottom()))
            painter.drawLine(QPointF(mark.right() - 1.0, mark.top()), QPointF(mark.right() - 4.0, mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 4.0, mark.center().y()), QPointF(mark.right() - 1.0, mark.bottom()))
        elif code == "LOP":
            painter.drawLine(QPointF(mark.left(), mark.top() + 1.0), QPointF(mark.right(), mark.top() + 1.0))
            painter.drawLine(QPointF(mark.right(), mark.top() + 1.0), QPointF(mark.right(), mark.bottom() - 2.0))
            painter.drawLine(QPointF(mark.right(), mark.bottom() - 2.0), QPointF(mark.left() + 2.0, mark.bottom() - 2.0))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.bottom() - 2.0), QPointF(mark.left() + 5.0, mark.bottom() - 4.8))
        elif code == "CLS":
            painter.drawRect(mark.adjusted(1.0, 1.0, -1.0, -1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 3.0, mark.top() + 1.0), QPointF(mark.left() + 3.0, mark.bottom() - 1.0))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 4.5), QPointF(mark.right() - 1.0, mark.top() + 4.5))
        elif code == "IMP":
            painter.drawLine(QPointF(mark.left(), mark.center().y()), QPointF(mark.right(), mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 3.0, mark.center().y() - 3.0), QPointF(mark.right(), mark.center().y()))
            painter.drawLine(QPointF(mark.right() - 3.0, mark.center().y() + 3.0), QPointF(mark.right(), mark.center().y()))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 1.0), QPointF(mark.left() + 1.0, mark.bottom() - 1.0))
        elif code == "TST":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.center().y()), QPointF(mark.left() + 3.6, mark.bottom() - 1.0))
            painter.drawLine(QPointF(mark.left() + 3.6, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.top() + 1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
        elif code == "REV":
            painter.drawLine(QPointF(mark.left() + 1.0, mark.top() + 1.0), QPointF(mark.right() - 1.0, mark.top() + 1.0))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.center().y()), QPointF(mark.right() - 3.0, mark.center().y()))
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
            _paint_signal_pixel(painter, QPointF(mark.right() - 1.2, mark.center().y()), 1.6, dim)
        else:
            painter.drawLine(QPointF(mark.left() + 1.0, mark.bottom() - 1.0), QPointF(mark.center().x(), mark.top() + 1.0))
            painter.drawLine(QPointF(mark.center().x(), mark.top() + 1.0), QPointF(mark.right() - 1.0, mark.bottom() - 1.0))
            painter.setPen(QPen(dim, 0.46))
            painter.drawLine(QPointF(mark.left() + 2.0, mark.center().y()), QPointF(mark.right() - 2.0, mark.center().y()))

        label_size = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(port.left() + 5.0, port.top() + 7.0),
            code,
            scale=1,
            color=QColor(246, 248, 250, 68 if engaged else 42),
        )
        _ = label_size
        painter.restore()


class _LessonRouteRow(QFrame):
    """Source-route row used inside the curriculum sidebar."""

    clicked = Signal(str)

    def __init__(self, spec: LessonSpec, index: int, parent=None):
        super().__init__(parent)
        self.spec = spec
        self._index = index
        self._active = False
        self._hover = False
        self._phase = 0.0
        self._game_state = (
            "archived" if spec.status == "completed"
            else "available" if spec.status == "current"
            else "locked-risk"
        )
        self._micro_goal = micro_goal_for(self._game_state).label
        self.setObjectName("LessonRouteRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"复盘节点: {index + 1}. {spec.title}")
        self.setAccessibleDescription(self._accessibility_text())
        self.setToolTip(self._tooltip_text())

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 21, 12, 22)
        root.setSpacing(0)

        body_wrap = QHBoxLayout()
        body_wrap.setContentsMargins(0, 0, 0, 0)
        body_wrap.setSpacing(14)

        self._node = _LessonNodeGlyph(spec, index)
        body_wrap.addWidget(self._node, 0, Qt.AlignmentFlag.AlignTop)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(6)
        self._title = QLabel(spec.title)
        self._title.setWordWrap(True)
        self._title.setMaximumHeight(58)
        apply_pixel_title(self._title, 15)
        text_box.addWidget(self._title)

        self._meta_label = QLabel(_lesson_sidebar_meta(spec))
        self._meta_label.setWordWrap(False)
        self._meta_label.setMinimumHeight(30)
        self._meta_label.setStyleSheet("background: transparent;")
        text_box.addWidget(self._meta_label)

        self._progress_label = QLabel("")
        self._progress_label.setWordWrap(False)
        self._progress_label.setVisible(False)
        self._progress_label.setStyleSheet("background: transparent;")
        text_box.addWidget(self._progress_label)
        self._goal_label = QLabel(f"下一步  {self._micro_goal}")
        self._goal_label.setWordWrap(False)
        self._goal_label.setStyleSheet("background: transparent;")
        text_box.addWidget(self._goal_label)
        body_wrap.addLayout(text_box, 1)

        label, _tone = _STATUS_ROW_SPEC.get(spec.status, _STATUS_ROW_SPEC["pending"])
        status_box = QVBoxLayout()
        status_box.setContentsMargins(0, 1, 0, 0)
        status_box.setSpacing(7)
        self._status_label = QLabel(label)
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setFixedWidth(52)
        self._status_code = _PixelLabel(_status_code(spec.status), scale=1, color=theme.FG_FAINT)
        status_box.addWidget(self._status_label, 0, Qt.AlignmentFlag.AlignHCenter)
        status_box.addWidget(self._status_code, 0, Qt.AlignmentFlag.AlignHCenter)
        self._status_code.hide()
        status_box.addStretch(1)
        body_wrap.addLayout(status_box, 0)
        root.addLayout(body_wrap, 1)

        self._refresh_style()
        self._sync_interaction()

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self._node.set_active(active)
            self._refresh_style()
            self.update()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self._node.set_visual_phase(self._phase)
        self.update()

    def uses_route_command_scan(self) -> bool:
        return False

    def uses_lesson_waypoint_lane(self) -> bool:
        return False

    def uses_expanded_lesson_route_surface(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_backend_progress_binding(self) -> bool:
        return True

    def uses_quiet_lesson_command_rows(self) -> bool:
        return True

    def uses_pixel_title_language(self) -> bool:
        return bool(self._title.property("debriefPixelTitle"))

    def set_progress(self, title: str, body: str, status: str = "复盘模型") -> None:
        clean_title = (title or "后台生成中").strip()
        clean_body = (body or "").strip()
        clean_status = model_display_name(status)
        progress_text = clean_title
        if clean_body:
            progress_text = f"{progress_text} · {_elide_middle(clean_body, 34)}"
        self._progress_label.setText(progress_text)
        self._progress_label.setToolTip(clean_body or clean_title)
        self._progress_label.setVisible(True)
        self._status_label.setText("生成中")
        self._status_code.set_text((clean_status[:2] or "DS").upper())
        self.setAccessibleDescription(f"后台生成中; {clean_title}; {clean_body}")
        self.update()

    def clear_progress(self) -> None:
        self._progress_label.clear()
        self._progress_label.setToolTip("")
        self._progress_label.setVisible(False)
        self.setAccessibleDescription(
            f"{_NODE_STATE_STYLE[self._game_state][0]}; "
            f"下一步 {self._micro_goal}; {_lesson_meta(self.spec)}"
        )
        self._refresh_style()

    def set_generation_failed(self, message: str) -> None:
        self.clear_progress()
        self._progress_label.setText("节点生成中断 · 当前位置已保留")
        self._progress_label.setToolTip((message or "当前节点生成中断").strip())
        self._progress_label.setVisible(True)
        self._status_label.setText("待重试")
        self._status_code.set_text("RE")
        self._status_code.set_color(theme.ACCENT_AMBER)
        self.setAccessibleDescription(
            f"节点生成中断; 当前位置已保留; 下一步重新生成; {_lesson_meta(self.spec)}"
        )
        self.update()

    def set_game_state(self, state: str, micro_goal: str = "", support_level: int = 0) -> None:
        goal = micro_goal_for(state, support_level=support_level)
        self._game_state = goal.state
        self._micro_goal = (micro_goal or goal.label).strip()
        self._goal_label.setText(f"下一步  {self._micro_goal}")
        self._node.set_game_state(self._game_state)
        self.setAccessibleDescription(
            f"{_NODE_STATE_STYLE[self._game_state][0]}; 下一步 {self._micro_goal}; {_lesson_meta(self.spec)}"
        )
        self._sync_interaction()
        self._refresh_style()

    def _sync_interaction(self) -> None:
        locked = self._game_state == "locked-risk"
        self.setEnabled(not locked)
        self.setFocusPolicy(
            Qt.FocusPolicy.NoFocus if locked else Qt.FocusPolicy.StrongFocus
        )
        self.setCursor(
            Qt.CursorShape.ArrowCursor
            if locked
            else Qt.CursorShape.PointingHandCursor
        )
        self.setAccessibleName(
            f"复盘节点: {self._index + 1}. {self.spec.title}"
            f"{'，已锁定' if locked else ''}"
        )
        self.setToolTip(
            f"{self.spec.title}\n完成前一关后解锁"
            if locked
            else self._tooltip_text()
        )

    def _tooltip_text(self) -> str:
        concepts = ", ".join(
            lesson_concept_label(value)
            for value in (getattr(self.spec, "concept_refs", []) or [])[:4]
        )
        meta = _lesson_meta(self.spec)
        if concepts:
            return f"{self.spec.title}\n{meta}\n概念: {concepts}"
        return f"{self.spec.title}\n{meta}"

    def _accessibility_text(self) -> str:
        status_label, _tone = _STATUS_ROW_SPEC.get(self.spec.status, _STATUS_ROW_SPEC["pending"])
        return f"{status_label}; {_lesson_meta(self.spec)}"

    def _refresh_style(self) -> None:
        status_label, status_code, tone = _NODE_STATE_STYLE[self._game_state]
        title_color = theme.FG if self._active else "#E2E6E4"
        meta_color = theme.FG_DIM if self._active else "#757B76"
        self.setStyleSheet(
            "QFrame#LessonRouteRow { background: transparent; border: none; }"
        )
        self._title.setStyleSheet(
            f"color: {title_color}; background: transparent;"
        )
        self._meta_label.setStyleSheet(
            f"color: {meta_color}; background: transparent; "
            f"font-size: 12px; font-family: {theme.FONT_MONO}; letter-spacing: 0px;"
        )
        self._progress_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            f"font-size: 12px; font-family: {theme.FONT_MONO};"
        )
        self._goal_label.setStyleSheet(
            f"color: {tone}; background: transparent; font-size: 12px; "
            f"font-family: {theme.FONT_UI};"
        )
        self._status_label.setText(status_label)
        self._status_code.set_text(status_code)
        self._status_code.set_color(tone)
        status_alpha = "58" if self._active else "30"
        self._status_label.setStyleSheet(
            f"color: {tone}; background: transparent; "
            f"border: none; border-top: 1px solid rgba(255,255,255,{status_alpha}); "
            "border-bottom: 1px solid rgba(255,255,255,10); "
            f"font-family: {theme.FONT_UI}; "
            "padding: 5px 4px; font-size: 12px; font-weight: 700;"
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        engaged = self._active or self._hover or self.hasFocus()
        if engaged:
            field = QLinearGradient(rect.topLeft(), rect.bottomRight())
            accent = QColor(_COURSE_ACCENT)
            accent.setAlpha(9 if self._active else 4)
            field.setColorAt(0.0, accent)
            field.setColorAt(0.42, QColor(255, 255, 255, 3 if self._active else 1))
            field.setColorAt(1.0, QColor(0, 0, 0, 22))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(field))
            painter.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
        if self._active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(_COURSE_ACCENT))
            painter.drawRect(QRectF(rect.left(), rect.top() + 18, 2.0, rect.height() - 36))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
        painter.end()

    def enterEvent(self, event):  # noqa: N802 - Qt override
        self._hover = True
        self._node.set_hover(True)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt override
        self._hover = False
        self._node.set_hover(False)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.spec.id)
            ev.accept()
            return
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):  # noqa: N802 - Qt override
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.spec.id)
            ev.accept()
            return
        super().keyPressEvent(ev)


class _LessonPartHeader(QFrame):
    """Source-line section chip between lesson-path groups."""

    def __init__(self, part: int, title: str, parent=None):
        super().__init__(parent)
        self._part = int(part)
        self._title = title
        self.setFixedHeight(28)
        self.setAccessibleName(f"课程第 {self._part} 部分")
        self.setAccessibleDescription(title)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -2.5)

        _paint_source_route_surface(painter, rect, fill_alpha=2, edge_alpha=7)
        rail = QLinearGradient(
            QPointF(rect.left() + 8, rect.center().y()),
            QPointF(rect.right() - 8, rect.center().y()),
        )
        rail.setColorAt(0.0, QColor(255, 255, 255, 24))
        rail.setColorAt(0.42, QColor(255, 255, 255, 8))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(rail), 0.62))
        painter.drawLine(
            QPointF(rect.left() + 8, rect.center().y()),
            QPointF(rect.right() - 8, rect.center().y()),
        )

        painter.setFont(_ui_font(9, QFont.Weight.DemiBold))
        painter.setPen(QColor(247, 249, 251, 126))
        painter.drawText(
            QRectF(rect.left() + 8, rect.top() + 2, 64, rect.height() - 2),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"第 {self._part} 部分",
        )
        painter.setFont(_mono_font(9, QFont.Weight.DemiBold))
        painter.setPen(QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 72, rect.top() + 2, rect.width() - 92, rect.height() - 2),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            _elide_middle(self._title, 20),
        )
        for index in range(3):
            x = rect.right() - 26 + index * 7
            active = index == 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 64 if active else 28))
            size = 2.6 if active else 1.9
            painter.drawRect(QRectF(x - size / 2, rect.center().y() - size / 2, size, size))
        painter.end()


class _QuestMapNode(QPushButton):
    """One large, legible waypoint on the course map."""

    lesson_requested = Signal(str)

    def __init__(self, spec: LessonSpec, index: int, parent=None):
        super().__init__("", parent)
        self.spec = spec
        self._index = index
        self._state = (
            "archived" if spec.status == "completed" else
            "available" if spec.status == "current" else
            "locked-risk"
        )
        self._active = False
        self._phase = 0.0
        self.setFixedSize(430, 132)
        self.setFlat(True)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")
        self.clicked.connect(lambda _checked=False: self.lesson_requested.emit(self.spec.id))
        self._sync_interaction()
        self._sync_accessibility()

    def set_game_state(self, state: str) -> None:
        self._state = state if state in _NODE_STATE_STYLE else "available"
        self._sync_interaction()
        self._sync_accessibility()
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.update()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def _sync_accessibility(self) -> None:
        state_label = _NODE_STATE_STYLE.get(self._state, _NODE_STATE_STYLE["available"])[0]
        locked = self._state == "locked-risk"
        suffix = "；完成前一关后解锁" if locked else ""
        self.setAccessibleName(
            f"第 {self._index + 1} 关: {self.spec.title}{'，已锁定' if locked else ''}"
        )
        self.setAccessibleDescription(f"{state_label}{suffix}; {_lesson_meta(self.spec)}")

    def _sync_interaction(self) -> None:
        locked = self._state == "locked-risk"
        self.setEnabled(not locked)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus if locked else Qt.FocusPolicy.StrongFocus)
        self.setCursor(
            Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.PointingHandCursor
        )
        self.setToolTip(
            f"{self.spec.title} · 完成前一关后解锁" if locked else self.spec.title
        )

    def anchor(self) -> QPointF:
        return QPointF(self.x() + 28.0, self.y() + self.height() / 2)

    def uses_chapter_world_palette(self) -> bool:
        return True

    def uses_state_bound_beacon(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        state_label, state_code, tone = _NODE_STATE_STYLE.get(
            self._state, _NODE_STATE_STYLE["available"],
        )
        locked = self._state == "locked-risk"
        archived = self._state == "archived"
        active = self._active or self._state in {
            "available", "observing", "predicting", "validating", "repairing", "review_due",
        }
        primary, _secondary, _highlight = _quest_chapter_palette(self.spec.part)
        chapter_tone = QColor(primary if active and not locked else tone)
        center = QPointF(28.0, self.height() / 2)
        pulse = 0.0 if theme.reduce_motion_enabled() else (math.sin(self._phase * math.tau) + 1.0) * 0.5

        if active or self.hasFocus():
            field = QLinearGradient(QPointF(0, 0), QPointF(self.width(), 0))
            field.setColorAt(0.0, _tone(primary, 10 if active else 5))
            field.setColorAt(0.58, QColor(255, 255, 255, 2))
            field.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(field))
            painter.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.65))
        painter.drawLine(QPointF(58, self.height() - 1), QPointF(self.width(), self.height() - 1))

        marker_rect = QRectF(center.x() - 10, center.y() - 10, 20, 20)
        painter.setBrush(QColor(8, 10, 9, 246))
        painter.setPen(QPen(chapter_tone if not locked else QColor("#596065"), 1.0))
        painter.drawRect(marker_rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(chapter_tone if not locked else QColor("#596065"))
        if archived:
            painter.drawRect(QRectF(center.x() - 5, center.y() - 5, 10, 10))
            painter.setBrush(QColor(9, 12, 13))
            painter.drawRect(QRectF(center.x() - 2, center.y() - 2, 4, 4))
        elif locked:
            painter.drawRect(QRectF(center.x() - 3, center.y() - 1, 6, 5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#596065"), 1.0))
            painter.drawLine(QPointF(center.x() - 4, center.y() - 1), QPointF(center.x() - 4, center.y() - 5))
            painter.drawLine(QPointF(center.x() - 4, center.y() - 5), QPointF(center.x() + 4, center.y() - 5))
            painter.drawLine(QPointF(center.x() + 4, center.y() - 5), QPointF(center.x() + 4, center.y() - 1))
        else:
            size = 5.0 + pulse * 1.5
            painter.drawRect(QRectF(center.x() - size / 2, center.y() - size / 2, size, size))

        painter.setFont(_mono_font(9, QFont.Weight.DemiBold))
        painter.setPen(chapter_tone if not locked else QColor(theme.FG_FAINT))
        painter.drawText(
            QRectF(62, 18, 260, 18),
            Qt.AlignmentFlag.AlignLeft,
            f"第 {self._index + 1:02d} 关  /  {state_code}",
        )
        painter.setFont(_ui_font(16, QFont.Weight.DemiBold))
        painter.setPen(QColor(theme.FG if not locked else "#737A7E"))
        painter.drawText(
            QRectF(62, 38, max(322, self.width() - 86), 40),
            Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.spec.title,
        )
        painter.setFont(_ui_font(11))
        painter.setPen(QColor(theme.FG_DIM if not locked else theme.FG_FAINT))
        sidebar_meta = _lesson_sidebar_meta(self.spec).splitlines()
        visual_meta = f"{state_label}   ·   {sidebar_meta[0]}"
        if len(sidebar_meta) > 1:
            visual_meta = f"{visual_meta}\n{sidebar_meta[1]}"
        painter.drawText(
            QRectF(62, 82, max(336, self.width() - 86), 38),
            Qt.TextFlag.TextWordWrap
            | Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignVCenter,
            visual_meta,
        )
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(theme.FOCUS_RING), 1.0))
            painter.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        painter.end()


class _QuestLaunchDock(QFrame):
    """Keep the one actionable quest visible on the course map."""

    lesson_requested = Signal(str)
    course_results_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._brief = None
        self._model_required = False
        self._course_complete = False
        self._model_action_text = "选择复盘模型"
        self._model_action_description = "选择复盘模型后会自动回到这一关"
        self._phase = 0.0
        self.setMinimumHeight(144)
        self.setMaximumHeight(144)
        self.setAccessibleName("当前关卡")
        self.setStyleSheet("background: transparent; border: none;")

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(2)
        self._eyebrow = QLabel("下一关")
        self._eyebrow.setFont(_ui_font(9, QFont.Weight.DemiBold))
        self._title = QLabel("")
        self._title.setFont(_ui_font(17, QFont.Weight.Bold))
        self._title.setWordWrap(True)
        self._goal = QLabel("")
        self._goal.setFont(_ui_font(12, QFont.Weight.DemiBold))
        self._goal.setWordWrap(True)
        self._meta = QLabel("")
        self._meta.setFont(_mono_font(9))
        self._meta.setWordWrap(True)
        self._meta.setMinimumHeight(28)
        for label in (self._eyebrow, self._title, self._goal, self._meta):
            label.setStyleSheet("background: transparent; border: none;")
        left.addWidget(self._eyebrow)
        left.addWidget(self._title)
        left.addWidget(self._goal)
        left.addWidget(self._meta)

        self._start_button = QPushButton("开始关卡")
        self._start_button.setIcon(load_icon("play", 14, "#D8DEDC"))
        self._start_button.setIconSize(QSize(14, 14))
        self._start_button.setFixedSize(140, 44)
        self._start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_button.setAccessibleName("开始当前关卡")
        self._start_button.clicked.connect(self._request_action)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(24, 14, 18, 14)
        layout.setSpacing(16)
        layout.addLayout(left, 1)
        layout.addWidget(self._start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.hide()

    def set_brief(self, brief) -> None:
        self._brief = brief
        self._course_complete = False
        if brief is None:
            self.hide()
            return
        primary, secondary, _highlight = _quest_chapter_palette(brief.part)
        is_review = brief.state == "review_due"
        self._eyebrow.setText(
            f"{'待复习' if is_review else '下一关'}  {brief.position}/{brief.total}"
        )
        self._eyebrow.setStyleSheet(
            f"color: {primary}; background: transparent; border: none;"
        )
        self._title.setText(brief.title)
        self._title.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none;"
        )
        self._goal.setText(
            f"{'本次只确认一件事' if is_review else '这一关只完成一件事'}："
            f"{brief.micro_goal}"
        )
        self._goal.setStyleSheet(
            "color: rgba(226,235,239,205); background: transparent; border: none;"
        )
        concept = " / ".join(brief.concepts[:2]) or "项目行为"
        self._meta.setText(
            f"第 {brief.part} 部分  ·  {brief.estimated_minutes} 分钟  ·  "
            f"{brief.evidence_count} 处证据\n核心概念  {concept}"
        )
        self._meta.setStyleSheet(
            "color: rgba(188,202,208,150); background: transparent; border: none;"
        )
        action_label = (
            self._model_action_text
            if self._model_required
            else brief.action_label
        )
        self._start_button.setText(action_label)
        self._start_button.setAccessibleName(action_label)
        self._start_button.setIcon(
            load_icon(
                "settings" if self._model_required else "play",
                14,
                "#D8DEDC",
            )
        )
        self._start_button.setFixedWidth(196 if self._model_required else 140)
        self._start_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background-color: rgba(17,20,19,246); "
            "border: 1px solid rgba(156,170,168,72); padding: 8px 14px; "
            "font-size: 13px; font-weight: 700; text-align: center; }"
            "QPushButton:hover { background-color: rgba(156,170,168,22); "
            "border-color: rgba(193,202,199,118); color: #F7F6F1; }"
            "QPushButton:pressed { background-color: rgba(156,170,168,16); }"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        self.setAccessibleDescription(
            f"第 {brief.position} / {brief.total} 关"
            f"{'到期复习' if is_review else ''}；{brief.title}；"
            f"当前目标：{brief.micro_goal}；预计 {brief.estimated_minutes} 分钟；"
            f"{brief.evidence_count} 处项目证据；核心概念：{concept}"
            + (
                f"；关卡内容尚未生成，{self._model_action_description}"
                if self._model_required
                else ""
            )
        )
        self.show()
        self.raise_()
        self.update()

    def set_course_complete(self, total: int) -> None:
        total = max(1, int(total or 0))
        self._brief = None
        self._course_complete = True
        self._model_required = False
        primary, _secondary, _highlight = _quest_chapter_palette(4)
        self._eyebrow.setText("本轮完成")
        self._eyebrow.setStyleSheet(
            f"color: {primary}; background: transparent; border: none;"
        )
        self._title.setText(f"{total} 关已经归档")
        self._title.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none;"
        )
        self._goal.setText("已完成关卡、练习回执和学习结果已经进入复盘轨迹。")
        self._goal.setStyleSheet(
            "color: rgba(226,235,239,205); background: transparent; border: none;"
        )
        self._meta.setText(
            "复习到期后，课程会自动出现新的迁移关卡。\n"
            "也可以回到项目记忆，选择下一条项目路线。"
        )
        self._meta.setStyleSheet(
            "color: rgba(188,202,208,150); background: transparent; border: none;"
        )
        self._start_button.setText("查看复盘轨迹")
        self._start_button.setAccessibleName("查看课程复盘轨迹")
        self._start_button.setIcon(load_icon("calendar", 14, "#D8DEDC"))
        self._start_button.setFixedWidth(168)
        self._start_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background-color: rgba(17,20,19,246); "
            "border: 1px solid rgba(156,170,168,72); padding: 8px 14px; "
            "font-size: 13px; font-weight: 700; text-align: center; }"
            "QPushButton:hover { background-color: rgba(156,170,168,22); "
            "border-color: rgba(193,202,199,118); color: #F7F6F1; }"
            "QPushButton:pressed { background-color: rgba(156,170,168,16); }"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        self.setAccessibleDescription(
            f"本轮课程完成；{total} 关已经归档；"
            "复习到期后会自动出现新的迁移关卡；可查看复盘轨迹"
        )
        self.show()
        self.raise_()
        self.update()

    def set_model_required(
        self,
        required: bool,
        *,
        action_text: str = "选择复盘模型",
        action_description: str = "选择复盘模型后会自动回到这一关",
    ) -> None:
        required = bool(required)
        action_text = str(action_text or "选择复盘模型")
        action_description = str(
            action_description or "选择复盘模型后会自动回到这一关"
        )
        if (
            required == self._model_required
            and action_text == self._model_action_text
            and action_description == self._model_action_description
        ):
            return
        self._model_required = required
        self._model_action_text = action_text
        self._model_action_description = action_description
        self.set_brief(self._brief)

    def set_visual_phase(self, phase: float) -> None:
        next_phase = float(phase or 0.0) % 1.0
        if abs(next_phase - self._phase) < 0.001:
            return
        self._phase = next_phase
        self.update()

    def _request_action(self) -> None:
        if self._brief is not None:
            self.lesson_requested.emit(self._brief.lesson_id)
        elif self._course_complete:
            self.course_results_requested.emit()

    def uses_single_next_action(self) -> bool:
        return True

    def uses_persisted_quest_brief(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        part = int(getattr(self._brief, "part", 1) or 1)
        primary, secondary, highlight = _quest_chapter_palette(part)
        pulse = 0.0 if theme.reduce_motion_enabled() else (
            math.sin(self._phase * math.tau) + 1.0
        ) * 0.5
        field = QLinearGradient(rect.topLeft(), rect.topRight())
        field.setColorAt(0.0, _tone(primary, 14 + int(pulse * 4)))
        field.setColorAt(0.38, QColor(12, 15, 15, 238))
        field.setColorAt(0.72, _tone(secondary, 12 + int(pulse * 3)))
        field.setColorAt(1.0, _tone(highlight, 7))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        painter.setPen(QPen(_tone(primary, 74), 0.8))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.setPen(QPen(_tone(secondary, 54), 0.7))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_tone(highlight, 142 + int(pulse * 30)))
        painter.drawRect(QRectF(rect.left(), rect.top(), 2.0, rect.height()))
        painter.end()


class _DailyQuestPulse(QFrame):
    """One persisted daily goal with a one-shot, evidence-bound response."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._signal = daily_quest_signal()
        self._initialized = False
        self._response_progress = 1.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(620)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._set_response_progress)
        self.setFixedSize(366, 78)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("今日学习挑战")
        self.setStyleSheet("background: transparent; border: none;")

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(1)
        self._eyebrow = QLabel("今日目标")
        self._eyebrow.setFont(_ui_font(8, QFont.Weight.DemiBold))
        self._title = QLabel("")
        self._title.setFont(_ui_font(12, QFont.Weight.Bold))
        self._body = QLabel("")
        self._body.setFont(_ui_font(10))
        self._body.setWordWrap(False)
        for label in (self._eyebrow, self._title, self._body):
            label.setStyleSheet("background: transparent; border: none;")
        copy.addWidget(self._eyebrow)
        copy.addWidget(self._title)
        copy.addWidget(self._body)

        score = QVBoxLayout()
        score.setContentsMargins(0, 0, 0, 0)
        score.setSpacing(0)
        self._count = QLabel("0/1")
        self._count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._count.setFont(_mono_font(15, QFont.Weight.Bold))
        self._streak = QLabel("从今天开始")
        self._streak.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._streak.setFont(_ui_font(9, QFont.Weight.DemiBold))
        for label in (self._count, self._streak):
            label.setStyleSheet("background: transparent; border: none;")
        score.addWidget(self._count)
        score.addWidget(self._streak)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 9, 14, 11)
        layout.setSpacing(16)
        layout.addLayout(copy, 1)
        layout.addLayout(score, 0)
        self.set_progress({})

    def set_progress(self, progress: dict, *, animate: bool = False) -> None:
        previous = self._signal
        signal = daily_quest_signal(progress)
        should_respond = animate and self._initialized and (
            signal.completed > previous.completed or (signal.done and not previous.done)
        )
        self._signal = signal
        self._eyebrow.setText("今日目标 · 已完成" if signal.done else "今日目标")
        self._title.setText(signal.title)
        self._body.setText(signal.body)
        self._body.setToolTip(signal.body)
        self._count.setText(signal.progress_label)
        self._streak.setText(signal.streak_label)
        tone = "#89B4A5" if signal.done else "#9CAAA8"
        self._eyebrow.setStyleSheet(f"color: {tone}; background: transparent; border: none;")
        self._title.setStyleSheet(f"color: {theme.FG}; background: transparent; border: none;")
        self._body.setStyleSheet(
            "color: rgba(198,211,217,155); background: transparent; border: none;"
        )
        self._count.setStyleSheet(f"color: {tone}; background: transparent; border: none;")
        self._streak.setStyleSheet(
            "color: rgba(214,224,228,175); background: transparent; border: none;"
        )
        self.setAccessibleDescription(
            f"{signal.title}；{signal.body}；进度 {signal.progress_label}；{signal.streak_label}"
        )
        self._animation.stop()
        if should_respond and not theme.reduce_motion_enabled():
            self._animation.setStartValue(0.0)
            self._animation.setEndValue(1.0)
            self._animation.start()
        else:
            self._response_progress = 1.0
            self.update()
        self._initialized = True

    def _set_response_progress(self, value) -> None:
        self._response_progress = max(0.0, min(1.0, float(value or 0.0)))
        self.update()

    def uses_backend_daily_progress(self) -> bool:
        return True

    def uses_one_shot_completion_animation(self) -> bool:
        return True

    def uses_continuous_animation(self) -> bool:
        return False

    def stop_animation(self) -> None:
        self._animation.stop()
        self._response_progress = 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor("#89B4A5" if self._signal.done else "#9CAAA8")
        response = math.sin(self._response_progress * math.pi)

        field = QLinearGradient(rect.topLeft(), rect.topRight())
        field.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 8 + int(8 * response)))
        field.setColorAt(0.48, QColor(12, 15, 15, 198))
        field.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 3))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 52), 0.7))
        painter.drawLine(rect.topLeft(), rect.topRight())

        track = QRectF(rect.left() + 14, rect.bottom() - 5, rect.width() - 28, 1.5)
        painter.fillRect(track, QColor(255, 255, 255, 16))
        ratio = self._signal.completed / self._signal.target
        painter.fillRect(
            QRectF(track.left(), track.top(), track.width() * ratio, track.height()),
            QColor(accent.red(), accent.green(), accent.blue(), 196),
        )
        if response > 0.03:
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(5):
                x = track.left() + track.width() * (0.58 + index * 0.08)
                y = rect.top() + 8 + ((index * 13) % 34)
                alpha = int((70 + index * 24) * response)
                painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), alpha))
                size = 2.0 + (index % 2)
                painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        painter.end()


class _RecoveryArchivePanel(QFrame):
    """Visible, read-only access to learner work that no longer maps to a lesson."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[dict] = []
        self.setFixedHeight(104)
        self.setAccessibleName("历史学习记录")
        self.setStyleSheet("background: transparent; border: none;")

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(3)
        self._eyebrow = QLabel("课程刷新记录")
        self._eyebrow.setFont(_ui_font(8, QFont.Weight.DemiBold))
        self._title = QLabel("历史学习记录")
        self._title.setFont(_ui_font(12, QFont.Weight.Bold))
        self._body = QLabel("")
        self._body.setFont(_ui_font(10))
        self._body.setWordWrap(True)
        for label in (self._eyebrow, self._title, self._body):
            label.setStyleSheet("background: transparent; border: none;")
        self._eyebrow.setStyleSheet(
            "color: rgba(183,170,132,190); background: transparent; border: none;"
        )
        self._title.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none;"
        )
        self._body.setStyleSheet(
            "color: rgba(198,211,217,150); background: transparent; border: none;"
        )
        copy.addWidget(self._eyebrow)
        copy.addWidget(self._title)
        copy.addWidget(self._body)

        self._open_button = QPushButton("查看记录")
        self._open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_button.setAccessibleName("查看历史学习记录")
        self._open_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background: rgba(255,255,255,4); "
            "border: 1px solid rgba(183,170,132,52); padding: 7px 12px; "
            "font-size: 12px; font-weight: 700; }"
            "QPushButton:hover { background: rgba(183,170,132,14); "
            "border-color: rgba(183,170,132,92); }"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        self._open_button.clicked.connect(self._open_archive)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 11, 14, 12)
        layout.setSpacing(16)
        layout.addLayout(copy, 1)
        layout.addWidget(self._open_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.hide()

    def set_entries(self, entries: list[dict]) -> None:
        self._entries = [dict(entry) for entry in entries if isinstance(entry, dict)]
        count = len(self._entries)
        self.setVisible(bool(count))
        if not count:
            self.setAccessibleDescription("")
            return
        self._body.setText(
            f"{count} 条旧作答未强行并入新关卡，答案与反馈仍完整保留。"
        )
        self._open_button.setText(f"查看 {count} 条")
        self.setAccessibleDescription(
            f"{count} 条旧作答未映射到新课程；可以查看原答案和反馈"
        )

    def _open_archive(self) -> None:
        if not self._entries:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("历史学习记录")
        dialog.setModal(True)
        dialog.resize(680, 520)
        dialog.setAccessibleName("历史学习记录详情")
        dialog.setStyleSheet(
            f"QDialog {{ background: {theme.WORKSPACE_BG}; color: {theme.FG}; }}"
            f"QTextBrowser {{ background: {theme.WORKSPACE_PANEL}; color: {theme.FG}; "
            "border: 1px solid rgba(255,255,255,16); padding: 16px; }"
        )
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        title = QLabel("课程刷新前的学习记录")
        title.setFont(_ui_font(18, QFont.Weight.Bold))
        title.setStyleSheet(
            f"color: {theme.FG}; background: transparent; border: none;"
        )
        summary = QLabel(
            "这些答案无法可靠对应到新关卡，因此只作为历史保留，不会影响当前进度。"
        )
        summary.setWordWrap(True)
        summary.setStyleSheet(
            "color: rgba(198,211,217,170); background: transparent; border: none;"
        )
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setAccessibleName("课程刷新前的作答详情")
        browser.setAccessibleDescription("只读显示旧课程的问题、代码、答案和当时反馈")
        browser.setHtml(self._archive_html())
        close_button = QPushButton("返回课程")
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.setAccessibleName("关闭历史学习记录并返回课程")
        close_button.clicked.connect(dialog.accept)
        close_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background: {theme.BG_ELEVATED}; "
            "border: 1px solid rgba(255,255,255,28); padding: 8px 16px; "
            "font-size: 13px; font-weight: 700; }"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        layout.addWidget(title)
        layout.addWidget(summary)
        layout.addWidget(browser, 1)
        layout.addWidget(close_button, 0, Qt.AlignmentFlag.AlignRight)
        dialog.exec()

    def _archive_html(self) -> str:
        grade_labels = {
            "correct": "已掌握",
            "partial": "部分正确",
            "wrong": "需要修复",
        }
        sections: list[str] = []
        for index, entry in enumerate(self._entries, 1):
            exercise = entry.get("exercise")
            if not isinstance(exercise, dict):
                continue
            title = str(entry.get("source_lesson_title") or "旧课程关卡").strip()
            answer = str(exercise.get("user_answer") or "未记录文字答案").strip()
            grade = grade_labels.get(
                str(exercise.get("grade") or "").strip().lower(),
                str(exercise.get("grade") or "未判定").strip(),
            )
            feedback = str(exercise.get("feedback") or "没有模型反馈").strip()
            prompt = str(exercise.get("intro") or "").strip()
            code = str(exercise.get("code") or "").strip()
            prompt_html = (
                "<p><b>原检查点</b><br>"
                f"{html.escape(prompt).replace(chr(10), '<br>')}</p>"
                if prompt else ""
            )
            code_html = (
                "<p><b>当时代码</b></p>"
                "<pre style='color:#C6D3D9; background:#0A0C0C; "
                "padding:10px 12px; "
                "white-space:pre-wrap'>"
                f"{html.escape(code)}</pre>"
                if code else ""
            )
            runtime = str(exercise.get("runtime_error") or "").strip()
            runtime_html = (
                f"<p style='color:#9CAAA8'>{html.escape(runtime)}</p>"
                if runtime else ""
            )
            sections.append(
                "<section style='margin-bottom:22px'>"
                f"<p style='color:#B7AA84'>记录 {index:02d}</p>"
                f"<h3 style='color:#F2F3EF'>{html.escape(title)}</h3>"
                f"{prompt_html}{code_html}"
                "<p><b>原答案</b></p>"
                "<pre style='color:#F2F3EF; background:#101313; "
                "padding:10px 12px; white-space:pre-wrap'>"
                f"{html.escape(answer)}</pre>"
                f"<p><b>当时判定</b><br>{html.escape(grade)}</p>"
                f"<p><b>当时反馈</b><br>{html.escape(feedback)}</p>"
                f"{runtime_html}</section>"
            )
        return "".join(sections)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        field = QLinearGradient(rect.topLeft(), rect.topRight())
        field.setColorAt(0.0, QColor(183, 170, 132, 10))
        field.setColorAt(0.52, QColor(12, 15, 15, 198))
        field.setColorAt(1.0, QColor(183, 170, 132, 3))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor(183, 170, 132, 52), 0.7))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.end()


class _CourseQuestMap(QWidget):
    """A scrollable course route: one clear path, large nodes, restrained motion."""

    lesson_clicked = Signal(str)
    course_results_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lessons: list[LessonSpec] = []
        self._nodes: dict[str, _QuestMapNode] = {}
        self._states: dict[str, dict] = {}
        self._model_required_lesson_id = ""
        self._model_required_action_text = "选择复盘模型"
        self._model_required_action_description = "选择复盘模型后会自动回到这一关"
        self._active_lesson_id: str | None = None
        self._daily_quest = {"completed": 0, "target": 1, "done": False, "current_streak": 0}
        self._phase = 0.0
        self._reveal_lesson_id = ""
        self._reveal_progress = 1.0
        self._reveal_animation = QVariantAnimation(self)
        self._reveal_animation.setDuration(1080)
        self._reveal_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._reveal_animation.valueChanged.connect(self._set_reveal_progress)
        self._reveal_animation.finished.connect(self._finish_reveal)
        self.setMinimumWidth(860)
        self.setAccessibleName("课程闯关主路线")
        self.setStyleSheet("background: transparent; border: none;")
        self._daily_pulse = _DailyQuestPulse(self)
        self._launch_dock = _QuestLaunchDock(self)
        self._launch_dock.lesson_requested.connect(self.lesson_clicked)
        self._launch_dock.course_results_requested.connect(
            self.course_results_requested
        )
        self._recovery_archive = _RecoveryArchivePanel(self)

    def set_lessons(self, lessons: list[LessonSpec]) -> None:
        for node in self._nodes.values():
            node.deleteLater()
        self._lessons = list(lessons)
        self._nodes = {}
        for index, spec in enumerate(self._lessons):
            node = _QuestMapNode(spec, index, self)
            node.lesson_requested.connect(self.lesson_clicked)
            state = self._states.get(spec.id)
            if state:
                node.set_game_state(str(state.get("state") or "available"))
            node.show()
            self._nodes[spec.id] = node
        self.setMinimumHeight(max(640, 180 + len(self._lessons) * 144))
        self._sync_launch_dock()
        self._layout_nodes()
        self.update()

    def set_states(self, states: dict[str, dict]) -> None:
        self._states = {key: dict(value) for key, value in states.items()}
        for lesson_id, node in self._nodes.items():
            row = self._states.get(lesson_id)
            if row:
                node.set_game_state(str(row.get("state") or "available"))
        self._sync_launch_dock()
        self.update()

    def set_model_required_lesson(
        self,
        lesson_id: str | None,
        *,
        action_text: str = "选择复盘模型",
        action_description: str = "选择复盘模型后会自动回到这一关",
    ) -> None:
        self._model_required_lesson_id = str(lesson_id or "")
        self._model_required_action_text = str(action_text or "选择复盘模型")
        self._model_required_action_description = str(
            action_description or "选择复盘模型后会自动回到这一关"
        )
        self._sync_launch_dock()

    def set_active_lesson(self, lesson_id: str | None) -> None:
        self._active_lesson_id = lesson_id
        for key, node in self._nodes.items():
            node.set_active(key == lesson_id)

    def set_daily_quest(self, progress: dict, *, animate: bool = False) -> None:
        self._daily_quest = {
            "completed": max(0, int(progress.get("completed") or 0)),
            "target": max(1, int(progress.get("target") or 1)),
            "done": bool(progress.get("done")),
            "current_streak": max(0, int(progress.get("current_streak") or 0)),
        }
        self._daily_pulse.set_progress(self._daily_quest, animate=animate)
        self.update()

    def set_recovery_activity(self, recovery_activity: dict[str, list[dict]]) -> None:
        entries = [
            entry
            for lesson_id, lesson_entries in recovery_activity.items()
            if str(lesson_id).startswith("unmapped:")
            for entry in lesson_entries
            if isinstance(entry, dict)
        ]
        self._recovery_archive.set_entries(entries)
        self._layout_nodes()

    def set_visual_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        for node in self._nodes.values():
            node.set_visual_phase(self._phase)
        self._launch_dock.set_visual_phase(self._phase)
        self.update()

    def reveal_quest(self, lesson_id: str) -> bool:
        """Reveal one newly unlocked backend quest without replaying restored state."""
        node = self._nodes.get(str(lesson_id or ""))
        state = str(self._states.get(str(lesson_id or ""), {}).get("state") or "")
        if node is None or state == "locked-risk":
            return False
        self._reveal_animation.stop()
        self._reveal_lesson_id = node.spec.id
        self._reveal_progress = 1.0 if theme.reduce_motion_enabled() else 0.0
        position = node._index + 1
        message = f"新路线已解锁，第 {position} 关：{node.spec.title}"
        self.setAccessibleDescription(message)
        if QAccessible.isActive():
            announcement = QAccessibleAnnouncementEvent(self, message)
            announcement.setPoliteness(QAccessible.AnnouncementPoliteness.Polite)
            QAccessible.updateAccessibility(announcement)
        if not theme.reduce_motion_enabled():
            self._reveal_animation.setStartValue(0.0)
            self._reveal_animation.setEndValue(1.0)
            self._reveal_animation.start()
        else:
            self.update()
        return True

    def _set_reveal_progress(self, value) -> None:
        self._reveal_progress = max(0.0, min(1.0, float(value or 0.0)))
        self.update()

    def _finish_reveal(self) -> None:
        self._reveal_progress = 1.0
        self._reveal_lesson_id = ""
        self.update()

    def uses_gameplay_contrast_layer(self) -> bool:
        return True

    def uses_event_bound_world_state(self) -> bool:
        return True

    def uses_low_power_chapter_fields(self) -> bool:
        return True

    def uses_backend_unlock_reveal(self) -> bool:
        return True

    def uses_one_shot_unlock_animation(self) -> bool:
        return True

    def uses_continuous_unlock_animation(self) -> bool:
        return False

    def stop_animations(self) -> None:
        self._reveal_animation.stop()
        self._finish_reveal()
        self._daily_pulse.stop_animation()

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        self._layout_nodes()
        super().resizeEvent(event)

    def _layout_nodes(self) -> None:
        width = max(self.width(), self.minimumWidth())
        detail_left = min(width - 320, max(520, int(width * 0.45)))
        detail_width = max(300, width - detail_left - 54)
        self._launch_dock.setGeometry(detail_left, 150, detail_width, 144)
        self._daily_pulse.move(detail_left, 310)
        self._recovery_archive.setGeometry(detail_left, 408, detail_width, 104)
        node_width = min(620, max(430, detail_left - 90))
        for index, node in enumerate(self._nodes.values()):
            node.setFixedWidth(node_width)
            node.move(54, 142 + index * 144)

    def _sync_launch_dock(self) -> None:
        brief = current_quest_brief(self._lessons, self._states)
        if brief is None and self._lessons:
            self._launch_dock.set_course_complete(len(self._lessons))
            return
        self._launch_dock.set_model_required(
            bool(
                brief is not None
                and brief.lesson_id == self._model_required_lesson_id
            ),
            action_text=self._model_required_action_text,
            action_description=self._model_required_action_description,
        )
        self._launch_dock.set_brief(brief)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(7, 8, 7, 252))

        nodes = list(self._nodes.values())
        header_field = QLinearGradient(QPointF(0, 0), QPointF(rect.width(), 120))
        header_field.setColorAt(0.0, QColor(16, 18, 16, 208))
        header_field.setColorAt(0.62, QColor(10, 11, 10, 184))
        header_field.setColorAt(1.0, QColor(7, 8, 7, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(header_field))
        painter.drawRect(QRectF(0, 0, rect.width(), 118))

        painter.setFont(_ui_font(18, QFont.Weight.DemiBold))
        painter.setPen(QColor(243, 241, 234, 220))
        painter.drawText(QRectF(54, 26, 220, 26), Qt.AlignmentFlag.AlignLeft, "课程路线")
        painter.setFont(_ui_font(12))
        painter.setPen(QColor(200, 204, 198, 190))
        painter.drawText(
            QRectF(54, 66, max(260.0, rect.width() - 108.0), 32),
            Qt.TextWordWrap,
            "按顺序完成关卡。每一关都从真实代码开始，并留下可以回看的复盘证据。",
        )

        detail_left = min(rect.width() - 320.0, max(520.0, rect.width() * 0.45))
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.7))
        painter.drawLine(
            QPointF(detail_left - 24.0, 132.0),
            QPointF(detail_left - 24.0, rect.bottom() - 34.0),
        )

        for index in range(len(nodes) - 1):
            start = nodes[index].anchor()
            end = nodes[index + 1].anchor()
            next_state = self._states.get(nodes[index + 1].spec.id, {}).get("state", "locked-risk")
            unlocked = next_state != "locked-risk"
            primary, _secondary, _highlight = _quest_chapter_palette(nodes[index].spec.part)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_tone(primary, 96 if unlocked else 24), 1.0 if unlocked else 0.65))
            painter.drawLine(start, end)
            if unlocked and not theme.reduce_motion_enabled():
                signal_progress = (self._phase + index * 0.17) % 1.0
                point = QPointF(
                    start.x(),
                    start.y() + (end.y() - start.y()) * signal_progress,
                )
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_tone(theme.FG, 160))
                painter.drawRect(QRectF(point.x() - 1.5, point.y() - 1.5, 3.0, 3.0))

        reveal_node = self._nodes.get(self._reveal_lesson_id)
        if reveal_node is not None and 0.0 < self._reveal_progress < 1.0:
            progress = self._reveal_progress
            response = math.sin(progress * math.pi)
            reveal_index = nodes.index(reveal_node)
            primary, _secondary, _highlight = _quest_chapter_palette(reveal_node.spec.part)
            center = reveal_node.anchor()

            if reveal_index > 0:
                start = nodes[reveal_index - 1].anchor()
                route_point = QPointF(
                    start.x(),
                    start.y() + (center.y() - start.y()) * progress,
                )
                painter.setPen(QPen(_tone(primary, int(150 * response)), 1.4))
                painter.drawLine(start, route_point)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(_tone(theme.FG, int(200 * response)))
                painter.drawRect(QRectF(route_point.x() - 2.0, route_point.y() - 2.0, 4.0, 4.0))

            painter.setFont(_ui_font(11, QFont.Weight.Bold))
            painter.setPen(_tone(primary, int(225 * response)))
            painter.drawText(
                QRectF(reveal_node.x() + 62, reveal_node.y() - 22, 290, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                f"第 {reveal_index + 1} 关已解锁",
            )

        previous_part = None
        for node in nodes:
            part = max(1, int(node.spec.part or 1))
            if part == previous_part:
                continue
            previous_part = part
            y = node.y() - 25
            primary, _secondary, _highlight = _quest_chapter_palette(part)
            painter.setFont(_ui_font(9, QFont.Weight.DemiBold))
            painter.setPen(_tone(primary, 145))
            painter.drawText(QRectF(54, y, 260, 18), Qt.AlignmentFlag.AlignLeft, f"第 {part} 部分")
        painter.end()


class _QuestBeatOverlay(QWidget):
    """Story/feedback beat with a short entrance and learner-controlled exit."""

    dismissed = Signal()
    blocking_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("QuestBeatOverlay")
        self._beat = None
        self._progress = 0.0
        self._blocking = True
        self._animation = QVariantAnimation(self)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._set_progress)
        self._animation.finished.connect(self._show_continue)
        self._auto_dismiss_timer = QTimer(self)
        self._auto_dismiss_timer.setSingleShot(True)
        self._auto_dismiss_timer.timeout.connect(self.dismiss)
        self._continue_button = QPushButton("继续", self)
        self._continue_button.setObjectName("QuestBeatContinueButton")
        self._continue_button.setAccessibleName("继续")
        self._continue_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._continue_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background-color: {theme.BG_ELEVATED}; "
            "border: 1px solid rgba(166,170,163,86); padding: 9px 18px; "
            "font-size: 13px; font-weight: bold; text-align: center; }"
            f"QPushButton:hover {{ background-color: {theme.BG_SELECTED}; }}"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        self._continue_button.clicked.connect(self.dismiss)
        self._continue_button.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

    def play(self, beat) -> None:
        self._beat = beat
        self._blocking = beat.kind in {
            "story_intro",
            "repair_open",
            "lesson_complete",
            "review_complete",
        }
        primary, _secondary, _highlight = _quest_beat_palette(beat.tone)
        self._continue_button.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background-color: {theme.BG_ELEVATED}; "
            f"border: 1px solid {primary}; padding: 9px 18px; "
            "font-size: 13px; font-weight: bold; text-align: center; }"
            f"QPushButton:hover {{ background-color: {theme.BG_SELECTED}; color: {theme.FG}; }}"
            f"QPushButton:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
        )
        stage_details = tuple(getattr(beat, "stage_details", ()) or ())
        stage_labels = tuple(getattr(beat, "stage_labels", ()) or ())
        stage_summary = ""
        if len(stage_details) == 3:
            labels = stage_labels or ("EVIDENCE", "CONCEPT", "NEXT ROUTE")
            stage_summary = "；".join(
                f"{_quest_stage_label(label)}：{value}"
                for label, value in zip(
                    labels,
                    stage_details,
                )
                if value
            )
        accessible_body = f"{beat.body}。{stage_summary}" if stage_summary else beat.body
        self.setAccessibleName(beat.title)
        self.setAccessibleDescription(accessible_body)
        default_action = {
            "story_intro": "进入关卡",
            "lesson_complete": "查看下一关",
            "review_complete": "返回课程地图",
            "repair_open": "开始修复",
        }.get(beat.kind, "继续")
        self._continue_button.setText(
            str(getattr(beat, "action_label", "") or default_action)
        )
        self._continue_button.setAccessibleName(self._continue_button.text())
        self._continue_button.setAccessibleDescription(
            f"{beat.title}。{accessible_body}"
        )
        self._continue_button.hide()
        self._auto_dismiss_timer.stop()
        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            not self._blocking,
        )
        self._animation.stop()
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._set_progress(0.0)
        self.raise_()
        self.show()
        QAccessible.updateAccessibility(
            QAccessibleEvent(self, QAccessible.Event.ObjectShow)
        )
        self.blocking_changed.emit(self._blocking)
        if self._blocking:
            self.setFocus(Qt.FocusReason.OtherFocusReason)
        self._animation.stop()
        if theme.reduce_motion_enabled():
            self._set_progress(1.0)
            self._show_continue()
            return
        duration = min(760, max(420, int(beat.duration_ms * 0.34)))
        self._animation.setDuration(duration)
        self._animation.start()

    def _set_progress(self, value) -> None:
        self._progress = float(value or 0.0)
        self.update()

    def _show_continue(self) -> None:
        self._progress = 1.0
        if not self._blocking:
            remaining = max(
                620,
                int(getattr(self._beat, "duration_ms", 1200)) - self._animation.duration(),
            )
            self._auto_dismiss_timer.start(remaining)
            self.update()
            return
        self._layout_continue_button()
        self._continue_button.show()
        self._continue_button.raise_()
        self._continue_button.setFocus(Qt.FocusReason.OtherFocusReason)
        QAccessible.updateAccessibility(
            QAccessibleEvent(self, QAccessible.Event.ObjectReorder)
        )
        QAccessible.updateAccessibility(
            QAccessibleEvent(self._continue_button, QAccessible.Event.ObjectShow)
        )
        QAccessible.updateAccessibility(
            QAccessibleEvent(self._continue_button, QAccessible.Event.Focus)
        )
        host = self.parent()
        publish = getattr(host, "_publish_accessible_sections_changed", None)
        if callable(publish):
            publish()
        self.update()

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        self._animation.stop()
        self._auto_dismiss_timer.stop()
        self._continue_button.hide()
        self.hide()
        QAccessible.updateAccessibility(
            QAccessibleEvent(self._continue_button, QAccessible.Event.ObjectHide)
        )
        QAccessible.updateAccessibility(
            QAccessibleEvent(self, QAccessible.Event.ObjectHide)
        )
        self.blocking_changed.emit(False)
        self.dismissed.emit()

    def reset(self) -> None:
        """Discard a beat even while its parent page is hidden."""
        self._animation.stop()
        self._auto_dismiss_timer.stop()
        self._continue_button.hide()
        self.hide()
        self._beat = None
        self._progress = 0.0
        self._blocking = False
        self.blocking_changed.emit(False)

    def is_blocking_beat(self) -> bool:
        return self._blocking

    def uses_transient_feedback(self) -> bool:
        return not self._blocking

    def uses_open_cinematic_field(self) -> bool:
        return True

    def uses_tone_bound_feedback_world(self) -> bool:
        return True

    def uses_compact_route_pulse(self) -> bool:
        return True

    def uses_sequential_settlement_reveal(self) -> bool:
        return True

    def visible_settlement_stage_count(self) -> int:
        if self._beat is None or self._beat.kind not in {
            "lesson_complete",
            "review_complete",
        }:
            return 0
        return sum(
            1
            for threshold in (0.24, 0.50, 0.76)
            if self._progress >= threshold
        )

    def _finish_blocking_reveal(self) -> bool:
        if (
            not self._blocking
            or self._continue_button.isVisible()
            or self._progress >= 1.0
        ):
            return False
        self._animation.stop()
        self._set_progress(1.0)
        self._show_continue()
        return True

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if self._blocking:
            if self._finish_blocking_reveal():
                event.accept()
                return
            self.dismiss()
            event.accept()
            return
        event.ignore()

    def keyPressEvent(self, event):  # noqa: N802 - Qt override
        if self._blocking and event.key() in {
            Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Space,
        }:
            if self._finish_blocking_reveal():
                event.accept()
                return
            self.dismiss()
            event.accept()
            return
        if self._blocking and event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        self._layout_continue_button()
        super().resizeEvent(event)

    def _panel_rect(self) -> QRectF:
        if self._blocking:
            width = min(1040.0, max(620.0, self.width() - 140.0))
            height = min(430.0, max(330.0, self.height() * 0.56))
            return QRectF((self.width() - width) / 2, self.height() * 0.17, width, height)
        width = max(720.0, self.width() - 64.0)
        return QRectF((self.width() - width) / 2, self.height() - 168.0, width, 128.0)

    def _layout_continue_button(self) -> None:
        panel = self._panel_rect()
        self._continue_button.setGeometry(
            int(panel.right() - 150), int(panel.bottom() - 50), 126, 36,
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        if self._beat is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p = self._progress
        fade = max(0.0, min(1.0, p / 0.42))
        if self._blocking:
            fade = max(0.52, fade)
        primary, secondary, highlight = _quest_beat_palette(self._beat.tone)
        if self._blocking:
            backdrop = QLinearGradient(0.0, 0.0, float(self.width()), float(self.height()))
            backdrop.setColorAt(0.0, QColor(4, 5, 5, int(244 * fade)))
            backdrop.setColorAt(0.52, QColor(7, 8, 7, int(239 * fade)))
            backdrop.setColorAt(1.0, QColor(12, 13, 12, int(244 * fade)))
            painter.fillRect(self.rect(), QBrush(backdrop))
        panel = self._panel_rect()
        width = panel.width()
        lift = (1.0 - min(1.0, p)) * (28.0 if self._blocking else 16.0)
        panel.translate(0, lift)
        if self._blocking:
            field = QLinearGradient(panel.topLeft(), panel.bottomRight())
            field.setColorAt(0.0, QColor(255, 255, 255, int(7 * fade)))
            field.setColorAt(0.42, QColor(14, 16, 14, int(240 * fade)))
            field.setColorAt(0.82, QColor(19, 20, 18, int(236 * fade)))
            field.setColorAt(1.0, _tone(primary, int(9 * fade)))
        else:
            field = QLinearGradient(panel.topLeft(), panel.topRight())
            field.setColorAt(0.0, QColor(9, 10, 9, int(255 * fade)))
            field.setColorAt(0.18, QColor(13, 15, 13, int(255 * fade)))
            field.setColorAt(0.50, QColor(16, 17, 15, int(255 * fade)))
            field.setColorAt(0.82, QColor(13, 15, 13, int(255 * fade)))
            field.setColorAt(1.0, QColor(9, 10, 9, int(255 * fade)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(panel)
        painter.setPen(QPen(_tone(primary, int((122 if self._blocking else 84) * fade)), 0.9))
        painter.drawLine(panel.topLeft(), panel.topRight())
        pulse = math.sin(min(1.0, p) * math.pi)
        graph_rect = (
            QRectF(panel.left() + 24, panel.top() + 44, 176, panel.height() - 94)
            if self._blocking
            else QRectF(panel.left() + 24, panel.top() + 24, 78, panel.height() - 48)
        )
        graph_points = (
            QPointF(0.08, 0.79), QPointF(0.20, 0.49), QPointF(0.36, 0.66),
            QPointF(0.47, 0.28), QPointF(0.68, 0.44), QPointF(0.83, 0.15), QPointF(0.91, 0.76),
        )
        for index in range(len(graph_points) - 1):
            start_point = graph_points[index]
            start = QPointF(
                graph_rect.left() + graph_rect.width() * start_point.x(),
                graph_rect.top() + graph_rect.height() * start_point.y(),
            )
            for jump in (1, 2):
                target_index = index + jump
                if target_index >= len(graph_points):
                    continue
                end_point = graph_points[target_index]
                end = QPointF(
                    graph_rect.left() + graph_rect.width() * end_point.x(),
                    graph_rect.top() + graph_rect.height() * end_point.y(),
                )
                path = QPainterPath(start)
                path.cubicTo(
                    start + QPointF(10 + index * 2, -graph_rect.height() * 0.10),
                    end + QPointF(-graph_rect.width() * 0.12, graph_rect.height() * (0.09 - index * 0.01)),
                    end,
                )
                link_tone = primary if jump == 1 else highlight
                painter.setPen(QPen(_tone(link_tone, int((48 + jump * 18) * fade)), 0.9))
                painter.drawPath(path)
        for index, point in enumerate(graph_points):
            absolute = QPointF(
                graph_rect.left() + graph_rect.width() * point.x(),
                graph_rect.top() + graph_rect.height() * point.y(),
            )
            reveal = max(0.0, min(1.0, p * 1.4 - index * 0.08))
            painter.setPen(Qt.PenStyle.NoPen)
            node_tone = highlight if index % 3 == 0 else primary
            painter.setBrush(_tone(node_tone, int(225 * reveal)))
            size = 3.0 + 3.0 * reveal + pulse * (1.2 if index == len(graph_points) - 1 else 0.0)
            painter.drawRect(QRectF(absolute.x() - size / 2, absolute.y() - size / 2, size, size))
        text_left = graph_rect.right() + (48 if self._blocking else 24)
        painter.setFont(_mono_font(10 if self._blocking else 9, QFont.Weight.DemiBold))
        painter.setPen(_tone(primary, int(235 * fade)))
        painter.drawText(
            QRectF(text_left, panel.top() + (48 if self._blocking else 20), panel.right() - text_left - 28, 22),
            _quest_eyebrow_text(self._beat.eyebrow),
        )
        title_size = (22 if len(self._beat.title) > 24 else 27) if self._blocking else 17
        painter.setFont(_ui_font(title_size, QFont.Weight.Bold))
        painter.setPen(QColor(245, 248, 250, int(250 * fade)))
        painter.drawText(
            QRectF(
                text_left,
                panel.top() + (87 if self._blocking else 46),
                panel.right() - text_left - 28,
                64 if self._blocking else 34,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self._beat.title,
        )
        stage_details = tuple(getattr(self._beat, "stage_details", ()) or ())
        body_top = panel.top() + (157 if self._blocking else 75)
        body_height = 78.0 if self._blocking else 31.0
        if self._blocking:
            stage_y = panel.bottom() - (142.0 if stage_details else 108.0)
            body_height = max(78.0, stage_y - body_top - 14.0)
        body_font_size = (
            13 if self._blocking and width < 800
            else 14 if self._blocking
            else 12
        )
        painter.setFont(_ui_font(body_font_size))
        painter.setPen(QColor(193, 204, 207, int(235 * fade)))
        painter.drawText(
            QRectF(
                text_left,
                body_top,
                panel.right() - text_left - 34,
                body_height,
            ),
            Qt.TextFlag.TextWordWrap, self._beat.body,
        )
        if self._blocking:
            stages = (
                tuple(getattr(self._beat, "stage_labels", ()) or ())
                or ("EVIDENCE", "CONCEPT", "NEXT ROUTE")
                if self._beat.kind in {"lesson_complete", "review_complete"}
                else ("OBSERVE", "PREDICT", "VERIFY")
            )
            stage_left = text_left
            stage_right = panel.right() - 34.0
            stage_y = panel.bottom() - (142.0 if stage_details else 108.0)
            stage_width = (stage_right - stage_left) / 3.0
            for index, label in enumerate(stages):
                left = stage_left + stage_width * index
                stage_tone = (primary, highlight, secondary)[index]
                stage_progress = 1.0
                if self._beat.kind in {"lesson_complete", "review_complete"}:
                    stage_progress = max(
                        0.0,
                        min(1.0, (p - (0.18 + index * 0.26)) / 0.20),
                    )
                stage_alpha = fade * stage_progress
                painter.setPen(QPen(_tone(stage_tone, int(118 * stage_alpha)), 1.15))
                painter.drawLine(
                    QPointF(left, stage_y),
                    QPointF(left + stage_width - 18.0, stage_y),
                )
                painter.setFont(_mono_font(9, QFont.Weight.DemiBold))
                painter.setPen(_tone(stage_tone, int(215 * stage_alpha)))
                painter.drawText(
                    QRectF(left, stage_y + 10.0, stage_width - 18.0, 20.0),
                    Qt.AlignmentFlag.AlignLeft,
                    _quest_stage_label(label),
                )
                if index < len(stage_details) and stage_details[index]:
                    painter.setFont(_ui_font(
                        10 if width < 800 else 11,
                        QFont.Weight.DemiBold,
                    ))
                    painter.setPen(QColor(222, 230, 232, int(225 * stage_alpha)))
                    detail_text = stage_details[index]
                    detail_flags = (
                        Qt.AlignmentFlag.AlignLeft
                        | Qt.AlignmentFlag.AlignTop
                        | Qt.TextFlag.TextWrapAnywhere
                    )
                    if width < 800 and stages[index] == "EVIDENCE":
                        detail_text = QFontMetrics(painter.font()).elidedText(
                            detail_text,
                            Qt.TextElideMode.ElideMiddle,
                            int(stage_width - 22.0),
                        )
                        detail_flags = (
                            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                        )
                    painter.drawText(
                        QRectF(left, stage_y + 31.0, stage_width - 22.0, 60.0),
                        detail_flags,
                        detail_text,
                    )
        line_x = panel.left() + width * min(1.0, p / 0.72)
        line_start = text_left if self._blocking else panel.left() + panel.width() * 0.12
        route_line = QLinearGradient(
            QPointF(line_start, panel.bottom() - 18),
            QPointF(panel.right(), panel.bottom() - 18),
        )
        route_line.setColorAt(0.0, _tone(primary, int(185 * fade)))
        route_line.setColorAt(0.58, _tone(highlight, int(205 * fade)))
        route_line.setColorAt(1.0, _tone(secondary, int(170 * fade)))
        painter.setPen(QPen(QBrush(route_line), 1.4))
        painter.drawLine(QPointF(line_start, panel.bottom() - 18), QPointF(line_x, panel.bottom() - 18))
        if self._beat.tone in {"success", "bright"} and p < 1.0:
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(9):
                angle = index * math.tau / 9.0
                radius = 34.0 + 78.0 * p
                point = graph_rect.center() + QPointF(math.cos(angle), math.sin(angle)) * radius
                size = 2.0 + (index % 3)
                particle_tone = (primary, highlight, secondary)[index % 3]
                painter.setBrush(_tone(particle_tone, int(205 * (1.0 - p))))
                painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
        painter.end()


class _LessonListItem(QListWidgetItem):
    def __init__(self, spec: LessonSpec, index: int):
        super().__init__()
        self.spec = spec
        self._index = index
        self._interactive_flags = self.flags()
        self.setText("")
        self.setToolTip(f"{index + 1}. {spec.title}")
        self.setSizeHint(QSize(0, 170))
        initial_state = (
            "archived" if spec.status == "completed"
            else "available" if spec.status == "current"
            else "locked-risk"
        )
        self.set_game_state(initial_state)

    def set_game_state(
        self,
        state: str,
        micro_goal: str = "",
        support_level: int = 0,
    ) -> None:
        goal = micro_goal_for(state, support_level=support_level)
        next_step = (micro_goal or goal.label).strip()
        status_label = _NODE_STATE_STYLE[goal.state][0]
        locked = goal.state == "locked-risk"
        self.setFlags(
            self._interactive_flags
            if not locked
            else self._interactive_flags
            & ~Qt.ItemFlag.ItemIsEnabled
            & ~Qt.ItemFlag.ItemIsSelectable
        )
        self.setToolTip(
            f"{self._index + 1}. {self.spec.title} · 完成前一关后解锁"
            if locked
            else f"{self._index + 1}. {self.spec.title}"
        )
        self.setData(
            Qt.ItemDataRole.AccessibleTextRole,
            f"第 {self._index + 1} 关: {self.spec.title}"
            f"{'，已锁定' if locked else ''}",
        )
        self.setData(
            Qt.ItemDataRole.AccessibleDescriptionRole,
            f"{status_label}; 下一步 {next_step}; {_lesson_meta(self.spec)}",
        )


class _SidebarSignalStrip(QFrame):
    """Subtle signal strip for non-list curriculum states."""

    def __init__(self, *, tone: str = "neutral", active: bool = False, parent=None):
        super().__init__(parent)
        self._tone = tone
        self._active = active
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(54)
        self._timer.timeout.connect(self._advance)
        self.setFixedHeight(34)
        self.setAccessibleName("复盘路线状态源线")
        self.setStyleSheet("background: transparent;")

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.035) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def uses_shared_micro_scene_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 5.5, -0.5, -5.5)

        _paint_source_route_surface(
            painter,
            rect,
            active=self._active,
            fill_alpha=3,
            edge_alpha=10 if self._active else 7,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_micro_scene_accents(
            painter,
            rect.adjusted(8.0, 2.0, -8.0, -2.0),
            phase + 0.31,
            tone="#D6E8EE" if self._active else "#B7BFC8",
            density=8 if self._active else 6,
            signal_alpha=7 if self._active else 4,
            wire_volume=rect.width() > 150,
            scan=self._active,
        )

        y = rect.center().y()
        xs = [
            rect.left() + rect.width() * 0.16,
            rect.left() + rect.width() * 0.50,
            rect.left() + rect.width() * 0.84,
        ]
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1))
        painter.drawLine(QPointF(xs[0], y), QPointF(xs[-1], y))
        for i, x in enumerate(xs):
            alpha = 96 if i == 1 else 64
            node = QColor(255, 255, 255, alpha)
            painter.setPen(QPen(node, 1.2))
            painter.setBrush(QColor(255, 255, 255, 12))
            size = 8.2 if i == 1 else 6.4
            painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))

        pulse_x = xs[0] + (xs[-1] - xs[0]) * self._phase
        pulse = QColor(255, 255, 255, 88 if self._active else 42)
        painter.setPen(QPen(pulse, 1.8 if self._active else 1.0))
        painter.drawLine(QPointF(max(xs[0], pulse_x - rect.width() * 0.12), y), QPointF(pulse_x, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pulse)
        painter.drawRect(QRectF(pulse_x - 1.5, y - 1.5, 3.0, 3.0))
        painter.end()


class _LiveModelQueueRail(QFrame):
    """Live model generation queue sourced from backend progress events."""

    _WAITING_ROWS = (
        {"code": "01", "label": "扫描证据", "state": "active"},
        {"code": "02", "label": "连接模型", "state": "pending"},
        {"code": "03", "label": "接收内容", "state": "pending"},
        {"code": "04", "label": "解析缓存", "state": "pending"},
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries: list[dict[str, str]] = [row.copy() for row in self._WAITING_ROWS]
        self._headline = "等待模型生成事件"
        self._detail = "后台进度会实时同步到这里"
        self._model = "复盘模型"
        self._chars: int | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(138)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(252, 108)
        self.setMaximumHeight(118)
        self.setAccessibleName("模型实时生成队列")
        self.setAccessibleDescription("等待后台生成事件")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(292, 112)

    def uses_live_model_queue(self) -> bool:
        return True

    def live_model_label(self) -> str:
        return f"LIVE / {self._model.upper()}"

    def uses_backend_progress_binding(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def set_waiting(self, title: str, body: str, status: str = "复盘模型") -> None:
        self._entries = [row.copy() for row in self._WAITING_ROWS]
        self._headline = (title or "等待模型生成事件").strip()
        self._detail = (body or "后台进度会实时同步到这里").strip()
        self._model = model_display_name(status)
        self._chars = None
        self._sync_accessibility()
        self.update()

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        rows: list[dict[str, str]] = []
        raw_rows = event.get("queue") or []
        if isinstance(raw_rows, list):
            for raw in raw_rows[:5]:
                if not isinstance(raw, dict):
                    continue
                code = str(raw.get("code") or f"{len(rows) + 1:02d}").strip()
                label = str(raw.get("label") or "生成").strip()
                state = str(raw.get("state") or "pending").strip()
                rows.append({"code": code, "label": label, "state": state})
        if not rows:
            rows.append({"code": "01", "label": str(event.get("title") or "生成"), "state": "active"})
        self._entries = rows
        self._headline = str(
            event.get("title") or event.get("stage_label") or "复盘模型正在生成"
        ).strip()
        self._detail = str(event.get("message") or "").strip()
        self._model = model_display_name(str(event.get("model") or ""))
        try:
            self._chars = int(event["chars"]) if "chars" in event else None
        except (TypeError, ValueError):
            self._chars = None
        self._sync_accessibility()
        self.update()

    def _sync_accessibility(self) -> None:
        row_text = " / ".join(
            f"{row.get('code', '')} {row.get('label', '')} {row.get('state', '')}".strip()
            for row in self._entries
        )
        chars = f"; {self._chars} 字符" if self._chars is not None else ""
        self.setAccessibleDescription(
            f"{self._model}; {self._headline}; {self._detail}{chars}; {row_text}"
        )

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_route_surface(painter, rect, active=True, fill_alpha=3, edge_alpha=7)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(8.0, 6.0, -8.0, -28.0),
            phase + 0.17,
            density=2,
            tone=QColor(214, 232, 238),
            signal_alpha=2,
        )
        if rect.width() > 220:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 38.0, rect.top() + 8.0, 22.0, 18.0),
                phase + 0.41,
                tone=QColor(214, 232, 238),
                alpha=2,
            )

        painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
        painter.setPen(QPen(QColor(246, 248, 250, 70)))
        chars_label = f"{self._chars} CHARS" if self._chars is not None else ""
        chars_width = QFontMetrics(painter.font()).horizontalAdvance(chars_label)
        model_width = max(48, int(rect.width() - 20 - chars_width - (12 if chars_label else 0)))
        model_label = QFontMetrics(painter.font()).elidedText(
            self.live_model_label(),
            Qt.TextElideMode.ElideRight,
            model_width,
        )
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 8, model_width, 13),
            model_label,
        )
        if self._chars is not None:
            painter.setPen(QPen(QColor(246, 248, 250, 70)))
            painter.drawText(
                QRectF(rect.left() + 10, rect.top() + 8, rect.width() - 20, 13),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                chars_label,
            )

        painter.setFont(_mono_font(8, QFont.Weight.DemiBold))
        painter.setPen(QPen(QColor(229, 233, 236, 206)))
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 23, rect.width() - 20, 15),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            _elide_middle(self._headline, 28),
        )

        lane_left = rect.left() + 34.0
        lane_right = rect.right() - 34.0
        lane_y = rect.top() + 68.0
        if lane_right <= lane_left:
            painter.end()
            return

        base_line = QLinearGradient(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))
        base_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        base_line.setColorAt(0.26, QColor(246, 248, 250, 7))
        base_line.setColorAt(0.72, QColor(186, 224, 244, 5))
        base_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(base_line), 0.42))
        painter.drawLine(QPointF(lane_left, lane_y), QPointF(lane_right, lane_y))

        sweep_x = lane_left + (lane_right - lane_left) * phase
        sweep = QLinearGradient(QPointF(max(lane_left, sweep_x - 36.0), lane_y), QPointF(sweep_x + 12.0, lane_y))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.72, QColor(214, 232, 238, 12))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 0.48))
        painter.drawLine(QPointF(max(lane_left, sweep_x - 36.0), lane_y), QPointF(min(lane_right, sweep_x + 12.0), lane_y))

        painter.setFont(_mono_font(7, QFont.Weight.DemiBold))
        count = max(1, len(self._entries))
        for index, row in enumerate(self._entries):
            x = lane_left + (lane_right - lane_left) * (index / max(1, count - 1))
            state = row.get("state", "pending")
            active = state == "active"
            done = state == "done"
            alpha = 78 if active else 48 if done else 20
            size = 5.6 if active else 4.6 if done else 3.5
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(QRectF(x - size / 2 + 0.8, lane_y - size / 2 + 1.0, size, size))
            painter.setBrush(QColor(246, 248, 250, 20 if active else 10 if done else 4))
            painter.setPen(QPen(QColor(246, 248, 250, alpha), 0.52))
            painter.drawRect(QRectF(x - size / 2, lane_y - size / 2, size, size))
            painter.setPen(QPen(QColor(246, 248, 250, 64 if active else 34), 0.30))
            painter.drawText(
                QRectF(x - 19, lane_y - 20, 38, 12),
                Qt.AlignmentFlag.AlignCenter,
                row.get("code", ""),
            )
            painter.setPen(QPen(QColor(theme.FG if active else theme.FG_DIM)))
            painter.drawText(
                QRectF(x - 30, lane_y + 8, 60, 13),
                Qt.AlignmentFlag.AlignCenter,
                _elide_middle(row.get("label", ""), 8),
            )

        painter.end()


class _SidebarStateField(QFrame):
    """Quiet source field for curriculum sidebar when no lesson list is available."""

    def __init__(self, title: str, body: str, *, status: str, tone: str = "neutral", parent=None):
        super().__init__(parent)
        self._tone = tone
        self.setMinimumHeight(230 if tone == "accent" else 178)
        self.setObjectName("SidebarStateField")
        color = theme.FG if tone == "accent" else theme.FG_DIM
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAccessibleName(title)
        self.setStyleSheet(
            "QFrame#SidebarStateField { background: transparent; border: none; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(15, 14, 15, 14)
        root.setSpacing(11)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        top.addWidget(_PixelLabel("STATE", scale=1, color=theme.FG_FAINT), 0)
        self._status_label = QLabel(status)
        self._status_label.setStyleSheet(
            f"color: {color}; background: rgba(255,255,255,3); "
            "border: none; border-top: 1px solid rgba(255,255,255,9); "
            "border-bottom: 1px solid rgba(255,255,255,4); "
            f"font-family: {theme.FONT_UI}; "
            "padding: 3px 7px; font-size: 10px; font-weight: 700;"
        )
        top.addWidget(self._status_label, 0)
        top.addStretch(1)
        root.addLayout(top)

        self._signal_strip = _SidebarSignalStrip(tone=tone, active=(tone == "accent"))
        root.addWidget(self._signal_strip)

        self._title_label = QLabel(title)
        self._title_label.setWordWrap(True)
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; background: transparent; "
            "font-size: 13px; font-weight: 700;"
        )
        root.addWidget(self._title_label)

        self._body_label = QLabel(body)
        self._body_label.setWordWrap(True)
        self._body_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "font-size: 11px; line-height: 145%;"
        )
        root.addWidget(self._body_label)

        self._live_queue = _LiveModelQueueRail()
        self._live_queue.setVisible(tone == "accent")
        if tone == "accent":
            self._live_queue.set_waiting(title, body, status)
        root.addWidget(self._live_queue)

    def set_progress(
        self,
        title: str,
        body: str,
        status: str = "复盘模型",
        event: dict | object | None = None,
    ) -> None:
        clean_title = (title or "").strip()
        clean_body = (body or "").strip()
        if clean_title:
            self.setAccessibleName(clean_title)
            self._title_label.setText(clean_title)
        if clean_body:
            self._body_label.setText(clean_body)
        if status:
            self._status_label.setText(status)
        if event is not None:
            self._live_queue.setVisible(True)
            self._live_queue.apply_generation_progress(event)
        elif self._tone == "accent":
            self._live_queue.set_waiting(clean_title, clean_body, status)

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._tone == "accent"
        risk = self._tone == "risk"

        _paint_source_route_surface(
            painter,
            rect,
            active=active,
            fill_alpha=3 if active else 2 if risk else 1,
            edge_alpha=6 if active else 5 if risk else 3,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 11 if active else 8 if risk else 4))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 22, 0.58, rect.height() - 44))

        if active:
            console_line = QLinearGradient(
                QPointF(rect.left() + 14.0, rect.bottom() - 18.0),
                QPointF(rect.right() - 14.0, rect.bottom() - 18.0),
            )
            console_line.setColorAt(0.0, QColor(255, 255, 255, 0))
            console_line.setColorAt(0.42, QColor(246, 248, 250, 5))
            console_line.setColorAt(0.72, QColor(214, 232, 238, 4))
            console_line.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(console_line), 0.30))
            painter.drawLine(
                QPointF(rect.left() + 14.0, rect.bottom() - 18.0),
                QPointF(rect.right() - 14.0, rect.bottom() - 18.0),
            )
        painter.end()


class _LessonRepairSignal(QFrame):
    """Static source-line diagnostic for a failed lesson node."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setMinimumSize(246, 132)
        self.setMaximumWidth(292)
        self.setAccessibleName("复盘节点恢复源线")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(266, 138)

    def uses_source_ports(self) -> bool:
        return True

    def uses_shared_micro_scene_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic phase for UI audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _draw_node(
        self,
        painter: QPainter,
        point: QPointF,
        radius: float,
        tone: str,
        *,
        active: bool = False,
    ) -> None:
        _paint_source_port(painter, point, radius * 1.55, tone, active=active)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        _paint_source_route_surface(painter, rect, fill_alpha=3, edge_alpha=8)
        y = rect.center().y() - 6.0
        left = QPointF(rect.left() + rect.width() * 0.18, y)
        mid = QPointF(rect.center().x(), y)
        right = QPointF(rect.right() - rect.width() * 0.18, y)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 0.8))
        painter.drawLine(left, right)
        painter.setPen(QPen(QColor(_COURSE_ACCENT), 1.0))
        painter.drawLine(left, mid)

        self._draw_node(painter, left, 6.4, theme.DEBT_MUTED)
        self._draw_node(painter, mid, 8.0, theme.DEBT_PRIMARY, active=True)
        self._draw_node(painter, right, 6.4, theme.DEBT_RISK)

        label_font = QFont()
        label_font.setPointSize(9)
        label_font.setBold(True)
        painter.setFont(label_font)
        for label, point, color in (
            ("证据", left, theme.FG_FAINT),
            ("复盘节点", mid, theme.FG),
            ("重试", right, theme.FG_DIM),
        ):
            painter.setPen(QPen(QColor(color)))
            painter.drawText(
                QRectF(point.x() - 34, point.y() + 16, 68, 14),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
        painter.end()


class _LessonRetryCommandButton(QPushButton):
    """Cold black retry command for a failed curriculum node."""

    def __init__(self, text: str = "重新生成当前节点", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(168, 48)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_route_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=11 if enabled else 4,
            edge_alpha=22 if enabled else 10,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(painter, node, 13.6, theme.FG, active=engaged)
        self._paint_retry_glyph(painter, node, enabled)

        font = painter.font()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 34,
            rect.top() + 8,
            max(34, rect.width() - 42),
            rect.height() - 14,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_retry_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(QPointF(center.x() - 4.2, center.y() - 2.8), QPointF(center.x() + 3.8, center.y() - 2.8))
        painter.drawLine(QPointF(center.x() - 4.2, center.y() - 2.8), QPointF(center.x() - 4.2, center.y() + 2.8))
        painter.drawLine(QPointF(center.x() - 4.2, center.y() + 2.8), QPointF(center.x() + 2.2, center.y() + 2.8))
        painter.drawLine(QPointF(center.x() + 3.8, center.y() - 2.8), QPointF(center.x() + 1.8, center.y() - 4.8))
        painter.drawLine(QPointF(center.x() + 3.8, center.y() - 2.8), QPointF(center.x() + 1.8, center.y() - 0.8))
        painter.restore()


class _CurriculumRegenerateCommandButton(QPushButton):
    """Cold black command for regenerating the full lesson path."""

    def __init__(self, text: str = "重新编排路线", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(146, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def uses_source_ports(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_route_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=10 if enabled else 4,
            edge_alpha=21 if enabled else 10,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 12))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(painter, node, 13.2, theme.FG, active=engaged)
        self._paint_path_glyph(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 34,
            rect.top() + 8,
            max(34, rect.width() - 42),
            rect.height() - 13,
        )
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, int(text_rect.width())
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_path_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.SquareCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() + 3.6, center.y() - 3.1),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() - 3.1),
            QPointF(center.x() + 3.6, center.y() + 2.7),
        )
        painter.drawLine(
            QPointF(center.x() + 3.6, center.y() + 2.7),
            QPointF(center.x() - 2.2, center.y() + 2.7),
        )
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() - 2.2, center.y() - 5.0),
        )
        painter.drawLine(
            QPointF(center.x() - 4.4, center.y() - 3.1),
            QPointF(center.x() - 2.2, center.y() - 1.1),
        )
        painter.restore()


def _lesson_failure_guidance(reason: str) -> str:
    normalized = (reason or "").strip().lower()
    if any(token in normalized for token in ("401", "403", "api key", "凭据", "权限")):
        return "当前模型没有通过连接验证。课程地图和项目证据已保留；重新连接或更换模型后，会回到当前节点。"
    if any(token in normalized for token in ("超时", "timeout", "停顿过久")):
        return "模型在规定时间内没有完成回答。当前位置已保留；先重试当前节点，如果仍然超时再更换模型。"
    if any(token in normalized for token in ("429", "请求较多", "rate limit", "限流")):
        return "模型服务当前繁忙。当前位置已保留；稍后重试当前节点即可，不会重复前面的课程。"
    if any(token in normalized for token in ("连接", "503", "502", "504", "service unavailable")):
        return "模型服务暂时没有恢复连接。当前位置已保留；可以直接重试，或换一条可用的模型链路。"
    if any(token in normalized for token in ("格式", "结构", "json", "解析")):
        return "模型返回的课程结构没有通过质量检查。当前路线未受影响；只需重新生成这个节点。"
    return "模型没有完成当前节点。课程地图、项目证据和学习位置都已保留，可以直接重试或更换模型。"


class _LessonRepairRoute(QFrame):
    """Source-line recovery route for lesson generation failures."""

    retry_requested = Signal()
    model_setup_requested = Signal()

    def __init__(self, lesson_title: str, reason: str, parent=None):
        super().__init__(parent)
        self.setObjectName("LessonRepairRoute")
        self.setAccessibleName("复盘节点恢复源线")
        self.setMaximumWidth(780)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#LessonRepairRoute { "
            "background: transparent; border: none; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(16)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        top.addWidget(_PixelLabel("RECOVERY NODE", scale=1, color=theme.FG_FAINT), 0)
        self._status_node = QLabel("生成未完成")
        self._status_node.setAccessibleName("复盘节点恢复状态源节点")
        apply_pixel_title(self._status_node, 9)
        top.addWidget(self._status_node, 0)
        continuity = QLabel("左侧复盘路线已保留")
        continuity.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; font-size: 12px;"
        )
        top.addWidget(continuity, 0)
        top.addStretch(1)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(20)
        self._signal = _LessonRepairSignal()
        body.addWidget(self._signal, 0, Qt.AlignmentFlag.AlignTop)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 2, 0, 0)
        copy.setSpacing(10)

        self._title_label = QLabel("当前节点暂未生成")
        self._title_label.setWordWrap(True)
        apply_pixel_title(self._title_label, 17)
        copy.addWidget(self._title_label)

        self._lesson_label = QLabel(_elide_middle(lesson_title, 72))
        self._lesson_label.setWordWrap(True)
        self._lesson_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "font-size: 13px; font-weight: 650;"
        )
        copy.addWidget(self._lesson_label)

        self._reason_label = QLabel(f"原因: {reason}")
        self._reason_label.setTextFormat(Qt.TextFormat.PlainText)
        self._reason_label.setWordWrap(True)
        self._reason_label.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; "
            f"font-family: {theme.FONT_MONO}; padding: 8px 0; font-size: 13px;"
        )
        copy.addWidget(self._reason_label)

        guidance = QLabel(_lesson_failure_guidance(reason))
        guidance.setWordWrap(True)
        guidance.setStyleSheet(
            f"color: {theme.FG_FAINT}; background: transparent; "
            "font-size: 13px; line-height: 145%;"
        )
        copy.addWidget(guidance)
        self._guidance_label = guidance
        self.setAccessibleDescription(
            f"{self._title_label.text()}: {reason}. {guidance.text()}"
        )

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 2, 0, 0)
        actions.setSpacing(10)
        self._retry_btn = _LessonRetryCommandButton("重新生成当前节点")
        self._retry_btn.setAccessibleName("重新生成当前节点")
        self._retry_btn.setToolTip("只重新生成当前节点，保留左侧复盘路线")
        self._retry_btn.clicked.connect(self.retry_requested.emit)
        actions.addWidget(self._retry_btn, 0)
        self._model_btn = _LessonRetryCommandButton("更换复盘模型")
        self._model_btn.setAccessibleName("更换复盘模型后继续当前节点")
        self._model_btn.setToolTip("保留当前课程地图和项目证据，只更换生成模型")
        self._model_btn.clicked.connect(self.model_setup_requested.emit)
        actions.addWidget(self._model_btn, 0)
        actions.addStretch(1)
        copy.addLayout(actions)
        copy.addStretch(1)

        body.addLayout(copy, 1)
        root.addLayout(body)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        _paint_source_route_surface(painter, rect, fill_alpha=4, edge_alpha=13)
        painter.end()


class CurriculumView(QWidget):
    """Stack 第 3 页. 没课表显示生成中, 有课表显示 sidebar + lesson page."""

    code_ref_clicked = Signal(str, int)
    exercise_submitted = Signal(str, str)  # lesson_id, answer
    exercise_draft_changed = Signal(str, str)
    exercise_executed = Signal(str, str, str, int, int)
    exercise_runtime_started = Signal(str, str)
    exercise_runtime_recorded = Signal(str, str, str, str, int, int, str)
    exercise_runtime_invalidated = Signal(str, str)
    repair_retry_requested = Signal(str)
    lesson_story_entered = Signal(str)
    lesson_completed = Signal(str)
    teaching_completed = Signal(str)
    part_completed = Signal(int)
    course_results_requested = Signal()
    ask_chat = Signal(str)
    regenerate_requested = Signal()
    model_setup_requested = Signal()
    lesson_model_setup_requested = Signal(str)
    # Step 2m: 段落 inline review — 传 (lesson_title, lesson_content_md, paragraph_text, question, widget)
    inline_review_submitted = Signal(str, str, str, str, object)

    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.setAccessibleName("课程闯关页面")
        self.setAccessibleDescription("浏览按项目证据生成的课程地图和当前学习关卡")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._config = config
        self._curriculum: Curriculum | None = None
        self._project_context_epoch = 0
        self._lesson_rows: dict[str, _LessonRouteRow] = {}
        self._lesson_items: dict[str, _LessonListItem] = {}
        self._sidebar_state_field: _SidebarStateField | None = None
        self._game_states: dict[str, dict] = {}
        self._lesson_cards = self._lesson_rows  # Backward-compatible route alias for older controller code.
        self._active_lesson_id: str | None = None
        self._lesson_error_route: _LessonRepairRoute | None = None
        self._model_setup_required = False
        self._model_ready = True
        self._model_readiness_provider: Callable[[], bool] | None = None
        self._celebrated_parts: set[int] = set()
        self._pending_map_return = False
        self._pending_unlock_lesson_id = ""
        self._completion_rejection: tuple[str, str] | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(_CURRICULUM_AMBIENT_INTERVAL_MS)
        self._timer.timeout.connect(self._advance_background)
        self.setStyleSheet("background: transparent;")
        self._build()
        bump_explicit_font_sizes(self, 2)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not self._model_setup_required:
            self._learning_cue.play_event("lesson_opened")
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        pending_map_return = self._pending_map_return
        self._learning_cue.stop_animation()
        self._beat_overlay.reset()
        self._quest_map.stop_animations()
        super().hideEvent(event)
        if pending_map_return:
            self.show_course_map()

    def _sync_ambient_timer(self) -> None:
        should_run = (
            self.isVisible()
            and not self._model_setup_required
            and not theme.reduce_motion_enabled()
        )
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def _advance_background(self) -> None:
        if self._model_setup_required or theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self._phase = (self._phase + 0.11) % 1.0
        self._learning_cue.set_animation_phase(self._phase)
        self._progress.set_visual_phase(self._phase)
        self._handoff_rail.set_animation_phase(self._phase)
        if self._sidebar_state_field is not None:
            self._sidebar_state_field._signal_strip.set_animation_phase(self._phase)
            self._sidebar_state_field._live_queue.set_animation_phase(self._phase)
        if self._body_stack.currentWidget() is self._map_scroll:
            self._quest_map.set_visual_phase(self._phase)
        else:
            for row in self._lesson_rows.values():
                row.set_visual_phase(self._phase)

    def resizeEvent(self, event):  # noqa: N802 - Qt override
        if hasattr(self, "_beat_overlay"):
            self._beat_overlay.setGeometry(self.rect())
        super().resizeEvent(event)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        content = rect.adjusted(14, 10, -14, -14)
        self._paint_curriculum_black_field(painter, content)
        painter.end()

    def uses_curriculum_route_plane(self) -> bool:
        return False

    def uses_curriculum_black_field(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_low_power_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_quiet_curriculum_command_rows(self) -> bool:
        return True

    def uses_quiet_generation_workspace(self) -> bool:
        return True

    def uses_calm_task_console(self) -> bool:
        return True

    def _paint_curriculum_black_field(self, painter: QPainter, content: QRectF) -> None:
        base = QLinearGradient(content.topLeft(), content.bottomRight())
        base.setColorAt(0.0, QColor(theme.WORKSPACE_SURFACE))
        base.setColorAt(0.44, QColor(theme.WORKSPACE_PANEL))
        base.setColorAt(1.0, QColor(theme.WORKSPACE_BG))
        painter.fillRect(content, QBrush(base))
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_black_field_lumen(
            painter,
            content.adjusted(8.0, 6.0, -8.0, -10.0),
            phase + 0.11,
            tone="#D6E8EE",
            intensity=0.14,
            upper_bias=0.16,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.48))
        painter.drawLine(content.topLeft(), content.topRight())

    def _paint_curriculum_motion_accents(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            content.adjusted(42.0, 34.0, -42.0, -38.0),
            phase + 0.09,
            density=2,
            tone="#D6E8EE",
            signal_alpha=1,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(
                content.right() - 58.0,
                content.top() + 28.0,
                24.0,
                20.0,
            ),
            phase + 0.18,
            tone="#D6E8EE",
            alpha=2,
        )

    def _paint_curriculum_route_plane(self, painter: QPainter, content: QRectF) -> None:
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        line_y = content.top() + content.height() * 0.58
        line_left = content.left() + 46.0
        line_right = content.right() - 46.0
        route = QLinearGradient(QPointF(line_left, line_y), QPointF(line_right, line_y))
        route.setColorAt(0.0, QColor(255, 255, 255, 0))
        route.setColorAt(0.32, QColor(246, 248, 250, 5))
        route.setColorAt(0.68, QColor(214, 232, 238, 7))
        route.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(route), 0.52))
        painter.drawLine(QPointF(line_left, line_y), QPointF(line_right, line_y))

        for ratio in (0.22, 0.50, 0.78):
            x = line_left + (line_right - line_left) * ratio
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(214, 232, 238, 12))
            painter.drawRect(QRectF(x - 1.5, line_y - 1.5, 3.0, 3.0))

        pulse_x = line_left + (line_right - line_left) * phase
        pulse = QLinearGradient(
            QPointF(pulse_x - 42.0, line_y),
            QPointF(pulse_x + 18.0, line_y),
        )
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.68, QColor(214, 232, 238, 18))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(pulse), 0.68))
        painter.drawLine(QPointF(pulse_x - 42.0, line_y), QPointF(pulse_x + 18.0, line_y))

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # 顶部条: 项目名 + 进度 + 重新生成
        self._top_wrap = QFrame()
        self._top_wrap.setObjectName("CurriculumTopBar")
        self._top_wrap.setStyleSheet(
            f"QFrame#CurriculumTopBar {{ background: {theme.WORKSPACE_PANEL}; "
            "border: none; border-bottom: 1px solid rgba(255,255,255,14); }"
        )
        self._top_wrap.setMinimumHeight(160)
        topbar = QVBoxLayout(self._top_wrap)
        topbar.setContentsMargins(24, 10, 20, 10)
        topbar.setSpacing(8)
        self._command_wrap = QWidget()
        self._command_wrap.setObjectName("CurriculumMapCommands")
        self._command_wrap.setStyleSheet("background: transparent; border: none;")
        command_row = QHBoxLayout(self._command_wrap)
        command_row.setContentsMargins(0, 0, 0, 0)
        command_row.setSpacing(22)

        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(2)
        title_box.addWidget(_PixelLabel("COURSE", scale=1, color=theme.FG_FAINT))
        self._title_label = QLabel("复盘路线")
        self._title_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 720; background: transparent;"
        )
        self._title_label.setMaximumWidth(360)
        title_box.addWidget(self._title_label)
        self._project_caption = _PathElideLabel("等待项目接入")
        self._project_caption.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 12px; background: transparent;"
        )
        self._project_caption.setMaximumWidth(500)
        title_box.addWidget(self._project_caption)
        command_row.addLayout(title_box, 0)

        self._handoff_rail = _ProjectHandoffRail()
        command_row.addWidget(self._handoff_rail, 1)

        self._progress = _LessonProgressRail()
        self._progress.setAccessibleName("课程闯关进度")
        self._progress.setMaximum(100)
        self._progress.setValue(0)
        self._progress.setFormat("0/0")
        command_row.addWidget(self._progress)

        self._regen_btn = _CurriculumRegenerateCommandButton("重新编排路线")
        self._regen_btn.setAccessibleName("重新编排路线")
        self._regen_btn.setAccessibleDescription("重新读取项目证据并生成完整课程地图")
        self._regen_btn.clicked.connect(self.regenerate_requested)
        self._regen_btn.setEnabled(False)
        command_row.addWidget(self._regen_btn)
        topbar.addWidget(self._command_wrap)

        self._learning_cue = _LearningGuideCue()
        topbar.addWidget(self._learning_cue)

        outer.addWidget(self._top_wrap)

        self._body_stack = QStackedWidget()
        self._body_stack.setStyleSheet("QStackedWidget { background: transparent; border: none; }")

        self._map_scroll = QScrollArea()
        self._map_scroll.setAccessibleName("课程闯关路线")
        self._map_scroll.setWidgetResizable(True)
        self._map_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._map_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 5px; margin: 18px 2px; }"
            "QScrollBar::handle:vertical { background: rgba(145,163,159,24); min-height: 44px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        self._quest_map = _CourseQuestMap()
        self._quest_map.lesson_clicked.connect(self._open_lesson)
        self._quest_map.course_results_requested.connect(
            self.course_results_requested
        )
        self._map_scroll.setWidget(self._quest_map)
        self._body_stack.addWidget(self._map_scroll)

        lesson_shell = QFrame()
        lesson_shell.setStyleSheet("background: transparent; border: none;")
        lesson_layout = QVBoxLayout(lesson_shell)
        lesson_layout.setContentsMargins(0, 0, 0, 0)
        lesson_layout.setSpacing(0)
        lesson_commands = QHBoxLayout()
        lesson_commands.setContentsMargins(24, 4, 24, 4)
        self._map_btn = QPushButton("←  返回课程路线")
        self._map_btn.setAccessibleName("返回课程路线")
        self._map_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._map_btn.setStyleSheet(
            f"QPushButton {{ color: {theme.FG}; background: transparent; border: none; "
            "padding: 7px 3px; font-size: 13px; font-weight: 700; text-align: left; }"
            f"QPushButton:hover {{ color: {_COURSE_ACCENT}; }}"
            f"QPushButton:focus {{ border-bottom: 1px solid {theme.FOCUS_RING}; }}"
        )
        self._map_btn.clicked.connect(self.show_course_map)
        self._map_btn.hide()
        lesson_commands.addWidget(self._map_btn)
        lesson_commands.addStretch(1)
        lesson_layout.addLayout(lesson_commands)

        # 关卡内部保留证据导航 + 学习页，地图不再挤在这一列里。
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setHandleWidth(1)
        self._splitter.setStyleSheet(
            "QSplitter { background: transparent; }"
            "QSplitter::handle { background: rgba(255,255,255,3); }"
        )

        self._sidebar = QListWidget()
        self._sidebar.setAccessibleName("课程闯关地图")
        self._sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._sidebar.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._sidebar.setStyleSheet(
            f"QListWidget {{ background: {theme.WORKSPACE_BG}; border: none; "
            "border-right: 1px solid rgba(255,255,255,14); outline: 0; padding: 30px 18px 30px 18px; }"
            "QListWidget::item { background: transparent; border: none; padding: 0; }"
            "QListWidget::item:hover { background: transparent; }"
            "QListWidget::item:selected { background: transparent; }"
            "QListWidget QScrollBar:vertical { background: transparent; width: 4px; margin: 18px 1px 18px 1px; }"
            "QListWidget QScrollBar::handle:vertical { background: rgba(214,232,238,18); min-height: 30px; }"
            "QListWidget QScrollBar::handle:vertical:hover { background: rgba(245,248,250,34); }"
            "QListWidget QScrollBar::add-line:vertical, QListWidget QScrollBar::sub-line:vertical { height: 0px; }"
            "QListWidget QScrollBar::add-page:vertical, QListWidget QScrollBar::sub-page:vertical { background: transparent; }"
        )
        self._sidebar.setMinimumWidth(370)
        self._sidebar.itemClicked.connect(self._on_sidebar_clicked)
        self._sidebar.itemActivated.connect(self._on_sidebar_clicked)
        self._splitter.addWidget(self._sidebar)

        self._lesson_page = LessonPage()
        self._lesson_page.code_ref_clicked.connect(self.code_ref_clicked)
        self._lesson_page.exercise_submitted.connect(self.exercise_submitted)
        self._lesson_page.exercise_draft_changed.connect(
            self.exercise_draft_changed
        )
        self._lesson_page.exercise_executed.connect(self.exercise_executed)
        self._lesson_page.exercise_runtime_started.connect(self.exercise_runtime_started)
        self._lesson_page.exercise_runtime_recorded.connect(self.exercise_runtime_recorded)
        self._lesson_page.exercise_runtime_invalidated.connect(
            self.exercise_runtime_invalidated
        )
        self._lesson_page.repair_retry_requested.connect(self.repair_retry_requested)
        self._lesson_page.lesson_completed.connect(self._on_lesson_completed)
        self._lesson_page.teaching_completed.connect(self.teaching_completed)
        self._lesson_page.ask_chat.connect(self.ask_chat)
        self._lesson_page.state_action_requested.connect(self.model_setup_requested)
        self._lesson_page.quest_started.connect(self._open_lesson)
        self._lesson_page.inline_review_submitted.connect(self.inline_review_submitted)
        self._splitter.addWidget(self._lesson_page)

        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 3)
        self._splitter.setSizes([380, 900])
        self._splitter.setChildrenCollapsible(False)
        lesson_layout.addWidget(self._splitter, 1)
        self._body_stack.addWidget(lesson_shell)
        self._body_stack.setCurrentWidget(lesson_shell)
        outer.addWidget(self._body_stack, 1)

        self._beat_overlay = _QuestBeatOverlay(self)
        self._beat_overlay.blocking_changed.connect(self._set_blocking_beat_active)
        self._beat_overlay.dismissed.connect(self._on_beat_dismissed)
        self._pending_model_route_name = ""
        self._applying_model_route_name = ""

        # 默认空状态
        self._set_sidebar_state(
            "等待项目接入",
            "导入项目后，这里会生成按顺序解锁的课程地图。",
            status="未接入",
        )
        self._lesson_page.show_loading("课程地图尚未生成。debrief 会先整理项目证据，再生成按顺序学习的关卡。")

    # ---------- 状态管理 ----------

    def reset_project_context(self) -> None:
        """Clear view state that belongs to the project being left."""
        self._project_context_epoch += 1
        self._curriculum = None
        self._map_btn.hide()
        self._game_states.clear()
        self._active_lesson_id = None
        self._lesson_error_route = None
        self._celebrated_parts.clear()
        self._pending_map_return = False
        self._pending_unlock_lesson_id = ""
        self._pending_model_route_name = ""
        self._applying_model_route_name = ""
        self._beat_overlay.reset()
        self._set_lesson_chrome(False)
        self._quest_map.set_active_lesson(None)
        self._quest_map.set_states({})
        self._quest_map.set_model_required_lesson(None)
        self._quest_map.set_lessons([])
        self._quest_map.set_recovery_activity({})
        self._handoff_rail.set_next_step("等待路线")
        self._set_sidebar_state(
            "等待项目接入",
            "导入项目后，这里会生成按顺序解锁的课程地图。",
            status="未接入",
        )
        self._lesson_page.show_loading(
            "正在切换项目。debrief 会先整理当前项目证据，再生成新的课程地图。"
        )

    def set_project_context(
        self,
        current_path: Path | str | None,
        previous_path: Path | str | None = None,
    ) -> None:
        current = Path(current_path) if current_path else None
        previous = Path(previous_path) if previous_path else None
        if current is None:
            self._title_label.setText("课程闯关")
            self._project_caption.setText("等待项目接入")
            self._handoff_rail.set_paths(None)
            self._handoff_rail.set_next_step("等待路线")
            return

        self._title_label.setText(_path_name(current))
        self._project_caption.setText(str(current))
        self._project_caption.setToolTip(str(current))
        self._handoff_rail.set_paths(current, previous)
        self._sync_handoff_route()

    def _sync_handoff_route(self) -> None:
        if self._curriculum is None:
            self._handoff_rail.set_next_step("等待路线")
            return
        brief = current_quest_brief(
            self._curriculum.skeleton,
            self._game_states,
        )
        if brief is None:
            label = "课程完成"
        elif self._lesson_requires_model(brief.lesson_id):
            label = self._model_setup_action_text()
        elif brief.state == "review_due":
            label = f"复习第 {brief.position} 关"
        elif brief.state == "available":
            label = f"开始第 {brief.position} 关"
        else:
            label = f"继续第 {brief.position} 关"
        self._handoff_rail.set_next_step(label)

    def set_model_ready(self, ready: bool) -> None:
        self._model_ready = bool(ready)
        self._sync_model_requirement()

    def set_model_readiness_provider(
        self,
        provider: Callable[[], bool] | None,
    ) -> None:
        """Resolve model readiness from the request router when a quest opens."""
        self._model_readiness_provider = provider
        self._sync_model_requirement()

    def _model_is_ready(self) -> bool:
        provider = self._model_readiness_provider
        if provider is None:
            return self._model_ready
        try:
            ready = bool(provider())
        except Exception:
            ready = False
        self._model_ready = ready
        return ready

    def _lesson_requires_model(self, lesson_id: str) -> bool:
        return bool(
            not self._model_is_ready()
            and self._curriculum is not None
            and lesson_id not in self._curriculum.details
        )

    def _api_key_recovery_required(self) -> bool:
        recovery_reader = getattr(self._config, "api_key_recovery_message", None)
        if not callable(recovery_reader):
            return False
        try:
            return bool(str(recovery_reader() or "").strip())
        except Exception:
            return False

    def _model_setup_action_text(self) -> str:
        return "验证 API Key" if self._api_key_recovery_required() else "选择复盘模型"

    def _model_setup_action_description(self) -> str:
        if self._api_key_recovery_required():
            return "API Key 验证后会自动回到这一关，模型路线和课程进度已保留"
        return "选择复盘模型后会自动回到这一关"

    def _sync_model_requirement(self) -> None:
        brief = (
            current_quest_brief(self._curriculum.skeleton, self._game_states)
            if self._curriculum is not None
            else None
        )
        required_lesson_id = (
            brief.lesson_id
            if brief is not None and self._lesson_requires_model(brief.lesson_id)
            else None
        )
        self._quest_map.set_model_required_lesson(
            required_lesson_id,
            action_text=self._model_setup_action_text(),
            action_description=self._model_setup_action_description(),
        )
        self._sync_handoff_route()

    def show_generating(self, msg: str | None = None) -> None:
        self._map_btn.hide()
        if self._pending_model_route_name:
            self._applying_model_route_name = self._pending_model_route_name
            self._pending_model_route_name = ""
            self._learning_cue.play_event(
                "model_applying",
                f"正在用 {self._applying_model_route_name} 重新编排完整课程。",
            )
        self._model_setup_required = False
        self._sync_ambient_timer()
        self._progress.set_state_code("ROUTE / BUILD")
        self._progress.setFormat("生成中")
        self._set_sidebar_state(
            "debrief 正在生成课程地图",
            msg or "正在把项目证据、概念依赖和练习节点排成按顺序解锁的关卡。",
            status="生成中",
            tone="accent",
        )
        # 用动画 indicator (skeleton preset, 显示分钟级耗时 + 阶段性提示)
        # 若已经有 skeleton worker 在跑 (用户切走又切回), 拿它的 start_ts 显示真实 elapsed
        start_ts = self._skeleton_worker_start_ts()
        self._lesson_page.show_loading(text=None, preset="skeleton", start_ts=start_ts)
        self._regen_btn.setText("重新编排路线")
        self._regen_btn.setAccessibleName("重新编排路线")
        self._regen_btn.setAccessibleDescription("正在生成课程地图")
        self._regen_btn.setToolTip("正在生成课程地图")
        self._regen_btn.setEnabled(False)

    def show_refreshing_project_evidence(self, msg: str | None = None) -> None:
        """Show local source reconciliation without implying a model request."""
        self._map_btn.hide()
        self._model_setup_required = False
        self._sync_ambient_timer()
        self._progress.set_state_code("EVIDENCE / REFRESH")
        self._progress.setFormat("更新本地证据")
        body = msg or (
            "重新读取项目文件树和代码入口。已有课程、作答、XP 和掌握记录会保留。"
        )
        self._set_sidebar_state(
            "正在更新项目证据",
            body,
            status="本地扫描",
        )
        self._lesson_page.show_loading(text=None, preset="source_refresh")
        self._regen_btn.setText("正在更新证据")
        self._regen_btn.setAccessibleName("正在更新项目证据")
        self._regen_btn.setAccessibleDescription(
            "正在比对本地代码变化；不会调用复盘模型"
        )
        self._regen_btn.setToolTip("正在比对本地代码变化")
        self._regen_btn.setEnabled(False)

    def show_regenerating_preserving_course(self) -> None:
        """Keep the usable course visible until its replacement is ready."""
        self._model_setup_required = False
        self._sync_ambient_timer()
        self._progress.set_state_code("ROUTE / REFRESH")
        self._progress.setFormat("重新编排中 · 当前路线已保留")
        self._regen_btn.setText("正在重新编排")
        self._regen_btn.setAccessibleName("正在重新编排课程")
        self._regen_btn.setAccessibleDescription(
            "新课程生成完成前，当前课程和学习进度保持可用"
        )
        self._regen_btn.setToolTip("新课程生成完成前，当前路线不会被删除")
        self._regen_btn.setEnabled(False)
        self._learning_cue.play_event(
            "model_applying",
            "正在重新编排课程；新路线完成前，当前课程和学习进度保持不变。",
        )

    def show_regeneration_failed_preserving_course(
        self,
        message: str,
        *,
        model_setup_required: bool = False,
    ) -> None:
        """Restore the regenerate command without replacing the current course."""
        self._model_setup_required = model_setup_required
        self._sync_ambient_timer()
        self._progress.set_state_code("ROUTE / KEPT")
        self._progress.setFormat("原路线已保留")
        self._regen_btn.setText("重试重新编排")
        self._regen_btn.setAccessibleName("重试重新编排课程")
        self._regen_btn.setAccessibleDescription(
            "上次重新编排没有完成；当前课程和学习进度未发生变化"
        )
        self._regen_btn.setToolTip("当前路线已保留，可以稍后重试")
        self._regen_btn.setEnabled(True)
        self._learning_cue.play_event(
            "model_apply_error",
            f"{message.strip()} 当前课程和学习进度没有丢失。",
        )

    def show_route_recovery_pending(self, message: str) -> None:
        """Keep a replacement hidden until its saved progress is migrated."""
        self._model_setup_required = False
        self._map_btn.hide()
        self._sync_ambient_timer()
        self._progress.set_state_code("ROUTE / RECOVER")
        self._progress.setFormat("等待恢复")
        self._set_sidebar_state(
            "课程地图已保存",
            "原课程的作答、XP、掌握度和关卡位置仍在本地恢复。",
            status="待恢复",
            tone="risk",
        )
        self._lesson_page.show_error(message)
        self._regen_btn.setText("继续恢复课程")
        self._regen_btn.setAccessibleName("继续恢复课程")
        self._regen_btn.setAccessibleDescription(
            "只重试本地学习进度迁移，不重新调用复盘模型"
        )
        self._regen_btn.setToolTip("继续恢复作答、XP、掌握度和关卡位置")
        self._regen_btn.setEnabled(True)

    def show_lesson_loading(self, lesson_id: str) -> None:
        self._model_setup_required = False
        self._lesson_error_route = None
        self._sync_ambient_timer()
        self._regen_btn.setEnabled(True)
        spec = self._find_spec(lesson_id)
        if spec:
            self._set_active_lesson(lesson_id)
            row = self._lesson_rows.get(lesson_id)
            if row is not None:
                row.set_progress("正在连接复盘模型", "准备重新生成当前节点")
            self._show_lesson_workspace()
            # 若已有 lesson worker 在跑 (prefetch 提前起的, 或用户切回), 拿它的 start_ts
            start_ts = self._lesson_worker_start_ts(lesson_id)
            self._lesson_page.show_loading(
                text=None, preset="lesson_detail", start_ts=start_ts,
            )

    def clear_lesson_progress(self, lesson_id: str) -> None:
        row = self._lesson_rows.get(lesson_id)
        if row is not None:
            row.clear_progress()

    def apply_generation_progress(self, event: dict | object) -> None:
        if not isinstance(event, dict):
            return
        task = str(event.get("task") or "")
        lesson_id = str(event.get("lesson_id") or "")
        if task == "lesson_detail" and lesson_id:
            row = self._lesson_rows.get(lesson_id)
            if row:
                row.set_progress(
                    str(event.get("title") or event.get("stage_label") or "后台生成中"),
                    str(event.get("message") or ""),
                    str(event.get("model") or "复盘模型"),
                )
            if lesson_id != self._active_lesson_id:
                return
        if task == "skeleton":
            widget = self._sidebar.itemWidget(self._sidebar.item(0)) if self._sidebar.count() else None
            if isinstance(widget, _SidebarStateField):
                widget.set_progress(
                    str(event.get("title") or "debrief 正在编排复盘路线"),
                    str(event.get("message") or ""),
                    str(event.get("model") or "复盘模型"),
                    event=event,
                )
        self._lesson_page.apply_generation_progress(event)

    def _skeleton_worker_start_ts(self) -> float | None:
        """拿当前 skeleton worker 的 start_ts; 没在跑就 None (从 0 起)."""
        mw = getattr(self, "_mw", None) or self.parent()
        # CurriculumView 没存 mw 引用 — 沿 parent 链找 main_window 上的 _curriculum_worker
        w = self._find_attr_on_mw("_curriculum_worker")
        if w is None:
            return None
        try:
            if w.isRunning():
                return getattr(w, "start_ts", None)
        except RuntimeError:
            # 底层 QThread 已删
            return None
        return None

    def _lesson_worker_start_ts(self, lesson_id: str) -> float | None:
        """拿 lesson_id 对应 worker 的 start_ts; 没在跑就 None."""
        workers = self._find_attr_on_mw("_lesson_workers")
        if not workers:
            return None
        w = workers.get(lesson_id)
        if w is None:
            return None
        try:
            if w.isRunning():
                return getattr(w, "start_ts", None)
        except RuntimeError:
            return None
        return None

    def _find_attr_on_mw(self, attr: str):
        """沿 parent 链向上找 MainWindow 上的属性 (CurriculumView 没存 mw 引用)."""
        node = self.parent()
        while node is not None:
            if hasattr(node, attr):
                return getattr(node, attr)
            node = node.parent() if hasattr(node, "parent") else None
        return None

    def show_no_project(self) -> None:
        self._model_setup_required = False
        self._map_btn.hide()
        self._sync_ambient_timer()
        self._progress.set_state_code("PROJECT / WAIT")
        self._progress.setFormat("等待项目")
        self.set_project_context(None)
        self._set_sidebar_state(
            "还没有可复盘的项目",
            "先从「我的 agent」选择项目，或直接拖入项目文件夹。",
            status="等待项目",
            tone="neutral",
        )
        self._lesson_page.show_loading("先从底部「项目记忆」选择项目，或直接拖入项目文件夹。")
        self._regen_btn.setEnabled(False)

    def show_error(self, msg: str) -> None:
        """整体出错 (例如骨架都生不出来) — 才动 sidebar."""
        self._model_setup_required = False
        self._map_btn.hide()
        self._sync_ambient_timer()
        self._progress.set_state_code("ROUTE / ERROR")
        self._progress.setFormat("需处理")
        self._set_sidebar_state(
            "复盘路线生成中断",
            "右侧会显示具体原因。检查配置或稍后重试即可继续。",
            status="需处理",
            tone="risk",
        )
        self._lesson_page.show_error(msg)
        if self._applying_model_route_name:
            self._pending_model_route_name = self._applying_model_route_name
            self._applying_model_route_name = ""
            self._regen_btn.setText("重试新模型")
            self._regen_btn.setAccessibleName("重试新模型编排")
            self._regen_btn.setAccessibleDescription("再次使用新模型生成完整课程地图")
            self._learning_cue.play_event("model_apply_error")
        self._regen_btn.setEnabled(True)

    def show_model_required(self, msg: str, *, retry_enabled: bool = False) -> None:
        """Show a direct recovery command when no review model is configured."""
        self._model_setup_required = True
        self._map_btn.hide()
        self._sync_ambient_timer()
        self._progress.set_state_code("MODEL / WAIT")
        self._progress.setFormat("等待模型")
        self._set_sidebar_state(
            "选择模型后生成课程",
            "项目证据已经保留。连接官方 API 或中转站后会从这里继续。",
            status="等待模型",
            tone="risk",
        )
        self._lesson_page.show_error(msg, action_text="选择复盘模型")
        self._learning_cue.play_event("model_waiting", msg)
        if self._applying_model_route_name:
            self._pending_model_route_name = self._applying_model_route_name
            self._applying_model_route_name = ""
            self._regen_btn.setText("重试新模型")
            self._regen_btn.setAccessibleName("重试新模型编排")
            self._regen_btn.setAccessibleDescription("检查连接后再次生成完整课程地图")
            self._learning_cue.play_event("model_apply_error")
        self._regen_btn.setEnabled(retry_enabled)

    def show_lesson_model_required(
        self,
        lesson_id: str,
        msg: str,
        *,
        title: str = "当前关卡等待模型",
        action_text: str = "选择复盘模型",
        progress_text: str = "当前关卡等待模型",
    ) -> None:
        """Keep cached teaching visible while one lesson waits for a model."""
        self._model_setup_required = True
        self._lesson_error_route = None
        detail_ready = bool(
            self._curriculum
            and self._curriculum.details.get(lesson_id) is not None
        )
        if detail_ready:
            self.show_lesson(lesson_id)
            self._model_setup_required = True
            self._lesson_page.show_model_recovery(
                msg,
                title=title,
                action_text=action_text,
            )
            self._publish_accessible_sections_changed()
        else:
            self._set_active_lesson(lesson_id)
            self._show_lesson_workspace()
            self._lesson_page.show_error(
                msg,
                title=title,
                action_text=action_text,
            )
        self._sync_ambient_timer()
        self._progress.set_state_code("MODEL / WAIT")
        self._progress.setFormat(progress_text)
        self._learning_cue.play_event(
            "model_waiting",
            (
                "当前关卡和进度已保留。重新验证 API Key 后从这里继续。"
                if "API Key" in action_text
                else "当前关卡和进度已保留。选择复盘模型后从这里继续。"
            ),
        )
        self._regen_btn.setEnabled(False)

    def needs_model_setup(self) -> bool:
        return self._model_setup_required

    def show_lesson_error(
        self,
        lesson_id: str,
        msg: str,
        *,
        model_setup_required: bool = False,
    ) -> None:
        """单 lesson 失败 — 保留 sidebar, 只在主区显示恢复源线。"""
        self._model_setup_required = model_setup_required
        self._sync_ambient_timer()
        self._set_active_lesson(lesson_id)
        self._progress.set_state_code("NODE / RETRY")
        self._progress.setFormat("当前关卡待重试")
        row = self._lesson_rows.get(lesson_id)
        if row is not None:
            row.set_generation_failed(msg)
        self._show_lesson_workspace()
        self._lesson_error_route = None
        self._lesson_page._clear()
        v = self._lesson_page._v
        spec = self._find_spec(lesson_id)
        title = spec.title if spec else f"复盘节点 {lesson_id}"
        route = _LessonRepairRoute(title, msg)
        route.retry_requested.connect(lambda: self._retry_failed_lesson(lesson_id))
        route.model_setup_requested.connect(self.model_setup_requested.emit)
        self._lesson_error_route = route
        v.addWidget(route, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(1)
        self._publish_accessible_sections_changed()

    def _retry_failed_lesson(self, lesson_id: str) -> None:
        self.show_lesson_loading(lesson_id)
        self.lesson_open_requested.emit(lesson_id)

    def set_curriculum(self, curr: Curriculum) -> None:
        self._model_setup_required = False
        self._sync_ambient_timer()
        was_regenerating = self._regen_btn.text() == "正在重新编排"
        replacing_course = self._curriculum is not curr
        already_rendered = (
            not replacing_course
            and len(self._lesson_rows) == len(curr.skeleton)
            and all(spec.id in self._lesson_rows for spec in curr.skeleton)
        )
        self._curriculum = curr
        self._lesson_page.set_language(curr.language)
        applied_model = self._applying_model_route_name
        self._applying_model_route_name = ""
        self._pending_model_route_name = ""
        self._regen_btn.setText("重新编排路线")
        self._regen_btn.setAccessibleName("重新编排路线")
        self._regen_btn.setAccessibleDescription("重新读取项目证据并生成完整课程地图")
        self._regen_btn.setToolTip("重新读取项目证据并生成完整课程地图")
        if applied_model:
            self._learning_cue.play_event(
                "model_applied",
                f"{applied_model} 已完成课程编排。接下来从当前可用关卡继续。",
            )
        elif was_regenerating:
            self._learning_cue.play_event(
                "source_refreshed",
                "课程已重新编排，当前进度、已掌握概念和历史学习记录保持不变。",
            )
        if already_rendered:
            self.set_project_context(curr.project_path)
            self._regen_btn.setEnabled(True)
            return
        parts = {spec.part for spec in curr.skeleton}
        self._celebrated_parts = {
            part for part in parts
            if all(spec.status == "completed" for spec in curr.skeleton if spec.part == part)
        }
        self.set_project_context(curr.project_path)
        self._refresh_sidebar()
        self._quest_map.set_lessons(curr.skeleton)
        self._quest_map.set_states(self._game_states)
        self._quest_map.set_recovery_activity(curr.recovery_activity)
        self._sync_model_requirement()
        if replacing_course or not self._active_lesson_id:
            self.show_course_map()
        self._regen_btn.setEnabled(True)
        # Step 2h.A: 首次进课程页弹引导蒙层
        self._maybe_show_onboarding()
        bump_explicit_font_sizes(self, 2)

    def set_game_states(self, states: list[dict]) -> None:
        next_states = {
            str(row.get("lesson_id") or ""): dict(row)
            for row in states if row.get("lesson_id")
        }
        if next_states == self._game_states:
            return
        self._game_states = next_states
        self._sync_handoff_route()
        self._quest_map.set_states(self._game_states)
        self._sync_model_requirement()
        for lesson_id, row in self._lesson_rows.items():
            state = self._game_states.get(lesson_id)
            if state:
                item = self._lesson_items.get(lesson_id)
                row.set_game_state(
                    str(state.get("state") or "available"),
                    str(state.get("micro_goal") or ""),
                    int(state.get("support_level") or 0),
                )
                if item:
                    item.set_game_state(
                        str(state.get("state") or "available"),
                        str(state.get("micro_goal") or ""),
                        int(state.get("support_level") or 0),
                    )
        if not self._active_lesson_id:
            self._show_course_brief()

    def update_game_state(self, lesson_id: str, state: dict) -> None:
        base = lesson_id.split("#", 1)[0]
        self._game_states[base] = {
            **self._game_states.get(base, {}),
            **dict(state),
        }
        self._sync_handoff_route()
        self._quest_map.set_states(self._game_states)
        self._sync_model_requirement()
        row = self._lesson_rows.get(base)
        if row:
            row.set_game_state(
                str(state.get("state") or "available"),
                str(state.get("micro_goal") or ""),
                int(state.get("support_level") or 0),
            )
        item = self._lesson_items.get(base)
        if item:
            item.set_game_state(
                str(state.get("state") or "available"),
                str(state.get("micro_goal") or ""),
                int(state.get("support_level") or 0),
            )
        if not self._active_lesson_id:
            self._show_course_brief()

    def _show_course_brief(self, message: str = "") -> None:
        if not self._curriculum:
            return
        brief = current_quest_brief(self._curriculum.skeleton, self._game_states)
        if brief is None:
            self._lesson_page.show_empty_state(
                "本轮课程已经完成。复习到期后会在这里生成新的迁移关卡。"
            )
            return
        body = message.strip() or (
            (
                f"已从本地项目索引整理出 {brief.total} 关完整路线。"
                "连接复盘模型后，会按这张地图生成逐关讲解和练习。"
            )
            if self._curriculum.outline_source == "local"
            else (
                f"这是第 {brief.position} 关，共 {brief.total} 关。"
                "先理解真实项目中的行为，再用一次练习证明你已经掌握。"
            )
        )
        self._lesson_page.show_empty_state(body, brief)

    def show_learning_event(self, event: str, message: str = "") -> None:
        self._learning_cue.play_event(event, message)

    def show_model_route_changed(self, model_name: str) -> None:
        """Explain how a newly selected model affects an existing course."""
        name = (model_name or "新模型").strip()
        self._pending_model_route_name = name
        self._applying_model_route_name = ""
        self._regen_btn.setText("应用新模型")
        self._regen_btn.setAccessibleName(f"应用 {name} 重新编排课程")
        self._regen_btn.setAccessibleDescription(
            "后续判分和新内容已使用新模型；点击后重新生成完整课程地图"
        )
        self._regen_btn.setToolTip(
            f"后续判分与新内容已使用 {name}；点击后让它重新编排完整课程。"
        )
        self._regen_btn.setEnabled(self._curriculum is not None)
        self._learning_cue.play_event(
            "model_updated",
            f"{name} 已接入。后续判分和新内容会使用它；当前课程保持不变，"
            "点“应用新模型”才会重新编排整条路线。",
        )

    def show_quest_feedback(
        self,
        grade: str,
        *,
        correct_chain: int = 0,
        support_level: int = 0,
        repaired: bool = False,
    ) -> None:
        beat = quest_beat_for_grade(
            grade,
            correct_chain=correct_chain,
            support_level=support_level,
            repaired=repaired,
        )
        self._beat_overlay.setGeometry(self.rect())
        self._beat_overlay.play(beat)

    def _set_blocking_beat_active(self, active: bool) -> None:
        """Keep hidden lesson controls out of the macOS accessibility route."""
        blocked = bool(active)
        self._top_wrap.setVisible(not blocked)
        self._body_stack.setVisible(not blocked)
        self.setAccessibleDescription(
            "当前显示关卡剧情；进入关卡后再浏览教学内容"
            if blocked
            else "浏览按项目证据生成的课程地图和当前学习关卡"
        )
        self._publish_accessible_sections_changed()

    def accessible_sections(self) -> tuple[QWidget, ...]:
        """Return only the controls relevant to the currently visible course state."""
        if self._beat_overlay.isVisible() and self._beat_overlay.is_blocking_beat():
            return (self._beat_overlay,)

        sections: list[QWidget] = []
        if not self._regen_btn.isHidden():
            sections.append(self._regen_btn)
        if self._body_stack.currentWidget() is self._map_scroll:
            dock = self._quest_map._launch_dock
            if not dock.isHidden() and not dock._start_button.isHidden():
                sections.append(dock._start_button)
            sections.extend(self._quest_map._nodes.values())
        else:
            if not self._map_btn.isHidden():
                sections.append(self._map_btn)
            sections.append(self._sidebar)
            repair = getattr(self, "_lesson_error_route", None)
            if repair is not None and repair.isVisible():
                sections.append(repair)
            else:
                sections.append(self._lesson_page)
        return tuple(section for section in sections if section is not None)

    def _publish_accessible_sections_changed(self) -> None:
        if QAccessible.isActive():
            QAccessible.updateAccessibility(
                QAccessibleEvent(self, QAccessible.Event.ObjectReorder)
            )

    def show_course_map(self) -> None:
        self._pending_map_return = False
        self._pending_unlock_lesson_id = ""
        self._set_lesson_chrome(False)
        self._map_btn.hide()
        self._body_stack.setCurrentWidget(self._map_scroll)
        self._active_lesson_id = None
        self._quest_map.set_active_lesson(None)
        self._show_course_brief()
        self._sync_ambient_timer()
        self._publish_accessible_sections_changed()

    def show_source_refreshed(self, changed_file_count: int) -> None:
        count = max(1, int(changed_file_count or 0))
        self._learning_cue.play_event(
            "source_refreshed",
            f"检测到 {count} 个课程证据文件发生变化。"
            "路线已按最新代码重建，XP、已掌握概念和历史复盘保持不变。",
        )

    def _on_beat_dismissed(self) -> None:
        beat = getattr(self._beat_overlay, "_beat", None)
        lesson_id = str(self._active_lesson_id or "")
        game_state = self._game_states.get(lesson_id, {})
        if (
            lesson_id
            and getattr(beat, "kind", "") == "story_intro"
            and str(game_state.get("state") or "") != "review_due"
            and not self._lesson_story_seen(lesson_id)
        ):
            self.lesson_story_entered.emit(lesson_id)
        if self._pending_map_return:
            unlocked_lesson_id = self._pending_unlock_lesson_id
            self._pending_map_return = False
            self._pending_unlock_lesson_id = ""
            if unlocked_lesson_id:
                self._open_lesson(unlocked_lesson_id)
            else:
                self.show_course_map()

    def _show_lesson_workspace(self) -> None:
        self._set_lesson_chrome(True)
        self._body_stack.setCurrentIndex(1)
        self._map_btn.setVisible(self._curriculum is not None)

    def _set_lesson_chrome(self, compact: bool) -> None:
        compact = bool(compact)
        self._command_wrap.setVisible(not compact)
        self._learning_cue.set_compact(compact)
        if compact:
            self._top_wrap.setMinimumHeight(72)
            self._top_wrap.setMaximumHeight(72)
        else:
            self._top_wrap.setMaximumHeight(16777215)
            self._top_wrap.setMinimumHeight(160)
        self._top_wrap.updateGeometry()

    def uses_compact_lesson_chrome(self) -> bool:
        return True

    def set_daily_quest(self, progress: dict, *, animate: bool = False) -> None:
        self._quest_map.set_daily_quest(progress, animate=animate)

    def _maybe_show_onboarding(self) -> None:
        if has_seen():
            return
        if not self._curriculum or not self._curriculum.skeleton:
            return
        overlay = OnboardingOverlay(self, config=self._config)
        overlay.set_steps([
            {
                "title": "沿复盘路线回看项目",
                "desc": (
                    "课程地图先展示完整学习顺序、当前进度和锁定关系。"
                    "不用猜要学什么，从唯一可开始的节点进入即可。"
                ),
                "target_fn": lambda: self._quest_map,
            },
            {
                "title": "一次只推进一个检查点",
                "desc": (
                    "地图只推荐下一关。进入后会先讲清概念，再回到真实代码预测和验证。"
                ),
                "target_fn": lambda: self._quest_map._launch_dock,
            },
            {
                "title": "需要时重新编排路线",
                "desc": (
                    "项目发生变化或顺序不合适时，debrief 会根据当前代码和项目记忆重新编排。"
                    "阅读过程中也可以随时回到代码证据继续复盘。"
                ),
                "target_fn": lambda: self._regen_btn,
            },
        ])
        overlay.finished.connect(self._settle_course_map_after_onboarding)
        overlay.show()
        overlay.raise_()

    def _settle_course_map_after_onboarding(self) -> None:
        self._body_stack.setVisible(True)
        self.show_course_map()
        self._body_stack.updateGeometry()
        self._map_scroll.viewport().update()
        self._quest_map.update()
        self.repaint()

    def _sync_course_progress(self) -> None:
        if not self._curriculum:
            return
        total = len(self._curriculum.skeleton)
        done = sum(1 for s in self._curriculum.skeleton if s.status == "completed")
        self._progress.setMaximum(max(total, 1))
        self._progress.setValue(done)
        self._progress.setFormat(f"{done}/{total} 关")
        self._progress.set_state_code("")
        self._progress.setAccessibleDescription(f"课程闯关进度: {done} / {total} 关完成")

    def _refresh_sidebar(self) -> None:
        self._sidebar.clear()
        self._sidebar_state_field = None
        self._lesson_rows.clear()
        self._lesson_items.clear()
        if not self._curriculum:
            return
        self._sync_course_progress()
        # Step 2g: 按 Part 分组, 每 Part 前面插一行不可选 header
        prev_part = None
        for i, spec in enumerate(self._curriculum.skeleton):
            if spec.part != prev_part:
                title_text = course_part_title(spec.part, self._curriculum.language)
                header = QListWidgetItem("")
                header.setSizeHint(QSize(0, 28))
                header.setFlags(Qt.ItemFlag.NoItemFlags)  # 不可选
                header.setData(
                    Qt.ItemDataRole.AccessibleTextRole,
                    f"课程分段 {spec.part}: {title_text}",
                )
                header.setData(
                    Qt.ItemDataRole.AccessibleDescriptionRole,
                    f"第 {spec.part} 部分课程",
                )
                self._sidebar.addItem(header)
                self._sidebar.setItemWidget(header, _LessonPartHeader(spec.part, title_text))
                prev_part = spec.part
            item = _LessonListItem(spec, i)
            self._sidebar.addItem(item)
            row = _LessonRouteRow(spec, i)
            row.clicked.connect(self._on_lesson_row_clicked)
            self._sidebar.setItemWidget(item, row)
            self._lesson_rows[spec.id] = row
            self._lesson_items[spec.id] = item
            state = self._game_states.get(spec.id)
            if state:
                row.set_game_state(
                    str(state.get("state") or "available"),
                    str(state.get("micro_goal") or ""),
                    int(state.get("support_level") or 0),
                )
                item.set_game_state(
                    str(state.get("state") or "available"),
                    str(state.get("micro_goal") or ""),
                    int(state.get("support_level") or 0),
                )
        if self._active_lesson_id:
            self._set_active_lesson(self._active_lesson_id)

    def _set_sidebar_state(
        self,
        title: str,
        body: str,
        *,
        status: str,
        tone: str = "neutral",
    ) -> None:
        self._sidebar.clear()
        self._lesson_rows.clear()
        self._lesson_items.clear()
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setSizeHint(QSize(0, 246 if tone == "accent" else 168))
        item.setData(Qt.ItemDataRole.AccessibleTextRole, title)
        item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, f"{status}; {body}")
        self._sidebar.addItem(item)
        self._sidebar_state_field = _SidebarStateField(
            title, body, status=status, tone=tone,
        )
        self._sidebar.setItemWidget(item, self._sidebar_state_field)

    def show_lesson(self, lesson_id: str) -> None:
        """详情已 ready, 真显示."""
        if not self._curriculum:
            return
        spec = self._find_spec(lesson_id)
        detail = self._curriculum.details.get(lesson_id)
        if not spec or not detail:
            return
        self._model_setup_required = False
        self._sync_model_requirement()
        self._lesson_error_route = None
        self._sync_ambient_timer()
        self._regen_btn.setEnabled(True)
        self._sync_course_progress()
        self.clear_lesson_progress(lesson_id)
        self._show_lesson_workspace()
        # 把当前 lesson 在 sidebar 上选中
        for i in range(self._sidebar.count()):
            item = self._sidebar.item(i)
            if isinstance(item, _LessonListItem) and item.spec.id == lesson_id:
                self._sidebar.setCurrentItem(item)
                self._set_active_lesson(lesson_id)
                break
        self._lesson_page.show_lesson(
            spec,
            detail,
            teaching_complete=self._lesson_teaching_complete(lesson_id),
            course_complete=all(
                item.status == "completed" for item in self._curriculum.skeleton
            ),
            has_next=self._find_next_lesson(lesson_id) is not None,
        )
        bump_explicit_font_sizes(self, 2)
        self._publish_accessible_sections_changed()
        repaint_shell = self._find_attr_on_mw("_repaint_shell_chrome")
        if callable(repaint_shell):
            repaint_shell()

    def refresh_lesson(self, lesson_id: str) -> None:
        """Task C: 答错重出新题后, 刷新当前 lesson 页 (重建 widget 列表, 把新题渲染出来).

        只在用户还在该 lesson 页时调; 否则静默返回 (用户下次切回会自然从 detail.exercises 重建).
        """
        if not self._curriculum:
            return
        # 当前不在该 lesson 就不刷 (LessonPage 自己用 _lesson_id 记着当前显示哪节)
        cur_id = getattr(self._lesson_page, "_lesson_id", "")
        if cur_id and cur_id != lesson_id:
            return
        spec = self._find_spec(lesson_id)
        detail = self._curriculum.details.get(lesson_id)
        if not spec or not detail:
            return
        self._lesson_page.show_lesson(
            spec,
            detail,
            teaching_complete=self._lesson_teaching_complete(lesson_id),
            course_complete=all(
                item.status == "completed" for item in self._curriculum.skeleton
            ),
            has_next=self._find_next_lesson(lesson_id) is not None,
        )
        self._lesson_page.focus_active_checkpoint()

    def _lesson_teaching_complete(self, lesson_id: str) -> bool:
        beat = str(self._game_states.get(lesson_id, {}).get("beat") or "")
        return beat in _TEACHING_COMPLETE_BEATS

    def _lesson_story_seen(self, lesson_id: str) -> bool:
        beat = str(self._game_states.get(lesson_id, {}).get("beat") or "")
        return bool(beat and beat != "story_intro")

    def show_retry_capped(self, lesson_id: str, message: str) -> None:
        """Task C: 重试达到上限 (或 LLM 出新题挂了) 时, 在 lesson 页底部插一行提示."""
        if not self._curriculum:
            return
        # 用户已经切走就别加了
        cur_id = getattr(self._lesson_page, "_lesson_id", "")
        if cur_id and cur_id != lesson_id:
            return
        try:
            self._lesson_page.show_retry_capped(message)
        except AttributeError:
            # 老版本 LessonPage 没这方法 — 不影响主流程
            pass

    def show_retry_failed(self, lesson_id: str, message: str) -> None:
        if lesson_id != getattr(self._lesson_page, "_lesson_id", ""):
            return
        self._lesson_page.show_retry_failure(message)

    def show_grade_failed(self, lesson_key: str, message: str) -> None:
        lesson_id = lesson_key.split("#", 1)[0]
        if lesson_id != getattr(self._lesson_page, "_lesson_id", ""):
            return
        self._lesson_page.show_grade_failure(lesson_key, message)

    def show_teaching_save_failed(self, lesson_id: str, message: str) -> None:
        if lesson_id != getattr(self._lesson_page, "_lesson_id", ""):
            return
        self._lesson_page.show_teaching_save_failure(lesson_id, message)

    def show_runtime_save_failed(self, lesson_key: str, message: str) -> None:
        lesson_id = lesson_key.split("#", 1)[0]
        if lesson_id != getattr(self._lesson_page, "_lesson_id", ""):
            return
        self._lesson_page.show_runtime_save_failure(lesson_key, message)

    def apply_grade(self, lesson_key: str, grade: str, feedback: str) -> None:
        """lesson_key 是 lesson_id 或 'lesson_id#idx' (Step 2g 多题)."""
        if not self._curriculum:
            return
        # 解析 key
        if "#" in lesson_key:
            lid, idx_str = lesson_key.split("#", 1)
            try:
                idx = int(idx_str)
            except ValueError:
                idx = 0
        else:
            lid, idx = lesson_key, 0
        detail = self._curriculum.details.get(lid)
        if not detail:
            return
        # 拿到对应 Exercise (优先 exercises 数组, 否则单条 exercise)
        ex_list = detail.exercises or ([detail.exercise] if detail.exercise else [])
        if idx >= len(ex_list):
            return
        ex = ex_list[idx]
        ex.grade = grade
        ex.feedback = feedback
        if lid != getattr(self._lesson_page, "_lesson_id", ""):
            return
        # 通知 LessonPage 显示在哪个 widget
        self._lesson_page.apply_grade_indexed(
            idx, grade, feedback, ex.expected_output, ex.explanation,
        )

    def show_progress_award(self, lesson_key: str, payload: dict) -> None:
        if "#" in lesson_key:
            lesson_id, idx_text = lesson_key.split("#", 1)
            try:
                idx = int(idx_text)
            except ValueError:
                idx = 0
        else:
            lesson_id, idx = lesson_key, 0
        if lesson_id != getattr(self._lesson_page, "_lesson_id", ""):
            return
        self._lesson_page.show_progress_award(idx, payload)

    def mark_completed(self, lesson_id: str) -> None:
        if not self._curriculum:
            return
        spec = self._find_spec(lesson_id)
        if spec:
            spec.status = "completed"
        self._sync_handoff_route()
        self._refresh_sidebar()

    def _open_lesson(self, lesson_id: str, *, play_story: bool = True) -> None:
        """sidebar 点击或外部调用 — 触发外层 listener 决定加载详情."""
        spec = self._find_spec(lesson_id)
        if not spec or not self._curriculum:
            return
        game_state = str(self._game_states.get(lesson_id, {}).get("state") or "available")
        if game_state == "locked-risk":
            message = f"「{spec.title}」将在前一关完成后解锁。先完成当前高亮关卡。"
            self.show_learning_event("lesson_opened", message)
            return
        model_required = self._lesson_requires_model(lesson_id)
        if model_required:
            self._model_setup_required = True
            self._sync_ambient_timer()
            self._learning_cue.play_event(
                "model_waiting",
                (
                    "API Key 验证后，会自动回到当前关卡继续；"
                    "模型路线和课程进度已保留。"
                    if self._api_key_recovery_required()
                    else "选择复盘模型后，会自动回到当前关卡继续。"
                ),
            )
            self.lesson_model_setup_requested.emit(lesson_id)
            return
        self._set_active_lesson(lesson_id)
        self._show_lesson_workspace()
        position = next(
            (index + 1 for index, item in enumerate(self._curriculum.skeleton) if item.id == lesson_id),
            1,
        )
        if (
            play_story
            and not model_required
            and (
                game_state == "review_due"
                or not self._lesson_story_seen(lesson_id)
            )
        ):
            self._beat_overlay.setGeometry(self.rect())
            self._beat_overlay.play(
                lesson_story_beat(spec, position=position, total=len(self._curriculum.skeleton)),
            )
        # 缓存内容先立即显示，再通知 controller 恢复持久状态和教学事件。
        if lesson_id in self._curriculum.details:
            self.show_lesson(lesson_id)
        else:
            self.show_lesson_loading(lesson_id)
        self.lesson_open_requested.emit(lesson_id)
        self._publish_accessible_sections_changed()

    def resume_lesson_after_model_setup(self, lesson_id: str) -> None:
        """Return a recovered model route to the exact quest entry beat."""
        # Model setup closes a modal dialog. Defer the story by one event-loop
        # turn so the recovered quest becomes the visible, focused surface in
        # frozen Qt builds as well as in source runs.
        project_context_epoch = self._project_context_epoch
        curriculum = self._curriculum
        view_ref = ref(self)

        def resume_if_current() -> None:
            view = view_ref()
            if view is None:
                return
            if (
                project_context_epoch != view._project_context_epoch
                or curriculum is not view._curriculum
            ):
                return
            view._open_lesson(lesson_id)

        QTimer.singleShot(0, resume_if_current)

    def resume_course_lesson(self, lesson_id: str) -> None:
        """Open the exact persisted quest selected from the home resume entry."""
        self._open_lesson(lesson_id)

    def _set_active_lesson(self, lesson_id: str | None) -> None:
        self._active_lesson_id = lesson_id
        self._quest_map.set_active_lesson(lesson_id)
        for lid, row in self._lesson_rows.items():
            row.set_active(lid == lesson_id)

    def _on_sidebar_clicked(self, item: QListWidgetItem) -> None:
        if not isinstance(item, _LessonListItem):
            return
        if str(self._game_states.get(item.spec.id, {}).get("state") or "") == "locked-risk":
            return
        self._open_lesson(item.spec.id)

    def _on_lesson_row_clicked(self, lesson_id: str) -> None:
        if str(self._game_states.get(lesson_id, {}).get("state") or "") == "locked-risk":
            return
        for i in range(self._sidebar.count()):
            item = self._sidebar.item(i)
            if isinstance(item, _LessonListItem) and item.spec.id == lesson_id:
                self._sidebar.setCurrentItem(item)
                break
        self._open_lesson(lesson_id)

    def _on_lesson_completed(self, lesson_id: str) -> None:
        """用户点了"下一课" — emit 给 main_window 决定下一步."""
        if not self._curriculum:
            return
        completed_spec = self._find_spec(lesson_id)
        if completed_spec is None or completed_spec.status == "completed":
            return
        detail = self._curriculum.details.get(lesson_id)
        exercises = (
            detail.exercises or ([detail.exercise] if detail.exercise else [])
            if detail is not None else []
        )
        if not _exercise_chain_complete(exercises):
            progress = checkpoint_progress(exercises)
            self._lesson_page.show_retry_capped(checkpoint_block_message(progress))
            return
        self._completion_rejection = None
        self.lesson_completed.emit(lesson_id)
        if (
            self._completion_rejection is not None
            and self._completion_rejection[0] == lesson_id
        ):
            self._lesson_page.show_retry_capped(self._completion_rejection[1])
            return
        next_spec = self._find_next_lesson(lesson_id)
        self._pending_unlock_lesson_id = next_spec.id if next_spec is not None else ""
        self.mark_completed(lesson_id)
        course_complete = all(
            spec.status == "completed" for spec in self._curriculum.skeleton
        )
        if course_complete:
            next_label = "课程已完成"
        elif next_spec is not None:
            next_label = "下一节点已解锁"
        else:
            next_label = "返回课程地图"
        self._lesson_page.show_archive_transition(
            next_label=next_label,
            course_complete=course_complete,
            has_next=next_spec is not None,
        )
        part = completed_spec.part
        part_lessons = [spec for spec in self._curriculum.skeleton if spec.part == part]
        if (
            part not in self._celebrated_parts
            and part_lessons
            and all(spec.status == "completed" for spec in part_lessons)
        ):
            self._celebrated_parts.add(part)
            self.part_completed.emit(part)
        # 结算必须被看见；确认后直接进入已解锁的下一关。
        self._pending_map_return = True
        self._beat_overlay.setGeometry(self.rect())
        self._beat_overlay.play(
            lesson_settlement_beat(
                completed_spec,
                exercises=exercises,
                xp=30,
                course_complete=course_complete,
                next_title=next_spec.title if next_spec is not None else "",
            ),
        )

    def show_review_completed(self, lesson_id: str) -> None:
        spec = self._find_spec(lesson_id.split("#", 1)[0])
        if spec is None:
            return
        self._pending_map_return = True
        self._pending_unlock_lesson_id = ""
        self._beat_overlay.setGeometry(self.rect())
        self._beat_overlay.play(review_settlement_beat(spec))

    def reject_lesson_completion(self, lesson_id: str, message: str) -> None:
        self._completion_rejection = (
            lesson_id.split("#", 1)[0],
            message.strip() or "学习记录尚未保存，请重试完成本关。",
        )

    def _find_spec(self, lesson_id: str) -> LessonSpec | None:
        if not self._curriculum:
            return None
        return next((s for s in self._curriculum.skeleton if s.id == lesson_id), None)

    def _find_next_lesson(self, current_id: str) -> LessonSpec | None:
        if not self._curriculum:
            return None
        skel = self._curriculum.skeleton
        for i, s in enumerate(skel):
            if s.id == current_id and i + 1 < len(skel):
                return skel[i + 1]
        return None

    def isRunning(self) -> bool:  # noqa: N802 - shutdown protocol
        return self._lesson_page.isRunning()

    def request_stop(self) -> None:
        self._lesson_page.request_stop()

    def wait(self, wait_ms: int) -> bool:
        return self._lesson_page.wait(wait_ms)

    # 外部触发"打开 lesson"用 — 主窗口需要异步生成详情
    lesson_open_requested = Signal(str)

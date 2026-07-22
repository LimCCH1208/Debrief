"""Quiet, evidence-backed checkpoint feedback for lesson exercises."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame

from ..engine.learning_progress import checkpoint_state
from ..engine.teaching_policy import checkpoint_feedback
from . import theme
from .agent_discovery_view import _draw_pixel_text


_EVENT_TITLES = {
    "exercise_correct": "验证通过",
    "exercise_partial": "接近掌握",
    "exercise_wrong": "修复路线已开启",
    "exercise_repaired": "修复完成",
    "lesson_completed": "节点已归档",
}


class LearningCheckpointFeedback(QFrame):
    """A one-shot result rail; no idle timer and no permanent motion."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._event_type = "exercise_correct"
        self._xp = 0
        self._total_xp = 0
        self._streak = 0
        self._support_level = 0
        self._checkpoint = checkpoint_state(0)
        self._display_progress = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(460)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_progress_value)
        self.setMinimumHeight(112)
        self.setMaximumHeight(120)
        self.setAccessibleName("学习检查点反馈")
        self.setStyleSheet("background: transparent; border: none;")

    def sizeHint(self) -> QSize:
        return QSize(720, 116)

    def set_award(self, payload: dict) -> None:
        self._event_type = str(payload.get("event_type") or "exercise_correct")
        self._xp = max(0, int(payload.get("xp") or 0))
        progress = payload.get("progress") if isinstance(payload.get("progress"), dict) else {}
        self._total_xp = max(0, int(progress.get("total_xp") or 0))
        self._streak = max(0, int(progress.get("current_streak") or 0))
        self._support_level = max(0, int(payload.get("support_level") or 0))
        self._checkpoint = checkpoint_state(self._total_xp)
        target = float(self._checkpoint["progress"])
        self._animation.stop()
        if theme.reduce_motion_enabled():
            self._display_progress = target
        else:
            previous = max(0.0, target - self._xp / int(self._checkpoint["target_xp"]))
            self._animation.setStartValue(previous)
            self._animation.setEndValue(target)
            self._animation.start()
        self.setAccessibleDescription(self._accessible_summary())
        self.update()

    def _accessible_summary(self) -> str:
        title = self._event_title()
        xp = f"获得 {self._xp} XP" if self._xp else "本次不增加 XP"
        streak = f"连续学习 {self._streak} 天" if self._streak else "连续学习尚未建立"
        return f"{title}，{xp}，{streak}，总计 {self._total_xp} XP"

    def _event_title(self) -> str:
        if self._support_level >= 2 and self._event_type in {"exercise_wrong", "exercise_partial"}:
            return "练习已自动拆小"
        return _EVENT_TITLES.get(self._event_type, "学习记录已更新")

    def _on_progress_value(self, value) -> None:
        self._display_progress = max(0.0, min(1.0, float(value or 0.0)))
        self.update()

    def uses_one_shot_progress_animation(self) -> bool:
        return True

    def uses_continuous_animation(self) -> bool:
        return False

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = QColor(theme.ACCENT)

        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 4))
        accent_fade = QColor(accent)
        accent_fade.setAlpha(9)
        wash.setColorAt(0.72, accent_fade)
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, QBrush(wash))

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 18, rect.top() + 12),
            "DEBRIEF / CHECKPOINT",
            scale=1,
            color=accent,
        )
        xp_text = f"+{self._xp} XP" if self._xp else "进度保留"
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - 78, rect.top() + 12),
            xp_text,
            scale=1,
            color=QColor(theme.FG_DIM),
        )

        title = self._event_title()
        title_font = painter.font()
        title_font.setPointSize(13)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG))
        node_field = QRectF(rect.left() + 18, rect.top() + 30, 46, 42)
        nodes = (
            QPointF(node_field.left() + 4, node_field.bottom() - 6),
            QPointF(node_field.center().x(), node_field.center().y()),
            QPointF(node_field.right() - 4, node_field.top() + 6),
        )
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 62), 0.8))
        painter.drawLine(nodes[0], nodes[1])
        painter.drawLine(nodes[1], nodes[2])
        for index, point in enumerate(nodes):
            active = index / max(1, len(nodes) - 1) <= self._display_progress + 0.001
            tone = QColor(accent if active else QColor(theme.FG_FAINT))
            tone.setAlpha(220 if active else 62)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tone)
            painter.drawRect(QRectF(point.x() - 2, point.y() - 2, 4, 4))

        painter.setPen(QColor(theme.FG))
        painter.drawText(
            QRectF(rect.left() + 78, rect.top() + 31, rect.width() * 0.48, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        meta_font = painter.font()
        meta_font.setPointSize(9)
        meta_font.setBold(False)
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 78, rect.top() + 54, rect.width() * 0.58, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            checkpoint_feedback(self._event_type, support_level=self._support_level),
        )
        checkpoint_text = (
            f"CP {int(self._checkpoint['index']):02d} · "
            f"{int(self._checkpoint['current_xp'])}/{int(self._checkpoint['target_xp'])} · "
            f"{self._streak}D"
        )
        painter.drawText(
            QRectF(rect.right() - 164, rect.top() + 50, 146, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            checkpoint_text,
        )

        line_left = rect.left() + 18
        line_right = rect.right() - 18
        line_y = rect.bottom() - 25
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.drawLine(QPointF(line_left, line_y), QPointF(line_right, line_y))
        fill_right = line_left + (line_right - line_left) * self._display_progress
        fill = QLinearGradient(QPointF(line_left, line_y), QPointF(line_right, line_y))
        cold = QColor(accent)
        cold.setAlpha(170)
        fill.setColorAt(0.0, QColor(239, 244, 246, 118))
        fill.setColorAt(1.0, cold)
        painter.setPen(QPen(QBrush(fill), 1.4))
        painter.drawLine(QPointF(line_left, line_y), QPointF(fill_right, line_y))

        painter.setPen(Qt.PenStyle.NoPen)
        for ratio in (0.0, 0.5, 1.0):
            x = line_left + (line_right - line_left) * ratio
            active = ratio <= self._display_progress + 0.001
            tone = QColor(accent if active else QColor(255, 255, 255))
            tone.setAlpha(196 if active else 38)
            painter.setBrush(tone)
            painter.drawRect(QRectF(x - 2, line_y - 2, 4, 4))

        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.6))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.end()

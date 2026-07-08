"""Compact learning progress pulse for the app shell."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from . import theme
from .visual_helpers import (
    paint_black_field_lumen,
    paint_rotating_wire_geometry,
    paint_twinkling_star_specks,
)


_RANK_THRESHOLDS = [
    (0, "8 kyu"),
    (200, "7 kyu"),
    (500, "6 kyu"),
    (900, "5 kyu"),
    (1400, "4 kyu"),
    (2200, "3 kyu"),
    (3500, "2 kyu"),
    (5200, "1 kyu"),
    (8000, "1 dan"),
]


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


class _XpSignalRail(QWidget):
    """Tiny source-port progress rail for rank memory."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 0
        self._phase = 0.0
        self.setMinimumWidth(86)
        self.setMaximumWidth(108)
        self.setFixedHeight(24)
        self.setAccessibleName("XP 段位进度")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(98, 24)

    def set_progress(self, value: int) -> None:
        self._progress = max(0, min(100, int(value or 0)))
        self.setAccessibleDescription(
            f"段位进度 {self._progress}%" if self._progress else "等待首次复盘接入进度"
        )
        self.update()

    def set_phase(self, value: float) -> None:
        self._phase = float(value or 0.0) % 1.0
        self.update()

    def uses_signal_vector(self) -> bool:
        return True

    def uses_rank_path_aperture(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)
        port = QRectF(rect.left() + 2, rect.top() + 4, 20, 12)
        line_left = port.right() + 10
        line_right = rect.right() - 5
        center_y = port.center().y()
        paint_twinkling_star_specks(
            painter,
            QRectF(line_left - 4, rect.top() + 2, max(16.0, line_right - line_left + 8), rect.height() - 4),
            self._phase + 0.12,
            density=5,
            tone=theme.ACCENT_CYAN,
            signal_alpha=5 if self._progress else 3,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.62))
        corner = 4.0
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
        painter.setPen(QPen(QColor(244, 248, 250, 92 if self._progress else 44), 0.7))
        painter.drawLine(QPointF(port.left() + 4, center_y), QPointF(port.right() - 4, center_y))
        painter.drawLine(QPointF(port.center().x(), port.top() + 2), QPointF(port.center().x(), port.bottom() - 2))

        left = line_left
        right = line_right
        if self._progress <= 0:
            painter.setPen(QPen(QColor(255, 255, 255, 24), 0.72))
            painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(3):
                breath = (1 + math.sin((self._phase + index * 0.23) * math.tau)) / 2
                x = left + (right - left) * index / 2
                painter.setBrush(QColor(236, 240, 242, 38 + int(breath * (28 if index == 1 else 14))))
                size = 3.0 + (0.8 * breath if index == 1 else 0.4 * breath)
                painter.drawRect(QRectF(x - size / 2, center_y - size / 2, size, size))
            painter.end()
            return

        progress_right = left + (right - left) * self._progress / 100
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.72))
        painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
        painter.setPen(QPen(QColor(255, 255, 255, 96), 1.0))
        painter.drawLine(QPointF(left, center_y), QPointF(progress_right, center_y))
        aperture = QRectF(left - 2.0, center_y - 7.0, right - left + 4.0, 14.0)
        path_field = QLinearGradient(aperture.topLeft(), aperture.bottomRight())
        path_field.setColorAt(0.0, QColor(255, 255, 255, 0))
        path_field.setColorAt(0.42, QColor(214, 232, 238, 7))
        path_field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(path_field))
        painter.drawRect(aperture)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 22), 0.38))
        corner = 3.0
        painter.drawLine(aperture.topLeft(), QPointF(aperture.left() + corner, aperture.top()))
        painter.drawLine(aperture.topLeft(), QPointF(aperture.left(), aperture.top() + corner))
        painter.drawLine(QPointF(aperture.right() - corner, aperture.top()), aperture.topRight())
        painter.drawLine(aperture.topRight(), QPointF(aperture.right(), aperture.top() + corner))
        painter.drawLine(QPointF(aperture.left(), aperture.bottom() - corner), aperture.bottomLeft())
        painter.drawLine(aperture.bottomLeft(), QPointF(aperture.left() + corner, aperture.bottom()))
        painter.drawLine(QPointF(aperture.right() - corner, aperture.bottom()), aperture.bottomRight())
        painter.drawLine(aperture.bottomRight(), QPointF(aperture.right(), aperture.bottom() - corner))
        if progress_right > left + 2:
            scan_x = left + (progress_right - left) * self._phase
            painter.setPen(QPen(QColor(214, 232, 238, 86), 0.54))
            painter.drawLine(QPointF(scan_x, center_y - 6), QPointF(scan_x, center_y + 6))
            painter.setPen(QPen(QColor(246, 248, 250, 74), 0.82))
            painter.drawLine(QPointF(max(left, scan_x - 9), center_y), QPointF(scan_x, center_y))

        for index in range(4):
            x = left + (right - left) * index / 3
            complete = x <= progress_right + 0.5
            breath = (1 + math.sin((self._phase + index * 0.19) * math.tau)) / 2
            painter.setPen(QPen(QColor(255, 255, 255, 118 if complete else 40), 0.8))
            painter.setBrush(QColor(236, 240, 242, (86 + int(breath * 28)) if complete else 40))
            size = (3.5 + breath * 0.7) if complete and index in {0, 3} else 3.2
            painter.drawRect(QRectF(x - size / 2, center_y - size / 2, size, size))
        painter.end()


class HomeWidget(QFrame):
    """Compact XP/rank summary mounted in the shell status bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_xp = 0
        self._rank = "8 kyu"
        self._next_rank = "7 kyu"
        self._remaining_xp = 200
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(140)
        self._timer.timeout.connect(self._advance_signal)
        self.setObjectName("HomeWidget")
        self.setAccessibleName("学习进度脉冲")
        self.setMinimumWidth(306)
        self.setMaximumWidth(366)
        self.setFixedHeight(36)
        self.setStyleSheet(
            "QFrame#HomeWidget { background: transparent; border: none; }\n"
            "QLabel { background: transparent; }"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(9)

        self._rank_label = QLabel("8 kyu")
        self._rank_label.setMinimumWidth(42)
        self._rank_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 760; font-family: {theme.FONT_MONO};"
        )
        row.addWidget(self._rank_label)

        self._progress = _XpSignalRail()
        row.addWidget(self._progress)

        copy = QHBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(5)
        self._xp_label = QLabel("0 XP")
        self._xp_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._xp_label.setStyleSheet(
            f"color: {theme.FG}; font-size: 11px; font-weight: 700; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._xp_label)

        self._detail_label = QLabel("等待首次复盘")
        self._detail_label.setMinimumWidth(72)
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._detail_label.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._detail_label)
        row.addLayout(copy, 1)

        self.update_state(0, 0, 0, 0)

    def sizeHint(self) -> QSize:
        return QSize(354, 36)

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_signal_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self._progress.set_phase(self._phase)
        self.update()

    def uses_learning_signal_field(self) -> bool:
        return True

    def uses_slow_signal_motion(self) -> bool:
        return True

    def uses_rank_path_aperture(self) -> bool:
        return self._progress.uses_rank_path_aperture()

    def uses_black_field_lumen(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _advance_signal(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_signal_timer()
            return
        self.set_animation_phase(self._phase + 0.012)

    def _sync_signal_timer(self) -> None:
        should_run = self.isVisible() and not theme.reduce_motion_enabled()
        if should_run and not self._timer.isActive():
            self._timer.start()
        elif not should_run and self._timer.isActive():
            self._timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._total_xp > 0
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        source_field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        source_field.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 3))
        source_field.setColorAt(0.30, QColor(8, 10, 10, 112))
        source_field.setColorAt(0.68, QColor(0, 0, 0, 140))
        source_field.setColorAt(1.0, QColor(214, 232, 238, 6 if active else 3))
        painter.setPen(QPen(QColor(255, 255, 255, 12 if active else 8), 0.58))
        painter.setBrush(QBrush(source_field))
        painter.drawRect(rect)
        paint_black_field_lumen(
            painter,
            rect.adjusted(1.0, 1.0, -1.0, -1.0),
            phase + 0.44,
            tone="#8CB7D2",
            intensity=0.46 if active else 0.24,
            upper_bias=0.26,
        )
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18, 5, -18, -5),
            phase + 0.37,
            density=14 if active else 9,
            tone="#D6E8EE",
            signal_alpha=11 if active else 6,
        )
        _paint_source_scan_spine(painter, rect, signal_alpha=19 if active else 12)

        if rect.width() > 330:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 72, rect.top() + 7, 25, 20),
                phase + 0.18,
                tone="#8CB7D2",
                alpha=11 if active else 6,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.left() + 78, rect.top() + 7, 22, 19),
                phase + 0.62,
                tone="#D6E8EE",
                alpha=8 if active else 4,
            )
            self._paint_rank_path_aperture(painter, rect, active=active, phase=phase)

        sweep_x = rect.left() + 18 + (rect.width() - 36) * phase
        sweep = QLinearGradient(QPointF(sweep_x - 42, rect.top() + 1), QPointF(sweep_x + 42, rect.bottom() - 1))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.48, QColor(214, 232, 238, 24 if active else 13))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 0.58))
        painter.drawLine(QPointF(sweep_x - 42, rect.top() + 3), QPointF(sweep_x + 42, rect.bottom() - 3))

        top_line = QLinearGradient(QPointF(rect.left() + 10, rect.top() + 1.0), QPointF(rect.right() - 10, rect.top() + 1.0))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.28, QColor(255, 255, 255, 14 if active else 7))
        top_line.setColorAt(0.72, QColor(214, 232, 238, 18 if active else 9))
        top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_line), 0.52))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 1.0), QPointF(rect.right() - 10, rect.top() + 1.0))

        for x in range(int(rect.left()) + 36, int(rect.right()) - 28, 34):
            pulse = (1 + math.sin(phase * math.tau + x * 0.041)) / 2
            painter.setPen(QPen(QColor(246, 248, 250, 3 + int(pulse * (6 if active else 3))), 1))
            painter.drawPoint(QPointF(x, rect.center().y()))

        node_y = rect.bottom() - 5.0
        for index, ratio in enumerate((0.18, 0.50, 0.82)):
            pulse = (1 + math.sin((phase + index * 0.21) * math.tau)) / 2
            x = rect.left() + rect.width() * ratio
            alpha = 18 + int(pulse * (34 if active else 16))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(214, 232, 238, alpha))
            size = 1.6 + pulse * 1.2
            painter.drawRect(QRectF(x - size / 2, node_y - size / 2, size, size))
        painter.end()

    def _paint_rank_path_aperture(self, painter: QPainter, rect: QRectF, *, active: bool, phase: float) -> None:
        lane = QRectF(rect.left() + 111.0, rect.top() + 4.0, max(42.0, rect.width() - 222.0), 12.0)
        if lane.width() < 46:
            return

        painter.save()
        rail = QLinearGradient(lane.topLeft(), lane.topRight())
        rail.setColorAt(0.0, QColor(255, 255, 255, 0))
        rail.setColorAt(0.30, QColor(246, 248, 250, 10 if active else 4))
        rail.setColorAt(0.68, QColor(214, 232, 238, 13 if active else 5))
        rail.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rail), 0.42))
        painter.drawLine(QPointF(lane.left(), lane.center().y()), QPointF(lane.right(), lane.center().y()))

        progress = self._progress._progress / 100 if active else 0.0
        hot_x = lane.left() + lane.width() * progress
        hot = QLinearGradient(QPointF(lane.left(), lane.center().y()), QPointF(max(lane.left() + 1.0, hot_x), lane.center().y()))
        hot.setColorAt(0.0, QColor(255, 255, 255, 0))
        hot.setColorAt(0.52, QColor(246, 248, 250, 38 if active else 12))
        hot.setColorAt(1.0, QColor(214, 232, 238, 48 if active else 16))
        painter.setPen(QPen(QBrush(hot), 0.78))
        painter.drawLine(QPointF(lane.left(), lane.center().y()), QPointF(hot_x, lane.center().y()))

        for index, ratio in enumerate((0.0, 0.5, 1.0)):
            x = lane.left() + lane.width() * ratio
            pulse = (1 + math.sin((phase + index * 0.19) * math.tau)) / 2
            complete = progress >= ratio - 0.01
            painter.setPen(QPen(QColor(246, 248, 250, 92 if complete else 34), 0.44))
            painter.setBrush(QColor(214, 232, 238, (68 + int(pulse * 24)) if complete and active else 24))
            size = 2.4 + pulse * (0.7 if complete and active else 0.25)
            painter.drawRect(QRectF(x - size / 2, lane.center().y() - size / 2, size, size))

        packet_x = lane.left() + lane.width() * ((phase * 0.58 + progress) % 1.0)
        packet = QLinearGradient(QPointF(packet_x - 16.0, lane.center().y()), QPointF(packet_x + 8.0, lane.center().y()))
        packet.setColorAt(0.0, QColor(255, 255, 255, 0))
        packet.setColorAt(0.62, QColor(214, 232, 238, 34 if active else 13))
        packet.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(packet), 0.44))
        painter.drawLine(QPointF(max(lane.left(), packet_x - 16.0), lane.center().y()), QPointF(min(lane.right(), packet_x + 8.0), lane.center().y()))
        painter.restore()

    def update_state(
        self,
        total_xp: int,
        mastered_count: int = 0,
        due_count: int = 0,
        reward_count: int = 0,
    ) -> None:
        """Update the visible XP summary."""
        self._total_xp = max(0, int(total_xp or 0))
        progress = _rank_progress(self._total_xp)
        self._rank = str(progress["rank"])
        self._next_rank = str(progress["next_rank"])
        self._remaining_xp = int(progress["remaining"])
        self._rank_label.setText(progress["rank"])
        self._xp_label.setText(f"{self._total_xp} XP")
        self._progress.set_progress(progress["progress"])
        bits = []
        if mastered_count:
            bits.append(f"{mastered_count} 掌握")
        if due_count:
            bits.append(f"{due_count} 待复习")
        if reward_count:
            bits.append(f"{reward_count} 奖励")
        if bits:
            detail = " · ".join(bits)
        elif self._total_xp <= 0:
            detail = "等待首次复盘"
        else:
            detail = f"距 {progress['next_rank']} {progress['remaining']}XP"
        self._detail_label.setText(detail)
        self.setAccessibleDescription(f"{progress['rank']} · {self._total_xp} XP · {detail}")
        if self._total_xp <= 0 and not bits:
            self.setToolTip("完成首次代码复盘后，debrief 会开始记录 XP、掌握概念和待复习项")
        else:
            self.setToolTip(f"{progress['rank']} · {self._total_xp} XP · 距 {progress['next_rank']} 还差 {progress['remaining']} XP")
        self._sync_signal_timer()
        self.update()

    def show_reward(self, reward: dict) -> None:
        """Surface a reward in the compact widget."""
        title = str(reward.get("title") or "奖励")
        title = title.strip().split()[0] if title.strip() else "奖励"
        xp = int(reward.get("xp") or 0)
        suffix = f" +{xp} XP" if xp else ""
        self._detail_label.setText(f"{title}{suffix}")
        self.setAccessibleDescription(f"学习奖励 {title}{suffix}")


def _rank_for_xp(xp: int) -> str:
    rank = _RANK_THRESHOLDS[0][1]
    for threshold, label in _RANK_THRESHOLDS:
        if xp >= threshold:
            rank = label
    return rank


def _rank_progress(xp: int) -> dict[str, int | str]:
    xp = max(0, int(xp or 0))
    current_index = 0
    for index, (threshold, _label) in enumerate(_RANK_THRESHOLDS):
        if xp >= threshold:
            current_index = index
    current_threshold, rank = _RANK_THRESHOLDS[current_index]
    if current_index >= len(_RANK_THRESHOLDS) - 1:
        return {"rank": rank, "next_rank": rank, "remaining": 0, "progress": 100}
    next_threshold, next_rank = _RANK_THRESHOLDS[current_index + 1]
    span = max(1, next_threshold - current_threshold)
    progress = int(round((xp - current_threshold) / span * 100))
    return {
        "rank": rank,
        "next_rank": next_rank,
        "remaining": max(0, next_threshold - xp),
        "progress": max(0, min(100, progress)),
    }

"""Compact learning progress pulse for the app shell."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from . import theme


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


class _XpSignalRail(QWidget):
    """Tiny shell rail for rank progress."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 0
        self.setMinimumWidth(92)
        self.setMaximumWidth(116)
        self.setFixedHeight(16)
        self.setAccessibleName("XP 段位进度")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(104, 16)

    def set_progress(self, value: int) -> None:
        self._progress = max(0, min(100, int(value or 0)))
        self.setAccessibleDescription(
            f"段位进度 {self._progress}%" if self._progress else "等待首次复盘接入进度"
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)

        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QColor(8, 9, 11, 226))
        painter.drawRoundedRect(rect, 5, 5)

        left = rect.left() + 9
        right = rect.right() - 9
        center_y = rect.center().y()
        if self._progress <= 0:
            painter.setPen(QPen(QColor(255, 255, 255, 32), 1.0))
            painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(3):
                x = left + (right - left) * index / 2
                painter.setBrush(QColor(236, 240, 242, 76 if index == 1 else 46))
                painter.drawEllipse(QPointF(x, center_y), 2.4 if index == 1 else 2.0, 2.4 if index == 1 else 2.0)
            painter.end()
            return

        progress_right = left + (right - left) * self._progress / 100
        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.0))
        painter.drawLine(QPointF(left, center_y + 1.2), QPointF(right, center_y + 1.2))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.9))
        painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
        painter.setPen(QPen(QColor(255, 255, 255, 82), 1.4))
        painter.drawLine(QPointF(left, center_y), QPointF(progress_right, center_y))

        for index in range(4):
            x = left + (right - left) * index / 3
            complete = x <= progress_right + 0.5
            radius = 2.8 if complete and index in {0, 3} else 2.3
            painter.setPen(QPen(QColor(255, 255, 255, 116 if complete else 44), 0.8))
            painter.setBrush(QColor(236, 240, 242, 112 if complete else 46))
            painter.drawEllipse(QPointF(x, center_y), radius, radius)
        painter.end()


class HomeWidget(QFrame):
    """Compact XP/rank summary mounted in the shell status bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_xp = 0
        self.setObjectName("HomeWidget")
        self.setAccessibleName("学习进度脉冲")
        self.setMinimumWidth(326)
        self.setMaximumWidth(398)
        self.setFixedHeight(38)
        self.setStyleSheet(
            "QFrame#HomeWidget { background: transparent; border: none; }\n"
            "QLabel { background: transparent; }"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(9)

        self._rank_label = QLabel("8 kyu")
        self._rank_label.setMinimumWidth(42)
        self._rank_label.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        row.addWidget(self._rank_label)

        self._progress = _XpSignalRail()
        row.addWidget(self._progress)

        copy = QHBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(5)
        self._xp_label = QLabel("0 XP")
        self._xp_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._xp_label.setStyleSheet(f"color: {theme.FG}; font-size: 11px; font-weight: 700; font-family: Menlo;")
        copy.addWidget(self._xp_label)

        self._detail_label = QLabel("等待首次复盘")
        self._detail_label.setMinimumWidth(72)
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._detail_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px;")
        copy.addWidget(self._detail_label)
        row.addLayout(copy, 1)

        self.update_state(0, 0, 0, 0)

    def sizeHint(self) -> QSize:
        return QSize(368, 38)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._total_xp > 0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 52))
        painter.drawRoundedRect(rect.adjusted(0, 1.5, 0, 1.5), theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(QPen(QColor(255, 255, 255, 26 if active else 18), 1))
        painter.setBrush(QColor(7, 8, 10, 232))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 240, 242, 94 if active else 56))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 8, 2.2, rect.height() - 16), 1.1, 1.1)

        painter.setPen(QPen(QColor(255, 255, 255, 30 if active else 20), 1.0))
        painter.drawLine(QPointF(rect.left() + 9, rect.top() + 1), QPointF(rect.right() - 9, rect.top() + 1))
        painter.end()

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

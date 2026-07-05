"""Compact learning progress pulse for the app shell."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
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


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.45, _alpha(theme.DEBT_PRIMARY, 14))
        material.setColorAt(1.0, QColor(0, 0, 0, 30))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, 5, 5)

        left = rect.left() + 9
        right = rect.right() - 9
        center_y = rect.center().y()
        if self._progress <= 0:
            painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 48), 1.0))
            painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
            painter.setPen(Qt.PenStyle.NoPen)
            for index, tone in enumerate((theme.DEBT_SECONDARY, theme.ACCENT, theme.STATUS_MASTERED)):
                x = left + (right - left) * index / 2
                node = QLinearGradient(QPointF(x - 3, center_y - 3), QPointF(x + 3, center_y + 3))
                node.setColorAt(0.0, QColor(255, 255, 255, 36 if index == 1 else 22))
                node.setColorAt(0.55, _alpha(tone, 76 if index == 1 else 48))
                node.setColorAt(1.0, QColor(0, 0, 0, 54))
                painter.setBrush(QBrush(node))
                painter.drawEllipse(QPointF(x, center_y), 2.4 if index == 1 else 2.0, 2.4 if index == 1 else 2.0)
            painter.end()
            return

        progress_right = left + (right - left) * self._progress / 100
        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.0))
        painter.drawLine(QPointF(left, center_y + 1.2), QPointF(right, center_y + 1.2))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 0.9))
        painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
        progress = QLinearGradient(QPointF(left, center_y), QPointF(right, center_y))
        progress.setColorAt(0.0, _alpha(theme.DEBT_PRIMARY, 110))
        progress.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 126))
        painter.setPen(QPen(QBrush(progress), 2.0))
        painter.drawLine(QPointF(left, center_y), QPointF(progress_right, center_y))

        for index in range(4):
            x = left + (right - left) * index / 3
            complete = x <= progress_right + 0.5
            tone = theme.STATUS_MASTERED if complete else theme.DEBT_SECONDARY
            radius = 2.8 if complete and index in {0, 3} else 2.3
            node = QLinearGradient(QPointF(x - radius, center_y - radius), QPointF(x + radius, center_y + radius))
            node.setColorAt(0.0, QColor(255, 255, 255, 42 if complete else 22))
            node.setColorAt(0.55, _alpha(tone, 104 if complete else 48))
            node.setColorAt(1.0, QColor(0, 0, 0, 52))
            painter.setPen(QPen(_alpha(tone, 112 if complete else 40), 0.8))
            painter.setBrush(QBrush(node))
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
        self._xp_label.setStyleSheet(f"color: {theme.ACCENT}; font-size: 11px; font-weight: 700;")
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
        tone = theme.ACCENT if active else theme.DEBT_PRIMARY

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 52))
        painter.drawRoundedRect(rect.adjusted(0, 1.5, 0, 1.5), theme.RADIUS_LG, theme.RADIUS_LG)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9 if active else 6))
        material.setColorAt(0.48, _alpha(tone, 18 if active else 10))
        material.setColorAt(1.0, QColor(0, 0, 0, 30))
        painter.setPen(QPen(_alpha(tone, 72 if active else 34), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(tone, 104 if active else 58))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 8, 2.2, rect.height() - 16), 1.1, 1.1)

        rim = QLinearGradient(rect.topLeft(), QPointF(rect.right(), rect.top()))
        rim.setColorAt(0.0, _alpha(tone, 42 if active else 24))
        rim.setColorAt(0.5, QColor(255, 255, 255, 16))
        rim.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(QPen(QBrush(rim), 1.0))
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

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
        self.setMinimumWidth(72)
        self.setMaximumWidth(92)
        self.setFixedHeight(12)
        self.setAccessibleName("XP 段位进度")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(84, 12)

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
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QColor(theme.BG_EDITOR))
        painter.drawRoundedRect(rect, 3, 3)
        if self._progress <= 0:
            center_y = rect.center().y()
            left = rect.left() + 7
            right = rect.right() - 7
            painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 48), 1))
            painter.drawLine(QPointF(left, center_y), QPointF(right, center_y))
            painter.setPen(Qt.PenStyle.NoPen)
            for index, tone in enumerate((theme.DEBT_SECONDARY, theme.ACCENT, theme.STATUS_MASTERED)):
                x = left + (right - left) * index / 2
                painter.setBrush(_alpha(tone, 68 if index == 1 else 44))
                painter.drawEllipse(QPointF(x, center_y), 1.9, 1.9)
            painter.end()
            return
        fill = QRectF(rect.left(), rect.top(), rect.width() * self._progress / 100, rect.height())
        material = QLinearGradient(fill.topLeft(), fill.topRight())
        material.setColorAt(0.0, _alpha(theme.DEBT_PRIMARY, 92))
        material.setColorAt(1.0, _alpha(theme.STATUS_MASTERED, 118))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(fill, 3, 3)
        painter.end()


class HomeWidget(QFrame):
    """Compact XP/rank summary mounted in the shell status bar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_xp = 0
        self.setObjectName("HomeWidget")
        self.setAccessibleName("学习进度脉冲")
        self.setMinimumWidth(292)
        self.setMaximumWidth(360)
        self.setFixedHeight(34)
        self.setStyleSheet(
            f"QFrame#HomeWidget {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}\n"
            "QLabel { background: transparent; }"
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 5, 10, 5)
        row.setSpacing(8)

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
        return QSize(332, 34)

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

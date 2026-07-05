"""Minimal gamification home widget.

The restored MainWindow keeps this widget off-layout for now, but the controller
already updates it after exercise grading. Keeping the real API in place lets
the next UI pass mount it without touching the learning flow again.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout

from . import theme


class HomeWidget(QFrame):
    """Compact XP/rank summary used by the gamification layer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._total_xp = 0
        self.setStyleSheet(
            f"QFrame {{ background: {theme.BG_PANEL}; border: 1px solid {theme.BORDER}; "
            "border-radius: 6px; }\n"
            "QLabel { background: transparent; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        row = QHBoxLayout()
        self._rank_label = QLabel("8 kyu")
        self._rank_label.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 600;")
        row.addWidget(self._rank_label)
        row.addStretch(1)
        self._xp_label = QLabel("0 XP")
        self._xp_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._xp_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        row.addWidget(self._xp_label)
        layout.addLayout(row)

        self._progress = QProgressBar()
        self._progress.setRange(0, 100)
        self._progress.setValue(12)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(8)
        self._progress.setStyleSheet(
            f"QProgressBar {{ background: {theme.BG_EDITOR}; border: 1px solid {theme.BORDER}; "
            "border-radius: 4px; }\n"
            f"QProgressBar::chunk {{ background: {theme.ACCENT_MINT}; border-radius: 3px; }}"
        )
        layout.addWidget(self._progress)

        self._detail_label = QLabel("开始复盘后会积累 XP")
        self._detail_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(self._detail_label)

    def update_state(
        self,
        total_xp: int,
        mastered_count: int = 0,
        due_count: int = 0,
        reward_count: int = 0,
    ) -> None:
        """Update the visible XP summary."""
        self._total_xp = max(0, int(total_xp or 0))
        self._rank_label.setText(_rank_for_xp(self._total_xp))
        self._xp_label.setText(f"{self._total_xp} XP")
        self._progress.setValue(max(12, min(100, self._total_xp % 100)))
        bits = []
        if mastered_count:
            bits.append(f"{mastered_count} 个概念已掌握")
        if due_count:
            bits.append(f"{due_count} 个概念今日复习")
        if reward_count:
            bits.append(f"{reward_count} 次奖励")
        self._detail_label.setText(" · ".join(bits) if bits else "继续做题会推进段位")

    def show_reward(self, reward: dict) -> None:
        """Surface a reward in the compact widget."""
        title = str(reward.get("title") or "奖励")
        xp = int(reward.get("xp") or 0)
        suffix = f" +{xp} XP" if xp else ""
        self._detail_label.setText(f"{title}{suffix}")


def _rank_for_xp(xp: int) -> str:
    thresholds = [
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
    rank = thresholds[0][1]
    for threshold, label in thresholds:
        if xp >= threshold:
            rank = label
    return rank

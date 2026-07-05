"""日历热力图 (GitHub contribution style) + 点击某天弹总结。

自绘 QWidget, 不依赖任何第三方日历库:
- 12 列 × 7 行 = 一年的格子 (每列一周, 每行一天)
- 颜色深度按当天 messages_count 分级 (0 / 1-5 / 6-20 / 21+)
- 点格子 → 弹出 dialog 显示当天 summary (若没生成就调 LLM 生成)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable

from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

from . import theme


# 5 级强度色 (透明度递增)
_HEAT_COLORS = [
    QColor(theme.BG_ELEVATED),
    QColor(79, 91, 100, 186),
    QColor(91, 111, 124, 204),
    QColor(111, 135, 148, 220),
    QColor(141, 171, 187, 232),
]


def _bucket(mc: int) -> int:
    if mc <= 0:
        return 0
    if mc <= 5:
        return 1
    if mc <= 20:
        return 2
    if mc <= 50:
        return 3
    return 4


class HeatmapView(QWidget):
    day_clicked = Signal(str)  # YYYY-MM-DD

    CELL = 16
    GAP = 3
    HEADER_H = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self._activity: dict[str, dict] = {}  # date_str → {sc, mc, has_summary}
        self._today = date.today()
        self._days_back = 365
        self.setMinimumHeight(7 * (self.CELL + self.GAP) + self.HEADER_H + 8)
        self.setMouseTracking(True)
        self._hover: tuple[int, int] | None = None

    def set_activity(self, activity_rows: list[dict]) -> None:
        self._activity = {r["d"]: r for r in activity_rows}
        self.update()

    def _day_at(self, col: int, row: int) -> date | None:
        # 列 0 是最早的一周（today - 51 周对应的周一往后），列 51 是本周
        # 我们用「从最后一天反推」更直观: 最右下角是 today, 往左/上推 365 天
        weeks = self._days_back // 7 + 1
        start_day = self._today - timedelta(days=self._days_back)
        # 让 start_day 落到周一
        offset_to_mon = start_day.weekday()
        first_col_mon = start_day - timedelta(days=offset_to_mon)
        d = first_col_mon + timedelta(days=col * 7 + row)
        if d > self._today or d < start_day:
            return None
        return d

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.fillRect(self.rect(), QColor(theme.BG_SURFACE))

        weeks = self._days_back // 7 + 1
        cell = self.CELL
        gap = self.GAP

        # 头部 月份标签
        p.setPen(QColor(theme.FG_FAINT))
        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(9)
        p.setFont(font)
        last_month = -1
        for c in range(weeks):
            d = self._day_at(c, 0)
            if d and d.month != last_month:
                p.drawText(QRect(c * (cell + gap), 0, 50, self.HEADER_H),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           f"{d.month}月")
                last_month = d.month

        # 格子
        for c in range(weeks):
            for r in range(7):
                d = self._day_at(c, r)
                x = c * (cell + gap)
                y = self.HEADER_H + r * (cell + gap)
                if not d:
                    continue
                ds = d.isoformat()
                row = self._activity.get(ds, {})
                level = _bucket(int(row.get("mc", 0)))
                color = _HEAT_COLORS[level]
                rect = QRect(x, y, cell, cell)
                p.setBrush(QBrush(color))
                if self._hover == (c, r):
                    p.setPen(QPen(QColor(theme.FOCUS_RING), 1))
                else:
                    p.setPen(QPen(QColor(theme.BORDER_SOFT), 1))
                p.drawRoundedRect(rect, 3, 3)

                # 有 summary 标记
                if row.get("has_summary"):
                    p.setPen(QColor(theme.FG))
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "·")

        p.end()

    def mouseMoveEvent(self, ev: QMouseEvent):
        c, r = self._coord_to_cell(ev.position().x(), ev.position().y())
        new_hover = (c, r) if c is not None and r is not None else None
        if new_hover != self._hover:
            self._hover = new_hover
            self.update()
            if new_hover:
                d = self._day_at(c, r)
                if d:
                    row = self._activity.get(d.isoformat(), {})
                    self.setToolTip(f"{d.isoformat()} · {row.get('mc', 0)} 条消息 · {row.get('sc', 0)} 个会话")
                    return
        self.setToolTip("")

    def mousePressEvent(self, ev: QMouseEvent):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        c, r = self._coord_to_cell(ev.position().x(), ev.position().y())
        if c is None or r is None:
            return
        d = self._day_at(c, r)
        if d:
            self.day_clicked.emit(d.isoformat())

    def _coord_to_cell(self, x: float, y: float) -> tuple[int | None, int | None]:
        cell = self.CELL
        gap = self.GAP
        if y < self.HEADER_H:
            return None, None
        col = int(x // (cell + gap))
        row = int((y - self.HEADER_H) // (cell + gap))
        if 0 <= row < 7 and col >= 0:
            return col, row
        return None, None


class DaySummaryDialog(QDialog):
    """单日 summary 弹窗。"""
    def __init__(self, date_str: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"复盘 — {date_str}")
        self.setMinimumWidth(560)
        self.setStyleSheet(f"background: {theme.BG}; color: {theme.FG};")
        v = QVBoxLayout(self)
        self._header = QLabel(f"<b>{date_str}</b>")
        self._header.setStyleSheet(f"font-size: 15px; color: {theme.FG};")
        v.addWidget(self._header)
        self._meta = QLabel("...")
        self._meta.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px;")
        v.addWidget(self._meta)
        self._summary = QTextBrowser()
        self._summary.setStyleSheet(
            f"QTextBrowser {{ background: {theme.BG_SURFACE}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 12px; }}"
        )
        v.addWidget(self._summary, 1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        self._regen = QPushButton("重新生成")
        self._close_btn = QPushButton("关闭")
        self._close_btn.clicked.connect(self.accept)
        btns.addWidget(self._regen)
        btns.addWidget(self._close_btn)
        v.addLayout(btns)

    def set_meta(self, sessions: int, messages: int) -> None:
        self._meta.setText(f"{sessions} 个会话 · {messages} 条消息")

    def set_summary(self, text: str) -> None:
        if not text:
            self._summary.setPlainText("（今天没有对话, 或总结还没生成）")
        else:
            # 简单 markdown
            html = (text.replace("**", "")
                        .replace("\n", "<br/>"))
            self._summary.setHtml(html)


class CalendarPanel(QWidget):
    """日历视图 = 标题 + 热力图 + 提示行"""
    day_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"CalendarPanel {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("日历复盘")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 18px; font-weight: 700; "
            f"border-left: 3px solid {theme.ACCENT}; padding-left: 12px;"
        )
        head.addWidget(title)
        head.addStretch(1)
        self._streak_label = QLabel("")
        self._streak_label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        head.addWidget(self._streak_label)
        layout.addLayout(head)

        self._heatmap = HeatmapView()
        self._heatmap.setStyleSheet(
            f"background: {theme.BG_SURFACE}; border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px;"
        )
        self._heatmap.day_clicked.connect(self.day_clicked.emit)
        layout.addWidget(self._heatmap, 1)

        hint = QLabel("· 表示已生成当日总结    点击格子查看详情")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(hint)

    def set_activity(self, rows: list[dict]) -> None:
        self._heatmap.set_activity(rows)
        # 计算 streak
        days_with_activity = sorted([r["d"] for r in rows if r.get("mc", 0) > 0], reverse=True)
        streak = 0
        if days_with_activity:
            today = date.today()
            cur = today
            for ds in days_with_activity:
                if ds == cur.isoformat():
                    streak += 1
                    cur = cur - timedelta(days=1)
                elif ds < cur.isoformat():
                    break
        total_days = sum(1 for r in rows if r.get("mc", 0) > 0)
        self._streak_label.setText(f"连续 {streak} 天 · 累计 {total_days} 天")

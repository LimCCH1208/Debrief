"""日历热力图 (GitHub contribution style) + 点击某天弹总结。

自绘 QWidget, 不依赖任何第三方日历库:
- 12 列 × 7 行 = 一年的格子 (每列一周, 每行一天)
- 颜色深度按当天 messages_count 分级 (0 / 1-5 / 6-20 / 21+)
- 点格子 → 弹出 dialog 显示当天 summary (若没生成就调 LLM 生成)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget,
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


def _calendar_metrics(rows: list[dict]) -> dict[str, int | str]:
    active_rows = [r for r in rows if int(r.get("mc", 0) or 0) > 0]
    total_messages = sum(int(r.get("mc", 0) or 0) for r in rows)
    total_sessions = sum(int(r.get("sc", 0) or 0) for r in rows)
    summary_days = sum(1 for r in rows if r.get("has_summary"))
    if active_rows:
        peak = max(active_rows, key=lambda r: int(r.get("mc", 0) or 0))
        peak_day = str(peak.get("d") or "")
        peak_messages = int(peak.get("mc", 0) or 0)
    else:
        peak_day = ""
        peak_messages = 0
    return {
        "active_days": len(active_rows),
        "messages": total_messages,
        "sessions": total_sessions,
        "summary_days": summary_days,
        "peak_day": peak_day,
        "peak_messages": peak_messages,
    }


class _CalendarMetric(QFrame):
    def __init__(self, label: str, value: str = "0", parent=None):
        super().__init__(parent)
        self.setObjectName("CalendarMetric")
        self.setStyleSheet(
            f"QFrame#CalendarMetric {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; border-radius: {theme.RADIUS_LG}px; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        self._value = QLabel(value)
        self._value.setStyleSheet(
            f"background: transparent; color: {theme.FG}; "
            f"font-size: 16px; font-weight: 750;"
        )
        self._label = QLabel(label)
        self._label.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(self._value)
        layout.addWidget(self._label)

    def set_value(self, value: str) -> None:
        self._value.setText(value)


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

    def sizeHint(self) -> QSize:
        weeks = self._days_back // 7 + 1
        cell, gap, _left = self._grid_metrics()
        return QSize(weeks * (cell + gap), self.HEADER_H + 7 * (cell + gap) + 8)

    def _grid_metrics(self) -> tuple[int, int, int]:
        weeks = self._days_back // 7 + 1
        width = max(1, self.width())
        gap = 3 if width >= 840 else 2
        cell = min(self.CELL, max(8, int((width - (weeks - 1) * gap) / weeks)))
        grid_w = weeks * cell + (weeks - 1) * gap
        left = max(0, int((width - grid_w) / 2))
        return cell, gap, left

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
        cell, gap, left = self._grid_metrics()

        # 头部 月份标签
        p.setPen(QColor(theme.FG_FAINT))
        font = QFont(theme.FONT_UI.split(",")[0].strip(' "'))
        font.setPointSize(9)
        p.setFont(font)
        last_month = -1
        for c in range(weeks):
            d = self._day_at(c, 0)
            if d and d.month != last_month:
                p.drawText(QRect(left + c * (cell + gap), 0, 50, self.HEADER_H),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           f"{d.month}月")
                last_month = d.month

        # 格子
        for c in range(weeks):
            for r in range(7):
                d = self._day_at(c, r)
                x = left + c * (cell + gap)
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
        cell, gap, left = self._grid_metrics()
        if y < self.HEADER_H:
            return None, None
        x = x - left
        if x < 0:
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
        v.setContentsMargins(18, 18, 18, 16)
        v.setSpacing(10)
        self._header = QLabel(f"<b>{date_str}</b>")
        self._header.setStyleSheet(f"background: transparent; font-size: 17px; color: {theme.FG};")
        v.addWidget(self._header)
        self._meta = QLabel("...")
        self._meta.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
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
        self._regen.setStyleSheet(theme.SECONDARY_BTN_QSS)
        self._close_btn = QPushButton("关闭")
        self._close_btn.setStyleSheet(theme.PRIMARY_BTN_QSS)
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
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        head = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(4)
        title = QLabel("复盘轨迹")
        title.setStyleSheet(
            f"background: transparent; color: {theme.FG}; font-size: 20px; font-weight: 750; "
            f"border-left: 3px solid {theme.ACCENT}; padding-left: 12px;"
        )
        subtitle = QLabel("用安静的日历账本回看 AI 复盘密度、总结和学习节奏")
        subtitle.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px; padding-left: 15px;")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        head.addLayout(title_box, 1)
        self._streak_label = QLabel("")
        self._streak_label.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 11px;")
        head.addWidget(self._streak_label)
        layout.addLayout(head)

        metrics = QHBoxLayout()
        metrics.setContentsMargins(0, 0, 0, 0)
        metrics.setSpacing(8)
        self._active_metric = _CalendarMetric("活跃天数")
        self._session_metric = _CalendarMetric("复盘会话")
        self._message_metric = _CalendarMetric("消息证据")
        self._summary_metric = _CalendarMetric("已生成总结")
        for metric in (self._active_metric, self._session_metric, self._message_metric, self._summary_metric):
            metrics.addWidget(metric, 1)
        layout.addLayout(metrics)

        self._heatmap = HeatmapView()
        self._heatmap.setStyleSheet(
            f"background: {theme.BG_SURFACE}; border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px;"
        )
        self._heatmap.day_clicked.connect(self.day_clicked.emit)
        layout.addWidget(self._heatmap, 1)

        self._insight = QLabel("点一个日期查看当天复盘。圆点表示已生成当日总结。")
        self._insight.setWordWrap(True)
        self._insight.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
        layout.addWidget(self._insight)

    def set_activity(self, rows: list[dict]) -> None:
        self._heatmap.set_activity(rows)
        metrics = _calendar_metrics(rows)
        self._active_metric.set_value(str(metrics["active_days"]))
        self._session_metric.set_value(str(metrics["sessions"]))
        self._message_metric.set_value(str(metrics["messages"]))
        self._summary_metric.set_value(str(metrics["summary_days"]))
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
        if metrics["peak_day"]:
            self._insight.setText(
                f"峰值复盘日 {metrics['peak_day']} · {metrics['peak_messages']} 条消息。"
                " 点日期查看当日总结，圆点表示已生成。"
            )
        else:
            self._insight.setText("还没有复盘记录。完成一次 AI 复盘后，这里会生成学习轨迹。")

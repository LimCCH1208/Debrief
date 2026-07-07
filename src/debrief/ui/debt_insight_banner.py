"""Knowledge-debt insight banner for the split workbench."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _draw_pixel_text, _pixel_text_size
from .inline_review_widget import _mini_md_to_html


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, int(value))))
    return qcolor


def _clean_summary_line(value: str, *, limit: int = 108) -> str:
    line = (value or "").strip().splitlines()[0] if (value or "").strip() else ""
    line = line.replace("**", "").replace("*", "").replace("`", "")
    if len(line) > limit:
        return line[:limit - 1] + "..."
    return line


def _mode_tone(mode: str) -> str:
    if mode == "error":
        return theme.DEBT_RISK
    if mode == "config":
        return theme.ACCENT_AMBER
    if mode == "generating":
        return theme.ACCENT
    return theme.STATUS_MASTERED


class _DebtSettingsCommandButton(QPushButton):
    """Cold black command node for linking the local model route."""

    def __init__(self, text: str = "打开设置", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setAccessibleName("打开模型链路设置")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(118, 42)
        self.setStyleSheet("QPushButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(
            0.0,
            QColor(
                10 if not pressed else 17,
                11 if not pressed else 18,
                13 if not pressed else 20,
                240 if enabled else 152,
            ),
        )
        material.setColorAt(0.58, QColor(3, 4, 5, 248 if enabled else 164))
        material.setColorAt(1.0, QColor(14, 15, 17, 230 if enabled else 142))
        painter.setPen(QPen(_alpha(theme.FG, 92 if engaged else 50 if enabled else 22), 1.0))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(theme.FG, 108 if engaged else 60 if enabled else 18))
        painter.drawRoundedRect(
            QRectF(rect.left() + 1.5, rect.top() + 7, 2.0, rect.height() - 14),
            1.0,
            1.0,
        )

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 64))
        painter.drawEllipse(QPointF(node.x() + 1.1, node.y() + 1.8), 8.4, 8.4)
        painter.setPen(QPen(_alpha(theme.FG, 124 if enabled else 38), 1.0))
        painter.setBrush(_alpha(theme.FG, 24 if enabled else 8))
        painter.drawEllipse(node, 6.7, 6.7)
        self._paint_link_glyph(painter, node, enabled)

        code = "LINK" if enabled else "WAIT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(theme.FG, 76 if enabled else 30),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        text_rect = QRectF(
            rect.left() + 35,
            rect.top() + 12,
            max(34, rect.width() - 48),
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

    def _paint_link_glyph(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(theme.FG, 138 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        left = QRectF(center.x() - 5.2, center.y() - 2.3, 5.8, 4.6)
        right = QRectF(center.x() - 0.6, center.y() - 2.3, 5.8, 4.6)
        painter.drawRoundedRect(left, 2.1, 2.1)
        painter.drawRoundedRect(right, 2.1, 2.1)
        painter.drawLine(
            QPointF(center.x() - 1.8, center.y()),
            QPointF(center.x() + 1.8, center.y()),
        )
        painter.restore()


class _DebtInsightSignal(QFrame):
    """A compact signal strip for debt insight states."""

    _LABELS = ("证据", "概念", "风险", "路径")

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = "summary"
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(52)
        self._timer.timeout.connect(self._advance)
        self.setMinimumSize(156, 42)
        self.setMaximumWidth(188)
        self.setAccessibleName("知识负债洞察信号")
        self.setToolTip("代码证据、概念风险和修复路径的洞察状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(168, 44)

    def set_mode(self, mode: str) -> None:
        self._mode = mode or "summary"
        self._sync_timer()
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audits."""
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _sync_timer(self) -> None:
        live = self._mode == "generating" and self.isVisible() and not theme.reduce_motion_enabled()
        if live and not self._timer.isActive():
            self._timer.start()
        elif not live and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.5, -0.5, -4.5)

        tone = self._tone()
        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(4, 5, 7, 236))
        material.setColorAt(0.44, QColor(1, 2, 4, 248))
        material.setColorAt(1.0, QColor(7, 8, 10, 228))
        painter.setBrush(QBrush(material))
        painter.setPen(QPen(QColor(255, 255, 255, 13), 0.72))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        glow = QRadialGradient(QPointF(rect.right() - rect.width() * 0.2, rect.center().y()), rect.width() * 0.72)
        glow.setColorAt(0.0, _alpha(tone, 13 if self._mode == "generating" else 8))
        glow.setColorAt(0.42, _alpha(tone, 4))
        glow.setColorAt(1.0, _alpha(tone, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawRoundedRect(rect.adjusted(0.6, 0.6, -0.6, -0.6), theme.RADIUS_LG - 1, theme.RADIUS_LG - 1)

        plot = rect.adjusted(12, 8, -12, -8)
        floor = plot.adjusted(0, 3, 0, 2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for row in range(2):
            y = floor.top() + floor.height() * (row + 1) / 3
            painter.setPen(QPen(QColor(255, 255, 255, 5 + row * 3), 0.58))
            painter.drawLine(QPointF(floor.left(), y), QPointF(floor.right(), y))

        left = plot.left()
        right = plot.right()
        y = plot.center().y() - 1
        span = max(1.0, right - left)
        points = [QPointF(left + span * index / 3, y + math.sin(index * 0.9) * 3.0) for index in range(4)]
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setPen(QPen(QColor(0, 0, 0, 50), 3.0))
        painter.drawPath(path)
        painter.setPen(QPen(_alpha(tone, 70), 1.08))
        painter.drawPath(path)

        if self._mode == "generating":
            pulse_x = left + span * self._phase
            segment = min(2, int(self._phase * 3))
            start = points[segment]
            end = points[segment + 1]
            local = self._phase * 3 - segment
            pulse_y = start.y() + (end.y() - start.y()) * local
            painter.setPen(QPen(_alpha(theme.ACCENT, 82), 1.18))
            painter.drawLine(QPointF(max(left, pulse_x - span * 0.18), pulse_y), QPointF(pulse_x, pulse_y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(theme.FG, 96))
            painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.4, 2.4)

        for index, point in enumerate(points):
            active = self._active_index() == index
            tone = self._tone() if active else theme.DEBT_PRIMARY
            radius = 5.8 if active else 4.6
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 48 if active else 28))
            node.setColorAt(0.5, _alpha(tone, 116 if active else 72))
            node.setColorAt(1.0, QColor(0, 0, 0, 66))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 46))
            painter.drawEllipse(QPointF(point.x() + 1.2, point.y() + 1.8), radius + 2.3, radius + 2.3)
            painter.setBrush(QBrush(node))
            painter.setPen(QPen(_alpha(tone, 122), 1))
            painter.drawEllipse(point, radius, radius)

        painter.end()

    def _active_index(self) -> int:
        return {
            "config": 0,
            "generating": 1,
            "error": 2,
            "summary": 3,
        }.get(self._mode, 3)

    def _tone(self) -> str:
        return _mode_tone(self._mode)


class DebtInsightBanner(QFrame):
    """Material banner for knowledge-debt summary, errors, and setup states."""

    clicked = Signal()
    action_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = "summary"
        self._summary = ""
        self._expanded = False
        self.setObjectName("DebtInsightBanner")
        self.setAccessibleName("知识负债洞察条")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMaximumHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#DebtInsightBanner { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 9)
        root.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)
        self._signal = _DebtInsightSignal()
        top.addWidget(self._signal)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(2)
        self._title = QLabel("知识负债洞察")
        self._title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 750;")
        copy.addWidget(self._title)
        self._detail = QLabel("等待项目证据")
        self._detail.setWordWrap(True)
        self._detail.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px; line-height: 135%;")
        copy.addWidget(self._detail)
        top.addLayout(copy, 1)

        self._action = _DebtSettingsCommandButton("打开设置")
        self._action.clicked.connect(self.action_requested.emit)
        self._action.hide()
        top.addWidget(self._action, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        self._body = QLabel("")
        self._body.setTextFormat(Qt.TextFormat.RichText)
        self._body.setWordWrap(True)
        self._body.setStyleSheet(
            f"color: {theme.FG_DIM}; background: transparent; "
            "border: none; border-top: 1px solid rgba(255,255,255,20); "
            "border-left: 1px solid rgba(255,255,255,34); "
            "padding: 10px 0 0 12px; font-size: 12px; line-height: 145%;"
        )
        self._body.hide()
        root.addWidget(self._body)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        tone = _mode_tone(self._mode)
        radius = 9.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(1, 2, 4, 238 if self._expanded else 224))
        painter.drawRoundedRect(rect, radius, radius)

        ambient = QRadialGradient(QPointF(rect.left() + rect.width() * 0.18, rect.top() + 28), rect.width() * 0.62)
        ambient.setColorAt(0.0, _alpha(tone, 12 if self._mode == "generating" else 8))
        ambient.setColorAt(0.48, _alpha(tone, 3))
        ambient.setColorAt(1.0, _alpha(tone, 0))
        painter.setBrush(QBrush(ambient))
        painter.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius - 1, radius - 1)

        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        wash.setColorAt(0.28, QColor(255, 255, 255, 7))
        wash.setColorAt(0.74, QColor(255, 255, 255, 2))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(wash))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1)

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 18))
        rim.setColorAt(0.52, QColor(255, 255, 255, 5))
        rim.setColorAt(1.0, QColor(255, 255, 255, 12))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rim), 0.72))
        painter.drawRoundedRect(rect, radius, radius)

        painter.setPen(QPen(_alpha(tone, 45), 0.72))
        painter.drawLine(QPointF(rect.left() + 14, rect.bottom() - 1.2), QPointF(rect.right() - 14, rect.bottom() - 1.2))
        if self._expanded:
            painter.setPen(QPen(QColor(255, 255, 255, 11), 0.62))
            painter.drawLine(QPointF(rect.left() + 18, rect.top() + 55.5), QPointF(rect.right() - 18, rect.top() + 55.5))
        painter.end()

    def set_config_missing(self) -> None:
        self._apply(
            "config",
            "模型链路未连接",
            "保存 API Key 后，debrief 会把项目证据压缩成知识负债和修复优先级。",
            action=True,
            expanded=False,
        )
        self.setToolTip("打开设置，保存 API Key 后启用知识负债洞察。")

    def set_generating(self) -> None:
        self._apply(
            "generating",
            "正在生成知识负债",
            "AI 正在读取代码证据、聚合概念风险，并生成下一步修复路径。",
            action=False,
            expanded=False,
        )
        self.setToolTip("知识负债洞察正在生成。")

    def set_error(self, message: str) -> None:
        detail = (message or "未知错误").strip()
        if len(detail) > 150:
            detail = detail[:149] + "..."
        self._apply(
            "error",
            "知识负债生成中断",
            detail,
            action=False,
            expanded=False,
        )
        self.setToolTip(message or detail)

    def set_summary(self, summary: str, *, expanded: bool = False) -> None:
        self._summary = summary or ""
        first = _clean_summary_line(self._summary) or "知识负债摘要已生成"
        detail = f"{first} · 点击查看完整洞察" if not expanded else "完整洞察已展开 · 点击收起"
        self._apply("summary", "知识负债洞察", detail, action=False, expanded=expanded)
        self._body.setText(_mini_md_to_html(self._summary))
        self.setToolTip(self._summary)

    def set_expanded(self, expanded: bool) -> None:
        self.set_summary(self._summary, expanded=expanded)

    def mousePressEvent(self, event):  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def _apply(self, mode: str, title: str, detail: str, *, action: bool, expanded: bool) -> None:
        self._mode = mode
        self._expanded = bool(expanded)
        self._title.setText(title)
        self._detail.setText(detail)
        self._action.setVisible(action)
        self._body.setVisible(self._expanded and bool(self._summary))
        self._signal.set_mode(mode)
        self.setAccessibleName(f"知识负债洞察条 ({'展开' if self._expanded else '折叠'})")
        self.setMaximumHeight(190 if self._expanded else 56)

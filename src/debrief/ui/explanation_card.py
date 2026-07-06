"""Concept expansion card shown after a line-level explanation."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size


_BUTTONS = [
    ("principle", "原理", "看底层机制、调用栈和 Python 实现"),
    ("alternatives", "替代写法", "比较 2-3 种等价写法和取舍"),
    ("if_not", "不这么写", "推演潜在风险和 AI 当时的选择原因"),
]


class _ExpansionPathRail(QWidget):
    """Low-noise replay rail showing which explanation branches are opened."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._completed: set[str] = set()
        self._phase = 0.0
        self.setMinimumHeight(26)
        self.setMaximumHeight(28)
        self.setAccessibleName("概念展开进度")
        self.setStyleSheet("background: transparent;")
        self._timer = QTimer(self)
        self._timer.setInterval(92)
        self._timer.timeout.connect(self._advance)

    def sizeHint(self) -> QSize:
        return QSize(240, 28)

    def set_completed(self, completed: set[str]) -> None:
        self._completed = set(completed)
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        if not theme.reduce_motion_enabled() and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._timer.stop()
            return
        self.set_animation_phase(self._phase + 0.015)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2.5, 4.5, -2.5, -4.5)
        if rect.width() <= 8:
            painter.end()
            return

        left = rect.left() + 14
        right = rect.right() - 14
        y = rect.center().y()
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        scan_x = left + (right - left) * self._phase
        scan = QPainterPath()
        scan.moveTo(max(left, scan_x - 34), y)
        scan.lineTo(min(right, scan_x + 8), y)
        painter.setPen(QPen(QColor(255, 255, 255, 68), 1.4))
        painter.drawPath(scan)

        node_count = len(_BUTTONS)
        for index, (key, _label, _tooltip) in enumerate(_BUTTONS):
            x = left + (right - left) * index / max(1, node_count - 1)
            done = key in self._completed
            radius = 5.2 if done else 4.1
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(x + 1, y + 1.2), radius + 1.5, radius + 1.5)
            painter.setBrush(QColor(255, 255, 255, 40 if done else 12))
            painter.setPen(QPen(QColor(255, 255, 255, 118 if done else 46), 1))
            painter.drawEllipse(QPointF(x, y), radius, radius)
            label = f"0{index + 1}"
            pixel = _pixel_text_size(label, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(x - pixel.width() / 2, rect.top() - 2),
                label,
                scale=1,
                color=QColor(255, 255, 255, 62 if done else 34),
            )
        painter.end()


class _ExpansionChoiceButton(QPushButton):
    """Monochrome branch command button."""

    def __init__(self, key: str, label: str, hint: str, index: int, parent=None):
        super().__init__(label, parent)
        self._key = key
        self._label = label
        self._hint = hint
        self._index = index
        self._completed = False
        self.setObjectName("ExpansionChoice")
        self.setAccessibleName(f"展开{label}")
        self.setToolTip(hint)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(58)
        self.setMouseTracking(True)
        self.setStyleSheet("QPushButton#ExpansionChoice { background: transparent; border: none; }")

    def set_completed(self, completed: bool) -> None:
        self._completed = completed
        self.setAccessibleName(("已展开" if completed else "展开") + self._label)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled() or self._completed
        engaged = enabled and (self.underMouse() or self.hasFocus())

        painter.setPen(QPen(QColor(255, 255, 255, 70 if engaged else 34 if enabled else 16), 1))
        painter.setBrush(QColor(12, 13, 15, 238 if enabled else 150))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 100 if self._completed else 44 if engaged else 22))
        painter.drawRoundedRect(QRectF(rect.left() + 1, rect.top() + 8, 2.0, rect.height() - 16), 1, 1)

        node = QPointF(rect.left() + 21, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 52))
        painter.drawEllipse(QPointF(node.x() + 1.2, node.y() + 1.8), 8.4, 8.4)
        painter.setPen(QPen(QColor(255, 255, 255, 108 if self._completed else 62 if engaged else 38), 1.0))
        painter.setBrush(QColor(255, 255, 255, 30 if self._completed else 14))
        painter.drawEllipse(node, 7.0, 7.0)
        self._paint_branch_icon(painter, QRectF(node.x() - 5, node.y() - 5, 10, 10))

        code = f"B{self._index + 1}"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 38, rect.top() + 10),
            code,
            scale=1,
            color=QColor(255, 255, 255, 74 if enabled else 26),
        )
        if self._completed:
            done = "DONE"
            pixel = _pixel_text_size(done, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(rect.right() - pixel.width() - 12, rect.top() + 10),
                done,
                scale=1,
                color=QColor(255, 255, 255, 82),
            )

        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        title_rect = QRectF(rect.left() + 38, rect.top() + 24, rect.width() - 48, 18)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._label)

        hint_font = QFont()
        hint_font.setPointSize(9)
        painter.setFont(hint_font)
        painter.setPen(QColor(theme.FG_DIM if enabled else theme.FG_FAINT))
        hint = painter.fontMetrics().elidedText(self._hint, Qt.TextElideMode.ElideRight, max(40, int(rect.width() - 52)))
        painter.drawText(QRectF(rect.left() + 38, rect.top() + 40, rect.width() - 48, 14), Qt.AlignmentFlag.AlignLeft, hint)

        painter.end()

    def _paint_branch_icon(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 118 if self._completed else 82), 1.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._key == "principle":
            painter.drawLine(QPointF(rect.left() + 2, rect.top() + 3), QPointF(rect.right() - 2, rect.top() + 3))
            painter.drawLine(QPointF(rect.left() + 2, rect.center().y()), QPointF(rect.right() - 2, rect.center().y()))
            painter.drawLine(QPointF(rect.left() + 2, rect.bottom() - 3), QPointF(rect.right() - 2, rect.bottom() - 3))
        elif self._key == "alternatives":
            painter.drawLine(QPointF(rect.left() + 2, rect.center().y()), QPointF(rect.center().x(), rect.center().y()))
            painter.drawLine(QPointF(rect.center().x(), rect.center().y()), QPointF(rect.right() - 2, rect.top() + 2))
            painter.drawLine(QPointF(rect.center().x(), rect.center().y()), QPointF(rect.right() - 2, rect.bottom() - 2))
            painter.drawEllipse(QPointF(rect.right() - 2, rect.top() + 2), 1.2, 1.2)
            painter.drawEllipse(QPointF(rect.right() - 2, rect.bottom() - 2), 1.2, 1.2)
        else:
            path = QPainterPath()
            path.moveTo(rect.center().x(), rect.top() + 1.5)
            path.lineTo(rect.right() - 1.5, rect.bottom() - 1.8)
            path.lineTo(rect.left() + 1.5, rect.bottom() - 1.8)
            path.closeSubpath()
            painter.drawPath(path)
            painter.drawPoint(QPointF(rect.center().x(), rect.bottom() - 3.2))
        painter.restore()


class ExplanationCard(QFrame):
    """嵌入 chat_panel 底部的 3 按钮卡片. 不参与流式渲染."""

    expansion_requested = Signal(str)  # 参数: "principle" / "alternatives" / "if_not"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._completed: set[str] = set()
        self._build()

    def _build(self) -> None:
        self.setAccessibleName("概念展开面板")
        self.setStyleSheet(
            "ExplanationCard { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(9)

        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(_PixelLabel("REPLAY BRANCH", scale=1, color=theme.FG_FAINT), 0, Qt.AlignmentFlag.AlignTop)
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(2)
        title = QLabel("把解释继续接成路线")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 12px; font-weight: 700;")
        hint = QLabel("按需展开概念、写法和风险，不打断当前上下文")
        hint.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 11px;")
        text_box.addWidget(title)
        text_box.addWidget(hint)
        top.addLayout(text_box, 1)

        self._progress_label = _PixelLabel("PATH 0/3", scale=1, color=theme.FG_FAINT)
        top.addWidget(self._progress_label, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)

        self._rail = _ExpansionPathRail()
        v.addWidget(self._rail)

        row = QHBoxLayout()
        row.setSpacing(8)
        for index, (key, label, tooltip) in enumerate(_BUTTONS):
            btn = _ExpansionChoiceButton(key, label, tooltip, index)
            btn.clicked.connect(lambda _checked=False, k=key: self._on_clicked(k))
            row.addWidget(btn, 1)
            self._buttons[key] = btn
        v.addLayout(row)
        self._sync_progress()

    def _on_clicked(self, kind: str) -> None:
        btn = self._buttons.get(kind)
        if btn is None or not btn.isEnabled():
            return
        btn.setEnabled(False)
        self._completed.add(kind)
        if isinstance(btn, _ExpansionChoiceButton):
            btn.set_completed(True)
        btn.setText(f"已展开 · {btn.text()}")
        self._sync_progress()
        self.expansion_requested.emit(kind)
        if len(self._completed) == len(_BUTTONS):
            self.update()

    def disable_all(self) -> None:
        """切换文件 / 用户重新点行时, 锁死老卡片防止误触发."""
        for b in self._buttons.values():
            b.setEnabled(False)

    def completed_count(self) -> int:
        return len(self._completed)

    def _sync_progress(self) -> None:
        self._progress_label.set_text(f"PATH {len(self._completed)}/{len(_BUTTONS)}")
        self._rail.set_completed(self._completed)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        complete = len(self._completed) == len(_BUTTONS)
        painter.setPen(QPen(QColor(255, 255, 255, 42 if complete else 28), 1))
        painter.setBrush(QColor(10, 11, 13, 236))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 34), QPointF(rect.right() - 14, rect.top() + 34))
        painter.drawLine(QPointF(rect.left() + 16, rect.bottom() - 7), QPointF(rect.right() - 16, rect.bottom() - 7))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(10):
            alpha = 54 if complete and index in {2, 5, 8} else 20
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawRect(int(rect.left() + 14 + index * 7), int(rect.top() + 13), 2, 2)
        painter.end()

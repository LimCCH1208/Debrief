"""Concept expansion source field shown after a line-level explanation."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


_BUTTONS = [
    ("principle", "原理", "看底层机制、调用栈和 Python 实现"),
    ("alternatives", "替代写法", "比较 2-3 种等价写法和取舍"),
    ("if_not", "不这么写", "推演潜在风险和 AI 当时的选择原因"),
]


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool = False,
    engaged: bool = False,
) -> None:
    if active or engaged:
        wash = QLinearGradient(port.topLeft(), port.bottomRight())
        wash.setColorAt(0.0, QColor(255, 255, 255, 13 if active else 8))
        wash.setColorAt(0.48, QColor(174, 231, 255, 7 if active else 3))
        wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

    corner = min(4.4, max(2.4, port.width() * 0.24))
    frame_alpha = 108 if engaged else 82 if active else 42
    cross_alpha = 52 if engaged else 34 if active else 14
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, frame_alpha), 0.72))
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))
    painter.setPen(QPen(QColor(255, 255, 255, cross_alpha), 0.52))
    painter.drawLine(QPointF(port.left() + corner, port.center().y()), QPointF(port.right() - corner, port.center().y()))
    painter.drawLine(QPointF(port.center().x(), port.top() + corner), QPointF(port.center().x(), port.bottom() - corner))


def _paint_field_corners(painter: QPainter, rect: QRectF, *, alpha: int, length: float = 13.0) -> None:
    mark = min(length, rect.width() * 0.18, rect.height() * 0.36)
    painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.58))
    painter.drawLine(rect.topLeft(), QPointF(rect.left() + mark, rect.top()))
    painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + mark))
    painter.drawLine(QPointF(rect.right() - mark, rect.top()), rect.topRight())
    painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + mark))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - mark), rect.bottomLeft())
    painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + mark, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - mark, rect.bottom()), rect.bottomRight())
    painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - mark))


def _paint_branch_lattice(painter: QPainter, rect: QRectF, *, progress: int, phase: float) -> None:
    area = rect.adjusted(17.0, 42.0, -17.0, -12.0)
    if area.width() < 180 or area.height() < 52:
        return

    top_y = area.top() + 5.0
    mid_y = area.top() + area.height() * 0.42
    low_y = area.bottom() - 6.0
    node_count = len(_BUTTONS)
    painter.save()
    for index in range(node_count):
        x = area.left() + area.width() * index / max(1, node_count - 1)
        active = index < progress
        alpha = 18 if active else 8
        lane = QLinearGradient(QPointF(x, top_y), QPointF(x, low_y))
        lane.setColorAt(0.0, QColor(255, 255, 255, 0))
        lane.setColorAt(0.42, QColor(238, 242, 245, alpha))
        lane.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lane), 0.46))
        painter.drawLine(QPointF(x, top_y), QPointF(x, low_y))

        marker_alpha = 28 if active else 13
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, marker_alpha))
        painter.drawRect(QRectF(x - 1.1, top_y - 1.1, 2.2, 2.2))
        painter.drawRect(QRectF(x - 1.1, low_y - 1.1, 2.2, 2.2))

    for index in range(node_count - 1):
        start_x = area.left() + area.width() * index / max(1, node_count - 1)
        end_x = area.left() + area.width() * (index + 1) / max(1, node_count - 1)
        complete = index + 1 <= progress
        t = (phase + index * 0.31) % 1.0
        alpha = 20 if complete else 9
        bridge = QLinearGradient(QPointF(start_x, mid_y), QPointF(end_x, mid_y))
        bridge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bridge.setColorAt(0.50, QColor(214, 232, 238, alpha))
        bridge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(bridge), 0.52))
        painter.drawLine(QPointF(start_x, mid_y), QPointF(end_x, mid_y))
        if complete:
            pulse_x = start_x + (end_x - start_x) * t
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 248, 250, 46))
            painter.drawRect(QRectF(pulse_x - 1.0, mid_y - 1.0, 2.0, 2.0))
    painter.restore()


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

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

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
        parent = self.parentWidget()
        if parent is not None:
            parent.update()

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
        painter.setPen(QPen(QColor(255, 255, 255, 17), 0.82))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor(255, 255, 255, 9), 0.5))
        painter.drawLine(QPointF(left + 5, rect.bottom() - 2), QPointF(right - 5, rect.bottom() - 2))
        painter.drawLine(QPointF(left + 5, rect.top() + 2), QPointF(right - 5, rect.top() + 2))
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(6, 2, -6, -2),
            self._phase + 0.21,
            density=6,
            tone="#D6E8EE",
            signal_alpha=4,
        )
        if rect.width() > 170:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 28, rect.top() + 2, 18, 15),
                self._phase + 0.44,
                tone="#B7BFC8",
                alpha=3,
            )

        scan_x = left + (right - left) * self._phase
        sweep = QLinearGradient(QPointF(scan_x - 40, y), QPointF(scan_x + 12, y))
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.62, QColor(238, 242, 245, 54))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(sweep), 1.0))
        painter.drawLine(QPointF(max(left, scan_x - 40), y), QPointF(min(right, scan_x + 12), y))

        node_count = len(_BUTTONS)
        for index, (key, _label, _tooltip) in enumerate(_BUTTONS):
            x = left + (right - left) * index / max(1, node_count - 1)
            done = key in self._completed
            size = 13.2 if done else 10.6
            _paint_source_port(
                painter,
                QRectF(x - size / 2, y - size / 2, size, size),
                active=done,
                engaged=done,
            )
            label = f"0{index + 1}"
            pixel = _pixel_text_size(label, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(x - pixel.width() / 2, rect.top() - 2),
                label,
                scale=1,
                color=QColor(255, 255, 255, 62 if done else 34),
            )
            if done:
                painter.setPen(QPen(QColor(255, 255, 255, 28), 0.58))
                painter.drawLine(QPointF(x, y + 7.8), QPointF(x, rect.bottom() - 2.0))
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

    def uses_source_port(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled() or self._completed
        engaged = enabled and (self.underMouse() or self.hasFocus())

        base_field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        top = QColor(theme.BG_ELEVATED)
        top.setAlpha(238 if enabled else 136)
        middle = QColor(theme.BG_SURFACE)
        middle.setAlpha(248 if enabled else 152)
        bottom = QColor(theme.BG_PANEL)
        bottom.setAlpha(232 if enabled else 128)
        base_field.setColorAt(0.0, top)
        base_field.setColorAt(0.52, middle)
        base_field.setColorAt(1.0, bottom)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(base_field))
        painter.drawRect(rect)

        if engaged or self._completed:
            active_field = QLinearGradient(
                QPointF(rect.left() + 8, rect.top() + 4),
                QPointF(rect.right() - 8, rect.bottom() - 4),
            )
            active_field.setColorAt(0.0, QColor(238, 242, 245, 12 if self._completed else 8))
            active_field.setColorAt(0.52, QColor(174, 231, 255, 4))
            active_field.setColorAt(1.0, QColor(238, 242, 245, 0))
            painter.setBrush(QBrush(active_field))
            painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 22 if engaged else 15 if enabled else 7))
        rim.setColorAt(0.48, QColor(255, 255, 255, 5 if enabled else 2))
        rim.setColorAt(1.0, QColor(255, 255, 255, 17 if engaged else 10 if enabled else 5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rim), 0.72))
        painter.drawRect(rect)
        _paint_field_corners(painter, rect, alpha=48 if engaged or self._completed else 24, length=11.0)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 74 if self._completed else 30 if engaged else 14))
        painter.drawRect(QRectF(rect.left() + 1.1, rect.top() + 9, 1.2, rect.height() - 18))
        painter.setBrush(QColor(255, 255, 255, 24 if engaged or self._completed else 9))
        painter.drawRect(QRectF(rect.left() + 5.0, rect.bottom() - 5.0, rect.width() - 10.0, 1.0))
        painter.setBrush(QColor(255, 255, 255, 18 if engaged or self._completed else 6))
        for mark in range(5):
            x = rect.left() + 46.0 + mark * 7.0
            painter.drawRect(QRectF(x, rect.top() + 6.0, 2.0, 1.0))

        port = QRectF(rect.left() + 10.0, rect.center().y() - 10.5, 21.0, 21.0)
        _paint_source_port(painter, port, active=self._completed, engaged=engaged)
        self._paint_branch_icon(painter, QRectF(port.center().x() - 5, port.center().y() - 5, 10, 10))

        code = f"B{self._index + 1}"
        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 38, rect.top() + 10),
            code,
            scale=1,
            color=QColor(255, 255, 255, 62 if enabled else 22),
        )
        if self._completed:
            done = "DONE"
            pixel = _pixel_text_size(done, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(rect.right() - pixel.width() - 12, rect.top() + 10),
                done,
                scale=1,
                color=QColor(255, 255, 255, 68),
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

        if self._completed:
            painter.setPen(QPen(QColor(238, 242, 245, 34), 0.62))
            y = rect.bottom() - 4.5
            painter.drawLine(QPointF(port.right() + 3.0, y), QPointF(rect.right() - 13.0, y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(238, 242, 245, 68))
            painter.drawRect(QRectF(rect.right() - 14.8, y - 1.0, 2.0, 2.0))

        painter.end()

    def _paint_branch_icon(self, painter: QPainter, rect: QRectF) -> None:
        painter.save()
        pen = QPen(QColor(255, 255, 255, 118 if self._completed else 82), 1.0)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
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
            painter.fillRect(QRectF(rect.right() - 3.2, rect.top() + 0.8, 2.4, 2.4), _alpha(theme.FG, 118 if self._completed else 82))
            painter.fillRect(QRectF(rect.right() - 3.2, rect.bottom() - 3.2, 2.4, 2.4), _alpha(theme.FG, 118 if self._completed else 82))
        else:
            top = QPointF(rect.center().x(), rect.top() + 1.5)
            right = QPointF(rect.right() - 1.5, rect.bottom() - 1.8)
            left = QPointF(rect.left() + 1.5, rect.bottom() - 1.8)
            painter.drawLine(top, right)
            painter.drawLine(right, left)
            painter.drawLine(left, top)
            painter.drawPoint(QPointF(rect.center().x(), rect.bottom() - 3.2))
        painter.restore()


class ExplanationField(QFrame):
    """嵌入 chat_panel 底部的 3 按钮源场. 不参与流式渲染."""

    expansion_requested = Signal(str)  # 参数: "principle" / "alternatives" / "if_not"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons: dict[str, QPushButton] = {}
        self._completed: set[str] = set()
        self._build()

    def _build(self) -> None:
        self.setAccessibleName("概念展开面板")
        self.setStyleSheet(
            "ExplanationField { background: transparent; border: none; }"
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
        """切换文件 / 用户重新点行时, 锁死旧源场防止误触发."""
        for b in self._buttons.values():
            b.setEnabled(False)

    def completed_count(self) -> int:
        return len(self._completed)

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_branch_lattice(self) -> bool:
        return True

    def _sync_progress(self) -> None:
        self._progress_label.set_text(f"PATH {len(self._completed)}/{len(_BUTTONS)}")
        self._rail.set_completed(self._completed)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        complete = len(self._completed) == len(_BUTTONS)

        painter.setPen(Qt.PenStyle.NoPen)
        base = QColor(theme.BG_SURFACE)
        base.setAlpha(236)
        painter.setBrush(base)
        painter.drawRect(rect)

        signal_wash = QLinearGradient(
            QPointF(rect.left() + rect.width() * 0.16, rect.top()),
            QPointF(rect.right() - rect.width() * 0.12, rect.bottom()),
        )
        signal_wash.setColorAt(0.0, QColor(238, 242, 245, 10 if complete else 6))
        signal_wash.setColorAt(0.50, QColor(174, 231, 255, 3))
        signal_wash.setColorAt(1.0, QColor(238, 242, 245, 0))
        painter.setBrush(QBrush(signal_wash))
        painter.drawRect(rect.adjusted(0.8, 0.8, -0.8, -0.8))
        _paint_branch_lattice(
            painter,
            rect,
            progress=len(self._completed),
            phase=self._rail._phase if hasattr(self, "_rail") else 0.0,
        )

        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 22 if complete else 16))
        rim.setColorAt(0.50, QColor(255, 255, 255, 5))
        rim.setColorAt(1.0, QColor(255, 255, 255, 12))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(rim), 0.72))
        painter.drawRect(rect)
        _paint_field_corners(painter, rect, alpha=42 if complete else 27, length=16.0)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18, 10, -18, -10),
            0.39 + len(self._completed) * 0.07,
            density=14,
            tone="#D6E8EE",
            signal_alpha=5 if complete else 3,
        )
        if rect.width() > 520:
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 52, rect.top() + 18, 26, 22),
                0.58 + len(self._completed) * 0.05,
                tone="#B7BFC8",
                alpha=4 if complete else 3,
            )

        painter.setPen(QPen(QColor(255, 255, 255, 10), 0.66))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 34), QPointF(rect.right() - 14, rect.top() + 34))
        lower = QLinearGradient(QPointF(rect.left() + 16, rect.bottom() - 7), QPointF(rect.right() - 16, rect.bottom() - 7))
        lower.setColorAt(0.0, QColor(255, 255, 255, 0))
        lower.setColorAt(0.18, QColor(255, 255, 255, 10 if complete else 6))
        lower.setColorAt(0.82, QColor(255, 255, 255, 18 if complete else 8))
        lower.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lower), 0.72))
        painter.drawLine(QPointF(rect.left() + 16, rect.bottom() - 7), QPointF(rect.right() - 16, rect.bottom() - 7))
        painter.setPen(QPen(QColor(255, 255, 255, 18 if complete else 9), 0.66))
        painter.drawLine(QPointF(rect.left() + 6.0, rect.top() + 46.0), QPointF(rect.left() + 6.0, rect.bottom() - 16.0))

        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(10):
            alpha = 42 if complete and index in {2, 5, 8} else 12
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawRect(int(rect.left() + 14 + index * 7), int(rect.top() + 13), 2, 2)
        painter.end()

"""Bottom app-shell command dock for the Mac client."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import theme
from .icon_loader import load_icon


_VIEWS = (
    ("agent", "我的 agent", "robot", "项目记忆"),
    ("curriculum", "课程", "book", "修复路径"),
    ("split", "代码问答", "message-circle", "代码证据"),
    ("knowledge", "知识树", "git-compare", "概念地图"),
    ("calendar", "日历", "clock-3", "复盘历史"),
)


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"


class _DebriefSignalMark(QFrame):
    """Tiny dot-matrix mark so the shell starts with Debrief's own language."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(24, 24)
        self.setAccessibleName("debrief 点阵标识")
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 0.9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 6, 6)

        grid = (
            "1110",
            "1001",
            "1001",
            "1110",
        )
        dot = 1.55
        gap = 4.7
        start = QPointF(rect.left() + 5.0, rect.top() + 4.8)
        for y, row in enumerate(grid):
            for x, value in enumerate(row):
                if value != "1":
                    continue
                alpha = 176 if x in (0, 3) or y in (0, 3) else 118
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(236, 240, 242, alpha))
                painter.drawEllipse(QPointF(start.x() + x * gap, start.y() + y * gap), dot, dot)
        painter.setPen(QPen(QColor(255, 255, 255, 54), 0.8))
        painter.drawLine(QPointF(rect.left() + 5, rect.bottom() - 4), QPointF(rect.right() - 5, rect.top() + 4))
        painter.end()


class _NavigationSignalStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._phase = 0.0
        self.setMinimumWidth(260)
        self.setMaximumWidth(380)
        self.setFixedHeight(32)
        self.setAccessibleName("应用视图路线信号")
        self.setStyleSheet("background: transparent;")
        self._sync_accessibility()

    def set_current(self, key: str) -> None:
        self._current_key = key
        self._sync_accessibility()
        self.update()

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.0, -0.5, -1.0)
        if rect.width() <= 0:
            return

        count = len(_VIEWS)
        current_index = next((index for index, item in enumerate(_VIEWS) if item[0] == self._current_key), 0)
        current_label = _VIEWS[current_index][3]

        label_font = QFont()
        label_font.setPointSize(7)
        label_font.setBold(True)
        label_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(label_font)
        painter.setPen(QPen(QColor(119, 127, 137, 210)))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 1, 94, 10),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "DEBRIEF ROUTE",
        )
        painter.setPen(QPen(QColor(183, 191, 200, 210)))
        painter.drawText(
            QRectF(rect.right() - 110, rect.top() + 1, 110, 10),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            current_label,
        )

        line_rect = rect.adjusted(2, 14, -2, -5)
        y = line_rect.center().y()
        points = [
            QPointF(line_rect.left() + line_rect.width() * index / max(1, count - 1), y)
            for index in range(count)
        ]

        painter.setPen(QPen(QColor(255, 255, 255, 20), 0.8))
        painter.drawLine(QPointF(line_rect.left(), y), QPointF(line_rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 74), 1.0))
            painter.drawLine(points[0], points[current_index])

        pulse_x = line_rect.left() + line_rect.width() * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 58))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 0.9))
        painter.drawLine(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))

        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            breath = 0.6 + 0.4 * math.sin((self._phase + index * 0.11) * math.tau)
            radius = (3.8 if active else 2.65) + (0.35 * max(0.0, breath) if active else 0.0)
            painter.setPen(Qt.PenStyle.NoPen)
            alpha = 160 if active else (92 if completed else 52)
            painter.setBrush(QColor(238, 242, 244, alpha))
            painter.setPen(QPen(QColor(255, 255, 255, min(190, alpha + 26)), 0.8))
            painter.drawEllipse(point, radius, radius)
            if active:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(255, 255, 255, 42 + int(24 * max(0.0, breath))), 0.7))
                painter.drawEllipse(point, radius + 4.0, radius + 4.0)

    def _sync_accessibility(self) -> None:
        current = next((item for item in _VIEWS if item[0] == self._current_key), _VIEWS[0])
        route = " -> ".join(item[3] for item in _VIEWS)
        self.setAccessibleDescription(f"当前视图路线: {current[3]}; 完整路径 {route}")


class _NavIconButton(QToolButton):
    """De-materialized icon button with a cold light point for the active view."""

    def __init__(self, key: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._key = key
        self._phase = 0.0

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        checked = self.isChecked()
        hover = self.underMouse()
        focused = self.hasFocus()
        breath = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        if checked or hover or focused:
            alpha = 58 if checked else 38 if focused else 24
            corner = 6.5
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.62))
            painter.drawLine(QPointF(rect.left() + 8, rect.top() + 6), QPointF(rect.left() + 8 + corner, rect.top() + 6))
            painter.drawLine(QPointF(rect.left() + 8, rect.top() + 6), QPointF(rect.left() + 8, rect.top() + 6 + corner))
            painter.drawLine(QPointF(rect.right() - 8 - corner, rect.top() + 6), QPointF(rect.right() - 8, rect.top() + 6))
            painter.drawLine(QPointF(rect.right() - 8, rect.top() + 6), QPointF(rect.right() - 8, rect.top() + 6 + corner))
            if checked:
                painter.setPen(QPen(QColor(255, 255, 255, 30 + int(18 * breath)), 0.56))
                painter.drawLine(
                    QPointF(rect.left() + 8, rect.bottom() - 7),
                    QPointF(rect.left() + 8 + corner, rect.bottom() - 7),
                )
                painter.drawLine(
                    QPointF(rect.right() - 8 - corner, rect.bottom() - 7),
                    QPointF(rect.right() - 8, rect.bottom() - 7),
                )

        if checked or hover:
            glow = QRadialGradient(rect.center(), 20.0)
            glow.setColorAt(0.0, QColor(255, 255, 255, 22 if checked else 12))
            glow.setColorAt(0.44, QColor(174, 231, 255, 12 if checked else 6))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(rect.center(), 18.0, 18.0)

        icon_size = self.iconSize()
        icon_rect = QRectF(
            rect.center().x() - icon_size.width() / 2,
            rect.center().y() - icon_size.height() / 2 - 1,
            icon_size.width(),
            icon_size.height(),
        )
        self.icon().paint(
            painter,
            icon_rect.toRect(),
            Qt.AlignmentFlag.AlignCenter,
            mode=QIcon.Mode.Normal,
            state=QIcon.State.On if checked else QIcon.State.Off,
        )

        dot = QPointF(rect.center().x(), rect.bottom() - 4.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 164 + int(30 * breath) if checked else (64 if hover else 22)))
        painter.drawEllipse(dot, 1.7 if checked else 1.15, 1.7 if checked else 1.15)

        if checked:
            core = QLinearGradient(
                QPointF(rect.center().x(), rect.top() + 7),
                QPointF(rect.center().x(), rect.bottom() - 8),
            )
            core.setColorAt(0.0, QColor(174, 231, 255, 0))
            core.setColorAt(0.46, QColor(174, 231, 255, 42 + int(16 * breath)))
            core.setColorAt(1.0, QColor(174, 231, 255, 0))
            painter.setPen(QPen(QBrush(core), 0.52))
            painter.drawLine(
                QPointF(rect.center().x(), rect.top() + 8),
                QPointF(rect.center().x(), rect.bottom() - 9),
            )
            painter.setPen(QPen(QColor(255, 255, 255, 52 + int(20 * breath)), 0.9))
            painter.drawLine(QPointF(rect.left() + 10, rect.bottom() - 1.1), QPointF(rect.right() - 10, rect.bottom() - 1.1))
            painter.setPen(QPen(QColor(255, 255, 255, 24 + int(12 * breath)), 0.6))
            painter.drawEllipse(rect.center(), 12.5, 12.5)
        painter.end()


class AppNavigationRail(QFrame):
    """Compact first-class navigation for the main desktop shell."""

    view_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._buttons: dict[str, QToolButton] = {}
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(140)
        self._timer.timeout.connect(self._advance)
        self.setObjectName("AppNavigationRail")
        self.setAccessibleName("debrief 主导航")
        self.setAccessibleDescription("底部去材质化导航: 项目记忆、课程、代码问答、知识树和日历复盘")
        self.setMinimumHeight(50)
        self.setMaximumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#AppNavigationRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 5, 18, 5)
        layout.setSpacing(9)

        brand = QFrame()
        brand.setObjectName("AppNavBrand")
        brand.setStyleSheet(
            "QFrame#AppNavBrand { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(8)
        mark = _DebriefSignalMark()
        brand_layout.addWidget(mark, 0, Qt.AlignmentFlag.AlignVCenter)
        copy = QFrame()
        copy.setStyleSheet("background: transparent; border: none;")
        copy_layout = QHBoxLayout(copy)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(10)
        title = QLabel("debrief")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 760; "
            f"letter-spacing: 0px; font-family: {theme.FONT_UI};"
        )
        self._context_label = QLabel("知识负债复盘")
        self._context_label.setStyleSheet(
            f"color: {_NODE_DIM}; font-size: 9px; font-weight: 620; font-family: {theme.FONT_MONO};"
        )
        copy_layout.addWidget(title)
        copy_layout.addWidget(self._context_label)
        brand_layout.addWidget(copy)
        layout.addWidget(brand, 0)

        layout.addStretch(1)
        self._strip = _NavigationSignalStrip()
        layout.addWidget(self._strip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for key, label, icon_name, tooltip in _VIEWS:
            button = self._make_button(key, label, icon_name, tooltip)
            self._buttons[key] = button
            self._group.addButton(button)
            layout.addWidget(button)

        self.set_current("agent")

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_motion()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self._strip.set_animation_phase(self._phase)
        for button in self._buttons.values():
            if isinstance(button, _NavIconButton):
                button.set_animation_phase(self._phase)
        self.update()

    def _sync_motion(self) -> None:
        should_animate = self.isVisible() and not theme.reduce_motion_enabled()
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_motion()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self._strip.set_animation_phase(self._phase)
        for button in self._buttons.values():
            if isinstance(button, _NavIconButton):
                button.set_animation_phase(self._phase)
        self.update()

    def _make_button(self, key: str, label: str, icon_name: str, tooltip: str) -> QToolButton:
        button = _NavIconButton(key)
        button.setObjectName(f"AppNavButton_{key}")
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"导航: {label}")
        button.setIcon(load_icon(icon_name, 15, theme.FG_DIM))
        button.setIconSize(QSize(16, 16))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(38, 36)
        button.setStyleSheet(self._button_qss())
        button.clicked.connect(lambda _checked=False, view_key=key: self.view_selected.emit(view_key))
        return button

    def _button_qss(self) -> str:
        return (
            "QToolButton {"
            f" background: transparent; color: {theme.FG_DIM};"
            " border: none;"
            " padding: 7px; font-size: 12px; font-weight: 640;"
            "}"
            "QToolButton:hover {"
            f" background: transparent; color: {theme.FG};"
            " border: none;"
            "}"
            "QToolButton:checked {"
            f" background: transparent; color: {theme.FG};"
            " border: none;"
            "}"
            "QToolButton:focus {"
            " border: none;"
            "}"
            "QToolButton:checked:focus {"
            f" background: transparent; color: {theme.FG};"
            " border: none;"
            "}"
        )

    def set_current(self, key: str) -> None:
        if key not in self._buttons:
            return
        self._current_key = key
        for view_key, button in self._buttons.items():
            button.setChecked(view_key == key)
        for view_key, _label, icon_name, _tooltip in _VIEWS:
            btn = self._buttons[view_key]
            color = theme.FG if view_key == key else theme.FG_DIM
            btn.setIcon(load_icon(icon_name, 15, color))
            route_label = next((item[3] for item in _VIEWS if item[0] == view_key), "")
            state = "当前视图" if view_key == key else "可切换"
            btn.setAccessibleDescription(f"{state}: {route_label}")
        self._strip.set_current(key)

    def set_project_context(self, name: str | None) -> None:
        self._context_label.setText(name or "知识负债复盘")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        field_width = min(745.0, max(180.0, rect.width() - 36.0))
        field_left = rect.right() - 18.0 - field_width
        field = QRectF(field_left, rect.top() + 7, field_width, rect.height() - 12)

        horizon = QLinearGradient(QPointF(field.left(), rect.top() + 1), QPointF(field.right(), rect.top() + 1))
        horizon.setColorAt(0.0, QColor(255, 255, 255, 0))
        horizon.setColorAt(0.24, QColor(255, 255, 255, 16))
        horizon.setColorAt(0.68, QColor(255, 255, 255, 20))
        horizon.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(horizon), 0.72))
        painter.drawLine(QPointF(field.left(), rect.top() + 1), QPointF(field.right(), rect.top() + 1))

        floor = QLinearGradient(QPointF(field.left(), field.bottom()), QPointF(field.right(), field.bottom()))
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.42, QColor(255, 255, 255, 8))
        floor.setColorAt(0.72, QColor(174, 231, 255, 12))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.62))
        painter.drawLine(QPointF(field.left() + 22, field.bottom()), QPointF(field.right() - 10, field.bottom()))

        dock_width = min(258.0, max(196.0, rect.width() * 0.24))
        dock = QRectF(rect.right() - 18.0 - dock_width, rect.top() + 5.5, dock_width, rect.height() - 9.5)
        dock_top = QLinearGradient(QPointF(dock.left(), dock.top()), QPointF(dock.right(), dock.top()))
        dock_top.setColorAt(0.0, QColor(255, 255, 255, 0))
        dock_top.setColorAt(0.28, QColor(255, 255, 255, 18))
        dock_top.setColorAt(0.66, QColor(174, 231, 255, 20))
        dock_top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(dock_top), 0.54))
        painter.drawLine(QPointF(dock.left() + 10, dock.top()), QPointF(dock.right() - 10, dock.top()))
        dock_floor = QLinearGradient(QPointF(dock.left(), dock.bottom()), QPointF(dock.right(), dock.bottom()))
        dock_floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        dock_floor.setColorAt(0.44, QColor(255, 255, 255, 12))
        dock_floor.setColorAt(0.56, QColor(174, 231, 255, 28))
        dock_floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(dock_floor), 0.7))
        painter.drawLine(QPointF(dock.left() + 14, dock.bottom()), QPointF(dock.right() - 14, dock.bottom()))
        painter.setPen(QPen(QColor(255, 255, 255, 14), 0.5))
        painter.drawLine(
            QPointF(dock.left() + 5, dock.center().y() - 7),
            QPointF(dock.left() + 5, dock.center().y() + 7),
        )
        painter.drawLine(
            QPointF(dock.right() - 5, dock.center().y() - 7),
            QPointF(dock.right() - 5, dock.center().y() + 7),
        )
        for index in range(len(_VIEWS)):
            x = dock.left() + dock.width() * (index + 0.5) / len(_VIEWS)
            painter.setPen(QPen(QColor(255, 255, 255, 9), 0.46))
            painter.drawLine(QPointF(x, dock.top() + 4), QPointF(x, dock.top() + 8))
            painter.drawLine(QPointF(x, dock.bottom() - 8), QPointF(x, dock.bottom() - 4))

        center_y = rect.center().y()
        for x in range(72, max(73, int(rect.width()) - 72), 42):
            distance = abs((x / max(1.0, rect.width())) - self._phase)
            alpha = 8 + int(18 * max(0.0, 1.0 - distance * 8.0))
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 1))
            painter.drawPoint(QPointF(x, center_y))

        pulse_x = 60 + (rect.width() - 120) * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 54))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 1.0))
        painter.drawLine(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))

        halo = QRadialGradient(QPointF(field.right() - 114, rect.center().y()), max(90.0, field.width() * 0.23))
        halo.setColorAt(0.0, QColor(168, 226, 255, 16))
        halo.setColorAt(0.38, QColor(255, 255, 255, 6))
        halo.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(QPointF(field.right() - 114, rect.center().y()), field.width() * 0.18, rect.height() * 0.64)
        painter.end()

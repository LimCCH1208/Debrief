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
        painter.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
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
                alpha = 164 if x in (0, 3) or y in (0, 3) else 102
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(236, 240, 242, alpha))
                painter.drawEllipse(QPointF(start.x() + x * gap, start.y() + y * gap), dot, dot)
        painter.setPen(QPen(QColor(255, 255, 255, 36), 0.7))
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

        painter.setPen(QPen(QColor(255, 255, 255, 16), 0.7))
        painter.drawLine(QPointF(line_rect.left(), y), QPointF(line_rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 58), 0.9))
            painter.drawLine(points[0], points[current_index])

        pulse_x = line_rect.left() + line_rect.width() * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 58))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 0.76))
        painter.drawLine(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))

        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            breath = 0.6 + 0.4 * math.sin((self._phase + index * 0.11) * math.tau)
            radius = (3.5 if active else 2.35) + (0.28 * max(0.0, breath) if active else 0.0)
            painter.setPen(Qt.PenStyle.NoPen)
            alpha = 142 if active else (80 if completed else 42)
            painter.setBrush(QColor(238, 242, 244, alpha))
            painter.setPen(QPen(QColor(255, 255, 255, min(190, alpha + 26)), 0.8))
            painter.drawEllipse(point, radius, radius)
            if active:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(174, 231, 255, 28 + int(18 * max(0.0, breath))), 0.62))
                painter.drawEllipse(point, radius + 4.2, radius + 4.2)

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

    def uses_source_aperture(self) -> bool:
        return self._key == "agent"

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        checked = self.isChecked()
        hover = self.underMouse()
        focused = self.hasFocus()
        breath = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        center = QPointF(rect.center().x(), rect.center().y() - 1.0)
        if checked or hover or focused:
            radius = 20.0 if checked else 17.0
            glow = QRadialGradient(center, radius)
            glow.setColorAt(0.0, QColor(232, 240, 244, 42 if checked else 20))
            glow.setColorAt(0.38, QColor(174, 231, 255, 22 if checked else 8))
            glow.setColorAt(0.72, QColor(255, 255, 255, 4 if checked else 2))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(center, radius, radius)

            edge_alpha = 58 + int(18 * breath) if checked else (28 if focused else 20)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, edge_alpha), 0.62))
            painter.drawEllipse(center, 12.6, 12.6)

            if checked:
                orbit_alpha = 34 + int(14 * breath)
                painter.setPen(QPen(QColor(174, 231, 255, orbit_alpha), 0.74))
                painter.drawArc(QRectF(center.x() - 16, center.y() - 16, 32, 32), 38 * 16, 116 * 16)
                painter.setPen(QPen(QColor(255, 255, 255, 20), 0.58))
                painter.drawArc(QRectF(center.x() - 18, center.y() - 18, 36, 36), 214 * 16, 70 * 16)

        if self.uses_source_aperture():
            self._paint_source_aperture(painter, center, checked=checked, hover=hover or focused, breath=breath)
        else:
            icon_size = self.iconSize()
            icon_rect = QRectF(
                rect.center().x() - icon_size.width() / 2,
                center.y() - icon_size.height() / 2,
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

        dot = QPointF(center.x(), rect.bottom() - 4.5)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(174, 231, 255, 166 + int(26 * breath) if checked else (64 if hover else 18)))
        painter.drawEllipse(dot, 1.7 if checked else 1.15, 1.7 if checked else 1.15)

        if checked:
            stem = QLinearGradient(QPointF(dot.x(), dot.y() - 1.5), QPointF(dot.x(), center.y() + 11))
            stem.setColorAt(0.0, QColor(174, 231, 255, 88))
            stem.setColorAt(1.0, QColor(174, 231, 255, 0))
            painter.setPen(QPen(QBrush(stem), 0.54))
            painter.drawLine(QPointF(dot.x(), dot.y() - 1.5), QPointF(dot.x(), center.y() + 11))
        painter.end()

    def _paint_source_aperture(
        self,
        painter: QPainter,
        center: QPointF,
        *,
        checked: bool,
        hover: bool,
        breath: float,
    ) -> None:
        """Draw the same source-aperture language used by the agent cards."""
        intensity = 1.0 if checked else (0.74 if hover else 0.54)
        shell = QRectF(center.x() - 10.5, center.y() - 10.5, 21.0, 21.0)

        aperture = QLinearGradient(shell.topLeft(), shell.bottomRight())
        aperture.setColorAt(0.0, QColor(255, 255, 255, int(8 + intensity * 12)))
        aperture.setColorAt(0.48, QColor(174, 231, 255, int(4 + intensity * 10)))
        aperture.setColorAt(1.0, QColor(0, 0, 0, int(18 + intensity * 20)))
        painter.setBrush(QBrush(aperture))
        painter.setPen(QPen(QColor(246, 248, 250, int(38 + intensity * 66)), 0.72))
        painter.drawEllipse(shell)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, int(10 + intensity * 26)), 0.52))
        painter.drawEllipse(shell.adjusted(4.0, 4.0, -4.0, -4.0))
        painter.setPen(QPen(QColor(174, 231, 255, int(26 + intensity * 56)), 0.76))
        painter.drawArc(shell.adjusted(1.2, 1.2, -1.2, -1.2), 28 * 16, 92 * 16)
        painter.setPen(QPen(QColor(255, 255, 255, int(16 + intensity * 32)), 0.54))
        painter.drawArc(shell.adjusted(1.2, 1.2, -1.2, -1.2), 210 * 16, 68 * 16)

        nodes = [
            QPointF(center.x() + math.cos(angle) * 5.7, center.y() + math.sin(angle) * 4.4)
            for angle in (-1.10, -0.20, 0.72, 2.18, 3.22)
        ]
        hot = QColor(246, 248, 250, int(104 + intensity * 112))
        dim = QColor(246, 248, 250, int(40 + intensity * 66))
        ghost = QColor(246, 248, 250, int(18 + intensity * 42))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ghost, 0.48))
        for index, node in enumerate(nodes):
            painter.drawLine(center, node)
            if index < len(nodes) - 1:
                painter.drawLine(node, nodes[index + 1])
        painter.setPen(QPen(hot, 0.74))
        painter.drawLine(QPointF(center.x() - 1.9, center.y()), QPointF(center.x() + 1.9, center.y()))
        painter.drawLine(QPointF(center.x(), center.y() - 1.8), QPointF(center.x(), center.y() + 1.8))

        active_node = int((self._phase + 0.08) * len(nodes)) % len(nodes)
        for index, node in enumerate(nodes):
            painter.setPen(QPen(hot if index == active_node and checked else dim, 0.68))
            radius = 0.96 if index == active_node and checked else 0.72
            painter.drawEllipse(node, radius, radius)

        if checked:
            orbit_angle = self._phase * math.tau - 0.42
            orbit = QPointF(center.x() + math.cos(orbit_angle) * 10.2, center.y() + math.sin(orbit_angle) * 10.2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, 132 + int(34 * breath)))
            painter.drawEllipse(orbit, 0.92, 0.92)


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
        layout.setContentsMargins(18, 4, 18, 4)
        layout.setSpacing(8)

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
            aperture_hint = "; 使用 Agent aperture 记忆源图像" if view_key == "agent" else ""
            btn.setAccessibleDescription(f"{state}: {route_label}{aperture_hint}")
        self._strip.set_current(key)

    def set_project_context(self, name: str | None) -> None:
        self._context_label.setText(name or "知识负债复盘")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(0, 0, 0))

        shell = QRectF(rect.left() + 8.0, rect.top() + 3.0, rect.width() - 16.0, rect.height() - 6.0)
        field = QLinearGradient(shell.topLeft(), shell.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 4))
        field.setColorAt(0.36, QColor(255, 255, 255, 0))
        field.setColorAt(0.72, QColor(174, 231, 255, 4))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRoundedRect(shell, 8, 8)

        for index, x in enumerate(range(int(shell.left()) + 18, int(shell.right()) - 18, 52)):
            if index % 3 == 1:
                continue
            alpha = 7 + (index % 4) * 3
            y = shell.top() + 12 + ((index * 7) % max(1, int(shell.height() - 22)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawEllipse(QPointF(float(x), float(y)), 0.72, 0.72)

        top_line = QLinearGradient(QPointF(shell.left() + 10, shell.top()), QPointF(shell.right() - 10, shell.top()))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.22, QColor(255, 255, 255, 12))
        top_line.setColorAt(0.56, QColor(174, 231, 255, 18))
        top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_line), 0.62))
        painter.drawLine(QPointF(shell.left() + 10, shell.top() + 0.6), QPointF(shell.right() - 10, shell.top() + 0.6))

        bottom_line = QLinearGradient(
            QPointF(shell.left() + 10, shell.bottom()), QPointF(shell.right() - 10, shell.bottom())
        )
        bottom_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_line.setColorAt(0.32, QColor(255, 255, 255, 7))
        bottom_line.setColorAt(0.72, QColor(255, 255, 255, 11))
        bottom_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_line), 0.5))
        painter.drawLine(
            QPointF(shell.left() + 10, shell.bottom() - 0.6), QPointF(shell.right() - 10, shell.bottom() - 0.6)
        )

        route_left = min(shell.right() - 360.0, shell.left() + max(300.0, shell.width() * 0.54))
        route_field = QRectF(route_left, shell.top() + 5, shell.right() - route_left - 10, shell.height() - 10)
        if route_field.width() > 150:
            route_glow = QRadialGradient(QPointF(route_field.right() - 116, route_field.center().y()), route_field.width() * 0.44)
            route_glow.setColorAt(0.0, QColor(174, 231, 255, 12))
            route_glow.setColorAt(0.38, QColor(255, 255, 255, 4))
            route_glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(route_glow))
            painter.drawEllipse(route_field.center(), route_field.width() * 0.42, route_field.height() * 0.74)

            runway = QLinearGradient(
                QPointF(route_field.left() + 20, route_field.bottom() - 5),
                QPointF(route_field.right() - 18, route_field.bottom() - 5),
            )
            runway.setColorAt(0.0, QColor(255, 255, 255, 0))
            runway.setColorAt(0.36, QColor(255, 255, 255, 10))
            runway.setColorAt(0.7, QColor(174, 231, 255, 20))
            runway.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(runway), 0.58))
            painter.drawLine(
                QPointF(route_field.left() + 20, route_field.bottom() - 5),
                QPointF(route_field.right() - 18, route_field.bottom() - 5),
            )

        pulse_x = 60 + (rect.width() - 120) * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 22))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 0.72))
        painter.drawLine(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))
        painter.end()

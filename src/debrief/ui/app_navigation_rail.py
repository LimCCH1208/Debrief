"""Top app-shell navigation rail for the Mac client."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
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


class _NavigationSignalStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self.setMinimumWidth(238)
        self.setMaximumWidth(320)
        self.setFixedHeight(34)
        self.setAccessibleName("应用视图路线信号")
        self.setStyleSheet("background: transparent;")
        self._sync_accessibility()

    def set_current(self, key: str) -> None:
        self._current_key = key
        self._sync_accessibility()
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if rect.width() <= 0:
            return

        count = len(_VIEWS)
        current_index = next((index for index, item in enumerate(_VIEWS) if item[0] == self._current_key), 0)
        current_label = _VIEWS[current_index][3]
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
        painter.setBrush(QColor(8, 9, 11, 226))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        label_font = QFont()
        label_font.setPointSize(7)
        label_font.setBold(True)
        label_font.setFamily("Menlo")
        painter.setFont(label_font)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left() + 10, rect.top() + 2, 76, 10),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "REPAIR LOOP",
        )
        painter.setPen(QPen(QColor(theme.FG_DIM)))
        painter.drawText(
            QRectF(rect.right() - 100, rect.top() + 2, 90, 10),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            current_label,
        )

        line_rect = rect.adjusted(13, 14, -13, -6)
        y = line_rect.center().y()
        points = [
            QPointF(line_rect.left() + line_rect.width() * index / max(1, count - 1), y)
            for index in range(count)
        ]

        painter.setPen(QPen(QColor(0, 0, 0, 45), 2.6))
        painter.drawLine(QPointF(line_rect.left(), y + 1.4), QPointF(line_rect.right(), y + 1.4))
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.9))
        painter.drawLine(QPointF(line_rect.left(), y), QPointF(line_rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 52), 1.1))
            painter.drawLine(points[0], points[current_index])

        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            radius = 3.9 if active else 2.8
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 44))
            painter.drawEllipse(QPointF(point.x() + 0.8, point.y() + 1.2), radius + 1.4, radius + 1.4)
            alpha = 160 if active else (92 if completed else 52)
            painter.setBrush(QColor(238, 242, 244, alpha))
            painter.setPen(QPen(QColor(255, 255, 255, min(190, alpha + 26)), 0.8))
            painter.drawEllipse(point, radius, radius)

    def _sync_accessibility(self) -> None:
        current = next((item for item in _VIEWS if item[0] == self._current_key), _VIEWS[0])
        route = " -> ".join(item[3] for item in _VIEWS)
        self.setAccessibleDescription(f"当前视图路线: {current[3]}; 完整路径 {route}")


class AppNavigationRail(QFrame):
    """Compact first-class navigation for the main desktop shell."""

    view_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._buttons: dict[str, QToolButton] = {}
        self.setObjectName("AppNavigationRail")
        self.setAccessibleName("debrief 主导航")
        self.setAccessibleDescription("项目记忆、课程、代码问答、知识树和日历复盘的主路线导航")
        self.setMinimumHeight(56)
        self.setMaximumHeight(60)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#AppNavigationRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 7, 14, 7)
        layout.setSpacing(10)

        brand = QFrame()
        brand.setObjectName("AppNavBrand")
        brand.setStyleSheet(
            "QFrame#AppNavBrand { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(8)
        dot = QLabel("")
        dot.setFixedSize(8, 8)
        dot.setStyleSheet("background: rgba(242,242,247,120); border: 1px solid rgba(255,255,255,120); border-radius: 4px;")
        brand_layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        copy = QFrame()
        copy.setStyleSheet("background: transparent; border: none;")
        copy_layout = QHBoxLayout(copy)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(10)
        title = QLabel("debrief")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 760; font-family: {theme.FONT_UI};")
        self._context_label = QLabel("知识负债复盘")
        self._context_label.setStyleSheet("color: rgba(162,167,176,180); font-size: 10px; font-weight: 620;")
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

    def _make_button(self, key: str, label: str, icon_name: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName(f"AppNavButton_{key}")
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"导航: {label}")
        button.setIcon(load_icon(icon_name, 15, theme.FG_DIM))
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
            " border: 1px solid transparent; border-radius: 10px;"
            " padding: 7px; font-size: 12px; font-weight: 640;"
            "}"
            "QToolButton:hover {"
            f" background: rgba(255,255,255,5); color: {theme.FG};"
            " border: 1px solid rgba(255,255,255,22);"
            "}"
            "QToolButton:checked {"
            f" background: rgba(255,255,255,8); color: {theme.FG};"
            " border: 1px solid rgba(255,255,255,36);"
            "}"
            "QToolButton:focus {"
            " border: 1px solid rgba(255,255,255,42);"
            "}"
            "QToolButton:checked:focus {"
            f" background: rgba(255,255,255,8); color: {theme.FG};"
            " border: 1px solid rgba(255,255,255,56);"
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
        painter.fillRect(self.rect(), QColor(4, 5, 7))

        rect = QRectF(self.rect()).adjusted(8.5, 5.5, -8.5, -5.5)
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1))
        painter.setBrush(QColor(7, 8, 10, 228))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.drawLine(QPointF(rect.left() + 11, rect.top() + 1), QPointF(rect.right() - 11, rect.top() + 1))
        painter.setPen(QPen(QColor(255, 255, 255, 8), 0.8))
        for x in range(int(rect.left()) + 28, int(rect.right()) - 20, 34):
            painter.drawPoint(QPointF(x, rect.center().y()))

        painter.setPen(QPen(QColor(0, 0, 0, 44), 1))
        painter.drawLine(QPointF(0, self.height() - 1), QPointF(self.width(), self.height() - 1))
        painter.end()

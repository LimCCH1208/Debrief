"""Top app-shell navigation rail for the Mac client."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import theme
from .icon_loader import load_icon


_VIEWS = (
    ("agent", "我的 agent", "robot", "项目记忆"),
    ("curriculum", "课程", "book", "修复路径"),
    ("split", "代码问答", "message-circle", "代码证据"),
    ("knowledge", "知识树", "git-compare", "概念地图"),
)


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


class _NavigationSignalStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self.setMinimumWidth(190)
        self.setMaximumWidth(260)
        self.setFixedHeight(28)
        self.setAccessibleName("应用视图路径信号")
        self.setStyleSheet("background: transparent;")

    def set_current(self, key: str) -> None:
        self._current_key = key
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(3, 5, -3, -5)
        if rect.width() <= 0:
            return

        count = len(_VIEWS)
        current_index = next((index for index, item in enumerate(_VIEWS) if item[0] == self._current_key), 0)
        y = rect.center().y()
        points = [
            QPointF(rect.left() + rect.width() * index / max(1, count - 1), y)
            for index in range(count)
        ]

        painter.setPen(QPen(QColor(0, 0, 0, 42), 3.0))
        painter.drawLine(QPointF(rect.left(), y + 1.5), QPointF(rect.right(), y + 1.5))
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(_alpha(theme.DEBT_PRIMARY, 88), 1.5))
            painter.drawLine(points[0], points[current_index])

        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            tone = theme.ACCENT if active else (theme.STATUS_MASTERED if completed else theme.FG_FAINT)
            radius = 4.8 if active else 3.6
            material = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            material.setColorAt(0.0, QColor(255, 255, 255, 44 if active else 22))
            material.setColorAt(0.5, _alpha(tone, 122 if active else 72))
            material.setColorAt(1.0, QColor(0, 0, 0, 60))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 42))
            painter.drawEllipse(QPointF(point.x() + 1, point.y() + 1.4), radius + 1.7, radius + 1.7)
            painter.setBrush(QBrush(material))
            painter.setPen(QPen(_alpha(tone, 128), 0.9))
            painter.drawEllipse(point, radius, radius)


class AppNavigationRail(QFrame):
    """Compact first-class navigation for the main desktop shell."""

    view_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._buttons: dict[str, QToolButton] = {}
        self.setObjectName("AppNavigationRail")
        self.setAccessibleName("debrief 主导航")
        self.setMinimumHeight(48)
        self.setMaximumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            f"QFrame#AppNavigationRail {{ background: {theme.BG_DEEPEST}; "
            f"border-bottom: 1px solid {theme.BORDER_SOFT}; }}"
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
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
        dot.setFixedSize(9, 9)
        dot.setStyleSheet(
            f"background: {theme.ACCENT}; border: 1px solid {theme.FOCUS_RING}; border-radius: 4px;"
        )
        brand_layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        copy = QFrame()
        copy.setStyleSheet("background: transparent; border: none;")
        copy_layout = QHBoxLayout(copy)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(8)
        title = QLabel("debrief")
        title.setStyleSheet(f"color: {theme.FG}; font-size: 13px; font-weight: 750;")
        self._context_label = QLabel("知识负债复盘")
        self._context_label.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px;")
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

        layout.addStretch(1)
        self._calendar_button = self._make_button("calendar", "日历", "clock-3", "复盘历史")
        self._calendar_button.setCheckable(False)
        layout.addWidget(self._calendar_button)

        self.set_current("agent")

    def _make_button(self, key: str, label: str, icon_name: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setObjectName(f"AppNavButton_{key}")
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"导航: {label}")
        button.setIcon(load_icon(icon_name, 15, theme.FG_DIM))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(self._button_qss())
        button.clicked.connect(lambda _checked=False, view_key=key: self.view_selected.emit(view_key))
        return button

    def _button_qss(self) -> str:
        return (
            "QToolButton {"
            f" background: transparent; color: {theme.FG_DIM};"
            f" border: 1px solid transparent; border-radius: {theme.RADIUS_LG}px;"
            " padding: 6px 10px; font-size: 12px; font-weight: 600;"
            "}"
            "QToolButton:hover {"
            f" background: rgba(255,255,255,10); color: {theme.FG};"
            f" border: 1px solid {theme.BORDER_SOFT};"
            "}"
            "QToolButton:checked {"
            f" background: {theme.BG_SURFACE}; color: {theme.FG};"
            f" border: 1px solid {theme.BORDER_HOT};"
            "}"
            "QToolButton:focus {"
            f" border: 1px solid {theme.FOCUS_RING};"
            "}"
        )

    def set_current(self, key: str) -> None:
        if key not in self._buttons:
            return
        self._current_key = key
        button = self._buttons[key]
        if not button.isChecked():
            button.setChecked(True)
        for view_key, _label, icon_name, _tooltip in _VIEWS:
            btn = self._buttons[view_key]
            color = theme.FG if view_key == key else theme.FG_DIM
            btn.setIcon(load_icon(icon_name, 15, color))
        self._strip.set_current(key)

    def set_project_context(self, name: str | None) -> None:
        self._context_label.setText(name or "知识负债复盘")

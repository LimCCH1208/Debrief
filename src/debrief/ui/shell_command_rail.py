"""Top app-shell command rail for global Debrief actions."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import theme
from .visual_helpers import (
    paint_rotating_wire_geometry as _paint_rotating_wire_geometry,
    paint_twinkling_star_specks as _paint_twinkling_star_specks,
)


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


class _ShellCommandButton(QToolButton):
    """Thin source-command button for global shell actions."""

    def __init__(self, text: str, command_key: str, *, command_code: str, accessible_name: str, parent=None):
        super().__init__(parent)
        self._command_key = command_key
        self._command_code = command_code
        self._phase = 0.0
        self.setObjectName("ShellCommandButton")
        self.setText(text)
        self.setAccessibleName(accessible_name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.setAutoRaise(True)
        self.setMinimumHeight(46)
        self.setMaximumHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QToolButton#ShellCommandButton { background: transparent; border: none; "
            f"color: {theme.FG_DIM}; padding: 0 22px; font-size: 11px; font-weight: 680; "
            f"font-family: {theme.FONT_MONO}; }}"
            f"QToolButton#ShellCommandButton:hover {{ color: {theme.FG}; }}"
            f"QToolButton#ShellCommandButton:pressed {{ color: {theme.FG_FAINT}; }}"
        )

    def uses_source_port(self) -> bool:
        return True

    def uses_source_glyph(self) -> bool:
        return True

    def uses_source_command_cell(self) -> bool:
        return True

    def uses_spacious_command_node(self) -> bool:
        return True

    def uses_command_focus_plane(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_micro_geometry(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(max(164, len(self.text()) * 14 + 92), 46)

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 4.0, -0.5, -4.0)
        engaged = self.underMouse() or self.hasFocus() or self.isDown()
        pressed = self.isDown()

        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, 8 if engaged else 2))
        fill.setColorAt(0.44, QColor(174, 231, 255, 5 if engaged else 1))
        fill.setColorAt(1.0, QColor(0, 0, 0, 28 if pressed else 20))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill))
        painter.drawRect(rect.adjusted(1.0, 1.0, -1.0, -1.0))

        edge_alpha = 42 if engaged else 18
        painter.setPen(QPen(QColor(255, 255, 255, edge_alpha), 0.56))
        painter.drawLine(QPointF(rect.left() + 8, rect.top()), QPointF(rect.right() - 8, rect.top()))
        painter.setPen(QPen(QColor(174, 231, 255, 18 if engaged else 6), 0.5))
        painter.drawLine(QPointF(rect.left() + 8, rect.bottom()), QPointF(rect.right() - 8, rect.bottom()))
        painter.setPen(QPen(QColor(255, 255, 255, 18 if engaged else 6), 0.42))
        painter.drawLine(QPointF(rect.left() + 32, rect.top() + 5), QPointF(rect.left() + 32, rect.bottom() - 5))
        painter.setPen(QPen(QColor(255, 255, 255, 9 if engaged else 3), 0.46))
        painter.drawLine(QPointF(rect.left() + 46, rect.center().y()), QPointF(rect.right() - 14, rect.center().y()))

        if engaged:
            _paint_twinkling_star_specks(
                painter,
                rect.adjusted(7.0, 3.0, -7.0, -3.0),
                self._phase + 0.46,
                density=4,
                tone="#8CB7D2",
                signal_alpha=13,
            )
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 24.0, rect.center().y() - 6.0, 13.0, 12.0),
                self._phase + 0.12,
                tone="#D6E8EE",
                alpha=9,
            )

        port = QRectF(rect.left() + 9, rect.center().y() - 5.0, 10, 10)
        painter.setPen(QPen(QColor(238, 242, 244, 80 if engaged else 34), 0.52))
        painter.setBrush(QColor(238, 242, 244, 28 if engaged else 12))
        painter.drawRect(port)
        glyph = QRectF(rect.left() + 23, rect.center().y() - 7.4, 15.0, 14.8)
        self._paint_command_glyph(painter, glyph, engaged=engaged)

        font = painter.font()
        font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        font.setPointSize(7)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(246, 248, 250, 176 if engaged else 86))
        painter.drawText(
            QRectF(rect.left() + 50, rect.top() + 5, rect.width() - 60, 10),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._command_code,
        )

        label_font = painter.font()
        label_font.setFamily(theme.FONT_UI.split(",")[0].strip(' "'))
        label_font.setPointSize(8)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(theme.FG if engaged else theme.FG_DIM))
        painter.drawText(
            QRectF(rect.left() + 50, rect.top() + 21, rect.width() - 60, 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )

        if engaged:
            signal_x = rect.left() + 8.0 + (rect.width() - 16.0) * self._phase
            scan = QLinearGradient(QPointF(signal_x - 24.0, rect.bottom()), QPointF(signal_x + 24.0, rect.bottom()))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.5, QColor(214, 232, 238, 68))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.64))
            painter.drawLine(
                QPointF(signal_x - 24.0, rect.bottom() - 0.6),
                QPointF(signal_x + 24.0, rect.bottom() - 0.6),
            )
        painter.end()

    def _paint_command_glyph(self, painter: QPainter, rect: QRectF, *, engaged: bool) -> None:
        hot = QColor(246, 248, 250, 142 if engaged else 82)
        dim = QColor(174, 231, 255, 54 if engaged else 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 0.68))
        if self._command_key == "settings":
            ys = (rect.top() + 2.0, rect.center().y(), rect.bottom() - 2.0)
            knobs = (rect.left() + 3.0, rect.right() - 3.0, rect.center().x())
            for y, knob_x in zip(ys, knobs):
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(hot)
                painter.drawRect(QRectF(knob_x - 1.1, y - 1.1, 2.2, 2.2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(hot, 0.68))
            painter.setPen(QPen(dim, 0.48))
            painter.drawLine(QPointF(rect.left() + 1.5, rect.top()), QPointF(rect.left() + 1.5, rect.bottom()))
            return

        left = rect.left() + 1.0
        right = rect.right() - 1.0
        top = rect.top() + 2.0
        bottom = rect.bottom() - 2.0
        painter.drawLine(QPointF(left, top), QPointF(right, top))
        painter.drawLine(QPointF(right, top), QPointF(right - 3.2, top - 2.2))
        painter.drawLine(QPointF(right, top), QPointF(right - 3.2, top + 2.2))
        painter.drawLine(QPointF(right, bottom), QPointF(left, bottom))
        painter.drawLine(QPointF(left, bottom), QPointF(left + 3.2, bottom - 2.2))
        painter.drawLine(QPointF(left, bottom), QPointF(left + 3.2, bottom + 2.2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(dim)
        painter.drawRect(QRectF(rect.center().x() - 1.1, rect.center().y() - 1.1, 2.2, 2.2))


class _ShellCommandMark(QFrame):
    """Small source mark for the top shell."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(26, 26)
        self.setAccessibleName("debrief 顶部源标识")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_dynamic_command_mark(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        phase = 0.21 if theme.reduce_motion_enabled() else self._phase

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 0.62))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor(238, 242, 244, 78), 0.62))
        corner = 5.2
        painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
        painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
        painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
        painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
        painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
        painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
        painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
        painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))

        center = rect.center()
        painter.setPen(QPen(QColor(174, 231, 255, 36), 0.48))
        painter.drawLine(QPointF(rect.left() + 4, center.y()), QPointF(rect.right() - 4, center.y()))
        painter.drawLine(QPointF(center.x(), rect.top() + 4), QPointF(center.x(), rect.bottom() - 4))

        _paint_twinkling_star_specks(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            phase + 0.27,
            density=4,
            tone="#8CB7D2",
            signal_alpha=7,
        )
        _paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 12.0, rect.top() + 3.5, 10.5, 10.0),
            phase + 0.58,
            tone="#D6E8EE",
            alpha=4,
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(245, 248, 250, 132))
        for point in (
            QPointF(center.x(), center.y()),
            QPointF(rect.left() + 7, rect.top() + 7),
            QPointF(rect.right() - 7, rect.bottom() - 7),
        ):
            painter.drawRect(QRectF(point.x() - 1.1, point.y() - 1.1, 2.2, 2.2))
        painter.end()


class ShellCommandRail(QFrame):
    """Custom top rail replacing native menu chrome."""

    settings_requested = Signal()
    reimport_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._advance)
        self.setObjectName("ShellCommandRail")
        self.setAccessibleName("debrief 顶部命令源线")
        self.setMinimumHeight(62)
        self.setMaximumHeight(70)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            "QFrame#ShellCommandRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        root = QHBoxLayout(self)
        root.setContentsMargins(30, 8, 30, 8)
        root.setSpacing(18)

        self._mark = _ShellCommandMark()
        root.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QHBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        self._title = QLabel("DEBRIEF")
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 12px; font-weight: 760; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._title, 0, Qt.AlignmentFlag.AlignVCenter)
        self._route = QLabel("PROJECT MEMORY / AI TRACE / REVIEW ROUTE")
        self._route.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; font-weight: 680; font-family: {theme.FONT_MONO};"
        )
        copy.addWidget(self._route, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(copy, 0)
        root.addStretch(1)

        self._settings_btn = _ShellCommandButton(
            "设置",
            "settings",
            command_code="/CONFIG",
            accessible_name="打开模型链路设置",
        )
        self._settings_btn.clicked.connect(self.settings_requested.emit)
        root.addWidget(self._settings_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._reimport_btn = _ShellCommandButton(
            "重新扫描",
            "refresh",
            command_code="/RESCAN",
            accessible_name="重新扫描当前项目",
        )
        self._reimport_btn.clicked.connect(self.reimport_requested.emit)
        root.addWidget(self._reimport_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._sync_accessibility()

    def uses_source_ports(self) -> bool:
        return True

    def uses_source_command_runway(self) -> bool:
        return True

    def uses_spacious_command_nodes(self) -> bool:
        return True

    def uses_command_dock_light_path(self) -> bool:
        return True

    def uses_micro_scene_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_motion()
            return
        self._phase = (self._phase + 0.016) % 1.0
        self._mark.set_animation_phase(self._phase)
        for button in (self._settings_btn, self._reimport_btn):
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
        self._phase = float(phase or 0.0) % 1.0
        self._mark.set_animation_phase(self._phase)
        for button in (self._settings_btn, self._reimport_btn):
            button.set_animation_phase(self._phase)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(theme.BG))
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        _paint_twinkling_star_specks(
            painter,
            rect.adjusted(26.0, 6.0, -26.0, -6.0),
            phase + 0.37,
            density=18,
            tone="#8CB7D2",
            signal_alpha=13,
        )

        top = QLinearGradient(
            QPointF(rect.left() + 20, rect.top() + 0.8),
            QPointF(rect.right() - 20, rect.top() + 0.8),
        )
        top.setColorAt(0.0, QColor(255, 255, 255, 0))
        top.setColorAt(0.32, QColor(255, 255, 255, 5))
        top.setColorAt(0.68, QColor(174, 231, 255, 4))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top), 0.5))
        painter.drawLine(
            QPointF(rect.left() + 20, rect.top() + 0.8),
            QPointF(rect.right() - 20, rect.top() + 0.8),
        )

        bottom = QLinearGradient(
            QPointF(rect.left() + 20, rect.bottom() - 0.8),
            QPointF(rect.right() - 20, rect.bottom() - 0.8),
        )
        bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom.setColorAt(0.24, QColor(255, 255, 255, 9))
        bottom.setColorAt(0.74, QColor(174, 231, 255, 7))
        bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom), 0.58))
        painter.drawLine(
            QPointF(rect.left() + 20, rect.bottom() - 0.8),
            QPointF(rect.right() - 20, rect.bottom() - 0.8),
        )

        painter.setPen(Qt.PenStyle.NoPen)
        for x in range(int(rect.left()) + 30, int(rect.right()) - 24, 54):
            painter.setBrush(QColor(255, 255, 255, 4))
            painter.drawRect(QRectF(x, rect.center().y() - 0.5, 1.0, 1.0))

        if rect.width() > 900:
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 330.0, rect.center().y() - 9.0, 27.0, 18.0),
                phase + 0.31,
                tone="#D6E8EE",
                alpha=11,
            )
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 250.0, rect.center().y() - 8.0, 22.0, 16.0),
                phase + 0.62,
                tone="#F3F1EA",
                alpha=8,
            )
        self._paint_command_dock_light_path(painter, rect)

        signal_x = rect.left() + 42.0 + (rect.width() - 84.0) * phase
        scan = QLinearGradient(
            QPointF(signal_x - 54.0, rect.bottom() - 0.8),
            QPointF(signal_x + 54.0, rect.bottom() - 0.8),
        )
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.5, QColor(214, 232, 238, 18))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.5))
        painter.drawLine(
            QPointF(signal_x - 54.0, rect.bottom() - 0.8),
            QPointF(signal_x + 54.0, rect.bottom() - 0.8),
        )
        painter.end()

    def _paint_command_dock_light_path(self, painter: QPainter, rect: QRectF) -> None:
        buttons = [self._settings_btn, self._reimport_btn]
        cells = [QRectF(button.geometry()) for button in buttons if not button.isHidden()]
        if not cells:
            return
        left = min(cell.left() for cell in cells) - 18.0
        right = max(cell.right() for cell in cells) + 14.0
        y = rect.center().y() + 16.0
        if right <= left + 24.0:
            return

        runway = QLinearGradient(QPointF(left, y), QPointF(right, y))
        runway.setColorAt(0.0, QColor(255, 255, 255, 0))
        runway.setColorAt(0.28, QColor(246, 248, 250, 13))
        runway.setColorAt(0.56, QColor(214, 232, 238, 22))
        runway.setColorAt(0.82, QColor(246, 248, 250, 12))
        runway.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(runway), 0.62))
        painter.drawLine(QPointF(left, y), QPointF(right, y))

        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)
        for index, cell in enumerate(cells):
            x = cell.center().x()
            branch = QLinearGradient(QPointF(x, y - 2.0), QPointF(x, cell.top() + 6.0))
            branch.setColorAt(0.0, QColor(214, 232, 238, 28))
            branch.setColorAt(0.58, QColor(246, 248, 250, 12))
            branch.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(branch), 0.42))
            painter.drawLine(QPointF(x, y - 2.0), QPointF(x, cell.top() + 6.0))
            _paint_signal_pixel(
                painter,
                QPointF(x, y),
                1.7 + (0.3 if index == 0 else 0.0),
                QColor(248, 250, 252, 58 + int(36 * pulse)),
            )

    def _sync_accessibility(self) -> None:
        self.setAccessibleDescription(
            "全局命令源线: 打开模型链路设置, 重新扫描当前项目; "
            "视图切换使用底部 Debrief Route"
        )

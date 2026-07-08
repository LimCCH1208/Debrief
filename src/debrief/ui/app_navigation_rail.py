"""Bottom app-shell command dock for the Mac client."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import theme
from .visual_helpers import (
    paint_black_field_lumen as _paint_black_field_lumen,
    paint_rotating_wire_geometry as _paint_rotating_wire_geometry,
    paint_twinkling_star_specks as _paint_twinkling_star_specks,
)


_VIEWS = (
    ("agent", "我的 agent", "robot", "项目记忆"),
    ("curriculum", "课程", "book", "修复路径"),
    ("split", "代码复盘", "ask", "代码证据"),
    ("knowledge", "知识树", "git-compare", "概念地图"),
    ("calendar", "日历", "clock-3", "复盘历史"),
)

_VIEW_COORDS = {
    "agent": ("01", "MEM"),
    "curriculum": ("02", "PATH"),
    "split": ("03", "REV"),
    "knowledge": ("04", "MAP"),
    "calendar": ("05", "LOG"),
}


_NODE_DIM = "#777F89"


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


class _DebriefSignalMark(QFrame):
    """Tiny scan-pixel source mark so the shell starts with Debrief's own language."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(30, 30)
        self.setAccessibleName("debrief 点阵标识")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_dynamic_brand_mark(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        phase = 0.18 if theme.reduce_motion_enabled() else self._phase

        field = QLinearGradient(rect.topLeft(), rect.bottomRight())
        field.setColorAt(0.0, QColor(255, 255, 255, 8))
        field.setColorAt(0.42, QColor(174, 231, 255, 3))
        field.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(rect)
        _paint_black_field_lumen(
            painter,
            rect.adjusted(1.0, 1.0, -1.0, -1.0),
            phase + 0.12,
            tone="#D6E8EE",
            intensity=0.44,
            upper_bias=0.24,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 34), 0.66))
        painter.drawRect(rect)
        corner = 5.4
        painter.setPen(QPen(QColor(245, 248, 250, 72), 0.72))
        painter.drawLine(rect.topLeft(), QPointF(rect.left() + corner, rect.top()))
        painter.drawLine(rect.topLeft(), QPointF(rect.left(), rect.top() + corner))
        painter.drawLine(QPointF(rect.right() - corner, rect.top()), rect.topRight())
        painter.drawLine(rect.topRight(), QPointF(rect.right(), rect.top() + corner))
        painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), rect.bottomLeft())
        painter.drawLine(rect.bottomLeft(), QPointF(rect.left() + corner, rect.bottom()))
        painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), rect.bottomRight())
        painter.drawLine(rect.bottomRight(), QPointF(rect.right(), rect.bottom() - corner))

        _paint_twinkling_star_specks(
            painter,
            rect.adjusted(3.0, 3.0, -3.0, -3.0),
            phase + 0.11,
            density=5,
            tone="#8CB7D2",
            signal_alpha=8,
        )
        _paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 14.0, rect.bottom() - 14.0, 12.5, 12.0),
            phase + 0.43,
            tone="#D6E8EE",
            alpha=5,
        )

        grid = (
            "1110",
            "1001",
            "1001",
            "1110",
        )
        dot = 1.42
        gap = 4.7
        start = QPointF(rect.left() + 5.0, rect.top() + 4.8)
        for y, row in enumerate(grid):
            for x, value in enumerate(row):
                if value != "1":
                    continue
                alpha = 184 if x in (0, 3) or y in (0, 3) else 112
                _paint_signal_pixel(
                    painter,
                    QPointF(start.x() + x * gap, start.y() + y * gap),
                    dot * 1.64,
                    QColor(236, 240, 242, alpha),
                )
        center = rect.center()
        painter.setPen(QPen(QColor(255, 255, 255, 38), 0.58))
        painter.drawLine(QPointF(rect.left() + 4.4, center.y()), QPointF(rect.right() - 4.4, center.y()))
        painter.drawLine(QPointF(center.x(), rect.top() + 4.4), QPointF(center.x(), rect.bottom() - 4.4))
        painter.setPen(QPen(QColor(174, 231, 255, 42), 0.52))
        painter.drawLine(QPointF(rect.left() + 5, rect.bottom() - 4), QPointF(rect.right() - 5, rect.top() + 4))
        painter.end()


class _NavigationSignalStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._phase = 0.0
        self.setMinimumWidth(360)
        self.setMaximumWidth(560)
        self.setFixedHeight(70)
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

    def uses_source_ports(self) -> bool:
        return True

    def uses_command_vector_specks(self) -> bool:
        return True

    def uses_progress_aperture_signal(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 1.0, -0.5, -1.0)
        if rect.width() <= 0:
            return
        _paint_black_field_lumen(
            painter,
            rect.adjusted(2.0, 2.0, -2.0, -2.0),
            self._phase + 0.21,
            tone="#D6E8EE",
            intensity=0.36,
            upper_bias=0.22,
        )
        _paint_twinkling_star_specks(
            painter,
            rect.adjusted(9.0, 7.0, -9.0, -7.0),
            self._phase + 0.29,
            density=14,
            tone="#8CB7D2",
            signal_alpha=20,
        )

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
            QRectF(rect.left(), rect.top() + 4, 120, 10),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "COMMAND VECTOR",
        )
        painter.setPen(QPen(QColor(183, 191, 200, 210)))
        painter.drawText(
            QRectF(rect.right() - 156, rect.top() + 4, 156, 10),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{_VIEW_COORDS.get(self._current_key, ('00', 'SRC'))[0]} {current_label}",
        )
        self._paint_progress_aperture(painter, rect, current_index, count)

        line_rect = rect.adjusted(6, 24, -6, -10)
        y = line_rect.center().y()
        points = [
            QPointF(line_rect.left() + line_rect.width() * index / max(1, count - 1), y)
            for index in range(count)
        ]

        painter.setPen(QPen(QColor(255, 255, 255, 13), 0.66))
        painter.drawLine(QPointF(line_rect.left(), y), QPointF(line_rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 52), 0.82))
            painter.drawLine(points[0], points[current_index])

        pulse_x = line_rect.left() + line_rect.width() * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 58))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 0.70))
        painter.drawLine(QPointF(pulse_x - 34, y), QPointF(pulse_x + 34, y))

        coord_font = QFont()
        coord_font.setPointSize(6)
        coord_font.setBold(True)
        coord_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(coord_font)
        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            breath = 0.6 + 0.4 * math.sin((self._phase + index * 0.11) * math.tau)
            self._paint_route_port(painter, point, active=active, completed=completed, breath=max(0.0, breath))
            coord, _code = _VIEW_COORDS.get(key, ("00", "SRC"))
            painter.setPen(QColor(246, 248, 250, 150 if active else 54 if completed else 32))
            painter.drawText(
                QRectF(point.x() - 13, line_rect.bottom() - 8, 26, 8),
                Qt.AlignmentFlag.AlignCenter,
                coord,
            )

        if rect.width() > 220:
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.left() + 136, rect.top() + 18, 27, 24),
                self._phase + 0.11,
                tone="#F3F1EA",
                alpha=9,
            )
            _paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 128, rect.top() + 17, 30, 24),
                self._phase + 0.42,
                tone="#D6E8EE",
                alpha=11,
            )

    def _paint_progress_aperture(self, painter: QPainter, rect: QRectF, index: int, count: int) -> None:
        total = max(1, count)
        done = max(0, min(index + 1, total))
        progress = done / total
        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)
        box = QRectF(rect.right() - 90.0, rect.top() + 16.0, 66.0, 21.0)
        if box.left() < rect.left() + 128.0:
            return

        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 18 + int(14 * pulse)), 0.52))
        painter.drawRect(box)

        span_top = QRectF(box.left() + 4.0, box.top() + 4.0, max(3.0, (box.width() - 8.0) * progress), 1.2)
        span_right = QRectF(
            box.right() - 5.2,
            box.top() + 4.0,
            1.2,
            max(2.0, (box.height() - 8.0) * max(0.0, progress - 0.34) / 0.66),
        )
        span_bottom = QRectF(
            box.left() + 4.0,
            box.bottom() - 5.2,
            max(3.0, (box.width() - 8.0) * min(1.0, progress * 1.14)),
            1.2,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(214, 232, 238, 36 + int(32 * pulse)))
        painter.drawRect(span_top)
        painter.drawRect(span_right)
        painter.setBrush(QColor(246, 248, 250, 18 + int(22 * pulse)))
        painter.drawRect(span_bottom)

        packet_x = span_top.left() + max(1.0, span_top.width()) * (self._phase % 1.0)
        _paint_signal_pixel(
            painter,
            QPointF(packet_x, span_top.center().y()),
            1.7,
            QColor(246, 248, 250, 112 + int(32 * pulse)),
        )

        readout = f"{done:02d}/{total:02d}"
        read_font = QFont()
        read_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        read_font.setPointSize(6)
        read_font.setBold(True)
        painter.setFont(read_font)
        painter.setPen(QColor(246, 248, 250, 116))
        painter.drawText(box.adjusted(5.0, 6.0, -5.0, -2.0), Qt.AlignmentFlag.AlignCenter, readout)
        painter.restore()

    def _paint_route_port(
        self,
        painter: QPainter,
        point: QPointF,
        *,
        active: bool,
        completed: bool,
        breath: float,
    ) -> None:
        width = 15.4 if active else (9.2 if completed else 7.2)
        height = 8.8 if active else 5.4
        port = QRectF(point.x() - width / 2, point.y() - height / 2, width, height)
        intensity = 1.0 if active else (0.58 if completed else 0.28)

        if active:
            scan = QLinearGradient(QPointF(port.left() - 13.0, point.y()), QPointF(port.right() + 13.0, point.y()))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.50, QColor(214, 232, 238, 38 + int(20 * breath)))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.62))
            painter.drawLine(QPointF(port.left() - 13.0, point.y()), QPointF(port.right() + 13.0, point.y()))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(174, 231, 255, 16 + int(16 * breath)), 0.48))
            painter.drawRect(port.adjusted(-2.8, -2.4, 2.8, 2.4))

        fill = QLinearGradient(port.topLeft(), port.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, int(5 + intensity * 8)))
        fill.setColorAt(0.54, QColor(174, 231, 255, int(1 + intensity * 7)))
        fill.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

        corner = min(3.4, port.width() * 0.32, port.height() * 0.5)
        edge_alpha = int(36 + intensity * 98)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(238, 242, 244, edge_alpha), 0.58 if active else 0.48))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        painter.setPen(QPen(QColor(255, 255, 255, int(10 + intensity * 30)), 0.42))
        painter.drawLine(QPointF(port.left() + 2.2, port.center().y()), QPointF(port.right() - 2.2, port.center().y()))
        _paint_signal_pixel(
            painter,
            port.center(),
            2.0 if active else 1.35,
            QColor(248, 250, 252, int(80 + intensity * 86)),
        )

    def _sync_accessibility(self) -> None:
        current = next((item for item in _VIEWS if item[0] == self._current_key), _VIEWS[0])
        route = " -> ".join(item[3] for item in _VIEWS)
        self.setAccessibleDescription(f"当前视图路线: {current[3]}; 完整路径 {route}")


class _NavIconButton(QToolButton):
    """Transparent source-port button for the global command runway."""

    def __init__(self, key: str, route_label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._key = key
        self._route_label = route_label
        self._route_index, self._route_code = _VIEW_COORDS.get(key, ("00", "SRC"))
        self._phase = 0.0

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def uses_source_port(self) -> bool:
        return True

    def uses_source_glyph(self) -> bool:
        return True

    def uses_source_aperture(self) -> bool:
        return self._key == "agent"

    def uses_route_coordinate_cell(self) -> bool:
        return True

    def uses_weightless_command_node(self) -> bool:
        return True

    def uses_lit_status_point(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_micro_geometry(self) -> bool:
        return True

    def uses_system_dock_lift(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        checked = self.isChecked()
        hover = self.underMouse()
        focused = self.hasFocus()
        active_like = checked or hover or focused
        breath = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        cell = rect.adjusted(1.0, 1.0, -1.0, -1.0)
        self._paint_command_port(painter, cell, checked=checked, hover=hover, focused=focused, breath=breath)
        if active_like:
            _paint_twinkling_star_specks(
                painter,
                cell.adjusted(8.0, 5.0, -8.0, -6.0),
                self._phase + 0.37,
                density=5,
                tone="#8CB7D2",
                signal_alpha=16 if checked else 10,
            )
            _paint_rotating_wire_geometry(
                painter,
                QRectF(cell.right() - 28.0, cell.top() + 8.0, 16.0, 15.0),
                self._phase + (0.19 if checked else 0.44),
                tone="#D6E8EE",
                alpha=13 if checked else 7,
            )

        port = QRectF(cell.left() + 10.0, cell.top() + 14.0, 25.0, 20.0)
        if self.uses_source_aperture():
            self._paint_source_port(
                painter,
                port.adjusted(2.0, 1.0, -2.0, -1.0),
                checked=checked,
                hover=hover or focused,
                breath=breath,
            )
        else:
            self._paint_view_glyph(
                painter,
                port.adjusted(2.0, 1.0, -2.0, -1.0),
                checked=checked,
                hover=hover or focused,
                breath=breath,
            )

        self._paint_route_text(painter, cell, checked=checked, hover=hover or focused)

        dot = QPointF(cell.right() - 9.5, cell.bottom() - 8.4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(214, 232, 238, 150 + int(22 * breath) if checked else (58 if hover else 18)))
        painter.drawRect(QRectF(dot.x() - 1.4, dot.y() - 1.0, 2.8 if checked else 2.1, 1.8 if checked else 1.35))

        if checked:
            stem = QLinearGradient(QPointF(dot.x(), dot.y() - 1.5), QPointF(dot.x(), cell.top() + 6))
            stem.setColorAt(0.0, QColor(214, 232, 238, 62))
            stem.setColorAt(1.0, QColor(214, 232, 238, 0))
            painter.setPen(QPen(QBrush(stem), 0.54))
            painter.drawLine(QPointF(dot.x(), dot.y() - 1.5), QPointF(dot.x(), cell.top() + 8))
        painter.end()

    def _paint_command_port(
        self,
        painter: QPainter,
        port: QRectF,
        *,
        checked: bool,
        hover: bool,
        focused: bool,
        breath: float,
    ) -> None:
        intensity = 1.0 if checked else (0.68 if hover or focused else 0.28)
        if checked or hover or focused:
            wash = QLinearGradient(port.topLeft(), port.bottomRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, int(4 + intensity * 9)))
            wash.setColorAt(0.46, QColor(174, 231, 255, int(1 + intensity * 5)))
            wash.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))
        _paint_black_field_lumen(
            painter,
            port.adjusted(1.0, 1.0, -1.0, -1.0),
            self._phase + (0.17 if checked else 0.39),
            tone="#D6E8EE",
            intensity=0.46 if checked else 0.22 if hover or focused else 0.12,
            upper_bias=0.28,
        )

        corner = 5.0
        alpha = int(24 + intensity * 76)
        hot_alpha = int(36 + intensity * 106)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(238, 244, 247, alpha), 0.68))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        painter.setPen(QPen(QColor(255, 255, 255, int(8 + intensity * 22)), 0.48))
        bus_y = port.bottom() - 7.0
        painter.drawLine(QPointF(port.left() + 8.0, bus_y), QPointF(port.right() - 8.0, bus_y))
        painter.drawLine(QPointF(port.left() + 9.0, port.top() + 7.0), QPointF(port.right() - 9.0, port.top() + 7.0))
        painter.setPen(QPen(QColor(255, 255, 255, int(7 + intensity * 19)), 0.42))
        painter.drawLine(
            QPointF(port.left() + 34.0, port.top() + 8.5),
            QPointF(port.left() + 34.0, port.bottom() - 8.0),
        )

        lift_y = port.bottom() - 2.8
        lift = QLinearGradient(QPointF(port.left() + 12.0, lift_y), QPointF(port.right() - 10.0, lift_y))
        lift.setColorAt(0.0, QColor(255, 255, 255, 0))
        lift.setColorAt(0.42, QColor(246, 248, 250, int(10 + intensity * 22)))
        lift.setColorAt(0.68, QColor(174, 231, 255, int(5 + intensity * 18)))
        lift.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lift), 0.56))
        painter.drawLine(QPointF(port.left() + 12.0, lift_y), QPointF(port.right() - 10.0, lift_y))

        if checked:
            scan_x = port.left() + 5.0 + (port.width() - 10.0) * self._phase
            scan = QLinearGradient(QPointF(scan_x - 13.0, bus_y), QPointF(scan_x + 13.0, bus_y))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.52, QColor(214, 232, 238, 74 + int(22 * breath)))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.78))
            painter.drawLine(QPointF(scan_x - 13.0, bus_y), QPointF(scan_x + 13.0, bus_y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, hot_alpha))
            painter.drawRect(QRectF(scan_x - 0.8, bus_y - 1.0, 1.6, 1.8))

    def _paint_route_text(self, painter: QPainter, rect: QRectF, *, checked: bool, hover: bool) -> None:
        mono = theme.FONT_MONO.split(",")[0].strip(' "')
        index_font = QFont()
        index_font.setFamily(mono)
        index_font.setPointSize(8)
        index_font.setBold(True)
        painter.setFont(index_font)
        painter.setPen(QColor(246, 248, 250, 136 if checked else 68 if hover else 40))
        painter.drawText(
            QRectF(rect.left() + 11.0, rect.top() + 6.0, 28.0, 11.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._route_index,
        )

        code_font = QFont()
        code_font.setFamily(mono)
        code_font.setPointSize(9)
        code_font.setBold(True)
        painter.setFont(code_font)
        painter.setPen(QColor(246, 248, 250, 206 if checked else 122 if hover else 74))
        painter.drawText(
            QRectF(rect.left() + 45.0, rect.top() + 18.0, rect.width() - 54.0, 14.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._route_code,
        )

        label_font = QFont()
        label_font.setFamily(theme.FONT_UI.split(",")[0].strip(' "'))
        label_font.setPointSize(8)
        label_font.setBold(True)
        painter.setFont(label_font)
        painter.setPen(QColor(168, 170, 163, 164 if checked else 104 if hover else 64))
        painter.drawText(
            QRectF(rect.left() + 45.0, rect.top() + 39.0, rect.width() - 54.0, 14.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._route_label,
        )

    def _paint_source_port(
        self,
        painter: QPainter,
        port: QRectF,
        *,
        checked: bool,
        hover: bool,
        breath: float,
    ) -> None:
        """Draw the same source-port language used by the agent source cells."""
        intensity = 1.0 if checked else (0.74 if hover else 0.54)
        center = port.center()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, int(24 + intensity * 72)), 0.64))
        painter.drawLine(QPointF(port.left(), port.center().y()), QPointF(port.right(), port.center().y()))
        painter.drawLine(QPointF(port.center().x(), port.top()), QPointF(port.center().x(), port.bottom()))

        nodes = (
            QPointF(port.left() + 2.0, port.top() + 3.0),
            QPointF(port.right() - 2.5, port.top() + 4.2),
            QPointF(port.right() - 3.6, port.bottom() - 2.6),
            QPointF(port.left() + 3.2, port.bottom() - 3.8),
        )
        hot = QColor(246, 248, 250, int(104 + intensity * 112))
        dim = QColor(246, 248, 250, int(40 + intensity * 66))
        ghost = QColor(246, 248, 250, int(18 + intensity * 42))
        painter.setPen(QPen(ghost, 0.48))
        for index, node in enumerate(nodes):
            painter.drawLine(center, node)
            painter.drawLine(node, nodes[(index + 1) % len(nodes)])
        painter.setPen(QPen(hot, 0.74))
        painter.drawLine(QPointF(center.x() - 2.1, center.y()), QPointF(center.x() + 2.1, center.y()))
        painter.drawLine(QPointF(center.x(), center.y() - 2.0), QPointF(center.x(), center.y() + 2.0))

        active_node = int((self._phase + 0.08) * len(nodes)) % len(nodes)
        for index, node in enumerate(nodes):
            painter.setPen(QPen(hot if index == active_node and checked else dim, 0.68))
            size = 1.9 if index == active_node and checked else 1.35
            painter.drawRect(QRectF(node.x() - size / 2, node.y() - size / 2, size, size))

        if checked:
            signal_x = port.left() + 1.0 + (port.width() - 2.0) * self._phase
            signal = QPointF(signal_x, port.top() + 1.2 + (1.0 - breath) * 2.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, 132 + int(34 * breath)))
            painter.drawRect(QRectF(signal.x() - 0.8, signal.y() - 0.8, 1.6, 1.6))

    def _paint_view_glyph(
        self,
        painter: QPainter,
        rect: QRectF,
        *,
        checked: bool,
        hover: bool,
        breath: float,
    ) -> None:
        alpha = 158 if checked else 104 if hover else 58
        hot = QColor(246, 248, 250, alpha)
        dim = QColor(174, 231, 255, 42 if checked else 20)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(hot, 0.68))

        if self._key == "curriculum":
            painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left(), rect.bottom()))
            painter.drawLine(QPointF(rect.left() + 3, rect.top() + 1), QPointF(rect.right(), rect.top() + 1))
            painter.drawLine(QPointF(rect.left() + 3, rect.center().y()), QPointF(rect.right() - 1, rect.center().y()))
            painter.drawLine(QPointF(rect.left() + 3, rect.bottom() - 1), QPointF(rect.right(), rect.bottom() - 1))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(dim)
            painter.drawRect(QRectF(rect.right() - 2.0, rect.top() + 0.5, 1.4, 1.4))
            painter.drawRect(QRectF(rect.right() - 4.5, rect.center().y() - 0.7, 1.4, 1.4))
            return

        if self._key == "split":
            mid = rect.center()
            painter.drawLine(QPointF(rect.left(), rect.top() + 2), QPointF(mid.x() - 2, mid.y()))
            painter.drawLine(QPointF(rect.left(), rect.bottom() - 2), QPointF(mid.x() - 2, mid.y()))
            painter.drawLine(QPointF(rect.right(), rect.top() + 2), QPointF(mid.x() + 2, mid.y()))
            painter.drawLine(QPointF(rect.right(), rect.bottom() - 2), QPointF(mid.x() + 2, mid.y()))
            painter.setPen(QPen(dim, 0.56))
            painter.drawLine(QPointF(mid.x(), rect.top()), QPointF(mid.x(), rect.bottom()))
            return

        if self._key == "knowledge":
            center = rect.center()
            nodes = (
                QPointF(rect.left() + 1.0, rect.top() + 1.0),
                QPointF(rect.right() - 1.0, rect.top() + 2.0),
                QPointF(rect.right() - 2.0, rect.bottom() - 1.0),
                QPointF(rect.left() + 2.0, rect.bottom() - 2.0),
            )
            painter.setPen(QPen(dim, 0.5))
            for node in nodes:
                painter.drawLine(center, node)
            painter.setPen(QPen(hot, 0.64))
            painter.drawLine(QPointF(center.x(), rect.top()), QPointF(center.x(), rect.bottom()))
            painter.drawLine(QPointF(rect.left(), center.y()), QPointF(rect.right(), center.y()))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(hot)
            active = int((self._phase + 0.12) * len(nodes)) % len(nodes)
            for index, node in enumerate(nodes):
                size = 1.8 if checked and index == active else 1.2
                painter.drawRect(QRectF(node.x() - size / 2, node.y() - size / 2, size, size))
            return

        if self._key == "calendar":
            painter.drawRect(rect.adjusted(0.4, 1.0, -0.4, -0.4))
            painter.drawLine(
                QPointF(rect.left() + 1.0, rect.top() + 4.0),
                QPointF(rect.right() - 1.0, rect.top() + 4.0),
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(hot)
            for row in range(2):
                for col in range(3):
                    x = rect.left() + 2.2 + col * 3.4
                    y = rect.top() + 6.1 + row * 3.0
                    painter.drawRect(QRectF(x, y, 1.2, 1.2))
            if checked:
                painter.setBrush(QColor(214, 232, 238, 96 + int(28 * breath)))
                painter.drawRect(QRectF(rect.right() - 2.8, rect.bottom() - 2.2, 1.6, 1.6))


class AppNavigationRail(QFrame):
    """Compact first-class navigation for the main desktop shell."""

    view_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._buttons: dict[str, QToolButton] = {}
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(135)
        self._timer.timeout.connect(self._advance)
        self.setObjectName("AppNavigationRail")
        self.setAccessibleName("debrief 主导航")
        self.setAccessibleDescription(
            "底部 source-port 命令导航: 项目记忆、课程、代码复盘、知识树和日历复盘"
        )
        self.setMinimumHeight(148)
        self.setMaximumHeight(160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#AppNavigationRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(34, 24, 34, 24)
        layout.setSpacing(18)

        brand = QFrame()
        brand.setObjectName("AppNavBrand")
        brand.setStyleSheet(
            "QFrame#AppNavBrand { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(8)
        self._mark = _DebriefSignalMark()
        brand_layout.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)
        copy = QFrame()
        copy.setStyleSheet("background: transparent; border: none;")
        copy_layout = QHBoxLayout(copy)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(12)
        title = QLabel("debrief")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 13px; font-weight: 760; "
            f"letter-spacing: 0px; font-family: {theme.FONT_UI};"
        )
        self._context_label = QLabel("知识负债复盘")
        self._context_label.setStyleSheet(
            f"color: {_NODE_DIM}; font-size: 10px; font-weight: 620; font-family: {theme.FONT_MONO};"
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

    def uses_source_ports(self) -> bool:
        return True

    def uses_route_coordinate_cells(self) -> bool:
        return True

    def uses_reference_site_black_field(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def uses_active_cold_light_point(self) -> bool:
        return True

    def uses_breathable_route_dock(self) -> bool:
        return True

    def uses_system_dock_light_path(self) -> bool:
        return True

    def uses_current_route_light_bridge(self) -> bool:
        return True

    def uses_active_route_aperture(self) -> bool:
        return True

    def uses_black_field_lumen(self) -> bool:
        return True

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_motion()
            return
        self._phase = (self._phase + 0.018) % 1.0
        self._mark.set_animation_phase(self._phase)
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
        self._mark.set_animation_phase(self._phase)
        self._strip.set_animation_phase(self._phase)
        for button in self._buttons.values():
            if isinstance(button, _NavIconButton):
                button.set_animation_phase(self._phase)
        self.update()

    def _make_button(self, key: str, label: str, _glyph_name: str, tooltip: str) -> QToolButton:
        button = _NavIconButton(key, tooltip)
        button.setObjectName(f"AppNavButton_{key}")
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"导航: {label}")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(146, 92)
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
        for view_key, _label, _glyph_name, _tooltip in _VIEWS:
            btn = self._buttons[view_key]
            btn.update()
            route_label = next((item[3] for item in _VIEWS if item[0] == view_key), "")
            state = "当前视图" if view_key == key else "可切换"
            coord, code = _VIEW_COORDS.get(view_key, ("00", "SRC"))
            aperture_hint = "; 使用 Agent source-port 记忆源图像" if view_key == "agent" else ""
            btn.setAccessibleDescription(f"{state}: {route_label}; 坐标 {coord} {code}{aperture_hint}")
        self._strip.set_current(key)

    def set_project_context(self, name: str | None) -> None:
        self._context_label.setText(name or "知识负债复盘")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(theme.BG))

        shell = QRectF(rect.left() + 8.0, rect.top() + 4.0, rect.width() - 16.0, rect.height() - 8.0)
        painter.fillRect(shell, QColor(8, 9, 8, 214))
        field = QLinearGradient(QPointF(shell.left(), shell.top()), QPointF(shell.right(), shell.bottom()))
        field.setColorAt(0.0, QColor(246, 248, 250, 12))
        field.setColorAt(0.46, QColor(17, 18, 15, 18))
        field.setColorAt(1.0, QColor(140, 183, 210, 10))
        painter.fillRect(shell, QBrush(field))
        _paint_black_field_lumen(
            painter,
            shell.adjusted(4.0, 3.0, -4.0, -4.0),
            self._phase + 0.08,
            tone="#D6E8EE",
            intensity=0.58,
            upper_bias=0.24,
        )
        _paint_twinkling_star_specks(
            painter,
            shell.adjusted(26.0, 12.0, -26.0, -12.0),
            self._phase + 0.21,
            density=34,
            tone="#8CB7D2",
            signal_alpha=22,
        )

        for index, x in enumerate(range(int(shell.left()) + 18, int(shell.right()) - 18, 52)):
            if index % 3 == 1:
                continue
            alpha = 7 + (index % 4) * 3
            y = shell.top() + 12 + ((index * 7) % max(1, int(shell.height() - 22)))
            _paint_signal_pixel(painter, QPointF(float(x), float(y)), 1.18, QColor(255, 255, 255, alpha))

        wash_x = shell.left() + shell.width() * (0.12 + 0.72 * self._phase)
        cold_wash = QLinearGradient(
            QPointF(wash_x - 180, shell.center().y()),
            QPointF(wash_x + 180, shell.center().y()),
        )
        cold_wash.setColorAt(0.0, QColor(255, 255, 255, 0))
        cold_wash.setColorAt(0.46, QColor(174, 231, 255, 5))
        cold_wash.setColorAt(0.58, QColor(219, 202, 255, 3))
        cold_wash.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(cold_wash))
        painter.drawRect(shell.adjusted(0.0, 5.0, 0.0, -5.0))

        _paint_rotating_wire_geometry(
            painter,
            QRectF(shell.left() + 168.0, shell.center().y() - 19.0, 46.0, 38.0),
            self._phase + 0.18,
            tone="#D6E8EE",
            alpha=13,
        )
        _paint_rotating_wire_geometry(
            painter,
            QRectF(shell.left() + 94.0, shell.center().y() - 14.0, 30.0, 28.0),
            self._phase + 0.04,
            tone="#F3F1EA",
            alpha=8,
        )
        _paint_rotating_wire_geometry(
            painter,
            QRectF(shell.right() - 250.0, shell.center().y() - 16.0, 39.0, 32.0),
            1.0 - self._phase * 0.8,
            tone="#777F89",
            alpha=10,
        )
        _paint_rotating_wire_geometry(
            painter,
            QRectF(shell.right() - 166.0, shell.center().y() - 13.0, 28.0, 25.0),
            1.0 - self._phase * 0.74,
            tone="#8CB7D2",
            alpha=9,
        )
        self._paint_active_route_aperture(painter, shell)
        self._paint_system_dock_light_path(painter, shell)
        self._paint_current_route_light_bridge(painter, shell)

        top_line = QLinearGradient(QPointF(shell.left() + 10, shell.top()), QPointF(shell.right() - 10, shell.top()))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.22, QColor(255, 255, 255, 9))
        top_line.setColorAt(0.56, QColor(174, 231, 255, 13))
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

        corner = 9.0
        painter.setPen(QPen(QColor(255, 255, 255, 18), 0.58))
        painter.drawLine(QPointF(shell.left(), shell.top() + corner), QPointF(shell.left(), shell.bottom() - corner))
        painter.drawLine(QPointF(shell.right(), shell.top() + corner), QPointF(shell.right(), shell.bottom() - corner))
        painter.drawLine(
            QPointF(shell.left(), shell.top() + corner),
            QPointF(shell.left() + corner, shell.top() + corner),
        )
        painter.drawLine(
            QPointF(shell.right() - corner, shell.top() + corner),
            QPointF(shell.right(), shell.top() + corner),
        )

        route_left = min(shell.right() - 360.0, shell.left() + max(300.0, shell.width() * 0.54))
        route_field = QRectF(route_left, shell.top() + 5, shell.right() - route_left - 10, shell.height() - 10)
        if route_field.width() > 150:
            runway = QLinearGradient(
                QPointF(route_field.left() + 20, route_field.bottom() - 5),
                QPointF(route_field.right() - 18, route_field.bottom() - 5),
            )
            runway.setColorAt(0.0, QColor(255, 255, 255, 0))
            runway.setColorAt(0.36, QColor(255, 255, 255, 8))
            runway.setColorAt(0.7, QColor(174, 231, 255, 13))
            runway.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(runway), 0.58))
            painter.drawLine(
                QPointF(route_field.left() + 20, route_field.bottom() - 5),
                QPointF(route_field.right() - 18, route_field.bottom() - 5),
            )

        active_button = self._buttons.get(self._current_key)
        if active_button is not None:
            active_rect = QRectF(active_button.geometry())
            marker_x = active_rect.center().x()
            marker_y = shell.bottom() - 8.0
            marker = QLinearGradient(QPointF(marker_x - 34.0, marker_y), QPointF(marker_x + 34.0, marker_y))
            marker.setColorAt(0.0, QColor(255, 255, 255, 0))
            marker.setColorAt(0.5, QColor(214, 232, 238, 32))
            marker.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(marker), 0.62))
            painter.drawLine(QPointF(marker_x - 34.0, marker_y), QPointF(marker_x + 34.0, marker_y))
            _paint_signal_pixel(
                painter,
                QPointF(marker_x, marker_y),
                2.6,
                QColor(248, 250, 252, 132 + int(24 * math.sin(self._phase * math.tau) ** 2)),
            )

        pulse_x = 60 + (rect.width() - 120) * self._phase
        pulse = QLinearGradient(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))
        pulse.setColorAt(0.0, QColor(255, 255, 255, 0))
        pulse.setColorAt(0.5, QColor(255, 255, 255, 22))
        pulse.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(pulse, 0.72))
        painter.drawLine(QPointF(pulse_x - 70, rect.top() + 1), QPointF(pulse_x + 70, rect.top() + 1))
        painter.end()

    def _paint_active_route_aperture(self, painter: QPainter, shell: QRectF) -> None:
        active_button = self._buttons.get(self._current_key)
        if active_button is None or active_button.isHidden() or active_button.geometry().width() <= 0:
            return
        active_rect = QRectF(active_button.geometry())
        lens = active_rect.adjusted(-10.0, -7.0, 10.0, 9.0)
        lens = lens.intersected(shell.adjusted(4.0, 4.0, -4.0, -4.0))
        if lens.width() < 40 or lens.height() < 28:
            return

        current = next((item for item in _VIEWS if item[0] == self._current_key), _VIEWS[0])
        coord, code = _VIEW_COORDS.get(self._current_key, ("00", "SRC"))
        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        painter.save()
        field = QLinearGradient(lens.topLeft(), lens.bottomRight())
        field.setColorAt(0.0, QColor(246, 248, 250, 6))
        field.setColorAt(0.34, QColor(214, 232, 238, 5 + int(3 * pulse)))
        field.setColorAt(0.70, QColor(0, 0, 0, 18))
        field.setColorAt(1.0, QColor(246, 248, 250, 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(lens)

        edge = QLinearGradient(QPointF(lens.left(), lens.top()), QPointF(lens.right(), lens.top()))
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.28, QColor(246, 248, 250, 28 + int(16 * pulse)))
        edge.setColorAt(0.50, QColor(214, 232, 238, 34 + int(20 * pulse)))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(edge), 0.76))
        painter.drawLine(QPointF(lens.left() + 7.0, lens.top() + 1.0), QPointF(lens.right() - 7.0, lens.top() + 1.0))

        floor = QLinearGradient(QPointF(lens.left(), lens.bottom()), QPointF(lens.right(), lens.bottom()))
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.42, QColor(246, 248, 250, 20))
        floor.setColorAt(0.64, QColor(214, 232, 238, 24 + int(12 * pulse)))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.66))
        painter.drawLine(QPointF(lens.left() + 9.0, lens.bottom() - 1.0), QPointF(lens.right() - 9.0, lens.bottom() - 1.0))

        corner = 9.0
        painter.setPen(QPen(QColor(246, 248, 250, 32 + int(18 * pulse)), 0.56))
        painter.drawLine(lens.topLeft(), QPointF(lens.left() + corner, lens.top()))
        painter.drawLine(lens.topLeft(), QPointF(lens.left(), lens.top() + corner))
        painter.drawLine(QPointF(lens.right() - corner, lens.top()), lens.topRight())
        painter.drawLine(lens.topRight(), QPointF(lens.right(), lens.top() + corner))
        painter.drawLine(QPointF(lens.left(), lens.bottom() - corner), lens.bottomLeft())
        painter.drawLine(lens.bottomLeft(), QPointF(lens.left() + corner, lens.bottom()))
        painter.drawLine(QPointF(lens.right() - corner, lens.bottom()), lens.bottomRight())
        painter.drawLine(lens.bottomRight(), QPointF(lens.right(), lens.bottom() - corner))

        scan_x = lens.left() + lens.width() * self._phase
        scan = QLinearGradient(QPointF(scan_x, lens.top() + 7.0), QPointF(scan_x, lens.bottom() - 7.0))
        scan.setColorAt(0.0, QColor(214, 232, 238, 0))
        scan.setColorAt(0.50, QColor(214, 232, 238, 28 + int(18 * pulse)))
        scan.setColorAt(1.0, QColor(214, 232, 238, 0))
        painter.setPen(QPen(QBrush(scan), 0.54))
        painter.drawLine(QPointF(scan_x, lens.top() + 8.0), QPointF(scan_x, lens.bottom() - 8.0))

        painter.setPen(Qt.PenStyle.NoPen)
        _paint_signal_pixel(
            painter,
            QPointF(lens.left() + 8.0, lens.center().y()),
            2.0,
            QColor(246, 248, 250, 76 + int(42 * pulse)),
        )
        _paint_signal_pixel(
            painter,
            QPointF(lens.right() - 8.0, lens.center().y()),
            1.7,
            QColor(214, 232, 238, 64 + int(34 * pulse)),
        )

        mono = theme.FONT_MONO.split(",")[0].strip(' "')
        font = QFont()
        font.setFamily(mono)
        font.setPointSize(6)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(246, 248, 250, 74 + int(42 * pulse)))
        painter.drawText(
            QRectF(lens.left() + 10.0, lens.top() + 6.0, 70.0, 10.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{coord} {code}",
        )
        painter.setPen(QColor(246, 248, 250, 62 + int(38 * pulse)))
        painter.drawText(
            QRectF(lens.right() - 92.0, lens.bottom() - 16.0, 82.0, 10.0),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            current[3].upper(),
        )
        painter.restore()

    def _paint_system_dock_light_path(self, painter: QPainter, shell: QRectF) -> None:
        cells = [
            (key, QRectF(button.geometry()))
            for key, button in self._buttons.items()
            if not button.isHidden() and button.geometry().width() > 0
        ]
        if not cells:
            return

        left = min(cell.left() for _key, cell in cells) - 12.0
        right = max(cell.right() for _key, cell in cells) + 12.0
        base_y = min(
            shell.bottom() - 12.0,
            max(shell.top() + 62.0, sum(cell.bottom() for _key, cell in cells) / len(cells) - 9.0),
        )
        band = QRectF(left, base_y - 23.0, right - left, 34.0)

        panel = QLinearGradient(QPointF(band.left(), band.top()), QPointF(band.right(), band.bottom()))
        panel.setColorAt(0.0, QColor(255, 255, 255, 0))
        panel.setColorAt(0.18, QColor(246, 248, 250, 4))
        panel.setColorAt(0.46, QColor(174, 231, 255, 7))
        panel.setColorAt(0.72, QColor(214, 232, 238, 5))
        panel.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(panel))
        painter.drawRect(band)

        line = QLinearGradient(QPointF(left, base_y), QPointF(right, base_y))
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.22, QColor(246, 248, 250, 16))
        line.setColorAt(0.48, QColor(174, 231, 255, 24))
        line.setColorAt(0.70, QColor(246, 248, 250, 15))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.82))
        painter.drawLine(QPointF(left, base_y), QPointF(right, base_y))

        active_rect = QRectF()
        for index, (key, cell) in enumerate(cells):
            center = cell.center()
            rise = math.sin((self._phase + index * 0.13) * math.tau)
            x = center.x()
            y = base_y - 4.6 - rise * 1.6
            active = key == self._current_key
            branch = QLinearGradient(QPointF(x, y - 19.0), QPointF(x, base_y + 2.0))
            branch.setColorAt(0.0, QColor(214, 232, 238, 0))
            branch.setColorAt(0.72, QColor(246, 248, 250, 24 if active else 8))
            branch.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(branch), 0.48 if active else 0.34))
            painter.drawLine(QPointF(x, y - 19.0), QPointF(x, base_y + 2.0))

            _paint_signal_pixel(
                painter,
                QPointF(x, y),
                2.7 if active else 1.55,
                QColor(248, 250, 252, 132 if active else 34),
            )
            painter.setPen(QPen(QColor(174, 231, 255, 25 if active else 8), 0.34))
            painter.drawLine(QPointF(x - 14.0, y + 7.0), QPointF(x + 14.0, y + 7.0))
            if active:
                active_rect = cell

        if active_rect.isValid():
            x = active_rect.center().x()
            flare = QLinearGradient(QPointF(x - 74.0, base_y + 8.0), QPointF(x + 74.0, base_y + 8.0))
            flare.setColorAt(0.0, QColor(255, 255, 255, 0))
            flare.setColorAt(0.42, QColor(246, 248, 250, 34))
            flare.setColorAt(0.57, QColor(174, 231, 255, 28))
            flare.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(flare), 0.72))
            painter.drawLine(QPointF(x - 74.0, base_y + 8.0), QPointF(x + 74.0, base_y + 8.0))
            _paint_rotating_wire_geometry(
                painter,
                QRectF(x - 17.0, active_rect.top() + 8.0, 34.0, 27.0),
                self._phase + 0.61,
                tone="#F3F1EA",
                alpha=10,
            )

    def _paint_current_route_light_bridge(self, painter: QPainter, shell: QRectF) -> None:
        active_button = self._buttons.get(self._current_key)
        if active_button is None or active_button.isHidden():
            return
        strip_rect = QRectF(self._strip.geometry())
        active_rect = QRectF(active_button.geometry())
        if strip_rect.width() <= 0 or active_rect.width() <= 0:
            return

        start_x = min(strip_rect.right() + 8.0, active_rect.center().x() - 26.0)
        end_x = active_rect.center().x()
        if end_x <= start_x + 24.0:
            return

        y = min(shell.bottom() - 18.0, max(shell.top() + 78.0, active_rect.bottom() - 14.0))
        bridge = QLinearGradient(QPointF(start_x, y), QPointF(end_x + 42.0, y))
        bridge.setColorAt(0.0, QColor(255, 255, 255, 0))
        bridge.setColorAt(0.30, QColor(246, 248, 250, 13))
        bridge.setColorAt(0.58, QColor(214, 232, 238, 34))
        bridge.setColorAt(0.82, QColor(246, 248, 250, 18))
        bridge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bridge), 0.72))
        painter.drawLine(QPointF(start_x, y), QPointF(end_x + 42.0, y))

        lift = QLinearGradient(QPointF(end_x, y), QPointF(end_x, active_rect.top() + 10.0))
        lift.setColorAt(0.0, QColor(214, 232, 238, 48))
        lift.setColorAt(0.46, QColor(246, 248, 250, 16))
        lift.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lift), 0.54))
        painter.drawLine(QPointF(end_x, y), QPointF(end_x, active_rect.top() + 10.0))

        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)
        _paint_signal_pixel(
            painter,
            QPointF(end_x, y),
            2.4,
            QColor(248, 250, 252, 104 + int(44 * pulse)),
        )

"""Bottom app-shell command dock for the Mac client."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from . import theme
from .icon_loader import load_pixmap
from .visual_helpers import (
    paint_black_field_lumen as _paint_black_field_lumen,
    paint_rotating_wire_geometry as _paint_rotating_wire_geometry,
    paint_twinkling_star_specks as _paint_twinkling_star_specks,
)


_VIEWS = (
    ("agent", "项目记忆", "folder-code", "项目记忆"),
    ("curriculum", "课程闯关", "route", "课程闯关"),
    ("split", "代码证据", "code-xml", "代码证据"),
    ("knowledge", "概念账本", "network", "概念账本"),
    ("calendar", "复盘轨迹", "calendar-days", "复盘轨迹"),
)

_VIEW_COORDS = {
    "agent": ("01", "MEM"),
    "curriculum": ("02", "PATH"),
    "split": ("03", "REV"),
    "knowledge": ("04", "LGR"),
    "calendar": ("05", "LOG"),
}


_NODE_DIM = "#777F89"
_DISABLED_GLYPH_OPACITY = 0.30
_DISABLED_LABEL_ALPHA = 94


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
        self.setFixedSize(26, 26)
        self.setAccessibleName("debrief 点阵标识")
        self.setStyleSheet("background: transparent; border: none;")

    def uses_source_ports(self) -> bool:
        return False

    def uses_unframed_pixel_mark(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_dynamic_brand_mark(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_system_dock(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        grid = (
            "1110",
            "1001",
            "1001",
            "1001",
            "1110",
        )
        dot = 2.0
        gap = 4.5
        width = 3 * gap + dot
        height = 4 * gap + dot
        start = QPointF(rect.center().x() - width / 2 + dot / 2, rect.center().y() - height / 2 + dot / 2)
        for y, row in enumerate(grid):
            for x, value in enumerate(row):
                if value != "1":
                    continue
                alpha = 108 if x in (0, 3) or y in (0, 4) else 62
                _paint_signal_pixel(
                    painter,
                    QPointF(start.x() + x * gap, start.y() + y * gap),
                    dot,
                    QColor(236, 240, 242, alpha),
                )
        painter.end()


class _NavigationSignalStrip(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._phase = 0.0
        self.setMinimumWidth(308)
        self.setMaximumWidth(438)
        self.setFixedHeight(52)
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
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_system_dock(self) -> bool:
        return True

    def uses_spacious_system_dock(self) -> bool:
        return True

    def uses_balanced_system_dock(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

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
        label_font.setPointSize(6)
        label_font.setBold(True)
        label_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(label_font)
        painter.setPen(QPen(QColor(142, 150, 160, 66)))
        painter.drawText(
            QRectF(rect.left(), rect.top() + 4, 124, 9),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "COMMAND VECTOR",
        )
        painter.setPen(QPen(QColor(205, 212, 220, 84)))
        painter.drawText(
            QRectF(rect.right() - 142, rect.top() + 4, 142, 9),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{_VIEW_COORDS.get(self._current_key, ('00', 'SRC'))[0]} {current_label}",
        )
        self._paint_progress_aperture(painter, rect, current_index, count)

        line_rect = rect.adjusted(10, 22, -10, -8)
        y = line_rect.center().y()
        points = [
            QPointF(line_rect.left() + line_rect.width() * index / max(1, count - 1), y)
            for index in range(count)
        ]

        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.28))
        painter.drawLine(QPointF(line_rect.left(), y), QPointF(line_rect.right(), y))

        if current_index > 0:
            painter.setPen(QPen(QColor(255, 255, 255, 7), 0.30))
            painter.drawLine(points[0], points[current_index])

        coord_font = QFont()
        coord_font.setPointSize(5)
        coord_font.setBold(True)
        coord_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        painter.setFont(coord_font)
        for index, point in enumerate(points):
            key = _VIEWS[index][0]
            active = key == self._current_key
            completed = index < current_index
            self._paint_route_port(painter, point, active=active, completed=completed, breath=0.6)
            coord, _code = _VIEW_COORDS.get(key, ("00", "SRC"))
            painter.setPen(QColor(246, 248, 250, 86 if active else 30 if completed else 20))
            painter.drawText(
                QRectF(point.x() - 14, line_rect.bottom() - 8, 28, 8),
                Qt.AlignmentFlag.AlignCenter,
                coord,
            )

    def _paint_progress_aperture(self, painter: QPainter, rect: QRectF, index: int, count: int) -> None:
        total = max(1, count)
        done = max(0, min(index + 1, total))
        progress = done / total
        pulse = 0.5
        box = QRectF(rect.right() - 99.0, rect.top() + 19.0, 74.0, 23.0)
        if box.left() < rect.left() + 142.0:
            return

        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(246, 248, 250, 4 + int(3 * pulse)), 0.26))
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
        painter.setBrush(QColor(214, 232, 238, 13 + int(7 * pulse)))
        painter.drawRect(span_top)
        painter.drawRect(span_right)
        painter.setBrush(QColor(246, 248, 250, 7 + int(5 * pulse)))
        painter.drawRect(span_bottom)

        packet_x = span_top.right()
        _paint_signal_pixel(
            painter,
            QPointF(packet_x, span_top.center().y()),
            1.2,
            QColor(246, 248, 250, 32 + int(8 * pulse)),
        )

        readout = f"{done:02d}/{total:02d}"
        read_font = QFont()
        read_font.setFamily(theme.FONT_MONO.split(",")[0].strip(' "'))
        read_font.setPointSize(6)
        read_font.setBold(True)
        painter.setFont(read_font)
        painter.setPen(QColor(246, 248, 250, 68))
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
        width = 9.8 if active else (6.4 if completed else 4.8)
        height = 5.2 if active else 3.4
        port = QRectF(point.x() - width / 2, point.y() - height / 2, width, height)
        intensity = 1.0 if active else (0.58 if completed else 0.28)

        if active:
            scan = QLinearGradient(QPointF(port.left() - 13.0, point.y()), QPointF(port.right() + 13.0, point.y()))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.50, QColor(214, 232, 238, 8 + int(4 * breath)))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.22))
            painter.drawLine(QPointF(port.left() - 13.0, point.y()), QPointF(port.right() + 13.0, point.y()))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(174, 231, 255, 2 + int(2 * breath)), 0.20))
            painter.drawRect(port.adjusted(-2.8, -2.4, 2.8, 2.4))

        fill = QLinearGradient(port.topLeft(), port.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, int(1 + intensity * 3)))
        fill.setColorAt(0.54, QColor(174, 231, 255, int(1 + intensity * 2)))
        fill.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill))
        painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))

        corner = min(3.4, port.width() * 0.32, port.height() * 0.5)
        edge_alpha = int(12 + intensity * 38)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(238, 242, 244, edge_alpha), 0.34 if active else 0.30))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        painter.setPen(QPen(QColor(255, 255, 255, int(3 + intensity * 6)), 0.18))
        painter.drawLine(QPointF(port.left() + 2.2, port.center().y()), QPointF(port.right() - 2.2, port.center().y()))
        _paint_signal_pixel(
            painter,
            port.center(),
            1.05 if active else 0.82,
            QColor(248, 250, 252, int(24 + intensity * 26)),
        )

    def _sync_accessibility(self) -> None:
        current = next((item for item in _VIEWS if item[0] == self._current_key), _VIEWS[0])
        route = " -> ".join(item[3] for item in _VIEWS)
        self.setAccessibleDescription(f"当前视图路线: {current[3]}; 完整路径 {route}")


class _NavIconButton(QToolButton):
    """Transparent source-port button for the global command runway."""

    def __init__(self, key: str, glyph_name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._key = key
        self._glyph_name = glyph_name
        # Paint events must stay memory-only. Reading an SVG here once avoids
        # blocking the macOS main thread when a page switch changes icon tone.
        self._glyph_active = load_pixmap(glyph_name, 22, theme.FG)
        self._glyph_dim = load_pixmap(glyph_name, 22, theme.FG_DIM)
        self._route_index, self._route_code = _VIEW_COORDS.get(key, ("00", "SRC"))
        self._phase = 0.0

    def set_animation_phase(self, phase: float) -> None:
        self._phase = phase % 1.0
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(176, 92)

    def uses_source_port(self) -> bool:
        return False

    def uses_source_glyph(self) -> bool:
        return True

    def uses_route_coordinate_cell(self) -> bool:
        return False

    def uses_transparent_icon_navigation(self) -> bool:
        return True

    def uses_weightless_command_node(self) -> bool:
        return True

    def uses_lit_status_point(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_micro_geometry(self) -> bool:
        return False

    def uses_system_dock_lift(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_system_dock(self) -> bool:
        return True

    def uses_spacious_system_dock(self) -> bool:
        return True

    def uses_balanced_system_dock(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def uses_always_visible_route_label(self) -> bool:
        return True

    def uses_lucide_glyph(self) -> bool:
        return True

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        enabled = self.isEnabled()
        checked = self.isChecked()
        hover = enabled and self.underMouse()
        focused = enabled and self.hasFocus()
        cell = rect.adjusted(1.0, 1.0, -1.0, -1.0)
        port = QRectF(cell.center().x() - 12.0, cell.top() + 18.0, 24.0, 24.0)
        glyph = self._glyph_active if checked and enabled else self._glyph_dim
        painter.save()
        painter.setOpacity(
            _DISABLED_GLYPH_OPACITY
            if not enabled
            else 0.96 if checked else 0.68 if hover or focused else 0.46
        )
        painter.drawPixmap(port.toRect(), glyph)
        painter.restore()

        self._paint_route_text(
            painter,
            cell,
            checked=checked and enabled,
            hover=hover or focused,
            enabled=enabled,
        )

        dot = QPointF(cell.center().x(), cell.bottom() - 7.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(174, 231, 255, 178 if checked else 34 if hover else 0))
        painter.drawRect(QRectF(dot.x() - 1.2, dot.y() - 1.2, 2.4, 2.4))

        if checked:
            line = QLinearGradient(QPointF(dot.x() - 24.0, dot.y()), QPointF(dot.x() + 24.0, dot.y()))
            line.setColorAt(0.0, QColor(174, 231, 255, 0))
            line.setColorAt(0.5, QColor(174, 231, 255, 42))
            line.setColorAt(1.0, QColor(174, 231, 255, 0))
            painter.setPen(QPen(QBrush(line), 0.5))
            painter.drawLine(QPointF(dot.x() - 24.0, dot.y()), QPointF(dot.x() + 24.0, dot.y()))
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
        intensity = 0.34 if checked else (0.18 if hover or focused else 0.055)
        if checked or hover or focused:
            wash = QLinearGradient(port.topLeft(), port.bottomRight())
            wash.setColorAt(0.0, QColor(255, 255, 255, int(1 + intensity * 2)))
            wash.setColorAt(0.46, QColor(174, 231, 255, int(1 + intensity)))
            wash.setColorAt(1.0, QColor(0, 0, 0, 2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(wash))
            painter.drawRect(port.adjusted(1.0, 1.0, -1.0, -1.0))
        corner = 4.4
        alpha = int(7 + intensity * 24)
        hot_alpha = int(12 + intensity * 30)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(238, 244, 247, alpha), 0.34))
        painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
        painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
        painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
        painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
        painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
        painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
        painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
        painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

        painter.setPen(QPen(QColor(255, 255, 255, int(1 + intensity * 4)), 0.18))
        bus_y = port.bottom() - 6.0
        painter.drawLine(QPointF(port.left() + 8.0, bus_y), QPointF(port.right() - 8.0, bus_y))
        painter.drawLine(QPointF(port.left() + 9.0, port.top() + 7.0), QPointF(port.right() - 9.0, port.top() + 7.0))
        painter.setPen(QPen(QColor(255, 255, 255, int(1 + intensity * 4)), 0.18))
        painter.drawLine(
            QPointF(port.left() + 34.0, port.top() + 8.5),
            QPointF(port.left() + 34.0, port.bottom() - 8.0),
        )

        lift_y = port.bottom() - 2.4
        lift = QLinearGradient(QPointF(port.left() + 12.0, lift_y), QPointF(port.right() - 10.0, lift_y))
        lift.setColorAt(0.0, QColor(255, 255, 255, 0))
        lift.setColorAt(0.42, QColor(246, 248, 250, int(1 + intensity * 3)))
        lift.setColorAt(0.68, QColor(174, 231, 255, int(1 + intensity * 2)))
        lift.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lift), 0.30))
        painter.drawLine(QPointF(port.left() + 12.0, lift_y), QPointF(port.right() - 10.0, lift_y))

        if checked:
            scan_x = port.left() + 5.0 + (port.width() - 10.0) * self._phase
            scan = QLinearGradient(QPointF(scan_x - 13.0, bus_y), QPointF(scan_x + 13.0, bus_y))
            scan.setColorAt(0.0, QColor(255, 255, 255, 0))
            scan.setColorAt(0.52, QColor(214, 232, 238, 6 + int(3 * breath)))
            scan.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(scan), 0.30))
            painter.drawLine(QPointF(scan_x - 13.0, bus_y), QPointF(scan_x + 13.0, bus_y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(248, 250, 252, hot_alpha))
            painter.drawRect(QRectF(scan_x - 0.8, bus_y - 1.0, 1.6, 1.8))

    def _paint_route_text(
        self,
        painter: QPainter,
        rect: QRectF,
        *,
        checked: bool,
        hover: bool,
        enabled: bool,
    ) -> None:
        label_font = QFont()
        label_font.setFamily(theme.FONT_UI.split(",")[0].strip(' "'))
        label_font.setPointSize(14)
        label_font.setWeight(QFont.Weight.DemiBold if checked else QFont.Weight.Medium)
        painter.setFont(label_font)
        alpha = (
            _DISABLED_LABEL_ALPHA
            if not enabled
            else 232 if checked else 190 if hover else 168
        )
        painter.setPen(QColor(242, 244, 246, alpha))
        painter.drawText(
            QRectF(rect.left() + 10.0, rect.bottom() - 34.0, rect.width() - 20.0, 22.0),
            Qt.AlignmentFlag.AlignCenter,
            self.text(),
        )

class AppNavigationRail(QFrame):
    """Readable first-class navigation for the main desktop shell."""

    view_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._current_key = "agent"
        self._buttons: dict[str, QToolButton] = {}
        self._syncing_current = False
        self._pressed_checked_key: str | None = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(320)
        self._timer.timeout.connect(self._advance)
        self.setObjectName("AppNavigationRail")
        self.setAccessibleName("debrief 主导航")
        self.setAccessibleDescription(
            "底部透明图标导航: 项目记忆、课程闯关、代码证据、概念账本和复盘轨迹"
        )
        self.setMinimumHeight(136)
        self.setMaximumHeight(152)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "QFrame#AppNavigationRail { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 16, 28, 16)
        layout.setSpacing(10)

        brand = QFrame()
        brand.setObjectName("AppNavBrand")
        brand.setStyleSheet(
            "QFrame#AppNavBrand { background: transparent; border: none; }"
            "QLabel { background: transparent; }"
        )
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(11)
        self._mark = _DebriefSignalMark()
        brand_layout.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)
        copy = QFrame()
        copy.setStyleSheet("background: transparent; border: none;")
        copy_layout = QHBoxLayout(copy)
        copy_layout.setContentsMargins(0, 0, 0, 0)
        copy_layout.setSpacing(10)
        title = QLabel("debrief")
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 15px; font-weight: 760; "
            f"letter-spacing: 0px; font-family: {theme.FONT_UI};"
        )
        self._context_label = QLabel("项目复盘")
        self._context_label.setStyleSheet(
            f"color: {_NODE_DIM}; font-size: 11px; font-weight: 620; font-family: {theme.FONT_MONO};"
        )
        copy_layout.addWidget(title)
        copy_layout.addWidget(self._context_label)
        brand_layout.addWidget(copy)
        layout.addWidget(brand, 0)

        layout.addSpacing(10)
        self._strip = _NavigationSignalStrip()
        self._strip.hide()
        layout.addWidget(self._strip, 0, Qt.AlignmentFlag.AlignVCenter)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        layout.addSpacing(4)
        for key, label, icon_name, tooltip in _VIEWS:
            button = self._make_button(key, label, icon_name, tooltip)
            self._buttons[key] = button
            self._group.addButton(button)
            layout.addWidget(button, 1)

        self.set_current("agent")
        self.set_project_context(None)

    def uses_source_ports(self) -> bool:
        return False

    def uses_route_coordinate_cells(self) -> bool:
        return False

    def uses_transparent_icon_dock(self) -> bool:
        return True

    def uses_reference_site_black_field(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_active_cold_light_point(self) -> bool:
        return True

    def uses_breathable_route_dock(self) -> bool:
        return True

    def uses_system_dock_light_path(self) -> bool:
        return False

    def uses_current_route_light_bridge(self) -> bool:
        return False

    def uses_active_route_aperture(self) -> bool:
        return False

    def uses_black_field_lumen(self) -> bool:
        return False

    def uses_quiet_system_dock(self) -> bool:
        return True

    def uses_spacious_system_dock(self) -> bool:
        return True

    def uses_balanced_system_dock(self) -> bool:
        return True

    def uses_cursor_scale_micro_symbols(self) -> bool:
        return True

    def _advance(self) -> None:
        self._sync_motion()

    def _sync_motion(self) -> None:
        if self._timer.isActive():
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

    def _make_button(self, key: str, label: str, glyph_name: str, tooltip: str) -> QToolButton:
        button = _NavIconButton(key, glyph_name)
        button.setObjectName(f"AppNavButton_{key}")
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"导航: {label}")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumSize(118, 92)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setStyleSheet(self._button_qss())
        button.toggled.connect(
            lambda checked, view_key=key: self._on_button_toggled(view_key, checked)
        )
        button.pressed.connect(
            lambda view_key=key, target=button:
            self._on_button_pressed(view_key, target.isChecked())
        )
        button.clicked.connect(
            lambda checked=False, view_key=key: self._on_button_clicked(view_key, checked)
        )
        return button

    def _on_button_toggled(self, key: str, checked: bool) -> None:
        if checked and not self._syncing_current:
            self.view_selected.emit(key)

    def _on_button_pressed(self, key: str, checked: bool) -> None:
        self._pressed_checked_key = key if checked else None

    def _on_button_clicked(self, key: str, checked: bool) -> None:
        repeated = checked and self._pressed_checked_key == key
        self._pressed_checked_key = None
        if repeated and not self._syncing_current:
            self.view_selected.emit(key)

    def _button_qss(self) -> str:
        return (
            "QToolButton {"
            f" background: transparent; color: {theme.FG_DIM};"
            " border: none;"
            " padding: 7px; font-size: 14px; font-weight: 640;"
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
        self._syncing_current = True
        try:
            for view_key, button in self._buttons.items():
                button.setChecked(view_key == key)
        finally:
            self._syncing_current = False
        for view_key, _label, _glyph_name, _tooltip in _VIEWS:
            btn = self._buttons[view_key]
            btn.update()
            route_label = next((item[3] for item in _VIEWS if item[0] == view_key), "")
            if not btn.isEnabled():
                btn.setAccessibleDescription(
                    f"暂不可用: {route_label}; 先在项目记忆中选择 Agent 项目"
                )
            else:
                state = "当前视图" if view_key == key else "可切换"
                btn.setAccessibleDescription(f"{state}: {route_label}; 透明图标导航")
        self._strip.set_current(key)

    def set_project_context(self, name: str | None) -> None:
        project_name = str(name or "").strip()
        has_project = bool(project_name)
        display_name = "当前项目" if project_name.casefold() == "debrief" else project_name
        self._context_label.setText(display_name or "项目复盘")
        self._context_label.setToolTip(project_name if has_project else "")
        context = f"当前项目: {project_name}; " if has_project else ""
        self.setAccessibleDescription(
            context + "底部透明图标导航: 项目记忆、课程闯关、代码证据、概念账本和复盘轨迹"
        )
        for key, button in self._buttons.items():
            button.setEnabled(key == "agent" or has_project)
            button.setCursor(
                Qt.CursorShape.PointingHandCursor
                if button.isEnabled()
                else Qt.CursorShape.ArrowCursor
            )
        self.set_current(self._current_key if has_project else "agent")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.fillRect(self.rect(), QColor(theme.BG))

        shell = QRectF(rect.left() + 14.0, rect.top() + 8.0, rect.width() - 28.0, rect.height() - 16.0)
        painter.fillRect(shell, QColor(7, 8, 7, 58))
        field = QLinearGradient(QPointF(shell.left(), shell.top()), QPointF(shell.right(), shell.bottom()))
        field.setColorAt(0.0, QColor(246, 248, 250, 1))
        field.setColorAt(0.46, QColor(17, 18, 15, 3))
        field.setColorAt(1.0, QColor(140, 183, 210, 1))
        painter.fillRect(shell, QBrush(field))
        top_line = QLinearGradient(QPointF(shell.left() + 10, shell.top()), QPointF(shell.right() - 10, shell.top()))
        top_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_line.setColorAt(0.22, QColor(255, 255, 255, 2))
        top_line.setColorAt(0.56, QColor(174, 231, 255, 2))
        top_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(top_line), 0.30))
        painter.drawLine(QPointF(shell.left() + 10, shell.top() + 0.6), QPointF(shell.right() - 10, shell.top() + 0.6))

        bottom_line = QLinearGradient(
            QPointF(shell.left() + 10, shell.bottom()), QPointF(shell.right() - 10, shell.bottom())
        )
        bottom_line.setColorAt(0.0, QColor(255, 255, 255, 0))
        bottom_line.setColorAt(0.32, QColor(255, 255, 255, 2))
        bottom_line.setColorAt(0.72, QColor(255, 255, 255, 2))
        bottom_line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bottom_line), 0.28))
        painter.drawLine(
            QPointF(shell.left() + 10, shell.bottom() - 0.6), QPointF(shell.right() - 10, shell.bottom() - 0.6)
        )

        corner = 9.0
        painter.setPen(QPen(QColor(255, 255, 255, 2), 0.22))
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
            runway.setColorAt(0.36, QColor(255, 255, 255, 1))
            runway.setColorAt(0.7, QColor(174, 231, 255, 2))
            runway.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(runway), 0.34))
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
            marker.setColorAt(0.5, QColor(214, 232, 238, 6))
            marker.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(marker), 0.34))
            painter.drawLine(QPointF(marker_x - 34.0, marker_y), QPointF(marker_x + 34.0, marker_y))
            _paint_signal_pixel(
                painter,
                QPointF(marker_x, marker_y),
                1.2,
                QColor(248, 250, 252, 48),
            )
        painter.end()

    def _paint_active_route_aperture(self, painter: QPainter, shell: QRectF) -> None:
        active_button = self._buttons.get(self._current_key)
        if active_button is None or active_button.isHidden() or active_button.geometry().width() <= 0:
            return
        active_rect = QRectF(active_button.geometry())
        lens = active_rect.adjusted(-5.0, -3.0, 5.0, 4.0)
        lens = lens.intersected(shell.adjusted(4.0, 4.0, -4.0, -4.0))
        if lens.width() < 40 or lens.height() < 28:
            return

        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)

        painter.save()
        field = QLinearGradient(lens.topLeft(), lens.bottomRight())
        field.setColorAt(0.0, QColor(246, 248, 250, 0))
        field.setColorAt(0.34, QColor(214, 232, 238, 1))
        field.setColorAt(0.70, QColor(0, 0, 0, 4))
        field.setColorAt(1.0, QColor(246, 248, 250, 1))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(field))
        painter.drawRect(lens)

        edge = QLinearGradient(QPointF(lens.left(), lens.top()), QPointF(lens.right(), lens.top()))
        edge.setColorAt(0.0, QColor(255, 255, 255, 0))
        edge.setColorAt(0.28, QColor(246, 248, 250, 3 + int(2 * pulse)))
        edge.setColorAt(0.50, QColor(214, 232, 238, 4 + int(2 * pulse)))
        edge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(edge), 0.30))
        painter.drawLine(QPointF(lens.left() + 7.0, lens.top() + 1.0), QPointF(lens.right() - 7.0, lens.top() + 1.0))

        floor = QLinearGradient(QPointF(lens.left(), lens.bottom()), QPointF(lens.right(), lens.bottom()))
        floor.setColorAt(0.0, QColor(255, 255, 255, 0))
        floor.setColorAt(0.42, QColor(246, 248, 250, 2))
        floor.setColorAt(0.64, QColor(214, 232, 238, 3 + int(2 * pulse)))
        floor.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(floor), 0.28))
        painter.drawLine(QPointF(lens.left() + 9.0, lens.bottom() - 1.0), QPointF(lens.right() - 9.0, lens.bottom() - 1.0))

        corner = 9.0
        painter.setPen(QPen(QColor(246, 248, 250, 4 + int(2 * pulse)), 0.22))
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
        scan.setColorAt(0.50, QColor(214, 232, 238, 5 + int(3 * pulse)))
        scan.setColorAt(1.0, QColor(214, 232, 238, 0))
        painter.setPen(QPen(QBrush(scan), 0.32))
        painter.drawLine(QPointF(scan_x, lens.top() + 8.0), QPointF(scan_x, lens.bottom() - 8.0))

        painter.setPen(Qt.PenStyle.NoPen)
        _paint_signal_pixel(
            painter,
            QPointF(lens.left() + 8.0, lens.center().y()),
            1.0,
            QColor(246, 248, 250, 24 + int(10 * pulse)),
        )
        _paint_signal_pixel(
            painter,
            QPointF(lens.right() - 8.0, lens.center().y()),
            0.9,
            QColor(214, 232, 238, 20 + int(8 * pulse)),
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
        panel.setColorAt(0.18, QColor(246, 248, 250, 1))
        panel.setColorAt(0.46, QColor(174, 231, 255, 1))
        panel.setColorAt(0.72, QColor(214, 232, 238, 1))
        panel.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(panel))
        painter.drawRect(band)

        line = QLinearGradient(QPointF(left, base_y), QPointF(right, base_y))
        line.setColorAt(0.0, QColor(255, 255, 255, 0))
        line.setColorAt(0.22, QColor(246, 248, 250, 3))
        line.setColorAt(0.48, QColor(174, 231, 255, 4))
        line.setColorAt(0.70, QColor(246, 248, 250, 3))
        line.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(line), 0.42))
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
            branch.setColorAt(0.72, QColor(246, 248, 250, 5 if active else 1))
            branch.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(branch), 0.30 if active else 0.24))
            painter.drawLine(QPointF(x, y - 19.0), QPointF(x, base_y + 2.0))

            _paint_signal_pixel(
                painter,
                QPointF(x, y),
                1.2 if active else 0.8,
                QColor(248, 250, 252, 44 if active else 9),
            )
            painter.setPen(QPen(QColor(174, 231, 255, 5 if active else 1), 0.18))
            painter.drawLine(QPointF(x - 14.0, y + 7.0), QPointF(x + 14.0, y + 7.0))
            if active:
                active_rect = cell

        if active_rect.isValid():
            x = active_rect.center().x()
            flare = QLinearGradient(QPointF(x - 74.0, base_y + 8.0), QPointF(x + 74.0, base_y + 8.0))
            flare.setColorAt(0.0, QColor(255, 255, 255, 0))
            flare.setColorAt(0.42, QColor(246, 248, 250, 6))
            flare.setColorAt(0.57, QColor(174, 231, 255, 5))
            flare.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(flare), 0.34))
            painter.drawLine(QPointF(x - 74.0, base_y + 8.0), QPointF(x + 74.0, base_y + 8.0))
            _paint_rotating_wire_geometry(
                painter,
                QRectF(x - 17.0, active_rect.top() + 8.0, 34.0, 27.0),
                self._phase + 0.61,
                tone="#F3F1EA",
                alpha=1,
            )

    def _paint_current_route_light_bridge(self, painter: QPainter, shell: QRectF) -> None:
        if self._strip.isHidden():
            return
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
        bridge.setColorAt(0.30, QColor(246, 248, 250, 2))
        bridge.setColorAt(0.58, QColor(214, 232, 238, 6))
        bridge.setColorAt(0.82, QColor(246, 248, 250, 3))
        bridge.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(bridge), 0.34))
        painter.drawLine(QPointF(start_x, y), QPointF(end_x + 42.0, y))

        lift = QLinearGradient(QPointF(end_x, y), QPointF(end_x, active_rect.top() + 10.0))
        lift.setColorAt(0.0, QColor(214, 232, 238, 8))
        lift.setColorAt(0.46, QColor(246, 248, 250, 3))
        lift.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(lift), 0.30))
        painter.drawLine(QPointF(end_x, y), QPointF(end_x, active_rect.top() + 10.0))

        pulse = 0.5 + 0.5 * math.sin(self._phase * math.tau)
        _paint_signal_pixel(
            painter,
            QPointF(end_x, y),
            1.1,
            QColor(248, 250, 252, 34 + int(10 * pulse)),
        )

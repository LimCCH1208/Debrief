"""Local model configuration dialog."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QDialog, QFrame, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout,
)

from ..data.config_store import ConfigManager
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .visual_helpers import paint_rotating_wire_geometry, paint_twinkling_star_specks


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"

class _SettingsSourceNode(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        self.setAccessibleName(f"设置源节点: {text}")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        color = {
            "accent": _NODE_HOT,
            "risk": _NODE_MID,
        }.get(tone, _NODE_DIM)
        bg = {
            "accent": "rgba(255,255,255,16)",
            "risk": "rgba(255,255,255,11)",
        }.get(tone, "rgba(255,255,255,8)")
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: {bg}; "
            "border: none; border-top: 1px solid rgba(255,255,255,28); "
            "border-bottom: 1px solid rgba(255,255,255,12); "
            "padding: 4px 9px; "
            f"font-size: 11px; }}"
        )

    def uses_source_ports(self) -> bool:
        return True


class _SettingsSaveButton(QPushButton):
    """Cold black command node for saving the local model route."""

    def __init__(self, text: str = "保存", parent=None):
        super().__init__(text, parent)
        self.setObjectName("SettingsSaveButton")
        self.setAccessibleName("保存设置")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(118, 38)
        self.setStyleSheet("QPushButton#SettingsSaveButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=10 if enabled else 4,
            edge_alpha=22 if enabled else 9,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 11))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 7.2, node.y() - 5.3, 14.4, 10.6),
            active=enabled,
            emphasis=engaged,
            tone=_NODE_HOT,
            alpha=84 if engaged else 58,
        )
        self._paint_check(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 8, rect.width() - 42, rect.height() - 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_check(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 138 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(center.x() - 3.6, center.y() + 0.2)
        path.lineTo(center.x() - 1.0, center.y() + 3.0)
        path.lineTo(center.x() + 4.0, center.y() - 3.4)
        painter.drawPath(path)
        painter.restore()

    def uses_source_port(self) -> bool:
        return True


class _SettingsCancelButton(QPushButton):
    """Low-priority exit command for the model settings dialog."""

    def __init__(self, text: str = "取消", parent=None):
        super().__init__(text, parent)
        self.setObjectName("SettingsCancelButton")
        self.setAccessibleName("取消设置")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setMinimumSize(112, 38)
        self.setStyleSheet("QPushButton#SettingsCancelButton { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        engaged = enabled and (self.underMouse() or self.hasFocus() or self.isDown())
        pressed = enabled and self.isDown()

        _paint_source_field_surface(
            painter,
            rect,
            active=engaged,
            fill_alpha=8 if enabled else 3,
            edge_alpha=18 if enabled else 8,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 9))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
        _paint_source_port(
            painter,
            QRectF(node.x() - 6.8, node.y() - 5.0, 13.6, 10.0),
            active=enabled,
            emphasis=engaged,
            tone=_NODE_MID,
            alpha=72 if engaged else 48,
        )
        self._paint_cancel(painter, node, enabled)

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        text_width = max(28, int(rect.width() - 46))
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, text_width
        )
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 8, text_width, rect.height() - 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_cancel(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_MID, 128 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(center.x() - 3.4, center.y() - 3.4),
            QPointF(center.x() + 3.4, center.y() + 3.4),
        )
        painter.drawLine(
            QPointF(center.x() + 3.4, center.y() - 3.4),
            QPointF(center.x() - 3.4, center.y() + 3.4),
        )
        painter.restore()

    def uses_source_port(self) -> bool:
        return True


class _SettingsField(QLineEdit):
    def __init__(self, value: str, *, secret: bool = False, parent=None):
        super().__init__(value, parent)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setMinimumHeight(34)
        self.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {theme.FG}; "
            f"border: none; padding: 6px 8px; "
            f"font-family: {theme.FONT_MONO}; }}"
            "QLineEdit:focus { border: none; }"
            f"QLineEdit:disabled {{ color: {theme.FG_FAINT}; }}"
        )


class _SettingsFieldSlot(QFrame):
    """Source input slot for the local model trust form."""

    def __init__(
        self,
        label: str,
        field: _SettingsField,
        *,
        tone: str,
        code: str = "",
        secret: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._label = label
        self._field = field
        self._tone = tone
        self._code = code
        self._secret = secret
        self.setAccessibleName(f"{label}输入源槽")
        self.setMinimumHeight(44)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 78, 4)
        layout.setSpacing(0)
        layout.addWidget(self._field, 1)
        self._field.textChanged.connect(self._sync_description)
        self._sync_description()

    def _sync_description(self) -> None:
        has_value = bool(self._field.text().strip())
        if self._secret:
            state = "已填写，内容隐藏" if has_value else "未填写"
        else:
            state = "已填写" if has_value else "未填写"
        self.setAccessibleDescription(f"{self._label}字段{state}")
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        filled = bool(self._field.text().strip())

        _paint_source_field_surface(
            painter,
            rect,
            active=False,
            fill_alpha=2,
            edge_alpha=14 if filled else 7,
        )

        if rect.width() >= 210 and self._code:
            code_size = _pixel_text_size(self._code, scale=1)
            code_x = rect.right() - code_size.width() - 12
            _draw_pixel_text(
                painter,
                QPointF(code_x, rect.top() + 8),
                self._code,
                scale=1,
                color=_alpha(_NODE_HOT if filled else _NODE_DIM, 160 if filled else 105),
            )
            self._paint_field_glyph(
                painter,
                QRectF(rect.right() - 48, rect.top() + 24, 34, max(10, rect.height() - 31)),
                filled,
            )
        painter.end()

    def _paint_field_glyph(self, painter: QPainter, rect: QRectF, filled: bool) -> None:
        tone_alpha = 92 if filled else 42
        center_y = rect.center().y()
        left = rect.left() + 3
        right = rect.right() - 3
        mid = rect.center().x()
        points = [
            QPointF(left, center_y + 4),
            QPointF(mid, center_y - 4),
            QPointF(right, center_y + 4),
        ]
        painter.setPen(QPen(_alpha(_NODE_MID, 36 if filled else 18), 1.0))
        painter.drawLine(points[0], points[1])
        painter.drawLine(points[1], points[2])
        for index, point in enumerate(points):
            active = filled or index == 0
            _paint_signal_pixel(
                painter,
                point,
                2.8 if active else 2.0,
                _alpha(_NODE_HOT if filled else _NODE_MID, tone_alpha if active else 36),
            )

    def uses_source_ports(self) -> bool:
        return True


class _SettingsHeroPanel(QFrame):
    """Dark vector shell for the local model route."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("SettingsHero")
        self.setStyleSheet("QFrame#SettingsHero { background: transparent; border: none; }")

    def uses_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        _paint_source_field_surface(painter, rect, fill_alpha=3, edge_alpha=8)
        _paint_settings_signal_specks(painter, rect.adjusted(12, 8, -12, -8), phase, density=0.74)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(16.0, 12.0, -16.0, -12.0),
            phase + 0.12,
            density=18,
            tone="#D6E8EE",
            signal_alpha=6,
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_MID, 18), 0.8))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 14), QPointF(rect.right() - 14, rect.top() + 14))
        painter.setPen(QPen(_alpha(_NODE_DIM, 12), 0.7))
        for offset in (0.25, 0.58, 0.84):
            x = rect.left() + rect.width() * offset
            painter.drawLine(QPointF(x, rect.top() + 14), QPointF(x + 22, rect.bottom() - 16))

        if rect.width() > 440:
            _paint_settings_wire_volume(
                painter,
                QPointF(rect.right() - 76, rect.center().y() - 5),
                16,
                (phase + 0.33) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 112.0, rect.bottom() - 48.0, 42.0, 32.0),
                phase + 0.28,
                tone="#D6E8EE",
                alpha=5,
            )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_MID, 40))
        y = int(rect.bottom() - 15)
        for x in range(int(rect.left() + 16), int(rect.right() - 16), 18):
            painter.drawRect(x, y, 1, 1)
        painter.end()


class _SettingsFormPanel(QFrame):
    """Trust surface for model service fields."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("SettingsFormPanel")
        self.setAccessibleName("模型服务表单")
        self.setAccessibleDescription("模型名称、API Key、API Base 和生成参数保存在本机配置中")
        self.setStyleSheet("QFrame#SettingsFormPanel { background: transparent; border: none; }")

    def uses_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase

        _paint_source_field_surface(painter, rect, fill_alpha=3, edge_alpha=8)
        _paint_settings_signal_specks(painter, rect.adjusted(14, 14, -14, -14), phase, density=0.52)
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(18.0, 16.0, -18.0, -16.0),
            phase + 0.16,
            density=16,
            tone="#D6E8EE",
            signal_alpha=5,
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_DIM, 20))
        for x in range(int(rect.left() + 15), int(rect.right() - 15), 22):
            painter.drawRect(x, int(rect.bottom() - 13), 1, 1)
        if rect.width() > 540:
            _paint_settings_wire_volume(
                painter,
                QPointF(rect.right() - 52, rect.top() + 48),
                12,
                (phase + 0.70) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(rect.right() - 92.0, rect.bottom() - 54.0, 38.0, 30.0),
                phase + 0.46,
                tone="#D6E8EE",
                alpha=5,
            )
        painter.end()


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_source_field_surface(
    painter: QPainter,
    rect: QRectF,
    *,
    active: bool = False,
    fill_alpha: int = 5,
    edge_alpha: int = 14,
) -> None:
    base = QColor(theme.BG_ELEVATED if active else theme.BG_PANEL)
    base.setAlpha(min(172, 82 + fill_alpha * 6 + (34 if active else 0)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)
    painter.drawRect(rect)

    source_field = QLinearGradient(rect.topLeft(), rect.bottomRight())
    source_field.setColorAt(0.0, QColor(255, 255, 255, min(13, fill_alpha + (6 if active else 2))))
    source_field.setColorAt(0.52, QColor(255, 255, 255, max(1, fill_alpha // 3)))
    source_field.setColorAt(1.0, QColor(0, 0, 0, 30 if active else 22))
    painter.setBrush(QBrush(source_field))
    painter.drawRect(rect.adjusted(0.4, 0.4, -0.4, -0.4))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, edge_alpha + (10 if active else 0)), 0.76))
    painter.drawRect(rect)
    _paint_source_scan_spine(painter, rect, signal_alpha=edge_alpha + (8 if active else 0))


def _paint_source_scan_spine(
    painter: QPainter,
    rect: QRectF,
    *,
    signal_alpha: int = 12,
) -> None:
    bottom = QLinearGradient(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )
    bottom.setColorAt(0.0, QColor(255, 255, 255, 0))
    bottom.setColorAt(0.24, QColor(255, 255, 255, max(2, signal_alpha // 3)))
    bottom.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 4)))
    bottom.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(bottom), 0.56))
    painter.drawLine(
        QPointF(rect.left() + 12, rect.bottom() - 1.4),
        QPointF(rect.right() - 12, rect.bottom() - 1.4),
    )

    spine = QLinearGradient(
        QPointF(rect.left() + 2.0, rect.top() + 13),
        QPointF(rect.left() + 2.0, rect.bottom() - 13),
    )
    spine.setColorAt(0.0, QColor(255, 255, 255, 0))
    spine.setColorAt(0.40, QColor(238, 242, 244, max(5, signal_alpha)))
    spine.setColorAt(0.72, QColor(186, 224, 244, max(2, signal_alpha // 2)))
    spine.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(spine))
    painter.drawRect(
        QRectF(rect.left() + 2.0, rect.top() + 13, 1.0, max(1.0, rect.height() - 26))
    )


def _paint_settings_black_field(painter: QPainter, rect: QRectF, phase: float) -> None:
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor(6, 7, 8, 255))
    base.setColorAt(0.42, QColor(1, 2, 3, 255))
    base.setColorAt(1.0, QColor(0, 0, 0, 255))
    painter.fillRect(rect, QBrush(base))

    upper = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.10, rect.top() + rect.height() * 0.07),
        QPointF(rect.left() + rect.width() * 0.82, rect.top() + rect.height() * 0.20),
    )
    upper.setColorAt(0.0, QColor(255, 255, 255, 0))
    upper.setColorAt(0.42, QColor(229, 240, 246, 8))
    upper.setColorAt(0.70, QColor(174, 231, 255, 3))
    upper.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(upper))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.08,
            rect.top() + rect.height() * 0.04,
            rect.width() * 0.80,
            rect.height() * 0.20,
        )
    )

    lower = QLinearGradient(
        QPointF(rect.left() + rect.width() * 0.04, rect.bottom() - rect.height() * 0.08),
        QPointF(rect.right() - rect.width() * 0.16, rect.bottom() - rect.height() * 0.20),
    )
    lower.setColorAt(0.0, QColor(255, 255, 255, 0))
    lower.setColorAt(0.50, QColor(180, 212, 224, 3))
    lower.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(QBrush(lower))
    painter.drawRect(
        QRectF(
            rect.left() + rect.width() * 0.04,
            rect.bottom() - rect.height() * 0.22,
            rect.width() * 0.72,
            rect.height() * 0.16,
        )
    )

    scan_y = rect.top() + rect.height() * (0.22 + math.sin(phase * math.tau) * 0.015)
    line = QLinearGradient(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))
    line.setColorAt(0.0, QColor(255, 255, 255, 0))
    line.setColorAt(0.34, QColor(255, 255, 255, 12))
    line.setColorAt(0.66, QColor(174, 231, 255, 5))
    line.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(line), 0.62))
    painter.drawLine(QPointF(rect.left() + 24, scan_y), QPointF(rect.right() - 24, scan_y))

    fade = QLinearGradient(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
    fade.setColorAt(0.0, QColor(0, 0, 0, 0))
    fade.setColorAt(0.54, QColor(0, 0, 0, 66))
    fade.setColorAt(1.0, QColor(0, 0, 0, 214))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fade))
    painter.drawRect(rect)


def _paint_settings_signal_specks(
    painter: QPainter,
    rect: QRectF,
    phase: float,
    *,
    density: float = 1.0,
) -> None:
    marks = (
        (0.08, 0.14, 0.11),
        (0.18, 0.44, 0.54),
        (0.29, 0.20, 0.73),
        (0.42, 0.10, 0.36),
        (0.58, 0.26, 0.88),
        (0.72, 0.16, 0.48),
        (0.88, 0.34, 0.68),
        (0.11, 0.82, 0.27),
        (0.34, 0.72, 0.80),
        (0.52, 0.88, 0.39),
        (0.70, 0.76, 0.62),
        (0.92, 0.86, 0.04),
    )
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(Qt.PenStyle.NoPen)
    for index, (rx, ry, seed) in enumerate(marks):
        signal = (1 + math.sin((phase + seed) * math.tau + index * 0.41)) / 2
        if signal < 0.18 + (1.0 - max(0.0, min(1.0, density))) * 0.22:
            continue
        x = rect.left() + rect.width() * rx + math.sin((phase + seed * 0.37) * math.tau) * 1.7
        y = rect.top() + rect.height() * ry + math.cos((phase + seed * 0.43) * math.tau) * 1.2
        alpha = 5 + int(signal * 24 * max(0.35, min(1.0, density)))
        tone = QColor(214, 232, 238, alpha)
        if index in {4, 9}:
            tone = QColor(174, 231, 255, alpha + 4)
        size = 1.0 + (0.7 if signal > 0.80 else 0.0)
        painter.setBrush(tone)
        painter.drawRect(QRectF(x - size / 2, y - size / 2, size, size))
        if signal > 0.88:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, min(42, tone.alpha() + 10)), 0.36))
            painter.drawLine(QPointF(x - 2.4, y), QPointF(x + 2.4, y))
            painter.drawLine(QPointF(x, y - 2.4), QPointF(x, y + 2.4))
            painter.setPen(Qt.PenStyle.NoPen)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)


def _paint_settings_wire_volume(painter: QPainter, center: QPointF, scale: float, phase: float) -> None:
    ax = phase * math.tau
    ay = phase * math.tau * 0.52 + 0.5
    cax = math.cos(ax)
    sax = math.sin(ax)
    cay = math.cos(ay)
    say = math.sin(ay)
    raw_points = (
        (-0.86, -0.50, -0.66),
        (0.86, -0.50, -0.66),
        (-0.86, 0.50, -0.66),
        (0.86, 0.50, -0.66),
        (-0.58, -0.34, 0.66),
        (0.58, -0.34, 0.66),
        (-0.58, 0.34, 0.66),
        (0.58, 0.34, 0.66),
    )
    projected: list[tuple[QPointF, float]] = []
    for x, y, z in raw_points:
        yz = y * cax - z * sax
        zz = y * sax + z * cax
        xx = x * cay + zz * say
        depth = -x * say + zz * cay
        projected.append((
            QPointF(center.x() + xx * scale, center.y() + (yz * 0.84 - depth * 0.24) * scale),
            depth,
        ))
    edges = (
        (0, 1),
        (1, 3),
        (3, 2),
        (2, 0),
        (4, 5),
        (5, 7),
        (7, 6),
        (6, 4),
        (0, 4),
        (1, 5),
        (2, 6),
        (3, 7),
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for start, end in edges:
        point_a, depth_a = projected[start]
        point_b, depth_b = projected[end]
        depth = (depth_a + depth_b) / 2
        alpha = 7 + int((depth + 1.0) * 9)
        painter.setPen(QPen(QColor(214, 232, 238, max(6, min(alpha, 30))), 0.46))
        painter.drawLine(point_a, point_b)
    painter.setPen(Qt.PenStyle.NoPen)
    for point, depth in projected:
        alpha = 9 + int((depth + 1.0) * 8)
        painter.setBrush(QColor(246, 248, 250, max(8, min(alpha, 29))))
        painter.drawRect(QRectF(point.x() - 0.75, point.y() - 0.75, 1.5, 1.5))


def _paint_signal_pixel(painter: QPainter, point: QPointF, size: float, color: QColor) -> None:
    half = size / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(QRectF(point.x() - half, point.y() - half, size, size))


def _paint_source_port(
    painter: QPainter,
    port: QRectF,
    *,
    active: bool,
    emphasis: bool = False,
    tone: str | QColor = _NODE_HOT,
    alpha: int = 72,
) -> None:
    fill = QLinearGradient(port.topLeft(), port.bottomRight())
    fill.setColorAt(0.0, QColor(255, 255, 255, 5 if active else 2))
    fill.setColorAt(0.48, _alpha(tone, 10 if active else 4))
    fill.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(fill))
    painter.drawRect(port.adjusted(-2.0, -2.0, 2.0, 2.0))

    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(_alpha(tone, min(150, alpha + (30 if emphasis else 0))), 0.66 if emphasis else 0.54))
    corner = min(4.4, port.width() * 0.25, port.height() * 0.48)
    painter.drawLine(port.topLeft(), QPointF(port.left() + corner, port.top()))
    painter.drawLine(port.topLeft(), QPointF(port.left(), port.top() + corner))
    painter.drawLine(QPointF(port.right() - corner, port.top()), port.topRight())
    painter.drawLine(port.topRight(), QPointF(port.right(), port.top() + corner))
    painter.drawLine(QPointF(port.left(), port.bottom() - corner), port.bottomLeft())
    painter.drawLine(port.bottomLeft(), QPointF(port.left() + corner, port.bottom()))
    painter.drawLine(QPointF(port.right() - corner, port.bottom()), port.bottomRight())
    painter.drawLine(port.bottomRight(), QPointF(port.right(), port.bottom() - corner))

    lane = QLinearGradient(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))
    lane.setColorAt(0.0, QColor(255, 255, 255, 0))
    lane.setColorAt(0.50, _alpha(tone, 24 if emphasis else 12))
    lane.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(lane), 0.48))
    painter.drawLine(QPointF(port.left() - 7.0, port.center().y()), QPointF(port.right() + 7.0, port.center().y()))

    _paint_signal_pixel(
        painter,
        port.center(),
        2.5 if emphasis else 1.7,
        _alpha(tone, 132 if emphasis else (86 if active else 42)),
    )


def _mask_secret(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return "未配置"
    if len(text) <= 8:
        return "已保存"
    return f"{text[:4]}…{text[-4:]}"


def _connection_state(config: ConfigManager) -> tuple[str, str, str]:
    model = str(config.get("model", "") or "").strip()
    api_key = str(config.get("api_key", "") or "").strip()
    api_base = str(config.get("api_base", "") or "").strip()
    if not api_key:
        return "需要 API Key", "路线编排、练习校验和代码复盘会在保存后启用", _NODE_MID
    if model and api_base:
        return "模型链路已就绪", f"{model} · {_mask_secret(api_key)}", _NODE_HOT
    return "链路信息不完整", "补齐模型名称和 API Base 后再保存", _NODE_MID


def _short_path(value: object, limit: int = 42) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    filename = text.rsplit("/", 1)[-1]
    if len(filename) + 2 >= limit:
        return "…" + filename[-(limit - 1):]
    prefix_len = max(4, limit - len(filename) - 3)
    return f"{text[:prefix_len]}…/{filename}"


def _clip_meta(value: object, limit: int = 42) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip(" ,，。.;；:：/-") + "…"


def _model_link_profile(config: ConfigManager) -> dict:
    model = str(config.get("model", "") or "").strip()
    api_key = str(config.get("api_key", "") or "").strip()
    api_base = str(config.get("api_base", "") or "").strip()
    ready = bool(model and api_key and api_base)
    missing_key = not bool(api_key)
    incomplete = bool(api_key) and not ready
    if ready:
        state = "ready"
        title = "模型链路已闭合"
        detail = "本机配置、密钥与模型服务已接入复盘路线"
        active_index = 3
    elif missing_key:
        state = "missing_key"
        title = "密钥节点未接入"
        detail = "API Key 保存后，模型服务会接入复盘路线"
        active_index = 1
    else:
        state = "incomplete"
        title = "模型节点待校准"
        detail = "补齐模型名称和 API Base 后，模型链路才会闭合"
        active_index = 2
    node_states = []
    labels = ["本机", "密钥", "模型", "复盘"]
    for index, label in enumerate(labels):
        if ready or index < active_index:
            node_state = "complete"
        elif index == active_index:
            node_state = "attention"
        else:
            node_state = "pending"
        node_states.append({"label": label, "state": node_state})
    return {
        "state": state,
        "title": title,
        "detail": detail,
        "model": model or "未命名模型",
        "base": api_base or "等待 API Base",
        "nodes": node_states,
        "active_index": active_index,
        "live": ready,
    }


class _ModelLinkSignal(QFrame):
    """Subtle spatial signal for model connectivity."""

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self._profile = _model_link_profile(config)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(58)
        self._timer.timeout.connect(self._advance)
        self.setMinimumHeight(92)
        self.setMaximumHeight(104)
        self.setAccessibleName("模型链路信号")
        self.setToolTip("本机配置、API Key、模型服务和复盘路线的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(320, 96)

    def uses_source_ports(self) -> bool:
        return True

    def uses_model_calibration_rangefinder(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def set_config(self, config: ConfigManager) -> None:
        self._profile = _model_link_profile(config)
        self._sync_timer()
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._timer.isActive():
            self._timer.stop()
        super().hideEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Set deterministic animation phase for visual audit screenshots."""
        self._phase = phase % 1.0
        self.update()

    def _sync_timer(self) -> None:
        should_animate = (
            bool(self._profile["live"])
            and self.isVisible()
            and not theme.reduce_motion_enabled()
        )
        if should_animate and not self._timer.isActive():
            self._timer.start()
        elif not should_animate and self._timer.isActive():
            self._timer.stop()

    def _advance(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_timer()
            return
        self._phase = (self._phase + 0.016) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -3.5)

        _paint_source_field_surface(
            painter,
            rect,
            active=bool(self._profile["live"]),
            fill_alpha=4,
            edge_alpha=12 if self._profile["live"] else 8,
        )
        phase = 0.0 if theme.reduce_motion_enabled() else self._phase
        paint_twinkling_star_specks(
            painter,
            rect.adjusted(12.0, 10.0, -12.0, -10.0),
            phase + 0.09,
            density=12,
            tone="#D6E8EE",
            signal_alpha=5 if self._profile["live"] else 3,
        )
        paint_rotating_wire_geometry(
            painter,
            QRectF(rect.right() - 58.0, rect.top() + 26.0, 30.0, 24.0),
            phase + 0.38,
            tone="#D6E8EE",
            alpha=4 if self._profile["live"] else 3,
        )

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 12, rect.top() + 10),
            "MODEL LINK",
            scale=1,
            color=_alpha(_NODE_DIM, 170),
        )
        status_code = {
            "ready": "READY",
            "missing_key": "KEY MISS",
            "incomplete": "SYNC WAIT",
        }.get(str(self._profile["state"]), "CHECK")
        status_size = _pixel_text_size(status_code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - status_size.width() - 12, rect.top() + 10),
            status_code,
            scale=1,
            color=_alpha(_NODE_HOT if self._profile["live"] else _NODE_MID, 180),
        )

        title_font = QFont()
        title_font.setPointSize(9)
        title_font.setBold(True)
        painter.setFont(title_font)
        tone = _NODE_HOT if self._profile["state"] == "ready" else _NODE_MID
        painter.setPen(QPen(QColor(tone)))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 28, rect.width() - 24, 15),
            Qt.AlignmentFlag.AlignLeft,
            self._profile["title"],
        )

        meta_font = QFont()
        meta_font.setPointSize(7)
        painter.setFont(meta_font)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        meta = self._profile["model"] if self._profile["live"] else self._profile["detail"]
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 44, rect.width() - 24, 12),
            Qt.AlignmentFlag.AlignLeft,
            _clip_meta(meta, 44),
        )

        plot = QRectF(rect.left() + 14, rect.top() + 61, rect.width() - 28, max(21, rect.height() - 69))
        self._paint_calibration_rangefinder(painter, plot.adjusted(-2, -4, 2, 3))
        self._paint_path(painter, plot)
        painter.end()

    def _paint_calibration_rangefinder(self, painter: QPainter, rect: QRectF) -> None:
        if rect.width() < 80 or rect.height() < 16:
            return
        live = bool(self._profile["live"])
        phase = self._phase % 1.0
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush)

        frame = QLinearGradient(rect.topLeft(), rect.topRight())
        frame.setColorAt(0.0, QColor(255, 255, 255, 0))
        frame.setColorAt(0.38, _alpha(_NODE_HOT, 18 if live else 10))
        frame.setColorAt(0.72, _alpha(_NODE_MID, 10 if live else 6))
        frame.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(frame), 0.52))
        painter.drawLine(QPointF(rect.left() + 4, rect.top() + 1), QPointF(rect.right() - 4, rect.top() + 1))
        painter.drawLine(QPointF(rect.left() + 4, rect.bottom() - 1), QPointF(rect.right() - 4, rect.bottom() - 1))

        painter.setPen(QPen(QColor(255, 255, 255, 5 if live else 3), 0.42))
        for row in range(1, 3):
            y = rect.top() + rect.height() * row / 3
            painter.drawLine(QPointF(rect.left() + 6, y), QPointF(rect.right() - 6, y))

        nodes = list(self._profile.get("nodes") or [])
        count = max(1, len(nodes) - 1)
        for index, node in enumerate(nodes):
            x = rect.left() + rect.width() * index / count
            state = str(node.get("state") or "pending")
            tone = {
                "complete": _NODE_HOT,
                "attention": _NODE_MID,
                "pending": theme.FG_FAINT,
            }.get(state, theme.FG_DIM)
            painter.setPen(QPen(_alpha(tone, 30 if state != "pending" else 10), 0.48))
            painter.drawLine(QPointF(x, rect.top() + 4), QPointF(x, rect.bottom() - 4))
            for step in range(3):
                active = state == "complete" or (state == "attention" and step <= 1)
                alpha = 48 if active else 13
                if live and active:
                    alpha += int(((1 + math.sin(phase * math.tau + index * 0.8 + step * 0.45)) / 2) * 18)
                _paint_signal_pixel(
                    painter,
                    QPointF(x, rect.top() + 6 + step * max(3.0, rect.height() / 4)),
                    1.8 if active else 1.2,
                    _alpha(tone, alpha),
                )

        scan_t = phase if live else min(0.98, max(0.02, int(self._profile.get("active_index", 0)) / count))
        scan_x = rect.left() + rect.width() * scan_t
        scan = QLinearGradient(QPointF(scan_x, rect.top()), QPointF(scan_x, rect.bottom()))
        scan.setColorAt(0.0, QColor(255, 255, 255, 0))
        scan.setColorAt(0.48, _alpha(_NODE_HOT if live else _NODE_MID, 28 if live else 18))
        scan.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(scan), 0.62))
        painter.drawLine(QPointF(scan_x, rect.top() + 3), QPointF(scan_x, rect.bottom() - 3))
        painter.restore()

    def _paint_path(self, painter: QPainter, rect: QRectF) -> None:
        nodes = self._profile["nodes"]
        if len(nodes) < 2:
            return
        left = rect.left() + 8
        right = rect.right() - 8
        span = max(1.0, right - left)
        mid = rect.center().y()
        points = []
        for index in range(len(nodes)):
            x = left + span * index / (len(nodes) - 1)
            y = mid + math.sin(index * math.pi * 0.72) * rect.height() * 0.16
            points.append(QPointF(x, y))

        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(0, 0, 0, 46), 3.4))
        painter.drawPath(path)
        painter.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        painter.drawPath(path)

        active_index = int(self._profile["active_index"])
        if active_index > 0:
            completed = QPainterPath(points[0])
            for point in points[1: min(active_index + 1, len(points))]:
                completed.lineTo(point)
            painter.setPen(QPen(_alpha(_NODE_HOT, 108), 2.0))
            painter.drawPath(completed)

        if self._profile["live"]:
            pulse_x = left + span * self._phase
            segment = min(len(points) - 2, max(0, int(self._phase * (len(points) - 1))))
            start = points[segment]
            end = points[segment + 1]
            local = (pulse_x - start.x()) / max(1.0, end.x() - start.x())
            pulse_y = start.y() + (end.y() - start.y()) * max(0.0, min(1.0, local))
            painter.setPen(QPen(_alpha(_NODE_HOT, 94), 1.7))
            painter.drawLine(QPointF(max(left, pulse_x - span * 0.10), pulse_y), QPointF(pulse_x, pulse_y))
            _paint_signal_pixel(painter, QPointF(pulse_x, pulse_y), 3.8, _alpha(theme.FG, 92))

        for index, (node, point) in enumerate(zip(nodes, points)):
            self._paint_node(painter, point, node["state"])
            code = f"N{index}"
            code_size = _pixel_text_size(code, scale=1)
            _draw_pixel_text(
                painter,
                QPointF(point.x() - code_size.width() / 2, max(rect.top() + 1, point.y() - 18)),
                code,
                scale=1,
                color=_alpha(_NODE_DIM, 155),
            )
            label_font = QFont()
            label_font.setPointSize(7)
            painter.setFont(label_font)
            painter.setPen(QColor(theme.FG_FAINT))
            painter.drawText(
                QRectF(point.x() - 30, rect.bottom() - 12, 60, 12),
                Qt.AlignmentFlag.AlignCenter,
                node["label"],
            )

    def _paint_node(self, painter: QPainter, point: QPointF, state: str) -> None:
        tone = {
            "complete": _NODE_HOT,
            "attention": _NODE_MID,
            "pending": theme.FG_FAINT,
        }.get(state, theme.FG_DIM)
        width = 16.2 if state == "attention" else 13.8
        height = 11.6 if state == "attention" else 9.8
        _paint_source_port(
            painter,
            QRectF(point.x() - width / 2, point.y() - height / 2, width, height),
            active=state != "pending",
            emphasis=state == "attention",
            tone=tone,
            alpha=112 if state == "attention" else 72,
        )


class _ConnectionSummary(QFrame):
    """Quiet system-style summary for model connectivity."""

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self.setObjectName("ConnectionSummary")
        self.setAccessibleName("模型链路状态")
        self.setStyleSheet("QFrame#ConnectionSummary { background: transparent; border: none; }")

        state, detail, _tone = _connection_state(config)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self._signal = _ModelLinkSignal(config)
        root.addWidget(self._signal)

        rows = [
            ("链路状态", state),
            ("保存位置", _short_path(config.path, limit=30)),
            ("使用范围", "路线编排 / 练习校验 / 代码复盘"),
            ("数据边界", "密钥本机保存；复盘上下文发往模型服务"),
        ]
        for label, value in rows:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            left = QLabel(label)
            left.setStyleSheet(f"background: transparent; color: {theme.FG_FAINT}; font-size: 11px;")
            right = QLabel(value)
            right.setWordWrap(True)
            right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            right.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 11px;")
            right.setToolTip(detail if label == "链路状态" else value)
            row.addWidget(left)
            row.addWidget(right, 1)
            root.addLayout(row)


class SettingsDialog(QDialog):
    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("debrief 设置")
        self.setMinimumSize(680, 520)
        self.setObjectName("SettingsDialog")
        self.setModal(True)
        self.setAccessibleName("debrief 模型链路设置")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            f"QDialog#SettingsDialog {{ background: {theme.BG}; color: {theme.FG}; }}"
        )
        self._cfg = config
        self._ambient_phase = 0.0
        self._ambient_timer = QTimer(self)
        self._ambient_timer.setInterval(72)
        self._ambient_timer.timeout.connect(self._advance_ambient)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 18)
        root.setSpacing(14)

        self._hero = _SettingsHeroPanel()
        hero_layout = QHBoxLayout(self._hero)
        hero_layout.setContentsMargins(18, 16, 18, 16)
        hero_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        eyebrow = _PixelLabel("MODEL LINK", scale=2, color=_NODE_DIM)
        copy.addWidget(eyebrow)
        title = QLabel("把模型链路接到本机项目")
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 20px; font-weight: 750; "
            f"background: transparent;"
        )
        copy.addWidget(title)
        desc = QLabel(
            "API key 只写入本机 config.json。debrief 用这条链路编排复盘路线、校验练习，并复盘当前代码证据。"
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        copy.addWidget(desc)
        self._source_nodes: list[_SettingsSourceNode] = [
            _SettingsSourceNode("本机保存", tone="accent"),
            _SettingsSourceNode("可换服务商"),
            _SettingsSourceNode("驱动复盘路线", tone="accent"),
        ]
        source_nodes = QHBoxLayout()
        source_nodes.setContentsMargins(0, 0, 0, 0)
        source_nodes.setSpacing(7)
        for node in self._source_nodes:
            source_nodes.addWidget(node)
        source_nodes.addStretch(1)
        copy.addLayout(source_nodes)
        hero_layout.addLayout(copy, 3)

        summary = _ConnectionSummary(config)
        summary.setMinimumWidth(300)
        hero_layout.addWidget(summary, 2)
        self._summary = summary
        root.addWidget(self._hero)

        self._form_panel = _SettingsFormPanel()
        form_wrap = QVBoxLayout(self._form_panel)
        form_wrap.setContentsMargins(18, 16, 18, 16)
        form_wrap.setSpacing(12)

        section_head = QHBoxLayout()
        section_head.setContentsMargins(0, 0, 0, 0)
        section_head.setSpacing(10)
        section_title = QLabel("模型服务")
        section_title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 700; "
            f"background: transparent; padding-left: 0;"
        )
        section_head.addWidget(section_title)
        section_head.addWidget(_PixelLabel("LOCAL ROUTER", scale=1, color=_NODE_DIM))
        section_head.addStretch(1)
        form_wrap.addLayout(section_head)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

        self._model = _SettingsField(str(config.get("model", "")))
        self._model.setAccessibleName("模型名称")
        self._api_key = _SettingsField(str(config.get("api_key", "")), secret=True)
        self._api_key.setAccessibleName("API Key")
        self._api_base = _SettingsField(str(config.get("api_base", "")))
        self._api_base.setAccessibleName("API Base")
        self._max_tokens = _SettingsField(str(config.get("max_tokens", 2048)))
        self._max_tokens.setAccessibleName("最大输出 token")
        self._temperature = _SettingsField(str(config.get("temperature", 0.3)))
        self._temperature.setAccessibleName("温度")

        rows = [
            ("模型", self._model, _NODE_MID, "MODEL", False),
            ("API Key", self._api_key, _NODE_HOT, "KEY", True),
            ("API Base", self._api_base, _NODE_MID, "BASE", False),
            ("最大 Tokens", self._max_tokens, _NODE_DIM, "TOK", False),
            ("温度", self._temperature, _NODE_DIM, "TEMP", False),
        ]
        self._field_slots: list[_SettingsFieldSlot] = []
        for label_text, field, tone, code, secret in rows:
            label = QLabel(label_text)
            label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
            slot = _SettingsFieldSlot(label_text, field, tone=tone, code=code, secret=secret)
            self._field_slots.append(slot)
            form.addRow(label, slot)
        form_wrap.addLayout(form)
        root.addWidget(self._form_panel)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("保存后立即更新当前会话的模型路由。")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
        actions.addWidget(hint, 1)
        self._cancel_btn = _SettingsCancelButton("取消")
        self._cancel_btn.clicked.connect(self.reject)
        actions.addWidget(self._cancel_btn)
        self._save_btn = _SettingsSaveButton("保存")
        self._save_btn.clicked.connect(self._save)
        actions.addWidget(self._save_btn)
        root.addLayout(actions)

    def uses_settings_black_field(self) -> bool:
        return True

    def uses_settings_motion_accents(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return True

    def uses_rotating_wire_geometry(self) -> bool:
        return True

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_ambient_timer()

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        self._ambient_phase = float(phase or 0.0) % 1.0
        for child_name in ("_hero", "_form_panel"):
            child = getattr(self, child_name, None)
            if child is not None and hasattr(child, "set_animation_phase"):
                child.set_animation_phase(self._ambient_phase)
        signal = getattr(getattr(self, "_summary", None), "_signal", None)
        if signal is not None and hasattr(signal, "set_animation_phase"):
            signal.set_animation_phase(self._ambient_phase)
        self.update()

    def _advance_ambient(self) -> None:
        if theme.reduce_motion_enabled():
            self._sync_ambient_timer()
            return
        self.set_animation_phase(self._ambient_phase + 0.006)

    def _sync_ambient_timer(self) -> None:
        active = self.isVisible() and not theme.reduce_motion_enabled()
        if active and not self._ambient_timer.isActive():
            self._ambient_timer.start()
        elif not active and self._ambient_timer.isActive():
            self._ambient_timer.stop()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        phase = 0.0 if theme.reduce_motion_enabled() else self._ambient_phase
        _paint_settings_black_field(painter, rect, phase)

        content = rect.adjusted(18, 18, -18, -18)
        _paint_settings_signal_specks(painter, content, phase, density=0.82)
        paint_twinkling_star_specks(
            painter,
            content.adjusted(28.0, 24.0, -28.0, -24.0),
            phase + 0.05,
            density=34,
            tone="#D6E8EE",
            signal_alpha=7,
        )
        if content.width() > 560 and content.height() > 420:
            _paint_settings_wire_volume(
                painter,
                QPointF(content.right() - 42, content.bottom() - 52),
                15,
                (phase + 0.58) % 1.0,
            )
            paint_rotating_wire_geometry(
                painter,
                QRectF(
                    content.left() + content.width() * 0.60,
                    content.top() + content.height() * 0.72,
                    42.0,
                    34.0,
                ),
                phase + 0.34,
                tone="#D6E8EE",
                alpha=6,
            )
        painter.setPen(QPen(QColor(255, 255, 255, 10), 1))
        drift = int(phase * 34)
        for x in range(int(content.left()) - 34 + drift, int(content.right()), 34):
            for y in range(int(content.top()), int(content.bottom()), 34):
                pulse = (1 + math.sin(phase * math.tau + x * 0.017 + y * 0.023)) / 2
                if (x * 3 + y * 5) % 19 == 0:
                    painter.setPen(QPen(QColor(255, 255, 255, 4 + int(pulse * 6)), 1))
                    painter.drawPoint(QPointF(x, y))

        top_trace = QLinearGradient(QPointF(content.left() + 10, content.top()), QPointF(content.right() - 10, content.top()))
        top_trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_trace.setColorAt(0.32, QColor(255, 255, 255, 12))
        top_trace.setColorAt(0.72, QColor(183, 191, 200, 10))
        top_trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(top_trace), 0.62))
        painter.drawLine(QPointF(content.left() + 10, content.top()), QPointF(content.right() - 10, content.top()))

        route = QPainterPath(QPointF(content.left() + 22, content.bottom() - 34))
        route.cubicTo(
            content.left() + content.width() * 0.34,
            content.bottom() - 64,
            content.left() + content.width() * 0.64,
            content.top() + 42,
            content.right() - 24,
            content.top() + 38,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 3), 0.54))
        painter.drawPath(route)
        painter.end()

    def _save(self) -> None:
        self._cfg.update({
            "model": self._model.text().strip(),
            "api_key": self._api_key.text().strip(),
            "api_base": self._api_base.text().strip(),
            "max_tokens": self._max_tokens.text().strip(),
            "temperature": self._temperature.text().strip(),
        })
        self.accept()

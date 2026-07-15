"""Local model configuration dialog."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QDialog, QFrame, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout,
)

from ..core.model_catalog import ModelDiscoveryError, validate_api_base
from ..data.config_store import ConfigManager
from ..engine.teacher_profiles import TEACHERS, get_teacher, teacher_asset_path
from ..engine.gameful_learning import normalize_presence
from . import theme
from .agent_discovery_view import _PixelLabel, _draw_pixel_text, _pixel_text_size
from .model_picker_dialog import ModelPickerDialog
from .visual_helpers import draw_pixmap_cover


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
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: transparent; "
            "border: none; padding: 2px 0; "
            f"font-size: 11px; }}"
        )

    def uses_source_ports(self) -> bool:
        return True


class _SettingsSaveButton(QPushButton):
    """Open save command for the local model route."""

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
            fill_alpha=8 if enabled else 3,
            edge_alpha=26 if enabled else 8,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 11))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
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
        return False

    def uses_unboxed_command_glyph(self) -> bool:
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
            fill_alpha=5 if enabled else 2,
            edge_alpha=18 if enabled else 7,
        )
        if pressed:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 9))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        node = QPointF(rect.left() + 17, rect.center().y())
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
        return False

    def uses_unboxed_command_glyph(self) -> bool:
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
    """Open parameter row for the local model trust form."""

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
        layout.setContentsMargins(8, 4, 48, 4)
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
            active=self._field.hasFocus(),
            fill_alpha=3,
            edge_alpha=19 if filled else 9,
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
            _paint_signal_pixel(
                painter,
                QPointF(rect.right() - 14, rect.center().y()),
                2.2 if filled else 1.5,
                _alpha(_NODE_HOT if filled else _NODE_DIM, 116 if filled else 52),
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
        return False

    def uses_open_parameter_row(self) -> bool:
        return True


class _SettingsHeroPanel(QFrame):
    """Open header band for the local model route."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("SettingsHero")
        self.setStyleSheet("QFrame#SettingsHero { background: transparent; border: none; }")

    def uses_motion_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_open_band(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        trace = QLinearGradient(rect.topLeft(), rect.topRight())
        trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        trace.setColorAt(0.16, QColor(255, 255, 255, 16))
        trace.setColorAt(0.72, QColor(186, 224, 244, 10))
        trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(trace), 0.62))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.end()


class _SettingsFormPanel(QFrame):
    """Open trust table for model service fields."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._phase = 0.0
        self.setObjectName("SettingsFormPanel")
        self.setAccessibleName("模型服务表单")
        self.setAccessibleDescription("API Key 由安全存储保管；模型名称、API Base 和生成参数保存在本机配置中")
        self.setStyleSheet("QFrame#SettingsFormPanel { background: transparent; border: none; }")

    def uses_motion_accents(self) -> bool:
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def uses_open_parameter_table(self) -> bool:
        return True

    def set_animation_phase(self, phase: float) -> None:
        self._phase = float(phase or 0.0) % 1.0
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        trace = QLinearGradient(rect.topLeft(), rect.topRight())
        trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        trace.setColorAt(0.10, QColor(255, 255, 255, 15))
        trace.setColorAt(0.74, QColor(186, 224, 244, 9))
        trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(trace), 0.62))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.end()


class _TeacherChoiceButton(QPushButton):
    """Compact primary-teacher choice while portrait assets are kept separate."""

    def __init__(self, teacher, parent=None):
        super().__init__(parent)
        self.teacher = teacher
        self._selected = False
        self._portrait = QPixmap(str(teacher_asset_path(teacher.id)))
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(126)
        self.setAccessibleName(f"选择 {teacher.name} 作为主导师")
        self.setStyleSheet("background: transparent; border: none;")

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self.setChecked(self._selected)
        self.setAccessibleDescription(
            f"{self.teacher.role}，{self.teacher.teaching_style}"
            + ("，当前主导师" if self._selected else "")
        )
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        active = self._selected or self.underMouse() or self.hasFocus()

        fill = QLinearGradient(rect.topLeft(), rect.topRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, 7 if self._selected else 2))
        fill.setColorAt(0.68, _alpha(self.teacher.accent, 10 if self._selected else 3))
        fill.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, QBrush(fill))
        painter.setPen(QPen(_alpha(self.teacher.accent, 74 if active else 24), 0.7))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        portrait = QRectF(rect.left() + 10, rect.top() + 10, 78, 78)
        painter.setPen(QPen(_alpha(self.teacher.accent, 82 if self._selected else 24), 0.7))
        painter.setBrush(QColor(theme.WORKSPACE_BG))
        painter.drawRect(portrait)
        if not self._portrait.isNull():
            draw_pixmap_cover(painter, portrait, self._portrait)

        _draw_pixel_text(
            painter,
            QPointF(rect.left() + 102, rect.top() + 15),
            self.teacher.name.upper(),
            scale=2,
            color=QColor(theme.FG if self._selected else theme.FG_DIM),
        )
        font = painter.font()
        font.setPointSize(12)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG_DIM))
        painter.drawText(
            QRectF(
                rect.left() + 102,
                rect.top() + 39,
                rect.width() - 114,
                rect.height() - 47,
            ),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            f"{self.teacher.role}\n{self.teacher.teaching_style}",
        )
        if self._selected:
            painter.setPen(QColor(self.teacher.accent))
            painter.drawText(
                QRectF(rect.right() - 52, rect.top() + 12, 40, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "主导师",
            )
        painter.end()


class _TeacherSelector(QFrame):
    def __init__(self, teacher_id: str, parent=None):
        super().__init__(parent)
        self._teacher_id = get_teacher(teacher_id).id
        self.setAccessibleName("主导师选择")
        self.setStyleSheet("background: transparent; border: none;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        self._buttons: dict[str, _TeacherChoiceButton] = {}
        for teacher in TEACHERS:
            button = _TeacherChoiceButton(teacher)
            button.clicked.connect(lambda checked=False, value=teacher.id: self.select(value))
            self._buttons[teacher.id] = button
            layout.addWidget(button, 1)
        self.select(self._teacher_id)

    def select(self, teacher_id: str) -> None:
        self._teacher_id = get_teacher(teacher_id).id
        for value, button in self._buttons.items():
            button.set_selected(value == self._teacher_id)

    def selected_teacher_id(self) -> str:
        return self._teacher_id


class _PresenceModeButton(QPushButton):
    def __init__(self, text: str, detail: str, parent=None):
        super().__init__(text, parent)
        self._detail = detail
        self.setCheckable(True)
        self.setMinimumHeight(34)
        self.setAccessibleDescription(detail)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selected(self, selected: bool) -> None:
        self.setChecked(bool(selected))
        self.setStyleSheet(
            "QPushButton {"
            f"background: {'rgba(255,255,255,7)' if selected else 'transparent'};"
            f"color: {theme.FG if selected else theme.FG_DIM};"
            f"border: 1px solid {'rgba(126,174,211,72)' if selected else 'rgba(255,255,255,14)'};"
            "padding: 6px 18px; font-size: 12px;"
            "}"
            "QPushButton:hover { background: rgba(255,255,255,5); color: #F1F4F7; }"
        )


class _PresenceSelector(QFrame):
    _MODES = (
        ("quiet", "安静", "只在连续卡住、修复完成和 Part 完成时主动出现"),
        ("standard", "标准", "在进入节点、错误、修复和 Part 完成时提供简短陪伴"),
        ("active", "主动", "增加提交确认、复习提醒和阶段回顾，不改变教学难度"),
    )

    def __init__(self, value: str, parent=None):
        super().__init__(parent)
        self._value = normalize_presence(value)
        self.setAccessibleName("导师陪伴强度")
        self.setStyleSheet("background: transparent; border: none;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._buttons: dict[str, _PresenceModeButton] = {}
        for mode, label, detail in self._MODES:
            button = _PresenceModeButton(label, detail)
            button.clicked.connect(lambda checked=False, selected=mode: self.select(selected))
            self._buttons[mode] = button
            layout.addWidget(button, 1)
        self.select(self._value)

    def select(self, value: str) -> None:
        self._value = normalize_presence(value)
        for mode, button in self._buttons.items():
            button.set_selected(mode == self._value)

    def selected_presence(self) -> str:
        return self._value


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
    if active:
        focus = QLinearGradient(rect.topLeft(), rect.topRight())
        focus.setColorAt(0.0, QColor(255, 255, 255, 0))
        focus.setColorAt(0.18, QColor(255, 255, 255, min(14, fill_alpha + 4)))
        focus.setColorAt(0.80, QColor(186, 224, 244, min(12, fill_alpha + 3)))
        focus.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(focus))
        painter.drawRect(rect.adjusted(0, 2, 0, -2))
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

    _paint_signal_pixel(
        painter,
        QPointF(rect.left() + 2.0, rect.bottom() - 1.4),
        1.7,
        QColor(186, 224, 244, max(4, signal_alpha)),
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
    """Open linear route for model connectivity."""

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self._profile = _model_link_profile(config)
        self._phase = 0.0
        self.setMinimumHeight(92)
        self.setMaximumHeight(104)
        self.setAccessibleName("模型链路信号")
        self.setToolTip("本机配置、API Key、模型服务和复盘路线的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(320, 96)

    def uses_source_ports(self) -> bool:
        return False

    def uses_linear_signal_nodes(self) -> bool:
        return True

    def uses_straight_signal_path(self) -> bool:
        return True

    def uses_model_calibration_rangefinder(self) -> bool:
        return True

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def set_config(self, config: ConfigManager) -> None:
        self._profile = _model_link_profile(config)
        self.update()

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        """Retain the visual-audit API; this route is intentionally static."""
        self._phase = phase % 1.0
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
            fill_alpha=3,
            edge_alpha=12 if self._profile["live"] else 8,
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
        baseline = QLinearGradient(rect.topLeft(), rect.topRight())
        baseline.setColorAt(0.0, QColor(255, 255, 255, 0))
        baseline.setColorAt(0.16, _alpha(_NODE_HOT, 18 if live else 10))
        baseline.setColorAt(0.78, _alpha(_NODE_MID, 12 if live else 7))
        baseline.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(QBrush(baseline), 0.52))
        painter.drawLine(
            QPointF(rect.left() + 4, rect.center().y()),
            QPointF(rect.right() - 4, rect.center().y()),
        )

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
            painter.setPen(QPen(_alpha(tone, 24 if state != "pending" else 8), 0.48))
            painter.drawLine(
                QPointF(x, rect.center().y() - 4),
                QPointF(x, rect.center().y() + 4),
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
            points.append(QPointF(x, mid))

        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 0.62))
        painter.drawPath(path)

        active_index = int(self._profile["active_index"])
        if active_index > 0:
            completed = QPainterPath(points[0])
            for point in points[1: min(active_index + 1, len(points))]:
                completed.lineTo(point)
            painter.setPen(QPen(_alpha(_NODE_HOT, 108), 0.92))
            painter.drawPath(completed)

        if self._profile["live"]:
            pulse_x = left + span * self._phase
            painter.setPen(QPen(_alpha(_NODE_HOT, 94), 0.86))
            painter.drawLine(QPointF(max(left, pulse_x - span * 0.10), mid), QPointF(pulse_x, mid))
            _paint_signal_pixel(painter, QPointF(pulse_x, mid), 3.2, _alpha(theme.FG, 92))

        for index, (node, point) in enumerate(zip(nodes, points)):
            self._paint_node(painter, point, node["state"])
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
        _paint_signal_pixel(
            painter,
            point,
            3.6 if state == "attention" else 2.8 if state == "complete" else 1.8,
            _alpha(tone, 174 if state == "attention" else 124 if state == "complete" else 48),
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
            ("密钥位置", config.api_key_storage_label()),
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
        # Keep the two-column status band legible at the smallest app window.
        self.setMinimumSize(780, 780)
        self.setObjectName("SettingsDialog")
        self.setModal(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("debrief 模型链路设置")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setStyleSheet(
            f"QDialog#SettingsDialog {{ background: {theme.WORKSPACE_BG}; color: {theme.FG}; }}"
        )
        self._cfg = config
        self._ambient_timer = QTimer(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 24)
        root.setSpacing(22)

        self._hero = _SettingsHeroPanel()
        hero_layout = QHBoxLayout(self._hero)
        hero_layout.setContentsMargins(0, 8, 0, 20)
        hero_layout.setSpacing(36)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(10)
        eyebrow = _PixelLabel("MODEL LINK", scale=3, color=theme.FG)
        copy.addWidget(eyebrow)
        self._title = QLabel("把模型链路接到本机项目")
        self._title.setWordWrap(True)
        self._title.setStyleSheet(
            f"color: {theme.FG}; font-size: 22px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        copy.addWidget(self._title)
        desc = QLabel(
            f"API Key 由{config.api_key_storage_label()}保管；模型名称和路由参数留在本机。"
            "debrief 用这条链路编排复盘路线、校验练习，并复盘当前代码证据。"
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
        source_nodes.setSpacing(12)
        for index, node in enumerate(self._source_nodes):
            source_nodes.addWidget(node)
            if index < len(self._source_nodes) - 1:
                divider = QLabel("/")
                divider.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 10px;")
                source_nodes.addWidget(divider)
        source_nodes.addStretch(1)
        copy.addLayout(source_nodes)
        hero_layout.addLayout(copy, 3)

        summary = _ConnectionSummary(config)
        summary.setMinimumWidth(320)
        hero_layout.addWidget(summary, 2)
        self._summary = summary
        root.addWidget(self._hero)

        self._form_panel = _SettingsFormPanel()
        form_wrap = QVBoxLayout(self._form_panel)
        form_wrap.setContentsMargins(0, 18, 0, 0)
        form_wrap.setSpacing(14)

        section_head = QHBoxLayout()
        section_head.setContentsMargins(0, 0, 0, 0)
        section_head.setSpacing(10)
        section_title = QLabel("模型服务")
        section_title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        section_head.addWidget(section_title)
        section_head.addWidget(_PixelLabel("LOCAL ROUTER", scale=1, color=_NODE_DIM))
        section_head.addStretch(1)
        self._choose_model_btn = QPushButton("选择大模型  →")
        self._choose_model_btn.setAccessibleName("打开选择大模型页面")
        self._choose_model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._choose_model_btn.setStyleSheet(
            f"QPushButton {{ color: {theme.FG_DIM}; background: transparent; border: none; "
            f"border-bottom: 1px solid {theme.BORDER}; padding: 5px 8px; font-size: 11px; }}"
            f"QPushButton:hover, QPushButton:focus {{ color: {theme.FG}; "
            f"border-bottom-color: {theme.FOCUS_RING}; }}"
        )
        self._choose_model_btn.clicked.connect(self._open_model_picker)
        section_head.addWidget(self._choose_model_btn)
        form_wrap.addLayout(section_head)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(18)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)

        self._model = _SettingsField(str(config.get("model", "")))
        self._model.setAccessibleName("模型名称")
        self._api_key = _SettingsField(str(config.get("api_key", "")), secret=True)
        self._api_key.setAccessibleName("API Key")
        storage_label = config.api_key_storage_label()
        self._api_key.setAccessibleDescription(f"保存在{storage_label}")
        self._api_key.setToolTip(f"保存在{storage_label}")
        self._api_base = _SettingsField(str(config.get("api_base", "")))
        self._api_base.setAccessibleName("API Base")
        self._max_tokens = _SettingsField(str(config.get("max_tokens", 2048)))
        self._max_tokens.setAccessibleName("最大输出 token")
        self._temperature = _SettingsField(str(config.get("temperature", 0.3)))
        self._temperature.setAccessibleName("温度")
        self._provider_id = str(config.get("provider", "auto") or "auto")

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

        teacher_head = QHBoxLayout()
        teacher_head.setContentsMargins(0, 0, 0, 0)
        teacher_title = QLabel("主导师")
        teacher_title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 650; "
            f"font-family: {theme.FONT_UI}; background: transparent;"
        )
        teacher_head.addWidget(teacher_title)
        teacher_head.addWidget(_PixelLabel("TEACHING VOICE", scale=1, color=_NODE_DIM))
        teacher_head.addStretch(1)
        teacher_hint = QLabel("设置中可随时切换")
        teacher_hint.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;"
        )
        teacher_head.addWidget(teacher_hint)
        root.addLayout(teacher_head)
        self._teacher_selector = _TeacherSelector(str(config.get("teacher_id", "mira")))
        root.addWidget(self._teacher_selector)

        presence_head = QHBoxLayout()
        presence_head.setContentsMargins(0, 2, 0, 0)
        presence_title = QLabel("陪伴强度")
        presence_title.setStyleSheet(
            f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;"
        )
        presence_head.addWidget(presence_title)
        presence_head.addStretch(1)
        presence_hint = QLabel("只改变出现频率，不改变评分")
        presence_hint.setStyleSheet(
            f"color: {theme.FG_FAINT}; font-size: 10px; background: transparent;"
        )
        presence_head.addWidget(presence_hint)
        root.addLayout(presence_head)
        self._presence_selector = _PresenceSelector(
            str(config.get("teacher_presence", "standard"))
        )
        root.addWidget(self._presence_selector)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        self._save_hint = QLabel("保存后立即更新当前会话的模型路由。")
        self._save_hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
        actions.addWidget(self._save_hint, 1)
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
        return False

    def uses_twinkling_star_specks(self) -> bool:
        return False

    def uses_rotating_wire_geometry(self) -> bool:
        return False

    def showEvent(self, event):  # noqa: N802 - Qt override
        super().showEvent(event)
        QTimer.singleShot(0, self._reset_initial_field_view)

    def _reset_initial_field_view(self) -> None:
        for field in (
            self._model,
            self._api_key,
            self._api_base,
            self._max_tokens,
            self._temperature,
        ):
            field.deselect()
            field.setCursorPosition(0)
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def hideEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):  # noqa: N802 - Qt override
        if self._ambient_timer.isActive():
            self._ambient_timer.stop()
        super().closeEvent(event)

    def set_animation_phase(self, phase: float) -> None:
        phase = float(phase or 0.0) % 1.0
        signal = getattr(getattr(self, "_summary", None), "_signal", None)
        if signal is not None and hasattr(signal, "set_animation_phase"):
            signal.set_animation_phase(phase)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.WORKSPACE_BG))
        content = rect.adjusted(24, 22, -24, -22)
        wash = QLinearGradient(content.topLeft(), content.topRight())
        wash.setColorAt(0.0, QColor(140, 183, 210, 0))
        wash.setColorAt(0.62, QColor(140, 183, 210, 7))
        wash.setColorAt(1.0, QColor(140, 183, 210, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(wash))
        painter.drawRect(QRectF(content.left(), content.top(), content.width(), 92))

        top_trace = QLinearGradient(QPointF(content.left(), content.top()), QPointF(content.right(), content.top()))
        top_trace.setColorAt(0.0, QColor(255, 255, 255, 0))
        top_trace.setColorAt(0.32, QColor(255, 255, 255, 14))
        top_trace.setColorAt(0.72, QColor(140, 183, 210, 11))
        top_trace.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QBrush(top_trace), 0.62))
        painter.drawLine(content.topLeft(), content.topRight())
        painter.end()

    def _save(self) -> None:
        model = self._model.text().strip()
        api_key = self._api_key.text().strip()
        api_base = self._api_base.text().strip()
        if api_base:
            try:
                validate_api_base(api_base)
            except ModelDiscoveryError as exc:
                self._save_hint.setText(str(exc))
                self._api_base.setFocus(Qt.FocusReason.OtherFocusReason)
                return
        elif model or api_key:
            self._save_hint.setText("模型链路尚未完成，请补充 API Base，或清空模型连接信息后只保存教师设置")
            self._api_base.setFocus(Qt.FocusReason.OtherFocusReason)
            return
        self._cfg.update({
            "provider": self._provider_id,
            "model": model,
            "api_key": api_key,
            "api_base": api_base,
            "max_tokens": self._max_tokens.text().strip(),
            "temperature": self._temperature.text().strip(),
            "teacher_id": self._teacher_selector.selected_teacher_id(),
            "teacher_presence": self._presence_selector.selected_presence(),
        })
        self.accept()

    def _open_model_picker(self) -> None:
        picker = ModelPickerDialog(
            {
                "provider": self._provider_id,
                "model": self._model.text().strip(),
                "api_key": self._api_key.text().strip(),
                "api_base": self._api_base.text().strip(),
            },
            self,
        )
        try:
            if picker.exec() != QDialog.DialogCode.Accepted:
                return
            selected = picker.selected_values()
            self._provider_id = selected["provider"]
            self._model.setText(selected["model"])
            self._api_key.setText(selected["api_key"])
            self._api_base.setText(selected["api_base"])
        finally:
            picker.deleteLater()

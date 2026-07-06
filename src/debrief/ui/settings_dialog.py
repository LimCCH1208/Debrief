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


_NODE_DIM = "#777F89"
_NODE_MID = "#B7BFC8"
_NODE_HOT = "#F2F5F8"

class _SettingsPill(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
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

        painter.fillRect(
            rect.adjusted(1, 1, -1, -1),
            QColor(255, 255, 255, 18 if pressed else 12 if engaged else 7 if enabled else 3),
        )
        _paint_corner_frame(painter, rect, alpha=58 if engaged else 32 if enabled else 13, corner=11.0)
        _paint_top_signal(painter, rect, alpha=28 if engaged else 15 if enabled else 6)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT, 104 if engaged else 58 if enabled else 18))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 7, 1.6, rect.height() - 14))

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(QPointF(node.x() + 1.2, node.y() + 1.8), 8.6, 8.6)
        painter.setPen(QPen(_alpha(_NODE_HOT, 116 if enabled else 38), 1.0))
        painter.setBrush(_alpha(_NODE_HOT, 24 if enabled else 8))
        painter.drawEllipse(node, 7.0, 7.0)
        self._paint_check(painter, node, enabled)

        code = "OK"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_HOT, 74 if enabled else 28),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(theme.FG if enabled else theme.FG_FAINT))
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 12, rect.width() - 44, rect.height() - 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.end()

    def _paint_check(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_HOT, 138 if enabled else 42), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(center.x() - 3.6, center.y() + 0.2)
        path.lineTo(center.x() - 1.0, center.y() + 3.0)
        path.lineTo(center.x() + 4.0, center.y() - 3.4)
        painter.drawPath(path)
        painter.restore()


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

        painter.fillRect(
            rect.adjusted(1, 1, -1, -1),
            QColor(255, 255, 255, 14 if pressed else 9 if engaged else 5 if enabled else 2),
        )
        _paint_corner_frame(painter, rect, alpha=48 if engaged else 26 if enabled else 10, corner=11.0)
        _paint_top_signal(painter, rect, alpha=22 if engaged else 11 if enabled else 5)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_MID, 86 if engaged else 38 if enabled else 14))
        painter.drawRect(QRectF(rect.left() + 1, rect.top() + 7, 1.6, rect.height() - 14))

        node = QPointF(rect.left() + 18, rect.center().y())
        painter.setBrush(QColor(0, 0, 0, 54))
        painter.drawEllipse(QPointF(node.x() + 1.1, node.y() + 1.7), 8.0, 8.0)
        painter.setPen(QPen(_alpha(_NODE_MID, 108 if enabled else 36), 1.0))
        painter.setBrush(_alpha(_NODE_MID, 18 if enabled else 7))
        painter.drawEllipse(node, 6.4, 6.4)
        self._paint_cancel(painter, node, enabled)

        code = "CANCEL" if enabled else "WAIT"
        pixel = _pixel_text_size(code, scale=1)
        _draw_pixel_text(
            painter,
            QPointF(rect.right() - pixel.width() - 9, rect.top() + 7),
            code,
            scale=1,
            color=_alpha(_NODE_DIM, 152 if enabled else 70),
        )

        font = painter.font()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(_NODE_HOT if engaged else _NODE_MID if enabled else theme.FG_FAINT))
        text_width = max(28, int(rect.width() - pixel.width() - 46))
        label = painter.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, text_width
        )
        painter.drawText(
            QRectF(rect.left() + 34, rect.top() + 12, text_width, rect.height() - 13),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )
        painter.end()

    def _paint_cancel(self, painter: QPainter, center: QPointF, enabled: bool) -> None:
        painter.save()
        pen = QPen(_alpha(_NODE_MID, 128 if enabled else 42), 1.1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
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
    """Material input slot for the local model trust form."""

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
        self.setAccessibleName(f"{label}输入材料槽")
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

        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(255, 255, 255, 10 if filled else 5))
        _paint_corner_frame(painter, rect, alpha=38 if filled else 18, corner=10.0)
        _paint_top_signal(painter, rect, alpha=22 if filled else 10)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_HOT if filled else _NODE_DIM, 118 if filled else 54))
        painter.drawRect(QRectF(rect.left() + 2, rect.top() + 8, 1.6, rect.height() - 16))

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
            radius = 2.7 if active else 2.1
            node = QLinearGradient(
                QPointF(point.x() - radius, point.y() - radius),
                QPointF(point.x() + radius, point.y() + radius),
            )
            node.setColorAt(0.0, QColor(255, 255, 255, 44 if active else 22))
            node.setColorAt(0.5, _alpha(_NODE_HOT if filled else _NODE_MID, tone_alpha if active else 36))
            node.setColorAt(1.0, QColor(0, 0, 0, 52))
            painter.setPen(QPen(_alpha(_NODE_MID, tone_alpha if active else 38), 0.8))
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)


class _SettingsHeroPanel(QFrame):
    """Dark vector shell for the local model route."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SettingsHero")
        self.setStyleSheet("QFrame#SettingsHero { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(255, 255, 255, 6))
        _paint_corner_frame(painter, rect, alpha=20, corner=16.0)
        _paint_top_signal(painter, rect, alpha=24)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_alpha(_NODE_MID, 30), 1))
        painter.drawLine(QPointF(rect.left() + 14, rect.top() + 14), QPointF(rect.right() - 14, rect.top() + 14))
        painter.setPen(QPen(_alpha(_NODE_DIM, 18), 1))
        for offset in (0.25, 0.58, 0.84):
            x = rect.left() + rect.width() * offset
            painter.drawLine(QPointF(x, rect.top() + 14), QPointF(x + 22, rect.bottom() - 16))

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
        self.setObjectName("SettingsFormPanel")
        self.setAccessibleName("模型服务表单")
        self.setAccessibleDescription("模型名称、API Key、API Base 和生成参数保存在本机配置中")
        self.setStyleSheet("QFrame#SettingsFormPanel { background: transparent; border: none; }")

    def paintEvent(self, event):  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(255, 255, 255, 5))
        _paint_corner_frame(painter, rect, alpha=18, corner=16.0)
        _paint_top_signal(painter, rect, alpha=26)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(_NODE_DIM, 32))
        for x in range(int(rect.left() + 15), int(rect.right() - 15), 22):
            painter.drawRect(x, int(rect.bottom() - 13), 1, 1)
        painter.end()


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


def _paint_corner_frame(
    painter: QPainter,
    rect: QRectF,
    *,
    alpha: int = 20,
    corner: float = 14.0,
) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.72))
    painter.drawLine(QPointF(rect.left(), rect.top() + corner), QPointF(rect.left(), rect.top()))
    painter.drawLine(QPointF(rect.left(), rect.top()), QPointF(rect.left() + corner, rect.top()))
    painter.drawLine(QPointF(rect.right() - corner, rect.top()), QPointF(rect.right(), rect.top()))
    painter.drawLine(QPointF(rect.right(), rect.top()), QPointF(rect.right(), rect.top() + corner))
    painter.drawLine(QPointF(rect.left(), rect.bottom() - corner), QPointF(rect.left(), rect.bottom()))
    painter.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.left() + corner, rect.bottom()))
    painter.drawLine(QPointF(rect.right() - corner, rect.bottom()), QPointF(rect.right(), rect.bottom()))
    painter.drawLine(QPointF(rect.right(), rect.bottom() - corner), QPointF(rect.right(), rect.bottom()))


def _paint_top_signal(painter: QPainter, rect: QRectF, *, alpha: int = 34) -> None:
    signal = QLinearGradient(
        QPointF(rect.left() + 18, rect.top() + 1.2),
        QPointF(rect.right() - 18, rect.top() + 1.2),
    )
    signal.setColorAt(0.0, QColor(255, 255, 255, 0))
    signal.setColorAt(0.34, QColor(255, 255, 255, alpha))
    signal.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setPen(QPen(QBrush(signal), 0.72))
    painter.drawLine(QPointF(rect.left() + 18, rect.top() + 1.2), QPointF(rect.right() - 18, rect.top() + 1.2))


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
        return "需要 API Key", "课程生成、判题和代码复盘会在保存后启用", _NODE_MID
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
        detail = "本机配置、密钥、模型服务与课程生成已形成完整回路"
        active_index = 3
    elif missing_key:
        state = "missing_key"
        title = "密钥节点未接入"
        detail = "API Key 保存后，模型服务和课程生成会接入复盘链路"
        active_index = 1
    else:
        state = "incomplete"
        title = "模型节点待校准"
        detail = "补齐模型名称和 API Base 后，课程生成链路才会闭合"
        active_index = 2
    node_states = []
    labels = ["本机", "密钥", "模型", "课程"]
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
        self.setToolTip("本机配置、API Key、模型服务和课程生成的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(320, 96)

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

        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor(255, 255, 255, 5))
        _paint_corner_frame(painter, rect, alpha=20, corner=12.0)
        _paint_top_signal(painter, rect, alpha=25 if self._profile["live"] else 14)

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
        self._paint_path(painter, plot)
        painter.end()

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
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(theme.FG, 92))
            painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.6, 2.6)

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
        radius = 7.4 if state == "attention" else 6.4
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 50))
        painter.drawEllipse(QPointF(point.x() + 1.4, point.y() + 2.0), radius + 3, radius + 3)

        node_material = QLinearGradient(
            QPointF(point.x() - radius, point.y() - radius),
            QPointF(point.x() + radius, point.y() + radius),
        )
        node_material.setColorAt(0.0, QColor(255, 255, 255, 50 if state != "pending" else 26))
        node_material.setColorAt(0.48, _alpha(tone, 124 if state != "pending" else 58))
        node_material.setColorAt(1.0, QColor(0, 0, 0, 70))
        painter.setBrush(QBrush(node_material))
        painter.setPen(QPen(_alpha(tone, 132), 1))
        painter.drawEllipse(point, radius, radius)
        if state == "attention":
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_alpha(_NODE_HOT, 62), 1))
            painter.drawRect(QRectF(point.x() - radius - 3, point.y() - radius - 3, (radius + 3) * 2, (radius + 3) * 2))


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
            ("使用范围", "课程生成 / 判题 / 代码复盘"),
            ("数据边界", "密钥留在本机配置文件"),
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
            f"QDialog#SettingsDialog {{ background: #000000; color: {theme.FG}; }}"
        )
        self._cfg = config

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 18)
        root.setSpacing(14)

        hero = _SettingsHeroPanel()
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(18, 16, 18, 16)
        hero_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        eyebrow = _PixelLabel("MODEL LINK", scale=2, color=_NODE_DIM)
        copy.addWidget(eyebrow)
        title = QLabel("把 AI 老师接到本机项目")
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color: {theme.FG}; font-size: 20px; font-weight: 750; "
            f"background: transparent;"
        )
        copy.addWidget(title)
        desc = QLabel(
            "API key 只写入本机 config.json。debrief 会用这条链路生成课程、判题、复盘代码上下文。"
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
        copy.addWidget(desc)
        pills = QHBoxLayout()
        pills.setContentsMargins(0, 0, 0, 0)
        pills.setSpacing(7)
        pills.addWidget(_SettingsPill("本机保存", tone="accent"))
        pills.addWidget(_SettingsPill("可换服务商"))
        pills.addWidget(_SettingsPill("影响课程生成", tone="risk"))
        pills.addStretch(1)
        copy.addLayout(pills)
        hero_layout.addLayout(copy, 3)

        summary = _ConnectionSummary(config)
        summary.setMinimumWidth(300)
        hero_layout.addWidget(summary, 2)
        root.addWidget(hero)

        form_panel = _SettingsFormPanel()
        form_wrap = QVBoxLayout(form_panel)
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
        root.addWidget(form_panel)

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

    def paintEvent(self, event):  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(0, 0, 0))

        content = rect.adjusted(18, 18, -18, -18)
        painter.setPen(QPen(QColor(255, 255, 255, 10), 1))
        for x in range(int(content.left()), int(content.right()), 34):
            for y in range(int(content.top()), int(content.bottom()), 34):
                if (x * 3 + y * 5) % 19 == 0:
                    painter.drawPoint(QPointF(x, y))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 12), 0.72))
        painter.drawLine(QPointF(content.left(), content.top()), QPointF(content.left() + 54, content.top()))
        painter.drawLine(QPointF(content.left(), content.top()), QPointF(content.left(), content.top() + 54))
        painter.drawLine(QPointF(content.right() - 54, content.top()), QPointF(content.right(), content.top()))
        painter.drawLine(QPointF(content.right(), content.top()), QPointF(content.right(), content.top() + 54))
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

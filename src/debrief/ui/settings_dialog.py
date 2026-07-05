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
from .icon_loader import load_icon


class _SettingsPill(QLabel):
    def __init__(self, text: str, *, tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        color = {
            "accent": theme.ACCENT,
            "risk": theme.DEBT_RISK,
        }.get(tone, theme.FG_DIM)
        bg = {
            "accent": theme.ACCENT_SOFT,
            "risk": "rgba(182,168,137,20)",
        }.get(tone, "rgba(255,255,255,18)")
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: {bg}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 4px 9px; "
            f"font-size: 11px; }}"
        )


class _SettingsField(QLineEdit):
    def __init__(self, value: str, *, secret: bool = False, parent=None):
        super().__init__(value, parent)
        if secret:
            self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setMinimumHeight(34)
        self.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {theme.FG}; "
            f"border: none; padding: 6px 8px; "
            f"font-family: {theme.FONT_UI}; }}"
            "QLineEdit:focus { border: none; }"
            f"QLineEdit:disabled {{ color: {theme.FG_FAINT}; }}"
        )


class _SettingsFieldSlot(QFrame):
    """Material input slot for the local model trust form."""

    def __init__(self, label: str, field: _SettingsField, *, tone: str, secret: bool = False, parent=None):
        super().__init__(parent)
        self._label = label
        self._field = field
        self._tone = tone
        self._secret = secret
        self.setAccessibleName(f"{label}输入材料槽")
        self.setMinimumHeight(44)
        self.setStyleSheet("background: transparent; border: none;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 46, 4)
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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 9 if filled else 6))
        material.setColorAt(0.45, _alpha(self._tone, 20 if filled else 10))
        material.setColorAt(1.0, QColor(0, 0, 0, 28))
        painter.setPen(QPen(_alpha(self._tone, 78 if filled else 32), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_alpha(self._tone, 118 if filled else 54))
        painter.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + 8, 2.2, rect.height() - 16), 1.1, 1.1)

        if rect.width() >= 190:
            self._paint_field_glyph(painter, rect.adjusted(rect.width() - 42, 8, -12, -8), filled)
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
        painter.setPen(QPen(_alpha(self._tone, 36 if filled else 18), 1.0))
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
            node.setColorAt(0.5, _alpha(self._tone, tone_alpha if active else 36))
            node.setColorAt(1.0, QColor(0, 0, 0, 52))
            painter.setPen(QPen(_alpha(self._tone, tone_alpha if active else 38), 0.8))
            painter.setBrush(QBrush(node))
            painter.drawEllipse(point, radius, radius)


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

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 48))
        painter.drawRoundedRect(rect.adjusted(0, 1.6, 0, 1.6), theme.RADIUS_LG, theme.RADIUS_LG)

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(theme.BG_ELEVATED))
        material.setColorAt(0.5, QColor(theme.BG_SURFACE))
        material.setColorAt(1.0, QColor(theme.BG_PANEL))
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        rim = QLinearGradient(rect.topLeft(), QPointF(rect.right(), rect.top()))
        rim.setColorAt(0.0, _alpha(theme.ACCENT, 44))
        rim.setColorAt(0.5, QColor(255, 255, 255, 16))
        rim.setColorAt(1.0, _alpha(theme.ACCENT, 0))
        painter.setPen(QPen(QBrush(rim), 1.0))
        painter.drawLine(QPointF(rect.left() + 10, rect.top() + 1), QPointF(rect.right() - 10, rect.top() + 1))
        painter.end()


def _alpha(color: str | QColor, value: int) -> QColor:
    qcolor = QColor(color)
    qcolor.setAlpha(max(0, min(255, value)))
    return qcolor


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
        return "需要 API Key", "课程生成、判题和代码复盘会在保存后启用", theme.DEBT_RISK
    if model and api_base:
        return "模型链路已就绪", f"{model} · {_mask_secret(api_key)}", theme.STATUS_MASTERED
    return "链路信息不完整", "补齐模型名称和 API Base 后再保存", theme.DEBT_RISK


def _short_path(value: object, limit: int = 42) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    filename = text.rsplit("/", 1)[-1]
    if len(filename) + 2 >= limit:
        return "…" + filename[-(limit - 1):]
    prefix_len = max(4, limit - len(filename) - 3)
    return f"{text[:prefix_len]}…/{filename}"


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
        self.setMinimumHeight(112)
        self.setMaximumHeight(126)
        self.setAccessibleName("模型链路信号")
        self.setToolTip("本机配置、API Key、模型服务和课程生成的接入状态")
        self.setStyleSheet("background: transparent;")

    def sizeHint(self) -> QSize:
        return QSize(320, 118)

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

        material = QLinearGradient(rect.topLeft(), rect.bottomRight())
        material.setColorAt(0.0, QColor(255, 255, 255, 8))
        material.setColorAt(0.45, _alpha(theme.DEBT_PRIMARY, 16))
        material.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QBrush(material))
        painter.drawRoundedRect(rect, theme.RADIUS_LG, theme.RADIUS_LG)

        title_font = QFont()
        title_font.setPointSize(8)
        title_font.setBold(True)
        painter.setFont(title_font)
        tone = theme.STATUS_MASTERED if self._profile["state"] == "ready" else theme.DEBT_RISK
        painter.setPen(QPen(QColor(tone)))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 10, rect.width() - 24, 13),
            Qt.AlignmentFlag.AlignLeft,
            self._profile["title"],
        )

        meta_font = QFont()
        meta_font.setPointSize(7)
        painter.setFont(meta_font)
        painter.setPen(QPen(QColor(theme.FG_FAINT)))
        painter.drawText(
            QRectF(rect.left() + 12, rect.top() + 25, rect.width() - 24, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            self._profile["detail"],
        )

        plot = QRectF(rect.left() + 14, rect.top() + 55, rect.width() - 28, rect.height() - 64)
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
            painter.setPen(QPen(_alpha(theme.STATUS_MASTERED, 92), 2.0))
            painter.drawPath(completed)

        if self._profile["live"]:
            pulse_x = left + span * self._phase
            segment = min(len(points) - 2, max(0, int(self._phase * (len(points) - 1))))
            start = points[segment]
            end = points[segment + 1]
            local = (pulse_x - start.x()) / max(1.0, end.x() - start.x())
            pulse_y = start.y() + (end.y() - start.y()) * max(0.0, min(1.0, local))
            painter.setPen(QPen(_alpha(theme.ACCENT, 86), 1.7))
            painter.drawLine(QPointF(max(left, pulse_x - span * 0.10), pulse_y), QPointF(pulse_x, pulse_y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_alpha(theme.FG, 92))
            painter.drawEllipse(QPointF(pulse_x, pulse_y), 2.6, 2.6)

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
            "complete": theme.STATUS_MASTERED,
            "attention": theme.DEBT_RISK,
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


class _ConnectionSummary(QFrame):
    """Quiet system-style summary for model connectivity."""

    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self.setObjectName("ConnectionSummary")
        self.setAccessibleName("模型链路状态")
        self.setStyleSheet("QFrame#ConnectionSummary { background: transparent; border: none; }")

        state, detail, tone = _connection_state(config)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(9)

        self._signal = _ModelLinkSignal(config)
        root.addWidget(self._signal)

        status = QLabel(state)
        status.setStyleSheet(
            f"background: transparent; color: {tone}; "
            f"font-size: 13px; font-weight: 750;"
        )
        root.addWidget(status)

        sub = QLabel(detail)
        sub.setWordWrap(True)
        sub.setStyleSheet(f"background: transparent; color: {theme.FG_DIM}; font-size: 12px;")
        root.addWidget(sub)

        rows = [
            ("保存位置", _short_path(config.path)),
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
        self.setStyleSheet(
            f"QDialog#SettingsDialog {{ background: {theme.BG}; color: {theme.FG}; }}"
        )
        self._cfg = config

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 18)
        root.setSpacing(14)

        hero = QFrame()
        hero.setObjectName("SettingsHero")
        hero.setStyleSheet(
            f"QFrame#SettingsHero {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(18, 16, 18, 16)
        hero_layout.setSpacing(18)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(8)
        eyebrow = QLabel("模型链路")
        eyebrow.setStyleSheet(
            f"color: {theme.ACCENT}; font-size: 11px; font-weight: 750; "
            f"background: transparent;"
        )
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

        section_title = QLabel("模型服务")
        section_title.setStyleSheet(
            f"color: {theme.FG}; font-size: 14px; font-weight: 700; "
            f"background: transparent; border-left: 3px solid {theme.ACCENT}; "
            f"padding-left: 10px;"
        )
        form_wrap.addWidget(section_title)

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
            ("模型", self._model, theme.ACCENT, False),
            ("API Key", self._api_key, theme.DEBT_RISK, True),
            ("API Base", self._api_base, theme.ACCENT_CYAN, False),
            ("最大 Tokens", self._max_tokens, theme.ACCENT_LILAC, False),
            ("温度", self._temperature, theme.ACCENT_MINT, False),
        ]
        self._field_slots: list[_SettingsFieldSlot] = []
        for label_text, field, tone, secret in rows:
            label = QLabel(label_text)
            label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
            slot = _SettingsFieldSlot(label_text, field, tone=tone, secret=secret)
            self._field_slots.append(slot)
            form.addRow(label, slot)
        form_wrap.addLayout(form)
        root.addWidget(form_panel)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("保存后立即更新当前会话的模型路由。")
        hint.setStyleSheet(f"color: {theme.FG_FAINT}; font-size: 11px; background: transparent;")
        actions.addWidget(hint, 1)
        cancel = QPushButton("取消")
        cancel.setAccessibleName("取消设置")
        cancel.setStyleSheet(theme.SECONDARY_BTN_QSS)
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        save = QPushButton("保存")
        save.setAccessibleName("保存设置")
        try:
            save.setIcon(load_icon("check-circle", 14, "white"))
        except Exception:
            pass
        save.setStyleSheet(theme.PRIMARY_BTN_QSS)
        save.clicked.connect(self._save)
        actions.addWidget(save)
        root.addLayout(actions)

    def _save(self) -> None:
        self._cfg.update({
            "model": self._model.text().strip(),
            "api_key": self._api_key.text().strip(),
            "api_base": self._api_base.text().strip(),
            "max_tokens": self._max_tokens.text().strip(),
            "temperature": self._temperature.text().strip(),
        })
        self.accept()

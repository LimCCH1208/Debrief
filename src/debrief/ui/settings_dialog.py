"""Local model configuration dialog."""
from __future__ import annotations

from PySide6.QtCore import Qt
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
        self.setMinimumHeight(36)
        self.setStyleSheet(
            f"QLineEdit {{ background: {theme.BG_EDITOR}; color: {theme.FG}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; padding: 8px 10px; "
            f"font-family: {theme.FONT_UI}; }}"
            f"QLineEdit:focus {{ border: 1px solid {theme.FOCUS_RING}; }}"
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

        form_panel = QFrame()
        form_panel.setObjectName("SettingsFormPanel")
        form_panel.setStyleSheet(
            f"QFrame#SettingsFormPanel {{ background: {theme.BG_SURFACE}; "
            f"border: 1px solid {theme.BORDER_SOFT}; "
            f"border-radius: {theme.RADIUS_LG}px; }}"
        )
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
            ("模型", self._model),
            ("API Key", self._api_key),
            ("API Base", self._api_base),
            ("最大 Tokens", self._max_tokens),
            ("温度", self._temperature),
        ]
        for label_text, field in rows:
            label = QLabel(label_text)
            label.setStyleSheet(f"color: {theme.FG_DIM}; font-size: 12px; background: transparent;")
            form.addRow(label, field)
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

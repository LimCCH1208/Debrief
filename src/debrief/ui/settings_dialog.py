"""Local model configuration dialog."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout,
)

from ..data.config_store import ConfigManager
from . import theme
from .debt_map import DebtMapWidget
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

        map_widget = DebtMapWidget(
            {"path": 3, "concept": 4, "test": 2, "arch": 3, "dep": 5},
            compact=False,
        )
        map_widget.setMinimumWidth(310)
        map_widget.setAccessibleName("模型链路知识负债星图")
        hero_layout.addWidget(map_widget, 2)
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

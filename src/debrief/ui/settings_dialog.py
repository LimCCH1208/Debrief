"""API key + model 一次性配置。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout,
)

from ..data.config_store import ConfigManager


class SettingsDialog(QDialog):
    def __init__(self, config: ConfigManager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("debrief 设置")
        self.setMinimumWidth(480)
        self._cfg = config

        intro = QLabel(
            "debrief 不存你的 API key，只在本机 config.json 写一次。\n"
            "默认走 dmxapi 中转商（中国可直连），也可换 OpenAI/Anthropic/Gemini 任意 provider。"
        )
        intro.setWordWrap(True)

        form = QFormLayout()
        form.setSpacing(8)

        self._model = QLineEdit(str(config.get("model", "")))
        self._api_key = QLineEdit(str(config.get("api_key", "")))
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_base = QLineEdit(str(config.get("api_base", "")))
        self._max_tokens = QLineEdit(str(config.get("max_tokens", 2048)))
        self._temperature = QLineEdit(str(config.get("temperature", 0.3)))

        form.addRow("Model", self._model)
        form.addRow("API Key", self._api_key)
        form.addRow("API Base", self._api_base)
        form.addRow("Max Tokens", self._max_tokens)
        form.addRow("Temperature", self._temperature)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addWidget(intro)
        root.addLayout(form)
        root.addWidget(buttons)

    def _save(self) -> None:
        self._cfg.update({
            "model": self._model.text().strip(),
            "api_key": self._api_key.text().strip(),
            "api_base": self._api_base.text().strip(),
            "max_tokens": self._max_tokens.text().strip(),
            "temperature": self._temperature.text().strip(),
        })
        self.accept()

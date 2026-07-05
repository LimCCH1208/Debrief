from __future__ import annotations

from debrief.data.config_store import ConfigManager
from debrief.ui.settings_dialog import _connection_state, _mask_secret, _short_path


def test_settings_dialog_masks_api_key() -> None:
    assert _mask_secret("") == "未配置"
    assert _mask_secret("short") == "已保存"
    assert _mask_secret("sk-abcdef123456") == "sk-a…3456"


def test_settings_dialog_shortens_long_paths() -> None:
    path = "/Users/example/Library/Application Support/debrief/config.json"

    shortened = _short_path(path, limit=34)

    assert shortened.startswith("/Users")
    assert shortened.endswith("/config.json")
    assert "…" in shortened


def test_settings_connection_state_requires_api_key(tmp_path) -> None:
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({"api_key": ""}, save=False)

    state, detail, _tone = _connection_state(cfg)

    assert state == "需要 API Key"
    assert "保存后启用" in detail


def test_settings_connection_state_ready(tmp_path) -> None:
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/gemini-2.5-pro",
        "api_base": "https://example.test/v1",
        "api_key": "sk-abcdef123456",
    }, save=False)

    state, detail, _tone = _connection_state(cfg)

    assert state == "模型链路已就绪"
    assert "openai/gemini-2.5-pro" in detail
    assert "sk-a…3456" in detail

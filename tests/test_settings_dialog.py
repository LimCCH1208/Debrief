from __future__ import annotations

import json
from pathlib import Path

from debrief.data.config_store import ConfigManager
from debrief.ui.settings_dialog import (
    SettingsDialog,
    _SettingsCancelButton,
    _SettingsFieldSlot,
    _SettingsFormPanel,
    _SettingsHeroPanel,
    _SettingsSaveButton,
    _SettingsSourceNode,
    _ModelLinkSignal,
    _connection_state,
    _mask_secret,
    _model_link_profile,
    _short_path,
)


def test_settings_dialog_masks_api_key() -> None:
    assert _mask_secret("") == "未配置"
    assert _mask_secret("short") == "已保存"
    assert _mask_secret("sk-abcdef123456") == "sk-a…3456"


def test_settings_dialog_contains_only_model_runtime_controls(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    config = ConfigManager(tmp_path / "config.json")
    dialog = SettingsDialog(config)
    try:
        assert not hasattr(dialog, "_teacher_selector")
        assert not hasattr(dialog, "_presence_selector")
        dialog._save()
        assert config.get("teacher_id") is None
        assert config.get("teacher_presence") is None
    finally:
        dialog.close()
        app.processEvents()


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
    assert "路线编排" in detail
    assert "练习校验" in detail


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


def test_settings_model_link_profile_marks_missing_key(tmp_path) -> None:
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/gemini-2.5-pro",
        "api_base": "https://example.test/v1",
        "api_key": "",
    }, save=False)

    profile = _model_link_profile(cfg)

    assert profile["state"] == "missing_key"
    assert profile["active_index"] == 1
    assert profile["live"] is False
    assert [node["label"] for node in profile["nodes"]] == ["本机", "密钥", "模型", "复盘"]
    assert "复盘路线" in profile["detail"]
    assert [node["state"] for node in profile["nodes"]] == [
        "complete",
        "attention",
        "pending",
        "pending",
    ]


def test_settings_model_link_profile_ready_is_live(tmp_path) -> None:
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/gemini-2.5-pro",
        "api_base": "https://example.test/v1",
        "api_key": "sk-abcdef123456",
    }, save=False)

    profile = _model_link_profile(cfg)

    assert profile["state"] == "ready"
    assert profile["active_index"] == 3
    assert profile["live"] is True
    assert all(node["state"] == "complete" for node in profile["nodes"])


def test_settings_model_link_signal_respects_reduced_motion(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/gemini-2.5-pro",
        "api_base": "https://example.test/v1",
        "api_key": "sk-abcdef123456",
    }, save=False)

    app = QApplication.instance() or QApplication([])
    signal = _ModelLinkSignal(cfg)
    signal.show()
    app.processEvents()

    try:
        assert signal.accessibleName() == "模型链路信号"
        assert not signal.uses_source_ports()
        assert signal.uses_linear_signal_nodes()
        assert signal.uses_straight_signal_path()
        assert signal.uses_model_calibration_rangefinder()
        assert not signal.uses_twinkling_star_specks()
        assert not signal.uses_rotating_wire_geometry()
        assert signal._profile["live"] is True
    finally:
        signal.hide()


def test_settings_dialog_uses_source_field_slots(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/gemini-2.5-pro",
        "api_base": "https://example.test/v1",
        "api_key": "sk-abcdef123456",
    }, save=False)

    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(cfg)
    rejected: list[bool] = []
    dialog.rejected.connect(lambda: rejected.append(True))
    dialog.show()
    app.processEvents()

    try:
        assert len(dialog._field_slots) == 5
        assert dialog._title.property("debriefPixelTitle") is not True
        assert dialog.uses_settings_black_field()
        assert not dialog.uses_settings_motion_accents()
        assert not dialog.uses_twinkling_star_specks()
        assert not dialog.uses_rotating_wire_geometry()
        assert not dialog._ambient_timer.isActive()
        assert isinstance(dialog._hero, _SettingsHeroPanel)
        assert dialog._hero.uses_open_band()
        assert not dialog._hero.uses_motion_accents()
        assert not dialog._hero.uses_twinkling_star_specks()
        assert not dialog._hero.uses_rotating_wire_geometry()
        assert isinstance(dialog._form_panel, _SettingsFormPanel)
        assert dialog._form_panel.uses_open_parameter_table()
        assert not dialog._form_panel.uses_motion_accents()
        assert not dialog._form_panel.uses_twinkling_star_specks()
        assert not dialog._form_panel.uses_rotating_wire_geometry()
        dialog.set_animation_phase(0.37)
        assert dialog._hero._phase == 0.0
        assert dialog._form_panel._phase == 0.0
        assert dialog._summary._signal._phase == 0.37
        assert dialog._summary._signal.uses_model_calibration_rangefinder()
        assert dialog._summary._signal.uses_linear_signal_nodes()
        assert dialog._summary._signal.uses_straight_signal_path()
        assert not dialog._summary._signal.uses_twinkling_star_specks()
        assert not dialog._summary._signal.uses_rotating_wire_geometry()
        assert all(isinstance(slot, _SettingsFieldSlot) for slot in dialog._field_slots)
        assert dialog._choose_model_btn.accessibleName() == "打开选择大模型页面"
        assert "border-bottom" in dialog._choose_model_btn.styleSheet()
        assert all(not slot.uses_source_ports() for slot in dialog._field_slots)
        assert all(slot.uses_open_parameter_row() for slot in dialog._field_slots)
        assert dialog._field_slots[0].accessibleName() == "模型输入源槽"
        assert dialog._field_slots[0].accessibleDescription() == "模型字段已填写"
        assert dialog._field_slots[1].accessibleName() == "API Key输入源槽"
        assert dialog._field_slots[1].accessibleDescription() == "API Key字段已填写，内容隐藏"
        assert dialog._api_key.accessibleDescription() == "保存在仅当前会话"
        assert len(dialog._source_nodes) == 3
        assert all(isinstance(node, _SettingsSourceNode) for node in dialog._source_nodes)
        assert all(node.uses_source_ports() for node in dialog._source_nodes)
        assert [node.accessibleName() for node in dialog._source_nodes] == [
            "设置源节点: 本机保存",
            "设置源节点: 可换服务商",
            "设置源节点: 驱动复盘路线",
        ]

        dialog._api_key.clear()
        app.processEvents()
        assert dialog._field_slots[1].accessibleDescription() == "API Key字段未填写"
        assert isinstance(dialog._save_btn, _SettingsSaveButton)
        assert dialog._save_btn.accessibleName() == "保存设置"
        assert not dialog._save_btn.uses_source_port()
        assert dialog._save_btn.uses_unboxed_command_glyph()
        assert "#FFFFFF" not in dialog._save_btn.styleSheet()
        assert "#101113" not in dialog._save_btn.styleSheet()
        assert isinstance(dialog._cancel_btn, _SettingsCancelButton)
        assert dialog._cancel_btn.accessibleName() == "取消设置"
        assert not dialog._cancel_btn.uses_source_port()
        assert dialog._cancel_btn.uses_unboxed_command_glyph()
        assert "rgba(255,255,255,6)" not in dialog._cancel_btn.styleSheet()
        assert "border: 1px solid" not in dialog._cancel_btn.styleSheet()

        dialog._cancel_btn.click()
        assert rejected == [True]
    finally:
        dialog.close()


def test_settings_dialog_keeps_verified_minimum_composition(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication, QFormLayout

    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(ConfigManager(tmp_path / "config.json"))
    dialog.resize(640, 480)
    dialog.show()
    app.processEvents()

    try:
        assert dialog.width() >= 780
        assert dialog.height() >= 650
        form = dialog._form_panel.layout().itemAt(1).layout()
        assert isinstance(form, QFormLayout)
        assert form.fieldGrowthPolicy() == QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        assert form.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows
        title_top_left = dialog._title.mapTo(dialog, QPoint(0, 0))
        summary_top_left = dialog._summary.mapTo(dialog, QPoint(0, 0))
        assert title_top_left.x() + dialog._title.width() < summary_top_left.x()
    finally:
        dialog.close()


def test_settings_dialog_opens_long_fields_from_their_start(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update({
        "model": "openai/a-very-long-model-name-that-must-start-visible",
        "api_base": "https://relay.example.test/a/very/long/openai-compatible/v1",
    }, save=False)
    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(cfg)
    dialog.show()
    QTest.qWait(20)
    app.processEvents()

    try:
        assert dialog._model.cursorPosition() == 0
        assert dialog._api_base.cursorPosition() == 0
        assert dialog._model.width() >= 480
        assert dialog._api_base.width() >= 480
        assert dialog.focusWidget() is dialog
    finally:
        dialog.close()


def test_settings_save_persists_typed_model_link(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    config_path = tmp_path / "config.json"
    cfg = ConfigManager(config_path)
    dialog = SettingsDialog(cfg)
    accepted: list[bool] = []
    dialog.accepted.connect(lambda: accepted.append(True))
    dialog._model.setText("deepseek/deepseek-v4-pro")
    dialog._api_key.setText("sk-local-test")
    dialog._api_base.setText("https://api.deepseek.com/v1/chat/completions")
    dialog._max_tokens.setText("8192")
    dialog._temperature.setText("0.35")
    dialog._provider_id = "deepseek"

    dialog._save_btn.click()
    app.processEvents()

    assert accepted == [True]
    assert config_path.exists()
    assert cfg.get("model") == "deepseek/deepseek-v4-pro"
    assert cfg.get("provider") == "deepseek"
    assert cfg.get("api_base") == "https://api.deepseek.com/v1"
    assert cfg.get("max_tokens") == 8192
    assert cfg.get("temperature") == 0.35


def test_settings_rejects_an_invalid_model_output_budget(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    dialog = SettingsDialog(cfg)
    dialog._max_tokens.setText("0")

    dialog._save_btn.click()
    app.processEvents()

    assert dialog.result() == SettingsDialog.DialogCode.Rejected
    assert "256 到 131072" in dialog._save_hint.text()


def test_settings_save_does_not_delete_an_unreadable_keychain_item(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import MacKeychainSecretStore

    class _DeniedBackend:
        writes: list[str] = []

        def read(self):
            return "", -25293

        def write(self, value: str):
            self.writes.append(value)
            return -25293

    backend = _DeniedBackend()
    cfg = ConfigManager(
        tmp_path / "config.json",
        secret_store=MacKeychainSecretStore(backend=backend),
    )
    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(cfg)

    dialog._temperature.setText("0.25")
    dialog._save_btn.click()
    app.processEvents()

    assert backend.writes == []
    assert "api_key" not in json.loads(cfg.path.read_text(encoding="utf-8"))
    assert cfg.api_key_recovery_message()


def test_settings_blocks_public_http_model_base_inline(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    dialog = SettingsDialog(cfg)
    dialog._model.setText("openai/custom")
    dialog._api_key.setText("sk-local-test")
    dialog._api_base.setText("http://relay.example.com/v1")

    dialog._save_btn.click()
    app.processEvents()

    assert dialog.result() != dialog.DialogCode.Accepted
    assert "必须使用 HTTPS" in dialog._save_hint.text()
    assert not (tmp_path / "config.json").exists()
    dialog.close()


def test_settings_model_picker_result_updates_form(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog
    from debrief.ui import settings_dialog as settings_module

    class _Picker:
        deleted = False

        def __init__(self, values, parent=None):
            assert values["model"] == ""
            assert values["api_base"] == ""
            assert values["model_max_output_tokens"] == 0

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "anthropic",
                "model": "anthropic/claude-opus-4-6",
                "api_base": "https://api.anthropic.com/v1",
                "api_key": "sk-ant-test",
                "model_max_output_tokens": 4096,
            }

        def deleteLater(self):
            type(self).deleted = True

    monkeypatch.setattr(settings_module, "ModelPickerDialog", _Picker)
    app = QApplication.instance() or QApplication([])
    dialog = SettingsDialog(ConfigManager(tmp_path / "config.json"))
    dialog._open_model_picker()
    app.processEvents()

    assert dialog._provider_id == "anthropic"
    assert dialog._model.text() == "anthropic/claude-opus-4-6"
    assert dialog._api_base.text() == "https://api.anthropic.com/v1"
    assert dialog._api_key.text() == "sk-ant-test"
    assert dialog._model_max_output_tokens == 4096
    assert _Picker.deleted is True


def test_settings_manual_model_change_clears_the_previous_model_output_limit(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json", secret_store=None)
    cfg.update({
        "provider": "relay",
        "model": "openai/old-model",
        "api_base": "https://relay.example.com/v1",
        "model_max_output_tokens": 4096,
    })
    dialog = SettingsDialog(cfg)
    dialog._model.setText("openai/manual-model")
    dialog._save()
    app.processEvents()

    assert cfg.get("model") == "openai/manual-model"
    assert cfg.get("model_max_output_tokens") == 0
    dialog.close()


def test_config_file_is_owner_only_on_posix(tmp_path) -> None:
    import os

    cfg = ConfigManager(tmp_path / "config.json")
    cfg.set("api_key", "secret")

    if os.name != "nt":
        assert cfg.path.stat().st_mode & 0o777 == 0o600


def test_settings_dialog_source_ports_do_not_use_round_glow_language() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/settings_dialog.py").read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "drawRoundedRect" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source
    assert "材料槽" not in source
    assert "_SettingsPill" not in source
    assert "把模型链路接到本机项目" in source
    assert "API key 只写入本机 config.json" not in source
    assert "API Key 由安全存储保管" in source
    assert "密钥位置" in source
    assert "把 AI 老师接到本机项目" not in source
    assert "路线编排 / 练习校验 / 代码复盘" in source
    assert "密钥本机保存；复盘上下文发往模型服务" in source
    assert "生成课程" not in source
    assert "课程生成" not in source
    assert "判题" not in source
    assert "SettingsPill" not in source
    assert "pill" not in source
    assert "Pill" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "_paint_product_surface" not in source
    assert "product" not in source
    assert "Product" not in source
    assert "_paint_source_field_surface" in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_calibration_rangefinder" in source
    assert "_paint_settings_black_field" in source
    assert "_paint_settings_signal_specks" in source
    assert "_paint_settings_wire_volume" in source
    assert "uses_settings_black_field" in source
    assert "uses_settings_motion_accents" in source
    assert "uses_model_calibration_rangefinder" in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source

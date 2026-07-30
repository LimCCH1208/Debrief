from __future__ import annotations

from debrief.core.model_catalog import DiscoveryResult, ModelOption
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)
from debrief.ui.model_picker_dialog import ModelPickerDialog


def _consented(values: dict) -> dict:
    configured = dict(values)
    configured["remote_data_consent_version"] = CURRENT_REMOTE_DATA_CONSENT_VERSION
    configured["remote_data_consent_scope"] = remote_data_scope(
        str(configured.get("provider") or "auto"),
        str(configured.get("api_base") or ""),
    )
    return configured


def _result() -> DiscoveryResult:
    return DiscoveryResult(
        provider_id="relay",
        provider_name="自定义中转站",
        protocol="OpenAI 兼容",
        endpoint="https://relay.example.com/v1/models",
        models=(
            ModelOption("gpt-5-mini", "openai/gpt-5-mini", "GPT-5 mini", "openai", 400000),
            ModelOption(
                "claude-sonnet-4",
                "openai/claude-sonnet-4",
                "Claude Sonnet 4",
                "anthropic",
                max_output_tokens=1024,
            ),
        ),
    )


def _official_result(provider_id: str, model_id: str) -> DiscoveryResult:
    labels = {
        "openai": ("OpenAI 官方", "OpenAI"),
        "deepseek": ("DeepSeek 官方", "OpenAI 兼容"),
    }
    provider_name, protocol = labels[provider_id]
    return DiscoveryResult(
        provider_id=provider_id,
        provider_name=provider_name,
        protocol=protocol,
        endpoint=f"https://api.{provider_id}.com/v1/models",
        models=(
            ModelOption(
                model_id,
                f"{provider_id}/{model_id}",
                model_id,
                provider_id,
                128000,
            ),
        ),
    )


def test_model_picker_starts_disconnected_without_a_third_party_default(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        {"provider": "auto", "model": "", "api_base": "", "api_key": ""}
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._api_base.text() == ""
        assert dialog._manual_model.text() == ""
        assert "不会默认连接任何服务" in dialog._provider_note.text()
        assert not dialog._use.isEnabled()
        assert dialog._provider.hasFocus()
        assert dialog._model_list.focusPolicy() == Qt.FocusPolicy.NoFocus
    finally:
        dialog.close()


def test_model_picker_stylesheet_parses_without_qt_warnings(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    messages: list[str] = []
    previous_handler = qInstallMessageHandler(
        lambda _kind, _context, message: messages.append(str(message))
    )
    dialog = None
    try:
        dialog = ModelPickerDialog({
            "provider": "relay",
            "model": "openai/gpt-5-mini",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
        })
        dialog.show()
        app.processEvents()

        assert not [
            message for message in messages
            if "Could not parse stylesheet" in message
        ]
    finally:
        if dialog is not None:
            dialog.close()
        qInstallMessageHandler(previous_handler)


def test_model_picker_blocks_stale_route_without_an_api_key(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "",
        })
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._status.text() == "等待输入 API Key"
        assert dialog._api_key.placeholderText() == "输入 API Key 继续当前课程"
        assert dialog.focusWidget() is dialog._api_key
        assert dialog._catalog_empty_title.text() == "输入 API Key"
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "填写 API Key 后可用"
        dialog._accept_selection()
        assert dialog.result() != dialog.DialogCode.Accepted
        assert dialog._status.text() == "请先填写 API Key"
        assert dialog._route.route_snapshot()["state"] == "error"

        dialog._api_key.setText("sk-restored")
        app.processEvents()
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "先读取官方可用模型"
        assert dialog._catalog_empty_title.text() == "读取官方模型目录"

        dialog._apply_discovery_result(
            _official_result("deepseek", "deepseek-chat")
        )
        app.processEvents()
        assert dialog._manual_model.text() == "deepseek-chat"
        assert dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "保存此模型并返回当前课程"
    finally:
        dialog.close()


def test_model_picker_explains_keychain_recovery_instead_of_new_setup(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    recovery = "macOS 阻止当前版本读取原有 API Key。模型和 API Base 已保留。"
    dialog = ModelPickerDialog(
        _consented({
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "",
            "api_key_recovery_message": recovery,
        })
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._recovery_band.isVisible()
        assert dialog._recovery_text.text() == recovery
        assert dialog._recovery_text.font().pixelSize() >= 13
        assert dialog._status.text() == "等待重新输入 API Key"
        assert dialog._api_key.placeholderText() == "重新输入 API Key 继续当前课程"
        assert dialog.focusWidget() is dialog._api_key
        assert dialog._use.accessibleDescription() == "重新输入 API Key 以继续当前课程"
        assert dialog._catalog_stack.currentWidget() is dialog._catalog_empty
        assert dialog._catalog_empty_title.text() == "重新输入 API Key"
        assert "模型 ID 不会丢失" in dialog._catalog_empty_detail.text()
        assert not dialog._search.isVisible()
        dialog._accept_selection()
        assert dialog._status.text() == recovery

        dialog._api_key.setText("sk-restored")
        app.processEvents()
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "先读取官方可用模型"
        assert dialog._catalog_empty_title.text() == "读取官方模型目录"
    finally:
        dialog.close()


def test_model_picker_names_code_replay_as_its_return_target(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "",
            "api_key_recovery_message": "模型凭据需要重新验证。",
            "return_context": "code_replay",
        })
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._api_key.placeholderText() == (
            "重新输入 API Key 继续当前代码复盘"
        )
        assert dialog._use.accessibleDescription() == (
            "重新输入 API Key 以继续当前代码复盘"
        )
        dialog._api_key.setText("fixture-model-credential")
        app.processEvents()
        assert dialog._use.accessibleDescription() == "先读取官方可用模型"
    finally:
        dialog.close()


def test_model_picker_requires_consent_and_clears_it_when_endpoint_changes(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog({
        "provider": "relay",
        "model": "openai/gpt-5-mini",
        "api_base": "https://relay.example.com/v1",
        "api_key": "sk-relay",
    })
    dialog.show()
    app.processEvents()

    try:
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "确认项目数据发送范围后可用"
        assert dialog._privacy_consent.minimumHeight() >= 24
        assert "font-size: 13px" in dialog._privacy_consent.styleSheet()
        assert "width: 17px" in dialog._privacy_consent.styleSheet()
        assert dialog._privacy_consent._checkmark_points() is None
        dialog._privacy_consent.setChecked(True)
        assert dialog._privacy_consent._checkmark_points() is not None
        assert dialog._use.isEnabled()

        dialog._api_base.setText("https://other.example.com/v1")
        app.processEvents()
        assert not dialog._privacy_consent.isChecked()
        assert dialog._privacy_consent._checkmark_points() is None
        assert not dialog._use.isEnabled()
    finally:
        dialog.close()


def test_model_picker_does_not_send_api_key_before_consent(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    calls: list[tuple[str, str, str]] = []

    class _Catalog:
        def discover(
            self,
            provider_id,
            api_base,
            api_key,
            *,
            consent_version=0,
            consent_scope="",
            cancelled=None,
        ):
            calls.append((provider_id, api_base, api_key))
            return _result()

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        {
            "provider": "relay",
            "model": "",
            "api_base": "https://relay.example.com/v1",
            "api_key": "key",
        },
        catalog_factory=_Catalog,
    )
    dialog.show()
    app.processEvents()

    try:
        dialog._scan.click()
        app.processEvents()

        assert calls == []
        assert dialog._active_discovery_serial is None
        assert dialog.focusWidget() is dialog._privacy_consent
        assert dialog._status.text() == "请先确认 API Key 与项目数据的发送范围"
        assert "读取模型会把 API Key 发给当前服务" in (
            dialog._catalog_empty_detail.text()
        )
    finally:
        dialog.close()


def test_model_picker_exposes_provider_aware_selection_page(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "auto",
            "model": "openai/gpt-5-mini",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
        })
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog.accessibleName() == "选择复盘大模型"
        assert dialog.uses_provider_model_discovery()
        assert dialog.uses_relay_auto_detection()
        assert dialog.uses_official_provider_protocols()
        assert dialog._provider.currentData() == "auto"
        assert "自定义中转站" in dialog._provider_note.text()
        assert dialog._scan.accessibleName() == "连接并读取可用模型"
        assert dialog._model_list.accessibleName() == "服务返回的可用模型"
        assert dialog._route.uses_live_provider_route()
        assert dialog._route.uses_single_low_power_pulse()
        assert dialog._route.route_snapshot()["state"] == "idle"
        assert dialog._use.isEnabled()
    finally:
        dialog.close()


def test_official_provider_note_distinguishes_custom_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog({
        "provider": "gemini",
        "model": "",
        "api_base": "https://generativelanguage.googleapis.com/v1beta",
        "api_key": "gemini-key",
    })
    app.processEvents()

    try:
        assert "官方直连" in dialog._provider_note.text()

        dialog._api_base.setText("https://gemini-relay.example.com/v1")
        app.processEvents()

        assert "Gemini 协议" in dialog._provider_note.text()
        assert "自定义服务地址" in dialog._provider_note.text()
        assert "官方直连" not in dialog._provider_note.text()
        assert dialog._route.route_snapshot()["provider"] == "Gemini 协议服务"
    finally:
        dialog.close()


def test_switching_from_official_provider_to_relay_clears_official_endpoint(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "deepseek",
            "model": "deepseek/deepseek-chat",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "deepseek-key",
        })
    )
    app.processEvents()

    try:
        assert dialog._privacy_consent.isChecked()
        relay_index = dialog._provider.findData("relay")
        dialog._provider.setCurrentIndex(relay_index)
        app.processEvents()

        assert dialog._provider.currentData() == "relay"
        assert dialog._api_base.text() == ""
        assert dialog._api_key.text() == ""
        assert dialog._manual_model.text() == ""
        assert not dialog._privacy_consent.isChecked()
        assert not dialog._use.isEnabled()
        assert "OpenAI 兼容协议" in dialog._provider_note.text()
    finally:
        dialog.close()


def test_switching_auto_detected_relay_to_explicit_relay_keeps_custom_endpoint(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog({
        "provider": "auto",
        "model": "openai/custom-model",
        "api_base": "https://relay.example.com/v1",
        "api_key": "relay-key",
    })
    app.processEvents()

    try:
        relay_index = dialog._provider.findData("relay")
        dialog._provider.setCurrentIndex(relay_index)
        app.processEvents()

        assert dialog._api_base.text() == "https://relay.example.com/v1"
        assert dialog._api_key.text() == ""
        assert dialog._manual_model.text() == ""
    finally:
        dialog.close()


def test_model_picker_applies_live_catalog_and_filters_models(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    previous_font = app.font()
    app.setFont(QFont("PingFang SC", 10))
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
        })
    )
    dialog._apply_discovery_result(_result())
    app.processEvents()

    try:
        assert dialog._model_list.count() == 2
        assert dialog._catalog_stack.currentWidget() is dialog._model_list
        assert not dialog._search.isHidden()
        assert dialog._resolved_provider == "relay"
        assert "2 个可用模型" in dialog._status.text()
        assert dialog._route.route_snapshot() == {
            "state": "ready",
            "provider": "自定义中转站",
            "nodes": ["complete", "complete", "complete"],
        }
        assert dialog._manual_model.text() == "gpt-5-mini"
        assert dialog._model_list.wordWrap()
        assert dialog._model_list.textElideMode() == Qt.TextElideMode.ElideNone
        first_item = dialog._model_list.item(0)
        assert "\n" in first_item.text()
        assert first_item.sizeHint().height() >= QFontMetrics(dialog._model_list.font()).lineSpacing() * 2 + 16

        dialog._search.setText("claude")
        app.processEvents()
        assert dialog._model_list.item(0).isHidden()
        assert not dialog._model_list.item(1).isHidden()

        dialog._model_list.setCurrentRow(1)
        app.processEvents()
        assert dialog._manual_model.text() == "claude-sonnet-4"
        assert dialog.selected_values() == {
            "provider": "relay",
            "model": "openai/claude-sonnet-4",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
            "model_max_output_tokens": 1024,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope(
                "relay", "https://relay.example.com/v1"
            ),
        }
    finally:
        dialog.close()
        app.setFont(previous_font)


def test_model_picker_preserves_or_clears_the_selected_model_output_limit(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "openai/gpt-5-mini",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
            "model_max_output_tokens": 4096,
        })
    )
    try:
        assert dialog.selected_values()["model_max_output_tokens"] == 4096
        dialog._manual_model.setText("manual-model")
        app.processEvents()
        assert dialog.selected_values()["model_max_output_tokens"] == 0
    finally:
        dialog.close()


def test_model_picker_invalidates_catalog_and_provider_when_endpoint_changes(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "auto",
            "model": "",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
        })
    )
    dialog._apply_discovery_result(_result())
    app.processEvents()

    try:
        assert dialog._resolved_provider == "relay"
        assert dialog._model_list.count() == 2
        assert dialog._manual_model.text() == "gpt-5-mini"

        dialog._api_base.setText("https://api.anthropic.com/v1")
        app.processEvents()

        assert dialog._resolved_provider == ""
        assert dialog._model_list.count() == 0
        assert dialog._manual_model.text() == ""
        assert dialog._catalog_stack.currentWidget() is dialog._catalog_empty
        assert "服务地址已更改" in dialog._status.text()
        assert "Claude 官方" in dialog._provider_note.text()
        assert not dialog._privacy_consent.isChecked()

        dialog._manual_model.setText("claude-sonnet-4-5")
        dialog._privacy_consent.setChecked(True)
        selected = dialog.selected_values()
        assert selected["provider"] == "anthropic"
        assert selected["model"] == "anthropic/claude-sonnet-4-5"
    finally:
        dialog.close()


def test_model_picker_invalidates_catalog_but_keeps_model_when_key_changes(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-old",
        })
    )
    dialog._apply_discovery_result(_result())
    app.processEvents()

    try:
        chosen_model = dialog._manual_model.text()
        dialog._api_key.setText("sk-new")
        app.processEvents()

        assert dialog._model_list.count() == 0
        assert dialog._manual_model.text() == chosen_model
        assert "API Key 已更改" in dialog._status.text()
        assert dialog._catalog_stack.currentWidget() is dialog._catalog_empty
        assert dialog._use.isEnabled()
    finally:
        dialog.close()


def test_model_picker_does_not_repeat_an_identical_display_name_and_id(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "",
            "api_base": "https://relay.example.com/v1",
            "api_key": "sk-relay",
        })
    )
    dialog._render_models([
        ModelOption(
            "debrief-teaching",
            "openai/debrief-teaching",
            "debrief-teaching",
            context_window=128000,
        )
    ])
    app.processEvents()

    try:
        item = dialog._model_list.item(0)
        assert item.text().splitlines() == ["debrief-teaching", "128k context"]
        assert item.text().count("debrief-teaching") == 1
    finally:
        dialog.close()


def test_model_picker_requires_live_catalog_for_a_new_official_route(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(_consented(
        {"provider": "relay", "model": "", "api_base": "https://relay.example.com/v1", "api_key": "key"}
    ))
    deepseek_index = dialog._provider.findData("deepseek")
    dialog._provider.setCurrentIndex(deepseek_index)
    dialog._api_key.setText("deepseek-key")
    dialog._manual_model.setText("deepseek-v4-pro")
    dialog._privacy_consent.setChecked(True)
    dialog._accept_selection()
    app.processEvents()

    assert dialog.result() != dialog.DialogCode.Accepted
    assert "先读取官方可用模型" in dialog._status.text()
    assert not dialog._use.isEnabled()

    dialog._apply_discovery_result(_official_result("deepseek", "deepseek-chat"))
    dialog._accept_selection()
    app.processEvents()

    assert dialog.result() == dialog.DialogCode.Accepted
    assert dialog.selected_values()["provider"] == "deepseek"
    assert dialog.selected_values()["api_base"] == "https://api.deepseek.com/v1"
    assert dialog.selected_values()["model"] == "deepseek/deepseek-chat"
    assert dialog._manual_model.text() == "deepseek-chat"


def test_model_picker_clears_cross_provider_credentials_and_model(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "deepseek-secret",
        })
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._use.isEnabled()
        assert dialog._manual_model.text() == "deepseek-v4-pro"
        openai_index = dialog._provider.findData("openai")
        dialog._provider.setCurrentIndex(openai_index)
        app.processEvents()

        assert dialog._api_base.text() == "https://api.openai.com/v1"
        assert dialog._api_key.text() == ""
        assert dialog._manual_model.text() == ""
        assert dialog._model_list.count() == 0
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "填写 API Key 后可用"

        dialog._api_key.setText("openai-secret")
        dialog._manual_model.setText("gpt-5-mini")
        dialog._privacy_consent.setChecked(True)
        assert not dialog._use.isEnabled()
        assert dialog._use.accessibleDescription() == "先读取官方可用模型"
        dialog._apply_discovery_result(
            _official_result("openai", "gpt-5-mini")
        )
        dialog._accept_selection()
        assert dialog.result() == dialog.DialogCode.Accepted
        assert dialog.selected_values()["provider"] == "openai"
        assert dialog.selected_values()["model"] == "openai/gpt-5-mini"
        assert dialog.selected_values()["api_key"] == "openai-secret"
    finally:
        dialog.close()


def test_model_picker_blocks_public_http_without_a_popup(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        {"provider": "relay", "model": "custom", "api_base": "http://relay.example.com/v1", "api_key": "key"}
    )
    dialog._accept_selection()
    app.processEvents()

    assert dialog.result() != dialog.DialogCode.Accepted
    assert "必须使用 HTTPS" in dialog._status.text()
    dialog.close()


def test_model_picker_keeps_manual_fallback_after_models_404(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(_consented(
        {"provider": "relay", "model": "", "api_base": "https://relay.example.com/v1", "api_key": "key"}
    ))
    dialog._apply_discovery_error("该地址没有提供模型列表接口，可以改用手动模型名称")
    dialog._manual_model.setText("custom-recap-model")
    dialog._accept_selection()
    app.processEvents()

    assert dialog.result() == dialog.DialogCode.Accepted
    assert dialog.selected_values()["model"] == "openai/custom-recap-model"

    second = ModelPickerDialog(_consented(
        {"provider": "relay", "model": "anthropic/claude-opus-4-6", "api_base": "https://relay.example.com/v1", "api_key": "key"}
    ))
    second._accept_selection()
    assert second.selected_values()["model"] == "openai/anthropic/claude-opus-4-6"
    second.close()


def test_model_picker_persists_a_resource_url_as_an_api_base(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(_consented({
        "provider": "relay",
        "model": "openai/custom-recap-model",
        "api_base": "https://relay.example.com/v1/chat/completions",
        "api_key": "key",
    }))
    try:
        dialog._accept_selection()
        app.processEvents()

        assert dialog.result() == dialog.DialogCode.Accepted
        assert dialog.selected_values()["api_base"] == "https://relay.example.com/v1"
        assert dialog.selected_values()["model"] == "openai/custom-recap-model"
    finally:
        dialog.close()


def test_model_picker_discovers_without_blocking_ui_thread(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QThreadPool, Qt
    from PySide6.QtWidgets import QApplication

    class _Catalog:
        def discover(
            self,
            provider_id,
            api_base,
            api_key,
            *,
            consent_version=0,
            consent_scope="",
            cancelled=None,
        ):
            assert provider_id == "relay"
            assert api_key == "key"
            assert consent_version == CURRENT_REMOTE_DATA_CONSENT_VERSION
            assert consent_scope == remote_data_scope(
                "relay",
                "https://relay.example.com/v1",
            )
            assert cancelled is not None
            return _result()

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({"provider": "relay", "model": "", "api_base": "https://relay.example.com/v1", "api_key": "key"}),
        catalog_factory=_Catalog,
    )
    dialog._scan.click()
    assert dialog._scan.isEnabled()
    assert dialog._scan.text() == "停止读取"
    assert not dialog._provider.isEnabled()
    assert not dialog._api_base.isEnabled()
    assert not dialog._api_key.isEnabled()
    assert dialog._route.route_snapshot()["state"] == "scanning"
    QThreadPool.globalInstance().waitForDone(1000)
    app.processEvents()

    assert dialog._scan.isEnabled()
    assert dialog._provider.isEnabled()
    assert dialog._api_base.isEnabled()
    assert dialog._api_key.isEnabled()
    assert dialog._model_list.count() == 2
    assert dialog._model_list.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert "2 个可用模型" in dialog._model_list.accessibleDescription()
    assert "OpenAI 兼容" in dialog._status.text()
    assert dialog._route.route_snapshot()["state"] == "ready"
    dialog.close()


def test_model_picker_can_stop_discovery_and_ignore_late_result(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from threading import Event

    from PySide6.QtCore import QThreadPool
    from PySide6.QtWidgets import QApplication

    started = Event()
    stopped = Event()

    class _SlowCatalog:
        def discover(
            self,
            provider_id,
            api_base,
            api_key,
            *,
            consent_version=0,
            consent_scope="",
            cancelled=None,
        ):
            started.set()
            assert consent_version == CURRENT_REMOTE_DATA_CONSENT_VERSION
            assert consent_scope == remote_data_scope(
                "relay",
                "https://relay.example.com/v1",
            )
            assert cancelled is not None
            while not cancelled():
                stopped.wait(0.01)
            stopped.set()
            return _result()

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "openai/manual-model",
            "api_base": "https://relay.example.com/v1",
            "api_key": "key",
        }),
        catalog_factory=_SlowCatalog,
    )
    dialog._scan.click()
    assert started.wait(1.0)
    app.processEvents()
    assert dialog._scan.isEnabled()
    assert dialog._scan.text() == "停止读取"

    dialog._scan.click()
    app.processEvents()

    assert dialog._provider.isEnabled()
    assert dialog._api_base.isEnabled()
    assert dialog._api_key.isEnabled()
    assert "已停止读取" in dialog._status.text()
    assert dialog._manual_model.text() == "manual-model"

    QThreadPool.globalInstance().waitForDone(1000)
    app.processEvents()

    assert stopped.is_set()
    assert dialog._model_list.count() == 0
    assert "已停止读取" in dialog._status.text()
    dialog.close()


def test_model_picker_accept_retires_discovery_and_ignores_queued_result(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    class _Task:
        stopped = False

        def request_stop(self) -> None:
            self.stopped = True

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "openai/manual-model",
            "api_base": "https://relay.example.com/v1",
            "api_key": "key",
        })
    )
    task = _Task()
    dialog._tasks.append(task)
    dialog._active_discovery_serial = 7
    dialog._discovery_serial = 7
    applied: list[DiscoveryResult] = []
    monkeypatch.setattr(dialog, "_apply_discovery_result", applied.append)

    dialog.accept()
    dialog._handle_discovery_result(7, _result())
    app.processEvents()

    assert task.stopped
    assert dialog._active_discovery_serial is None
    assert dialog._discovery_serial == 8
    assert applied == []


def test_model_picker_exposes_a_real_small_window_layout(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel

    app = QApplication.instance() or QApplication([])
    dialog = ModelPickerDialog(
        _consented({
            "provider": "relay",
            "model": "openai/gpt-5-mini",
            "api_base": "https://relay.example.com/v1",
            "api_key": "key",
        })
    )
    dialog.resize(760, 640)
    dialog.show()
    app.processEvents()

    try:
        assert dialog.width() == 760
        assert dialog._model_list.width() >= 280
        assert dialog._route.width() >= 680
        labels = {
            label.text(): label.geometry()
            for label in dialog.findChildren(QLabel)
            if label.text() in {"API Base", "API Key"}
        }
        assert dialog._provider.geometry().bottom() < labels["API Base"].top()
        assert dialog._api_base.geometry().bottom() < labels["API Key"].top()
        assert labels["API Base"].bottom() < dialog._api_base.geometry().top()
        assert labels["API Key"].bottom() < dialog._api_key.geometry().top()
    finally:
        dialog.close()

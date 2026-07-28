from __future__ import annotations

import base64
import ctypes
import json
import subprocess
import threading
import time

import pytest

from debrief.data.config_store import (
    ConfigManager,
    MacKeychainSecretStore,
    _MacSecurityCommand,
    SystemKeyringSecretStore,
    _MacSecurityFramework,
    _atomic_write_config,
    _default_secret_store,
)


class _SecretStore:
    def __init__(self, value: str = "", *, succeeds: bool = True):
        self.value = value
        self.succeeds = succeeds
        self.writes: list[str] = []

    def read(self) -> str:
        return self.value

    def write(self, value: str) -> bool:
        self.writes.append(value)
        if self.succeeds:
            self.value = value
        return self.succeeds


def test_fresh_config_has_no_implicit_provider_endpoint_or_model(tmp_path) -> None:
    config = ConfigManager(tmp_path / "config.json", secret_store=None)

    assert config.get("provider") == "auto"
    assert config.get("api_base") == ""
    assert config.get("model") == ""
    assert config.get("api_key") == ""
    assert config.get("remote_data_consent_version") == 0
    assert config.get("remote_data_consent_scope") == ""
    assert config.get("model_max_output_tokens") == 0


def test_remote_data_consent_scope_persists_without_being_treated_as_a_secret(tmp_path) -> None:
    path = tmp_path / "config.json"
    config = ConfigManager(path, secret_store=None)

    config.update({
        "remote_data_consent_version": 1,
        "remote_data_consent_scope": "relay|https://relay.example.com/v1",
    })

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["remote_data_consent_version"] == 1
    assert saved["remote_data_consent_scope"] == "relay|https://relay.example.com/v1"


def test_config_recovers_model_route_and_project_from_backup(tmp_path) -> None:
    path = tmp_path / "config.json"
    config = ConfigManager(path, secret_store=None)
    config.update({
        "provider": "relay",
        "model": "openai/replay-model",
        "api_base": "https://relay.example.com/v1",
        "remote_data_consent_version": 1,
        "remote_data_consent_scope": "relay|https://relay.example.com/v1",
        "last_project_path": "/Users/learner/project",
        "last_view": "curriculum",
    })
    backup = path.with_name("config.json.bak")
    assert backup.exists()

    path.write_text("{truncated", encoding="utf-8")
    recovered = ConfigManager(path, secret_store=None)

    assert recovered.get("provider") == "relay"
    assert recovered.get("model") == "openai/replay-model"
    assert recovered.get("api_base") == "https://relay.example.com/v1"
    assert recovered.get("remote_data_consent_version") == 1
    assert recovered.get("last_project_path") == "/Users/learner/project"
    assert recovered.get("last_view") == "curriculum"
    assert json.loads(path.read_text(encoding="utf-8"))["model"] == "openai/replay-model"


def test_config_backup_never_preserves_a_migrated_plaintext_api_key(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        '{"api_key":"sk-legacy","provider":"relay","model":"openai/replay-model"}',
        encoding="utf-8",
    )
    store = _SecretStore()

    ConfigManager(path, secret_store=store)

    backup = json.loads(
        path.with_name("config.json.bak").read_text(encoding="utf-8")
    )
    assert store.value == "sk-legacy"
    assert "api_key" not in backup
    assert "sk-legacy" not in path.with_name("config.json.bak").read_text(
        encoding="utf-8"
    )


def test_config_atomic_save_leaves_no_partial_temp_files(tmp_path) -> None:
    path = tmp_path / "config.json"
    config = ConfigManager(path, secret_store=None)

    config.set("model", "openai/replay-model")

    assert json.loads(path.read_text(encoding="utf-8"))["model"] == "openai/replay-model"
    assert json.loads(
        path.with_name("config.json.bak").read_text(encoding="utf-8")
    )["model"] == "openai/replay-model"
    assert list(tmp_path.glob(".config.json.*.tmp")) == []
    assert list(tmp_path.glob(".config.json.bak.*.tmp")) == []


def test_config_atomic_write_keeps_previous_file_when_replace_fails(
    monkeypatch, tmp_path,
) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"model":"openai/old-model"}', encoding="utf-8")

    def fail_replace(_source, _target):
        raise OSError("injected replace failure")

    monkeypatch.setattr("debrief.data.config_store.os.replace", fail_replace)

    with pytest.raises(OSError, match="injected replace failure"):
        _atomic_write_config(path, {"model": "openai/new-model"})

    assert json.loads(path.read_text(encoding="utf-8"))["model"] == "openai/old-model"
    assert list(tmp_path.glob(".config.json.*.tmp")) == []


def test_config_removes_retired_teacher_fields_on_load(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({
            "provider": "deepseek",
            "model": "deepseek/deepseek-chat",
            "teacher_id": "mira",
            "teacher_presence": "standard",
        }),
        encoding="utf-8",
    )

    config = ConfigManager(path, secret_store=None)
    saved = json.loads(path.read_text(encoding="utf-8"))

    assert config.get("provider") == "deepseek"
    assert config.get("teacher_id") is None
    assert config.get("teacher_presence") is None
    assert "teacher_id" not in saved
    assert "teacher_presence" not in saved


def test_config_does_not_rewrite_api_key_for_unrelated_saves(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"model": "openai/gpt-5-mini"}', encoding="utf-8")
    store = _SecretStore("sk-keychain")

    config = ConfigManager(path, secret_store=store)
    assert config.get("api_key") == "sk-keychain"

    config.set("temperature", 0.4)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert "api_key" not in saved
    assert store.writes == []
    assert config.api_key_storage_label() == "系统安全存储"

    config.set("api_key", "sk-replaced")
    assert store.writes == ["sk-replaced"]


def test_failed_keychain_delete_tombstone_survives_unrelated_saves(tmp_path) -> None:
    path = tmp_path / "config.json"
    store = _SecretStore("sk-old-keychain", succeeds=False)
    config = ConfigManager(path, secret_store=store)

    config.set("api_key", "")
    config.set("temperature", 0.4)

    assert store.writes == [""]
    assert json.loads(path.read_text(encoding="utf-8"))["api_key"] == ""


def test_config_migrates_plaintext_only_after_secret_write_succeeds(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"api_key": "sk-legacy", "provider": "relay"}', encoding="utf-8")
    store = _SecretStore()

    config = ConfigManager(path, secret_store=store)

    assert config.get("api_key") == "sk-legacy"
    assert store.value == "sk-legacy"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))


def test_config_keeps_key_in_memory_only_when_secret_write_fails(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"api_key": "sk-legacy"}', encoding="utf-8")

    config = ConfigManager(path, secret_store=_SecretStore(succeeds=False))

    assert config.get("api_key") == "sk-legacy"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
    assert config.api_key_storage_label() == "仅当前会话"


def test_failed_keychain_delete_does_not_restore_an_old_secret(tmp_path) -> None:
    path = tmp_path / "config.json"
    store = _SecretStore("sk-old-keychain", succeeds=False)
    config = ConfigManager(path, secret_store=store)
    assert config.get("api_key") == "sk-old-keychain"

    config.set("api_key", "")
    assert json.loads(path.read_text(encoding="utf-8"))["api_key"] == ""

    reloaded = ConfigManager(path, secret_store=store)
    assert reloaded.get("api_key") == ""


def test_environment_api_key_is_used_without_being_persisted(monkeypatch, tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"api_key": "sk-old", "temperature": 0.2}', encoding="utf-8")
    store = _SecretStore("sk-keychain")
    monkeypatch.setenv("API_KEY", "sk-session")

    config = ConfigManager(path, secret_store=store)
    assert config.get("api_key") == "sk-session"

    config.set("temperature", 0.5)
    assert store.writes == []
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
    assert config.api_key_storage_label() == "环境变量"


def test_environment_api_key_is_never_persisted_without_a_secret_store(monkeypatch, tmp_path) -> None:
    path = tmp_path / "config.json"
    monkeypatch.setenv("API_KEY", "sk-environment-only")

    config = ConfigManager(path, secret_store=None)
    config.set("temperature", 0.6)

    assert config.get("api_key") == "sk-environment-only"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))


def test_api_key_is_session_only_without_a_secret_store(tmp_path) -> None:
    path = tmp_path / "config.json"
    config = ConfigManager(path, secret_store=None)

    config.set("api_key", "sk-session-only")

    assert config.get("api_key") == "sk-session-only"
    assert config.api_key_storage_label() == "仅当前会话"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
    assert ConfigManager(path, secret_store=None).get("api_key") == ""


def test_legacy_plaintext_key_is_removed_when_secure_storage_is_disabled(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"api_key": "sk-legacy-session", "provider": "relay"}),
        encoding="utf-8",
    )

    config = ConfigManager(path, secret_store=None)

    assert config.get("api_key") == "sk-legacy-session"
    assert config.api_key_storage_label() == "仅当前会话"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))


def test_mac_keychain_store_has_a_user_facing_storage_label(tmp_path) -> None:
    class _MissingBackend:
        def read(self):
            return "", -25300

    config = ConfigManager(
        tmp_path / "config.json",
        secret_store=MacKeychainSecretStore(backend=_MissingBackend()),
    )

    assert config.api_key_storage_label() == "macOS 钥匙串"
    assert config.api_key_recovery_message() == ""


def test_mac_keychain_auth_failure_is_reported_as_recovery_not_new_setup(tmp_path) -> None:
    class _DeniedBackend:
        def read(self):
            return "", -25293

    config = ConfigManager(
        tmp_path / "config.json",
        secret_store=MacKeychainSecretStore(backend=_DeniedBackend()),
    )

    assert config.get("api_key") == ""
    assert config.api_key_storage_label() == "macOS 钥匙串（需重新验证）"
    assert "模型和 API Base 已保留" in config.api_key_recovery_message()
    assert "最后重新输入一次 API Key" in config.api_key_recovery_message()
    assert "不再需要重复输入" in config.api_key_recovery_message()


def test_successful_keychain_write_clears_recovery_state(tmp_path) -> None:
    class _RecoveringBackend:
        def read(self):
            return "", -25293

        def write(self, _value: str):
            return 0

    store = MacKeychainSecretStore(backend=_RecoveringBackend())
    config = ConfigManager(tmp_path / "config.json", secret_store=store)
    assert config.api_key_recovery_message()

    config.set("api_key", "sk-restored")

    assert config.api_key_storage_label() == "macOS 钥匙串"
    assert config.api_key_recovery_message() == ""


def test_transient_keychain_failure_recovers_without_reentering_secret(tmp_path) -> None:
    class _RecoveringBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            if self.reads == 1:
                return "", -25293
            return "sk-recovered", 0

    backend = _RecoveringBackend()
    config = ConfigManager(
        tmp_path / "config.json",
        secret_store=MacKeychainSecretStore(backend=backend),
    )
    changes: list[dict] = []
    config.subscribe(changes.append)

    assert config.get("api_key") == ""
    assert config.api_key_recovery_message()
    assert config.retry_api_key_recovery() is True
    assert config.get("api_key") == "sk-recovered"
    assert config.api_key_storage_label() == "macOS 钥匙串"
    assert config.api_key_recovery_message() == ""
    assert changes == [{"api_key": "sk-recovered"}]
    assert not (tmp_path / "config.json").exists()


def test_keychain_retry_respects_explicit_secret_tombstone(tmp_path) -> None:
    class _OldSecretBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            return "sk-deleted", 0

    path = tmp_path / "config.json"
    path.write_text('{"api_key": ""}', encoding="utf-8")
    backend = _OldSecretBackend()
    config = ConfigManager(
        path,
        secret_store=MacKeychainSecretStore(backend=backend),
    )

    assert config.retry_api_key_recovery() is False
    assert config.get("api_key") == ""
    assert backend.reads == 0


def test_keychain_retry_does_not_mask_a_loaded_but_rejected_key(tmp_path) -> None:
    class _LoadedBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            return "sk-loaded-but-rejected", 0

    backend = _LoadedBackend()
    config = ConfigManager(
        tmp_path / "config.json",
        secret_store=MacKeychainSecretStore(backend=backend),
    )

    assert config.get("api_key") == "sk-loaded-but-rejected"
    assert config.retry_api_key_recovery() is False
    assert backend.reads == 1


def test_unavailable_legacy_keychain_slots_keep_current_backend(monkeypatch) -> None:
    constructed: list[tuple[str, str, bool | None]] = []
    warnings: list[tuple] = []

    class _Command:
        def __init__(
            self,
            service: str,
            _account: str,
            *,
            encoded_value: bool = True,
        ):
            constructed.append(("command", service, encoded_value))

    class _Framework:
        def __init__(self, service: str, _account: str):
            constructed.append(("framework", service, None))
            raise OSError("keychain locked")

    monkeypatch.setattr("debrief.data.config_store.sys.platform", "darwin")
    monkeypatch.setattr("debrief.data.config_store._MacSecurityCommand", _Command)
    monkeypatch.setattr("debrief.data.config_store._MacSecurityFramework", _Framework)
    monkeypatch.setattr(
        "debrief.data.config_store.logger.warning",
        lambda *args: warnings.append(args),
    )

    store = MacKeychainSecretStore()

    assert isinstance(store._backend, _Command)
    assert len(store._legacy_backends) == 3
    assert constructed == [
        ("command", store.default_service, True),
        ("command", store.previous_service, True),
        ("command", store.older_service, False),
        ("framework", store.older_service, None),
        ("command", store.legacy_service, False),
        ("framework", store.legacy_service, None),
    ]
    assert len(warnings) == 2


def test_packaged_qa_can_isolate_keychain_service(monkeypatch) -> None:
    monkeypatch.setattr("debrief.data.config_store.sys.platform", "darwin")
    monkeypatch.setattr("debrief.data.config_store.sys.frozen", True, raising=False)
    monkeypatch.setenv("DEBRIEF_USE_KEYCHAIN", "1")
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_SERVICE", "com.debrief.app.qa-model-key")
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_ACCOUNT", "build-qa")

    store = _default_secret_store()

    assert isinstance(store, MacKeychainSecretStore)
    assert store.service == "com.debrief.app.qa-model-key"
    assert store.account == "build-qa"


def test_default_mac_keychain_service_uses_fresh_upgrade_safe_slot() -> None:
    store = MacKeychainSecretStore(backend=object())

    assert store.service == "com.debrief.app.llm-api-key.v4"
    assert store.previous_service == "com.debrief.app.llm-api-key.v3"
    assert store.older_service == "com.debrief.app.llm-api-key.v2"
    assert store.legacy_service == "com.debrief.app.llm-api-key"


def test_default_mac_keychain_store_migrates_v3_before_native_legacy_slots(
    monkeypatch,
) -> None:
    constructed: list[tuple[str, str, bool | None]] = []

    class _Command:
        def __init__(
            self,
            service: str,
            _account: str,
            *,
            encoded_value: bool = True,
        ):
            constructed.append(("command", service, encoded_value))

    class _Framework:
        def __init__(self, service: str, _account: str):
            constructed.append(("framework", service, None))

    monkeypatch.setattr("debrief.data.config_store.sys.platform", "darwin")
    monkeypatch.setattr("debrief.data.config_store._MacSecurityCommand", _Command)
    monkeypatch.setattr("debrief.data.config_store._MacSecurityFramework", _Framework)

    MacKeychainSecretStore()

    assert constructed == [
        ("command", "com.debrief.app.llm-api-key.v4", True),
        ("command", "com.debrief.app.llm-api-key.v3", True),
        ("command", "com.debrief.app.llm-api-key.v2", False),
        ("framework", "com.debrief.app.llm-api-key.v2", None),
        ("command", "com.debrief.app.llm-api-key", False),
        ("framework", "com.debrief.app.llm-api-key", None),
    ]


def test_inaccessible_v3_slot_does_not_block_reentry_into_v4() -> None:
    class _FreshBackend:
        def __init__(self):
            self.value = ""

        def read(self):
            return (self.value, 0) if self.value else ("", -25300)

        def write(self, value: str):
            self.value = value
            return 0

    class _DeniedV3Backend:
        def read(self):
            return "", -25293

    backend = _FreshBackend()
    store = MacKeychainSecretStore(backend=backend)
    store._legacy_backends = (_DeniedV3Backend(),)

    assert store.read() == ""
    assert store.read_state == "access_denied"
    assert store.write("sk-restored-v4")
    assert store.read_state == "ready"
    assert store.read() == "sk-restored-v4"


def test_inaccessible_legacy_slot_does_not_hide_an_older_readable_secret() -> None:
    class _FreshBackend:
        def __init__(self):
            self.value = ""

        def read(self):
            return (self.value, 0) if self.value else ("", -25300)

        def write(self, value: str):
            self.value = value
            return 0

    class _DeniedBackend:
        def read(self):
            return "", -25293

    class _ReadableBackend:
        def read(self):
            return "sk-readable-legacy", 0

    backend = _FreshBackend()
    store = MacKeychainSecretStore(backend=backend)
    store._legacy_backends = (_DeniedBackend(), _ReadableBackend())

    assert store.read() == "sk-readable-legacy"
    assert store.read_state == "ready"
    assert backend.value == "sk-readable-legacy"


def test_security_command_writes_secret_through_stdin(monkeypatch) -> None:
    calls = []

    def run(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return subprocess.CompletedProcess(arguments, 0, "", "")

    monkeypatch.setattr("debrief.data.config_store.subprocess.run", run)
    backend = _MacSecurityCommand("com.debrief.qa.secret", "local-qa")

    assert backend.write("sk-never-in-argv") == 0
    arguments, kwargs = calls[0]
    assert "sk-never-in-argv" not in arguments
    assert arguments == ["/usr/bin/security", "-i"]
    assert "sk-never-in-argv" not in kwargs["input"]
    assert base64.b64encode(b"sk-never-in-argv").decode("ascii") in kwargs["input"]
    assert "-T /usr/bin/security" in kwargs["input"]


def test_security_command_writes_unencoded_legacy_secret_through_stdin(
    monkeypatch,
) -> None:
    calls = []

    def run(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return subprocess.CompletedProcess(arguments, 0, "", "")

    monkeypatch.setattr("debrief.data.config_store.subprocess.run", run)
    backend = _MacSecurityCommand(
        "com.debrief.qa.legacy",
        "local-qa",
        encoded_value=False,
    )

    assert backend.write("sk-legacy-native") == 0
    arguments, kwargs = calls[0]
    assert "sk-legacy-native" not in arguments
    assert "sk-legacy-native" in kwargs["input"]


def test_security_command_reads_unencoded_legacy_secret(monkeypatch) -> None:
    def run(arguments, **_kwargs):
        return subprocess.CompletedProcess(
            arguments,
            0,
            "sk-legacy-native\n",
            "",
        )

    monkeypatch.setattr("debrief.data.config_store.subprocess.run", run)
    backend = _MacSecurityCommand(
        "com.debrief.qa.legacy",
        "local-qa",
        encoded_value=False,
    )

    assert backend.read() == ("sk-legacy-native", 0)


def test_security_command_maps_native_missing_status(monkeypatch) -> None:
    def run(arguments, **_kwargs):
        return subprocess.CompletedProcess(
            arguments,
            44,
            "",
            "find-generic-password: returned -25300\n",
        )

    monkeypatch.setattr("debrief.data.config_store.subprocess.run", run)
    backend = _MacSecurityCommand("com.debrief.qa.missing", "local-qa")

    assert backend.read() == ("", -25300)


def test_frozen_smoke_can_explicitly_disable_keychain(monkeypatch) -> None:
    monkeypatch.setattr("debrief.data.config_store.sys.platform", "darwin")
    monkeypatch.setattr("debrief.data.config_store.sys.frozen", True, raising=False)
    monkeypatch.setenv("DEBRIEF_USE_KEYCHAIN", "0")

    assert _default_secret_store() is None


def test_frozen_windows_uses_native_system_credential_store(monkeypatch) -> None:
    monkeypatch.setattr("debrief.data.config_store.sys.platform", "win32")
    monkeypatch.setattr("debrief.data.config_store.sys.frozen", True, raising=False)
    monkeypatch.setenv("DEBRIEF_USE_KEYCHAIN", "1")

    store = _default_secret_store()

    assert isinstance(store, SystemKeyringSecretStore)
    assert store.storage_label == "Windows 凭据管理器"


def test_frozen_linux_uses_native_system_credential_store(monkeypatch) -> None:
    monkeypatch.setattr("debrief.data.config_store.sys.platform", "linux")
    monkeypatch.setattr("debrief.data.config_store.sys.frozen", True, raising=False)
    monkeypatch.setenv("DEBRIEF_USE_KEYCHAIN", "1")

    store = _default_secret_store()

    assert isinstance(store, SystemKeyringSecretStore)
    assert store.storage_label == "Linux 密钥环"


def test_source_mode_uses_native_credential_store_by_default(monkeypatch) -> None:
    monkeypatch.setattr("debrief.data.config_store.sys.platform", "darwin")
    monkeypatch.setattr("debrief.data.config_store.sys.frozen", False, raising=False)
    monkeypatch.delenv("DEBRIEF_USE_KEYCHAIN", raising=False)

    assert isinstance(_default_secret_store(), MacKeychainSecretStore)


def test_unavailable_system_keyring_never_leaves_legacy_key_on_disk(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"api_key": "sk-legacy"}', encoding="utf-8")
    store = SystemKeyringSecretStore(backend=None, platform_name="linux")

    config = ConfigManager(path, secret_store=store)

    assert config.get("api_key") == "sk-legacy"
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
    assert config.api_key_storage_label() == "仅当前会话"


def test_system_keyring_store_uses_native_backend_api() -> None:
    class _Backend:
        priority = 5

        def __init__(self):
            self.value = "sk-native"
            self.writes: list[tuple[str, str, str]] = []
            self.deletes: list[tuple[str, str]] = []

        def get_password(self, service: str, account: str):
            return self.value

        def set_password(self, service: str, account: str, value: str):
            self.writes.append((service, account, value))
            self.value = value

        def delete_password(self, service: str, account: str):
            self.deletes.append((service, account))
            self.value = ""

    backend = _Backend()
    store = SystemKeyringSecretStore(backend=backend, platform_name="win32")

    assert store.read() == "sk-native"
    assert store.write("sk-replaced")
    assert backend.writes == [(store.service, store.account, "sk-replaced")]
    assert store.delete()
    assert backend.deletes == [(store.service, store.account)]


def test_system_keyring_read_timeout_does_not_block_app_startup() -> None:
    release = threading.Event()

    class _BlockedBackend:
        def get_password(self, service: str, account: str):
            release.wait(1)
            return "sk-late"

    store = SystemKeyringSecretStore(
        backend=_BlockedBackend(),
        read_timeout_seconds=0.05,
        platform_name="linux",
    )

    try:
        assert store.read() == ""
    finally:
        release.set()


@pytest.mark.parametrize("operation", ["write", "delete"])
def test_system_keyring_mutation_timeout_does_not_block_model_settings(
    operation: str,
) -> None:
    release = threading.Event()

    class _BlockedBackend:
        def set_password(self, service: str, account: str, value: str):
            release.wait(1)

        def delete_password(self, service: str, account: str):
            release.wait(1)

    store = SystemKeyringSecretStore(
        backend=_BlockedBackend(),
        read_timeout_seconds=0.05,
        platform_name="linux",
    )

    try:
        started = time.monotonic()
        if operation == "write":
            assert not store.write("sk-session-only")
        else:
            assert not store.delete()
        assert time.monotonic() - started < 0.3
    finally:
        release.set()


def test_keychain_store_uses_native_backend_without_spawning_a_process() -> None:
    class _Backend:
        def __init__(self):
            self.writes: list[str] = []

        def read(self):
            return "", -25300

        def write(self, value: str):
            self.writes.append(value)
            return 0

        def delete(self):
            return 0

    backend = _Backend()
    store = MacKeychainSecretStore(backend=backend)

    assert store.write("sk-private")
    assert backend.writes == ["sk-private"]
    assert store.read() == ""
    assert store.delete()


def test_keychain_queries_use_noninteractive_authentication_modes() -> None:
    backend = object.__new__(_MacSecurityFramework)
    backend._k_sec_use_authentication_ui = 101
    backend._k_sec_use_authentication_ui_fail = 202
    backend._k_sec_use_authentication_ui_skip = 303

    assert backend._authentication_entry(skip_protected=True) == (101, 303)
    assert backend._authentication_entry(skip_protected=False) == (101, 202)


def test_keychain_queries_are_bound_to_the_default_login_keychain() -> None:
    backend = object.__new__(_MacSecurityFramework)
    backend._service = "com.debrief.app.qa"
    backend._account = "isolated"
    backend._k_sec_class = 1
    backend._k_sec_class_generic = 2
    backend._k_sec_attr_service = 3
    backend._k_sec_attr_account = 4
    backend._k_sec_match_search_list = 5
    backend._default_keychain_search_list = 6
    backend._k_sec_use_keychain = 7
    backend._default_keychain = 8
    backend._string = lambda value: 9 if value == backend._service else 10

    entries, owned = backend._identity_entries()
    add_entries, add_owned = backend._identity_entries(for_add=True)

    assert entries == [(1, 2), (3, 9), (4, 10), (5, 6)]
    assert owned == [9, 10]
    assert add_entries == [(1, 2), (3, 9), (4, 10), (7, 8)]
    assert add_owned == [9, 10]


def test_keychain_bridge_disables_process_interaction_around_operations() -> None:
    class _Security:
        def __init__(self):
            self.allowed = 1
            self.changes: list[int] = []

        def SecKeychainGetUserInteractionAllowed(self, pointer):
            ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ubyte))[0] = self.allowed
            return 0

        def SecKeychainSetUserInteractionAllowed(self, value):
            self.allowed = int(value.value)
            self.changes.append(self.allowed)
            return 0

    backend = object.__new__(_MacSecurityFramework)
    backend._security = _Security()

    with backend._without_user_interaction():
        assert backend._security.allowed == 0

    assert backend._security.allowed == 1
    assert backend._security.changes == [0, 1]


def test_keychain_read_timeout_does_not_block_app_startup() -> None:
    release = threading.Event()

    class _BlockedBackend:
        def read(self):
            release.wait(1)
            return "sk-late", 0

    store = MacKeychainSecretStore(
        backend=_BlockedBackend(),
        read_timeout_seconds=0.05,
    )

    try:
        assert store.read() == ""
    finally:
        release.set()

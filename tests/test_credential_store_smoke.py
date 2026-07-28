from __future__ import annotations

from debrief.data import credential_store_smoke


class _Store:
    value = ""

    def __init__(self, service: str, account: str):
        self.service = service
        self.account = account
        self.read_state = "ready"
        self.last_status = 0

    def write(self, value: str) -> bool:
        type(self).value = value
        return True

    def read(self) -> str:
        return type(self).value

    def delete(self) -> bool:
        type(self).value = ""
        return True


def _configure(monkeypatch) -> None:
    monkeypatch.setattr(credential_store_smoke.sys, "platform", "darwin")
    monkeypatch.setattr(credential_store_smoke, "MacKeychainSecretStore", _Store)
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_SERVICE", "com.debrief.qa.credential-test")
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_ACCOUNT", "local-qa")
    monkeypatch.setenv("DEBRIEF_QA_CREDENTIAL_SECRET", "synthetic-secret")


def test_packaged_credential_store_smoke_roundtrip(monkeypatch) -> None:
    _configure(monkeypatch)

    assert credential_store_smoke.run_packaged_credential_store_smoke("write") == 0
    assert credential_store_smoke.run_packaged_credential_store_smoke("read") == 0
    assert credential_store_smoke.run_packaged_credential_store_smoke("delete") == 0


def test_packaged_credential_store_smoke_rejects_product_service(monkeypatch) -> None:
    _configure(monkeypatch)
    monkeypatch.setenv(
        "DEBRIEF_KEYCHAIN_SERVICE",
        "com.debrief.app.llm-api-key.v2",
    )

    assert credential_store_smoke.run_packaged_credential_store_smoke("read") == 2


def test_packaged_credential_store_smoke_migrates_an_isolated_previous_slot(
    monkeypatch,
) -> None:
    class _LegacyStore:
        def __init__(
            self,
            service: str,
            account: str,
            *,
            encoded_value: bool = True,
        ):
            self.service = service
            self.account = account

        def read(self):
            return "synthetic-secret", 0

    class _MigratingStore(_Store):
        def __init__(self, service: str, account: str):
            super().__init__(service, account)
            self._legacy_backends = ()

        def read(self) -> str:
            if type(self).value:
                return type(self).value
            value, status = self._legacy_backends[0].read()
            if status == 0:
                type(self).value = value
                self.read_state = "ready"
                return value
            return ""

    _MigratingStore.value = ""
    monkeypatch.setattr(
        credential_store_smoke,
        "MacKeychainSecretStore",
        _MigratingStore,
    )
    monkeypatch.setattr(
        credential_store_smoke,
        "_MacSecurityCommand",
        _LegacyStore,
    )
    monkeypatch.setattr(credential_store_smoke.sys, "platform", "darwin")
    monkeypatch.setenv(
        "DEBRIEF_KEYCHAIN_SERVICE",
        "com.debrief.qa.credential-test.v4",
    )
    monkeypatch.setenv(
        "DEBRIEF_KEYCHAIN_PREVIOUS_SERVICE",
        "com.debrief.qa.credential-test.v3",
    )
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_ACCOUNT", "local-qa")
    monkeypatch.setenv("DEBRIEF_QA_CREDENTIAL_SECRET", "synthetic-secret")

    assert credential_store_smoke.run_packaged_credential_store_smoke("migrate") == 0
    assert _MigratingStore.value == "synthetic-secret"


def test_packaged_credential_store_smoke_migrates_raw_legacy_slot(
    monkeypatch,
) -> None:
    encoded_modes: list[bool] = []

    class _LegacyStore:
        def __init__(
            self,
            service: str,
            account: str,
            *,
            encoded_value: bool = True,
        ):
            encoded_modes.append(encoded_value)

        def read(self):
            return "synthetic-secret", 0

    class _MigratingStore(_Store):
        def __init__(self, service: str, account: str):
            super().__init__(service, account)
            self._legacy_backends = ()

        def read(self) -> str:
            value, status = self._legacy_backends[0].read()
            if status == 0:
                type(self).value = value
                self.read_state = "ready"
                return value
            return ""

    _MigratingStore.value = ""
    monkeypatch.setattr(
        credential_store_smoke,
        "MacKeychainSecretStore",
        _MigratingStore,
    )
    monkeypatch.setattr(
        credential_store_smoke,
        "_MacSecurityCommand",
        _LegacyStore,
    )
    monkeypatch.setattr(credential_store_smoke.sys, "platform", "darwin")
    monkeypatch.setenv(
        "DEBRIEF_KEYCHAIN_SERVICE",
        "com.debrief.qa.credential-test.raw-v4",
    )
    monkeypatch.setenv(
        "DEBRIEF_KEYCHAIN_PREVIOUS_SERVICE",
        "com.debrief.qa.credential-test.raw-v2",
    )
    monkeypatch.setenv("DEBRIEF_KEYCHAIN_ACCOUNT", "local-qa")
    monkeypatch.setenv("DEBRIEF_QA_CREDENTIAL_SECRET", "synthetic-secret")

    assert (
        credential_store_smoke.run_packaged_credential_store_smoke(
            "migrate-legacy"
        )
        == 0
    )
    assert encoded_modes == [False]
    assert _MigratingStore.value == "synthetic-secret"

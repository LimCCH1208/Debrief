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

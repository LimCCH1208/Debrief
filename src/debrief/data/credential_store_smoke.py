"""Packaged credential-store checks using an isolated synthetic secret."""
from __future__ import annotations

import os
import sys

from .config_store import MacKeychainSecretStore


_QA_SERVICE_PREFIX = "com.debrief.qa."


def run_packaged_credential_store_smoke(action: str) -> int:
    """Exercise the native macOS store without touching product credentials."""
    if sys.platform != "darwin":
        print("credential-store smoke requires macOS", file=sys.stderr)
        return 2

    service = os.environ.get("DEBRIEF_KEYCHAIN_SERVICE", "").strip()
    account = os.environ.get("DEBRIEF_KEYCHAIN_ACCOUNT", "").strip()
    expected = os.environ.get("DEBRIEF_QA_CREDENTIAL_SECRET", "")
    if not service.startswith(_QA_SERVICE_PREFIX) or not account:
        print("credential-store smoke requires an isolated QA service", file=sys.stderr)
        return 2
    if action not in {"write", "read", "delete"}:
        print("credential-store smoke action must be write, read, or delete", file=sys.stderr)
        return 2
    if action in {"write", "read"} and not expected:
        print("credential-store smoke requires a synthetic expected secret", file=sys.stderr)
        return 2

    store = MacKeychainSecretStore(service=service, account=account)
    if action == "write":
        passed = store.write(expected)
    elif action == "read":
        passed = store.read() == expected
    else:
        passed = store.delete()

    if not passed:
        print(
            f"credential-store {action} failed: state={store.read_state} "
            f"status={store.last_status}",
            file=sys.stderr,
        )
        return 1
    print(f"credential-store {action} passed")
    return 0

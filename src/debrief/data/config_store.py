"""运行时配置管理 —— config.json + .env 合并。复用自 screen-copilot 风格，schema 精简。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from loguru import logger


CONFIG_SCHEMA: dict[str, tuple[str, Any]] = {
    "provider":    ("MODEL_PROVIDER", "auto"),
    "model":       ("MODEL", ""),
    "api_key":     ("API_KEY", ""),
    "api_base":    ("API_BASE", ""),
    "max_tokens":  ("MAX_TOKENS", 2048),
    "temperature": ("TEMPERATURE", 0.3),
    "teacher_id":  ("DEBRIEF_TEACHER", "mira"),
    "teacher_presence": ("DEBRIEF_TEACHER_PRESENCE", "standard"),
}

_DEFAULT_SECRET_STORE = object()


class MacKeychainSecretStore:
    """Store the packaged app's model credential in the user's login keychain."""

    default_service = "com.debrief.app.llm-api-key"
    default_account = "default"

    def __init__(self, service: str | None = None, account: str | None = None):
        self.service = (
            (service or self.default_service).strip() or self.default_service
        )
        self.account = (
            (account or self.default_account).strip() or self.default_account
        )

    def read(self) -> str:
        try:
            result = subprocess.run(
                [
                    "/usr/bin/security",
                    "find-generic-password",
                    "-a",
                    self.account,
                    "-s",
                    self.service,
                    "-w",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=4,
            )
        except (OSError, subprocess.SubprocessError):
            logger.warning("macOS Keychain 读取失败，继续使用本地配置")
            return ""
        return result.stdout.rstrip("\r\n") if result.returncode == 0 else ""

    def write(self, value: str) -> bool:
        secret = (value or "").strip()
        if not secret:
            return self.delete()
        try:
            # Keeping -w last makes security read the secret from stdin instead
            # of exposing it in the process argument list.
            result = subprocess.run(
                [
                    "/usr/bin/security",
                    "add-generic-password",
                    "-U",
                    "-a",
                    self.account,
                    "-s",
                    self.service,
                    "-w",
                ],
                input=secret + "\n",
                check=False,
                capture_output=True,
                text=True,
                timeout=4,
            )
        except (OSError, subprocess.SubprocessError):
            logger.warning("macOS Keychain 写入失败，API Key 仅保留在当前会话")
            return False
        if result.returncode != 0:
            logger.warning("macOS Keychain 写入失败，API Key 仅保留在当前会话")
            return False
        return True

    def delete(self) -> bool:
        try:
            result = subprocess.run(
                [
                    "/usr/bin/security",
                    "delete-generic-password",
                    "-a",
                    self.account,
                    "-s",
                    self.service,
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=4,
            )
        except (OSError, subprocess.SubprocessError):
            logger.warning("macOS Keychain 清理失败")
            return False
        # Exit 44 means there was no item to delete, which is already the
        # desired state.
        return result.returncode in {0, 44}


def _default_secret_store() -> MacKeychainSecretStore | None:
    use_keychain = (
        bool(getattr(sys, "frozen", False))
        or os.getenv("DEBRIEF_USE_KEYCHAIN") == "1"
    )
    if sys.platform == "darwin" and use_keychain:
        return MacKeychainSecretStore(
            service=os.getenv("DEBRIEF_KEYCHAIN_SERVICE") or None,
            account=os.getenv("DEBRIEF_KEYCHAIN_ACCOUNT") or None,
        )
    return None


def _coerce(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default
    if isinstance(default, float):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
    return str(value)


class ConfigManager:
    def __init__(
        self,
        config_json_path: Path,
        *,
        secret_store: Any = _DEFAULT_SECRET_STORE,
    ):
        self.path = Path(config_json_path)
        self._secret_store = (
            _default_secret_store()
            if secret_store is _DEFAULT_SECRET_STORE
            else secret_store
        )
        self._api_key_from_env = False
        self._secret_session_only = False
        self._lock = threading.RLock()
        self._values: dict[str, Any] = {}
        self._subscribers: list[Callable[[dict[str, Any]], None]] = []
        self.load()

    def load(self) -> None:
        with self._lock:
            merged: dict[str, Any] = {}
            self._api_key_from_env = os.getenv("API_KEY") is not None
            for key, (env_name, default) in CONFIG_SCHEMA.items():
                env_val = os.getenv(env_name)
                merged[key] = _coerce(env_val, default) if env_val is not None else default
            plaintext_api_key = ""
            api_key_present_in_json = False
            if self.path.exists():
                try:
                    # utf-8-sig 兼容 Windows / PowerShell 写出的 BOM
                    user_data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                    api_key_present_in_json = "api_key" in user_data
                    for key, value in user_data.items():
                        if key in CONFIG_SCHEMA:
                            if key == "api_key" and self._api_key_from_env:
                                continue
                            _, default = CONFIG_SCHEMA[key]
                            merged[key] = _coerce(value, default)
                    plaintext_api_key = str(user_data.get("api_key") or "").strip()
                except (OSError, json.JSONDecodeError):
                    logger.exception("config.json 读取失败，用默认值")
            if self._secret_store is not None and not self._api_key_from_env:
                if api_key_present_in_json:
                    merged["api_key"] = plaintext_api_key
                    self._secret_session_only = bool(plaintext_api_key)
                else:
                    stored_secret = self._secret_store.read()
                    if stored_secret:
                        merged["api_key"] = stored_secret
                    self._secret_session_only = False
            elif not self._api_key_from_env:
                self._secret_session_only = False
            self._values = merged
            if self._secret_store is not None and plaintext_api_key and not self._api_key_from_env:
                # Migrate legacy plaintext into secure storage. If the secure
                # write fails, save() removes the disk copy and keeps the key
                # only in this process.
                self.save()

    def save(self) -> None:
        with self._lock:
            data = dict(self._values)
            if self._api_key_from_env:
                data.pop("api_key", None)
            if self._secret_store is not None:
                secret = str(data.pop("api_key", "") or "").strip()
                if not self._api_key_from_env:
                    if self._secret_store.write(secret):
                        self._secret_session_only = False
                    else:
                        self._secret_session_only = bool(secret)
                        if not secret:
                            # A non-secret tombstone prevents a failed
                            # Keychain delete from restoring an older key on
                            # the next launch.
                            data["api_key"] = ""
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(
                    json.dumps(data, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                if os.name != "nt":
                    os.chmod(self.path, 0o600)
                logger.info("config.json 已保存: {}", self.path)
            except OSError as e:
                logger.error("config.json 保存失败: {}", e)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._values.get(key, default)

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._values)

    def api_key_storage_label(self) -> str:
        """Describe the active credential store without exposing the secret."""
        with self._lock:
            if self._api_key_from_env:
                return "环境变量"
            if self._secret_session_only:
                return "仅当前会话"
            if isinstance(self._secret_store, MacKeychainSecretStore):
                return "macOS 钥匙串"
            if self._secret_store is not None:
                return "系统安全存储"
            return "权限受限的 config.json"

    def set(self, key: str, value: Any, save: bool = True) -> None:
        with self._lock:
            if key in CONFIG_SCHEMA:
                _, default = CONFIG_SCHEMA[key]
                value = _coerce(value, default)
            self._values[key] = value
            if save:
                self.save()
        self._notify({key: value})

    def update(self, kv: dict[str, Any], save: bool = True) -> None:
        with self._lock:
            for key, value in kv.items():
                if key in CONFIG_SCHEMA:
                    _, default = CONFIG_SCHEMA[key]
                    value = _coerce(value, default)
                self._values[key] = value
            if save:
                self.save()
        self._notify(kv)

    def subscribe(self, callback: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._subscribers.append(callback)

    def _notify(self, changed: dict[str, Any]) -> None:
        subs = list(self._subscribers)
        for sub in subs:
            try:
                sub(dict(changed))
            except Exception:
                logger.exception("配置订阅者回调异常")

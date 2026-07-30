"""运行时配置管理 —— config.json + .env 合并。复用自 screen-copilot 风格，schema 精简。"""
from __future__ import annotations

import base64
import ctypes
import ctypes.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from loguru import logger


CONFIG_SCHEMA: dict[str, tuple[str, Any]] = {
    "provider":    ("MODEL_PROVIDER", "auto"),
    "model":       ("MODEL", ""),
    "api_key":     ("API_KEY", ""),
    "api_base":    ("API_BASE", ""),
    "remote_data_consent_version": ("REMOTE_DATA_CONSENT_VERSION", 0),
    "remote_data_consent_scope":   ("REMOTE_DATA_CONSENT_SCOPE", ""),
    "max_tokens":  ("MAX_TOKENS", 16000),
    "model_max_output_tokens": ("MODEL_MAX_OUTPUT_TOKENS", 0),
    "temperature": ("TEMPERATURE", 0.3),
    "last_project_path": ("DEBRIEF_LAST_PROJECT_PATH", ""),
    "last_view":    ("DEBRIEF_LAST_VIEW", "agent"),
}
_RETIRED_CONFIG_KEYS = frozenset({"teacher_id", "teacher_presence"})

_DEFAULT_SECRET_STORE = object()
_AUTO_KEYRING_BACKEND = object()


class _CFDictionaryKeyCallBacks(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_long),
        ("retain", ctypes.c_void_p),
        ("release", ctypes.c_void_p),
        ("copy_description", ctypes.c_void_p),
        ("equal", ctypes.c_void_p),
        ("hash", ctypes.c_void_p),
    ]


class _CFDictionaryValueCallBacks(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_long),
        ("retain", ctypes.c_void_p),
        ("release", ctypes.c_void_p),
        ("copy_description", ctypes.c_void_p),
        ("equal", ctypes.c_void_p),
    ]


class _CFArrayCallBacks(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_long),
        ("retain", ctypes.c_void_p),
        ("release", ctypes.c_void_p),
        ("copy_description", ctypes.c_void_p),
        ("equal", ctypes.c_void_p),
    ]


class _MacSecurityFramework:
    """Minimal generic-password bridge to Apple's Security Framework."""

    _ERR_SUCCESS = 0
    _ERR_DUPLICATE_ITEM = -25299
    _ERR_ITEM_NOT_FOUND = -25300
    _UTF8 = 0x08000100
    _interaction_lock = threading.RLock()

    def __init__(self, service: str, account: str):
        security_path = ctypes.util.find_library("Security")
        core_path = ctypes.util.find_library("CoreFoundation")
        if not security_path or not core_path:
            raise OSError("macOS Security Framework is unavailable")
        self._security = ctypes.CDLL(security_path)
        self._core = ctypes.CDLL(core_path)
        self._service = service
        self._account = account
        self._configure_functions()
        self._key_callbacks = _CFDictionaryKeyCallBacks.in_dll(
            self._core, "kCFTypeDictionaryKeyCallBacks"
        )
        self._value_callbacks = _CFDictionaryValueCallBacks.in_dll(
            self._core, "kCFTypeDictionaryValueCallBacks"
        )
        self._array_callbacks = _CFArrayCallBacks.in_dll(
            self._core, "kCFTypeArrayCallBacks"
        )
        self._k_sec_class = self._symbol(self._security, "kSecClass")
        self._k_sec_class_generic = self._symbol(
            self._security, "kSecClassGenericPassword"
        )
        self._k_sec_attr_service = self._symbol(
            self._security, "kSecAttrService"
        )
        self._k_sec_attr_account = self._symbol(
            self._security, "kSecAttrAccount"
        )
        self._k_sec_value_data = self._symbol(self._security, "kSecValueData")
        self._k_sec_return_data = self._symbol(
            self._security, "kSecReturnData"
        )
        self._k_sec_match_limit = self._symbol(
            self._security, "kSecMatchLimit"
        )
        self._k_sec_match_limit_one = self._symbol(
            self._security, "kSecMatchLimitOne"
        )
        self._k_sec_match_search_list = self._symbol(
            self._security, "kSecMatchSearchList"
        )
        self._k_sec_use_keychain = self._symbol(
            self._security, "kSecUseKeychain"
        )
        self._k_sec_use_authentication_ui = self._symbol(
            self._security, "kSecUseAuthenticationUI"
        )
        self._k_sec_use_authentication_ui_fail = self._symbol(
            self._security, "kSecUseAuthenticationUIFail"
        )
        self._k_sec_use_authentication_ui_skip = self._symbol(
            self._security, "kSecUseAuthenticationUISkip"
        )
        self._k_cf_true = self._symbol(self._core, "kCFBooleanTrue")
        default_keychain = ctypes.c_void_p()
        status = int(
            self._security.SecKeychainCopyDefault(
                ctypes.byref(default_keychain)
            )
        )
        if status != self._ERR_SUCCESS or not default_keychain.value:
            raise OSError(f"failed to open the default Keychain: {status}")
        self._default_keychain = int(default_keychain.value)
        keychain_values = (ctypes.c_void_p * 1)(self._default_keychain)
        search_list = self._core.CFArrayCreate(
            None,
            keychain_values,
            1,
            ctypes.byref(self._array_callbacks),
        )
        if not search_list:
            raise OSError("failed to create the default Keychain search list")
        self._default_keychain_search_list = int(search_list)

    @staticmethod
    def _symbol(library, name: str) -> int:
        value = ctypes.c_void_p.in_dll(library, name).value
        if not value:
            raise OSError(f"missing framework symbol: {name}")
        return value

    def _configure_functions(self) -> None:
        self._core.CFStringCreateWithCString.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_uint32,
        ]
        self._core.CFStringCreateWithCString.restype = ctypes.c_void_p
        self._core.CFDataCreate.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_long,
        ]
        self._core.CFDataCreate.restype = ctypes.c_void_p
        self._core.CFDataGetLength.argtypes = [ctypes.c_void_p]
        self._core.CFDataGetLength.restype = ctypes.c_long
        self._core.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
        self._core.CFDataGetBytePtr.restype = ctypes.POINTER(ctypes.c_uint8)
        self._core.CFDictionaryCreateMutable.argtypes = [
            ctypes.c_void_p,
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self._core.CFDictionaryCreateMutable.restype = ctypes.c_void_p
        self._core.CFDictionarySetValue.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self._core.CFArrayCreate.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_long,
            ctypes.c_void_p,
        ]
        self._core.CFArrayCreate.restype = ctypes.c_void_p
        self._core.CFRelease.argtypes = [ctypes.c_void_p]
        self._security.SecItemCopyMatching.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._security.SecItemCopyMatching.restype = ctypes.c_int32
        self._security.SecItemAdd.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._security.SecItemAdd.restype = ctypes.c_int32
        self._security.SecItemUpdate.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._security.SecItemUpdate.restype = ctypes.c_int32
        self._security.SecItemDelete.argtypes = [ctypes.c_void_p]
        self._security.SecItemDelete.restype = ctypes.c_int32
        self._security.SecKeychainCopyDefault.argtypes = [
            ctypes.POINTER(ctypes.c_void_p)
        ]
        self._security.SecKeychainCopyDefault.restype = ctypes.c_int32
        self._security.SecKeychainGetUserInteractionAllowed.argtypes = [
            ctypes.POINTER(ctypes.c_ubyte)
        ]
        self._security.SecKeychainGetUserInteractionAllowed.restype = ctypes.c_int32
        self._security.SecKeychainSetUserInteractionAllowed.argtypes = [
            ctypes.c_ubyte
        ]
        self._security.SecKeychainSetUserInteractionAllowed.restype = ctypes.c_int32

    def _string(self, value: str) -> int:
        ref = self._core.CFStringCreateWithCString(
            None,
            value.encode("utf-8"),
            self._UTF8,
        )
        if not ref:
            raise OSError("failed to create Keychain string")
        return ref

    def _data(self, value: bytes) -> int:
        buffer = (ctypes.c_uint8 * len(value)).from_buffer_copy(value)
        ref = self._core.CFDataCreate(None, buffer, len(value))
        if not ref:
            raise OSError("failed to create Keychain data")
        return ref

    def _dictionary(self, entries: list[tuple[int, int]]) -> int:
        ref = self._core.CFDictionaryCreateMutable(
            None,
            0,
            ctypes.byref(self._key_callbacks),
            ctypes.byref(self._value_callbacks),
        )
        if not ref:
            raise OSError("failed to create Keychain query")
        for key, value in entries:
            self._core.CFDictionarySetValue(ref, key, value)
        return ref

    def _identity_entries(
        self,
        *,
        for_add: bool = False,
    ) -> tuple[list[tuple[int, int]], list[int]]:
        service = self._string(self._service)
        account = self._string(self._account)
        keychain_entry = (
            (self._k_sec_use_keychain, self._default_keychain)
            if for_add
            else (
                self._k_sec_match_search_list,
                self._default_keychain_search_list,
            )
        )
        return (
            [
                (self._k_sec_class, self._k_sec_class_generic),
                (self._k_sec_attr_service, service),
                (self._k_sec_attr_account, account),
                keychain_entry,
            ],
            [service, account],
        )

    def _authentication_entry(self, *, skip_protected: bool) -> tuple[int, int]:
        mode = (
            self._k_sec_use_authentication_ui_skip
            if skip_protected
            else self._k_sec_use_authentication_ui_fail
        )
        return self._k_sec_use_authentication_ui, mode

    @contextmanager
    def _without_user_interaction(self):
        with self._interaction_lock:
            previous = ctypes.c_ubyte(1)
            previous_status = int(
                self._security.SecKeychainGetUserInteractionAllowed(
                    ctypes.byref(previous)
                )
            )
            status = int(
                self._security.SecKeychainSetUserInteractionAllowed(
                    ctypes.c_ubyte(0)
                )
            )
            if status != self._ERR_SUCCESS:
                raise OSError(
                    f"failed to disable Keychain interaction: {status}"
                )
            try:
                yield
            finally:
                restore = previous.value if previous_status == self._ERR_SUCCESS else 1
                self._security.SecKeychainSetUserInteractionAllowed(
                    ctypes.c_ubyte(restore)
                )

    def read(self) -> tuple[str, int]:
        entries, owned = self._identity_entries()
        query = self._dictionary(
            entries
            + [
                (self._k_sec_return_data, self._k_cf_true),
                (self._k_sec_match_limit, self._k_sec_match_limit_one),
                self._authentication_entry(skip_protected=True),
            ]
        )
        result = ctypes.c_void_p()
        try:
            with self._without_user_interaction():
                status = int(
                    self._security.SecItemCopyMatching(
                        query,
                        ctypes.byref(result),
                    )
                )
                if status != self._ERR_SUCCESS or not result.value:
                    return "", status
                length = self._core.CFDataGetLength(result.value)
                pointer = self._core.CFDataGetBytePtr(result.value)
                raw = ctypes.string_at(pointer, length) if length > 0 else b""
                return raw.decode("utf-8"), status
        finally:
            if result.value:
                self._core.CFRelease(result.value)
            self._core.CFRelease(query)
            for ref in owned:
                self._core.CFRelease(ref)

    def write(self, value: str) -> int:
        encoded = value.encode("utf-8")
        secret = self._data(encoded)
        entries, owned = self._identity_entries()
        noninteractive = [self._authentication_entry(skip_protected=False)]
        query = self._dictionary(entries + noninteractive)
        attrs = self._dictionary([(self._k_sec_value_data, secret)])
        try:
            with self._without_user_interaction():
                status = int(self._security.SecItemUpdate(query, attrs))
                if status != self._ERR_ITEM_NOT_FOUND:
                    return status
                add_entries, add_owned = self._identity_entries(for_add=True)
                add_query = self._dictionary(
                    add_entries
                    + [(self._k_sec_value_data, secret)]
                    + noninteractive
                )
                try:
                    status = int(self._security.SecItemAdd(add_query, None))
                    if status == self._ERR_DUPLICATE_ITEM:
                        return int(self._security.SecItemUpdate(query, attrs))
                    return status
                finally:
                    self._core.CFRelease(add_query)
                    for ref in add_owned:
                        self._core.CFRelease(ref)
        finally:
            self._core.CFRelease(attrs)
            self._core.CFRelease(query)
            self._core.CFRelease(secret)
            for ref in owned:
                self._core.CFRelease(ref)

    def delete(self) -> int:
        entries, owned = self._identity_entries()
        query = self._dictionary(
            entries
            + [
                self._authentication_entry(skip_protected=False)
            ]
        )
        try:
            with self._without_user_interaction():
                return int(self._security.SecItemDelete(query))
        finally:
            self._core.CFRelease(query)
            for ref in owned:
                self._core.CFRelease(ref)


class _MacSecurityCommand:
    """Use Apple's stable security executable without putting secrets in argv."""

    _ERR_SUCCESS = 0
    _ERR_ITEM_NOT_FOUND = -25300
    _SECURITY = "/usr/bin/security"

    def __init__(
        self,
        service: str,
        account: str,
        *,
        timeout_seconds: float = 1.0,
        encoded_value: bool = True,
    ):
        self._service = self._validated_identifier(service)
        self._account = self._validated_identifier(account)
        self._timeout_seconds = max(0.1, float(timeout_seconds))
        self._encoded_value = bool(encoded_value)

    @staticmethod
    def _validated_identifier(value: str) -> str:
        text = str(value or "").strip()
        allowed = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
        if not text or len(text) > 160 or any(char not in allowed for char in text):
            raise ValueError("invalid Keychain service or account identifier")
        return text

    @staticmethod
    def _status(result: subprocess.CompletedProcess[str]) -> int:
        if result.returncode == 0:
            return 0
        match = re.search(r"returned\s+(-?\d+)", result.stderr or "")
        if match:
            return int(match.group(1))
        if result.returncode == 44:
            return _MacSecurityCommand._ERR_ITEM_NOT_FOUND
        return -1

    def _run(
        self,
        arguments: list[str],
        *,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [self._SECURITY, *arguments],
            input=input_text,
            check=False,
            capture_output=True,
            text=True,
            timeout=self._timeout_seconds,
        )

    def read(self) -> tuple[str, int]:
        result = self._run(
            ["-i"],
            input_text=(
                f"find-generic-password -a {self._account} "
                f"-s {self._service} -w\n"
            ),
        )
        status = self._status(result)
        if status != 0:
            return "", status
        stored = result.stdout.strip()
        if not self._encoded_value:
            return stored, status
        try:
            value = base64.b64decode(stored, validate=True).decode("utf-8")
        except (UnicodeError, ValueError):
            return "", -1
        return value, status

    def write(self, value: str) -> int:
        stored = (
            base64.b64encode(value.encode("utf-8")).decode("ascii")
            if self._encoded_value
            else value
        )
        result = self._run(
            ["-i"],
            input_text=(
                f"add-generic-password -U -a {self._account} "
                f"-s {self._service} -T {self._SECURITY} -w {stored}\n"
            ),
        )
        return self._status(result)

    def delete(self) -> int:
        result = self._run(
            [
                "delete-generic-password",
                "-a",
                self._account,
                "-s",
                self._service,
            ]
        )
        return self._status(result)


class MacKeychainSecretStore:
    """Store the model credential in the user's macOS login keychain."""

    default_service = "com.debrief.app.llm-api-key.v4"
    previous_service = "com.debrief.app.llm-api-key.v3"
    older_service = "com.debrief.app.llm-api-key.v2"
    legacy_service = "com.debrief.app.llm-api-key"
    default_account = "default"
    _ERR_AUTH_FAILED = -25293

    def __init__(
        self,
        service: str | None = None,
        account: str | None = None,
        *,
        backend: Any = None,
        read_timeout_seconds: float = 1.5,
    ):
        self.service = (
            (service or self.default_service).strip() or self.default_service
        )
        self.account = (
            (account or self.default_account).strip() or self.default_account
        )
        self._backend = backend
        self._legacy_backends: tuple[Any, ...] = ()
        self._read_timeout_seconds = max(0.05, float(read_timeout_seconds))
        self._state_lock = threading.Lock()
        self._read_state = "not_read"
        self._last_status: int | None = None
        if self._backend is None and sys.platform == "darwin":
            try:
                self._backend = _MacSecurityCommand(self.service, self.account)
            except (OSError, AttributeError, ValueError) as exc:
                logger.warning("macOS 钥匙串当前安全槽位不可用: {}", exc)
            if self._backend is not None and service is None:
                legacy_backends: list[Any] = []
                for constructor, legacy_service, options in (
                    (_MacSecurityCommand, self.previous_service, {}),
                    (
                        _MacSecurityCommand,
                        self.older_service,
                        {"encoded_value": False},
                    ),
                    (_MacSecurityFramework, self.older_service, {}),
                    (
                        _MacSecurityCommand,
                        self.legacy_service,
                        {"encoded_value": False},
                    ),
                    (_MacSecurityFramework, self.legacy_service, {}),
                ):
                    try:
                        legacy_backends.append(
                            constructor(legacy_service, self.account, **options)
                        )
                    except (OSError, AttributeError, ValueError) as exc:
                        logger.warning(
                            "跳过暂时不可读的旧版 macOS 钥匙串槽位 {}: {}",
                            legacy_service,
                            exc,
                        )
                self._legacy_backends = tuple(legacy_backends)
        if self._backend is None:
            self._set_read_state("unavailable")

    def _set_read_state(self, state: str, status: int | None = None) -> None:
        with self._state_lock:
            self._read_state = state
            self._last_status = status

    @property
    def read_state(self) -> str:
        with self._state_lock:
            return self._read_state

    @property
    def last_status(self) -> int | None:
        with self._state_lock:
            return self._last_status

    def read(self) -> str:
        if self._backend is None:
            self._set_read_state("unavailable")
            return ""
        completed = threading.Event()
        result: dict[str, Any] = {}

        def read_keychain() -> None:
            try:
                result["value"], result["status"] = self._backend.read()
                if result["status"] == _MacSecurityFramework._ERR_ITEM_NOT_FOUND:
                    denied_status: int | None = None
                    for legacy_backend in self._legacy_backends:
                        legacy_value, legacy_status = legacy_backend.read()
                        if legacy_status == _MacSecurityFramework._ERR_ITEM_NOT_FOUND:
                            continue
                        if legacy_status == self._ERR_AUTH_FAILED:
                            denied_status = legacy_status
                            continue
                        if legacy_status == _MacSecurityFramework._ERR_SUCCESS and not legacy_value:
                            continue
                        result["value"] = legacy_value
                        result["status"] = legacy_status
                        result["legacy"] = True
                        if legacy_status == 0 and legacy_value:
                            result["migration_status"] = self._backend.write(legacy_value)
                        break
                    else:
                        if denied_status is not None:
                            result["status"] = denied_status
            except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
                result["error"] = exc
            finally:
                completed.set()

        threading.Thread(
            target=read_keychain,
            name="debrief-keychain-read",
            daemon=True,
        ).start()
        if not completed.wait(self._read_timeout_seconds):
            self._set_read_state("timeout")
            logger.warning("macOS Keychain 读取超时，跳过本次自动恢复")
            return ""
        if "error" in result:
            self._set_read_state("error")
            logger.warning("macOS Keychain 读取失败，继续使用本地配置")
            return ""
        value = str(result.get("value") or "")
        status = int(result.get("status", _MacSecurityFramework._ERR_ITEM_NOT_FOUND))
        if status == self._ERR_AUTH_FAILED:
            self._set_read_state("access_denied", status)
            logger.warning("macOS Keychain 拒绝当前应用身份读取，状态码 {}", status)
            return ""
        if status == _MacSecurityFramework._ERR_ITEM_NOT_FOUND:
            self._set_read_state("missing", status)
            return ""
        if status != 0:
            self._set_read_state("error", status)
            logger.warning("macOS Keychain 读取失败，状态码 {}", status)
            return ""
        if result.get("legacy") and result.get("migration_status") not in {None, 0}:
            logger.warning(
                "旧版 macOS Keychain 密钥已读取，但迁移新安全槽位失败，状态码 {}",
                result["migration_status"],
            )
        self._set_read_state("ready", status)
        return value.rstrip("\r\n")

    def write(self, value: str) -> bool:
        secret = (value or "").strip()
        if not secret:
            return self.delete()
        if self._backend is None:
            self._set_read_state("unavailable")
            return False
        try:
            status = self._backend.write(secret)
        except (OSError, UnicodeError, subprocess.SubprocessError):
            self._set_read_state("error")
            logger.warning("macOS Keychain 写入失败，API Key 仅保留在当前会话")
            return False
        if status != 0:
            self._set_read_state(
                "access_denied" if status == self._ERR_AUTH_FAILED else "error",
                status,
            )
            logger.warning(
                "macOS Keychain 写入失败，状态码 {}，API Key 仅保留在当前会话",
                status,
            )
            return False
        self._set_read_state("ready", status)
        return True

    def delete(self) -> bool:
        if self._backend is None:
            return False
        try:
            status = self._backend.delete()
        except (OSError, subprocess.SubprocessError):
            logger.warning("macOS Keychain 清理失败")
            return False
        return status in {0, _MacSecurityFramework._ERR_ITEM_NOT_FOUND}


class SystemKeyringSecretStore:
    """Store model credentials in the native Windows or Linux keyring."""

    default_service = "com.debrief.app.llm-api-key"
    default_account = "default"

    def __init__(
        self,
        service: str | None = None,
        account: str | None = None,
        *,
        backend: Any = _AUTO_KEYRING_BACKEND,
        read_timeout_seconds: float = 1.5,
        platform_name: str | None = None,
    ):
        self.service = (
            (service or self.default_service).strip() or self.default_service
        )
        self.account = (
            (account or self.default_account).strip() or self.default_account
        )
        self.platform_name = platform_name or sys.platform
        self._read_timeout_seconds = max(0.05, float(read_timeout_seconds))
        self._backend = None
        if backend is not _AUTO_KEYRING_BACKEND:
            self._backend = backend
            return
        try:
            import keyring

            candidate = keyring.get_keyring()
            priority = float(getattr(candidate, "priority", 0))
            if priority > 0:
                self._backend = candidate
            else:
                logger.warning("系统凭据存储不可用，API Key 将仅保留在当前会话")
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            logger.exception("系统凭据存储初始化失败")

    def _call_backend(
        self,
        operation: Callable[[], Any],
        *,
        action: str,
    ) -> tuple[bool, Any]:
        completed = threading.Event()
        result: dict[str, Any] = {}

        def invoke() -> None:
            try:
                result["value"] = operation()
            except Exception as exc:
                result["error"] = exc
            finally:
                completed.set()

        threading.Thread(
            target=invoke,
            name=f"debrief-system-keyring-{action}",
            daemon=True,
        ).start()
        if not completed.wait(self._read_timeout_seconds):
            logger.warning("系统凭据存储{}超时，继续使用当前会话配置", action)
            return False, None
        if "error" in result:
            logger.warning("系统凭据存储{}失败，继续使用当前会话配置", action)
            return False, None
        return True, result.get("value")

    @property
    def available(self) -> bool:
        return self._backend is not None

    @property
    def storage_label(self) -> str:
        if self.platform_name == "win32":
            return "Windows 凭据管理器"
        if self.platform_name.startswith("linux"):
            return "Linux 密钥环"
        return "系统安全存储"

    def read(self) -> str:
        if self._backend is None:
            return ""
        succeeded, value = self._call_backend(
            lambda: self._backend.get_password(
                self.service,
                self.account,
            ),
            action="读取",
        )
        if not succeeded:
            return ""
        return str(value or "").rstrip("\r\n")

    def write(self, value: str) -> bool:
        secret = (value or "").strip()
        if not secret:
            return self.delete()
        if self._backend is None:
            return False
        succeeded, _ = self._call_backend(
            lambda: self._backend.set_password(
                self.service,
                self.account,
                secret,
            ),
            action="写入",
        )
        return succeeded

    def delete(self) -> bool:
        if self._backend is None:
            return False
        succeeded, _ = self._call_backend(
            lambda: self._backend.delete_password(
                self.service,
                self.account,
            ),
            action="清理",
        )
        return succeeded


def _default_secret_store() -> MacKeychainSecretStore | SystemKeyringSecretStore | None:
    if os.getenv("DEBRIEF_USE_KEYCHAIN") == "0":
        return None
    if sys.platform == "darwin":
        return MacKeychainSecretStore(
            service=os.getenv("DEBRIEF_KEYCHAIN_SERVICE") or None,
            account=os.getenv("DEBRIEF_KEYCHAIN_ACCOUNT") or None,
        )
    if sys.platform in {"win32", "linux"}:
        return SystemKeyringSecretStore(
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


def _config_backup_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.bak")


def _read_config_mapping(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("config root must be a JSON object")
    return data


def _atomic_write_config(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    fd, raw_temporary = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
        text=True,
    )
    temporary = Path(raw_temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
            if os.name != "nt":
                os.fchmod(handle.fileno(), 0o600)
        os.replace(temporary, path)
        if os.name != "nt":
            os.chmod(path, 0o600)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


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
        self._secret_dirty = False
        self._secret_tombstone = False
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
            retired_keys_present = False
            recovered_from_backup = False
            user_data: dict[str, Any] | None = None
            backup_path = _config_backup_path(self.path)
            if self.path.exists():
                try:
                    # utf-8-sig 兼容 Windows / PowerShell 写出的 BOM
                    user_data = _read_config_mapping(self.path)
                except (OSError, json.JSONDecodeError, ValueError) as exc:
                    logger.warning("config.json 读取失败，尝试恢复备份: {}", exc)
            if user_data is None and backup_path.exists():
                try:
                    user_data = _read_config_mapping(backup_path)
                    recovered_from_backup = True
                    logger.warning("已从 config.json.bak 恢复本地配置")
                except (OSError, json.JSONDecodeError, ValueError) as exc:
                    logger.warning("config.json 备份也无法读取，使用默认值: {}", exc)
            if user_data is not None:
                retired_keys_present = bool(_RETIRED_CONFIG_KEYS.intersection(user_data))
                api_key_present_in_json = "api_key" in user_data
                for key, value in user_data.items():
                    if key in CONFIG_SCHEMA:
                        if key == "api_key" and self._api_key_from_env:
                            continue
                        _, default = CONFIG_SCHEMA[key]
                        merged[key] = _coerce(value, default)
                plaintext_api_key = str(user_data.get("api_key") or "").strip()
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
                self._secret_session_only = bool(plaintext_api_key)
            self._values = merged
            self._secret_dirty = False
            self._secret_tombstone = bool(
                api_key_present_in_json and not plaintext_api_key
            )
            if plaintext_api_key and not self._api_key_from_env:
                # Migrate legacy plaintext into secure storage. If no secure
                # store is active or the write fails, remove the disk copy and
                # keep the key only in this process.
                self._secret_dirty = True
                self.save()
            elif retired_keys_present or recovered_from_backup:
                self.save()

    def save(self) -> None:
        with self._lock:
            data = dict(self._values)
            if self._api_key_from_env:
                data.pop("api_key", None)
            if self._secret_store is not None:
                secret = str(data.pop("api_key", "") or "").strip()
                if not self._api_key_from_env and self._secret_dirty:
                    if self._secret_store.write(secret):
                        self._secret_session_only = False
                        self._secret_tombstone = False
                    else:
                        self._secret_session_only = bool(secret)
                        if not secret:
                            # A non-secret tombstone prevents a failed
                            # Keychain delete from restoring an older key on
                            # the next launch.
                            self._secret_tombstone = True
                            data["api_key"] = ""
                    self._secret_dirty = False
                elif self._secret_tombstone:
                    data["api_key"] = ""
            elif not self._api_key_from_env:
                secret = str(data.pop("api_key", "") or "").strip()
                self._secret_session_only = bool(secret)
            try:
                _atomic_write_config(self.path, data)
                _atomic_write_config(_config_backup_path(self.path), data)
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
                if self._secret_store.read_state == "access_denied":
                    return "macOS 钥匙串（需重新验证）"
                if self._secret_store.read_state == "timeout":
                    return "macOS 钥匙串（本次读取超时）"
                if self._secret_store.read_state in {"error", "unavailable"}:
                    return "macOS 钥匙串不可用"
                return "macOS 钥匙串"
            if isinstance(self._secret_store, SystemKeyringSecretStore):
                if not self._secret_store.available:
                    return "系统安全存储不可用"
                return self._secret_store.storage_label
            if self._secret_store is not None:
                return "系统安全存储"
            return "仅当前会话"

    def api_key_recovery_message(self) -> str:
        """Explain a secure-store failure without treating it as a new setup."""
        with self._lock:
            if self._api_key_from_env or not isinstance(
                self._secret_store, MacKeychainSecretStore
            ):
                return ""
            state = self._secret_store.read_state
            if state == "access_denied":
                return (
                    "旧版安全槽位无法由当前版本读取。模型和 API Base 已保留；"
                    "请最后重新输入一次 API Key，保存后升级 debrief 不再需要重复输入。"
                )
            if state == "timeout":
                return (
                    "macOS 钥匙串本次读取超时。模型和 API Base 已保留；"
                    "可以重试打开此页面，或重新输入 API Key。"
                )
            if state in {"error", "unavailable"}:
                return (
                    "macOS 钥匙串当前不可用。模型和 API Base 已保留；"
                    "重新输入的 API Key 将只在安全保存成功后跨会话保留。"
                )
            return ""

    def retry_api_key_recovery(self) -> bool:
        """Retry a transient macOS Keychain read before asking for re-entry."""
        recovered = self.read_api_key_recovery_candidate()
        return self.apply_api_key_recovery(recovered)

    def read_api_key_recovery_candidate(self) -> str:
        """Read a recoverable Keychain secret without mutating subscribers."""
        with self._lock:
            current = str(self._values.get("api_key") or "").strip()
            if current:
                return ""
            if (
                self._api_key_from_env
                or self._secret_tombstone
                or not isinstance(self._secret_store, MacKeychainSecretStore)
                or self._secret_store.read_state
                not in {"access_denied", "error", "timeout", "unavailable"}
            ):
                return ""
            store = self._secret_store

        return str(store.read() or "").strip()

    def apply_api_key_recovery(self, recovered: str) -> bool:
        """Apply a secret read in the background and notify on the caller thread."""
        recovered = str(recovered or "").strip()
        if not recovered:
            return False

        with self._lock:
            if self._secret_tombstone:
                return False
            current = str(self._values.get("api_key") or "").strip()
            if current:
                return True
            self._values["api_key"] = recovered
            self._secret_session_only = False
            self._secret_dirty = False
        self._notify({"api_key": recovered})
        return True

    def set(self, key: str, value: Any, save: bool = True) -> None:
        with self._lock:
            if key in CONFIG_SCHEMA:
                _, default = CONFIG_SCHEMA[key]
                value = _coerce(value, default)
            self._values[key] = value
            if key == "api_key" and not self._api_key_from_env:
                self._secret_dirty = True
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
            if "api_key" in kv and not self._api_key_from_env:
                self._secret_dirty = True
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

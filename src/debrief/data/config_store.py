"""运行时配置管理 —— config.json + .env 合并。复用自 screen-copilot 风格，schema 精简。"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

from loguru import logger


CONFIG_SCHEMA: dict[str, tuple[str, Any]] = {
    "provider":    ("MODEL_PROVIDER", "auto"),
    "model":       ("MODEL", "openai/gemini-2.5-pro"),
    "api_key":     ("API_KEY", ""),
    "api_base":    ("API_BASE", "https://www.dmxapi.com/v1"),
    "max_tokens":  ("MAX_TOKENS", 2048),
    "temperature": ("TEMPERATURE", 0.3),
    "teacher_id":  ("DEBRIEF_TEACHER", "mira"),
    "teacher_presence": ("DEBRIEF_TEACHER_PRESENCE", "standard"),
}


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
    def __init__(self, config_json_path: Path):
        self.path = Path(config_json_path)
        self._lock = threading.RLock()
        self._values: dict[str, Any] = {}
        self._subscribers: list[Callable[[dict[str, Any]], None]] = []
        self.load()

    def load(self) -> None:
        with self._lock:
            merged: dict[str, Any] = {}
            for key, (env_name, default) in CONFIG_SCHEMA.items():
                env_val = os.getenv(env_name)
                merged[key] = _coerce(env_val, default) if env_val is not None else default
            if self.path.exists():
                try:
                    # utf-8-sig 兼容 Windows / PowerShell 写出的 BOM
                    user_data = json.loads(self.path.read_text(encoding="utf-8-sig"))
                    for key, value in user_data.items():
                        if key in CONFIG_SCHEMA:
                            _, default = CONFIG_SCHEMA[key]
                            merged[key] = _coerce(value, default)
                except (OSError, json.JSONDecodeError):
                    logger.exception("config.json 读取失败，用默认值")
            self._values = merged

    def save(self) -> None:
        with self._lock:
            data = dict(self._values)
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

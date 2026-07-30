"""Provider detection and model discovery for official and relay APIs."""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
import time
from typing import Any, Callable, Mapping
from urllib.parse import urlparse, urlunparse

import requests


_MAX_DISCOVERY_PAGES = 20
_MAX_DISCOVERY_ATTEMPTS = 3
_DEFAULT_DISCOVERY_TOTAL_TIMEOUT = 20.0
_TRANSIENT_DISCOVERY_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_DISCOVERY_RETRY_DELAYS = (0.15, 0.3)
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_RESOURCE_PATH_SUFFIXES = (
    "/chat/completions",
    "/responses",
    "/messages",
    "/models",
)


def ensure_loopback_proxy_bypass(endpoint: str) -> None:
    """Keep local model traffic on-device even when a desktop proxy is active."""
    if (urlparse(endpoint).hostname or "").lower() not in _LOOPBACK_HOSTS:
        return
    for variable in ("NO_PROXY", "no_proxy"):
        existing = [
            item.strip()
            for item in os.environ.get(variable, "").split(",")
            if item.strip()
        ]
        seen = {item.lower() for item in existing}
        additions = [host for host in sorted(_LOOPBACK_HOSTS) if host.lower() not in seen]
        if additions:
            os.environ[variable] = ",".join([*existing, *additions])


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    default_base: str
    protocol: str
    model_prefix: str


PROVIDERS: dict[str, ProviderSpec] = {
    "relay": ProviderSpec("relay", "自定义中转站", "", "OpenAI 兼容", "openai"),
    "openai": ProviderSpec("openai", "OpenAI 官方", "https://api.openai.com/v1", "OpenAI", "openai"),
    "anthropic": ProviderSpec("anthropic", "Claude 官方", "https://api.anthropic.com/v1", "Anthropic", "anthropic"),
    "gemini": ProviderSpec(
        "gemini",
        "Gemini 官方",
        "https://generativelanguage.googleapis.com/v1beta",
        "Gemini",
        "gemini",
    ),
    "deepseek": ProviderSpec(
        "deepseek",
        "DeepSeek 官方",
        "https://api.deepseek.com/v1",
        "OpenAI 兼容",
        "deepseek",
    ),
}


@dataclass(frozen=True)
class ModelOption:
    model_id: str
    routing_model: str
    display_name: str
    owner: str = ""
    context_window: int | None = None
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class DiscoveryResult:
    provider_id: str
    provider_name: str
    protocol: str
    endpoint: str
    models: tuple[ModelOption, ...]


class ModelDiscoveryError(RuntimeError):
    """Safe user-facing model discovery failure without credentials."""


def validate_api_base(api_base: str, *, allow_empty: bool = False) -> str:
    """Validate transport before a credential can be sent to a model host."""
    base = (api_base or "").strip().rstrip("/")
    if not base:
        if allow_empty:
            return ""
        raise ModelDiscoveryError("请填写中转站 API Base")
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ModelDiscoveryError("API Base 必须是完整的 http 或 https 地址")
    if parsed.username or parsed.password:
        raise ModelDiscoveryError("API Base 不能包含用户名或密码")
    if parsed.query or parsed.fragment:
        raise ModelDiscoveryError("API Base 不能包含查询参数或锚点")
    loopback_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme == "http" and (parsed.hostname or "").lower() not in loopback_hosts:
        raise ModelDiscoveryError("公网模型服务必须使用 HTTPS；HTTP 仅允许本机中转站")
    path = parsed.path.rstrip("/")
    for suffix in _RESOURCE_PATH_SUFFIXES:
        if path.endswith(suffix):
            path = path[: -len(suffix)].rstrip("/")
            break
    return urlunparse(parsed._replace(path=path))


def detect_provider(api_base: str) -> str:
    """Infer an official provider from its host; unknown hosts are relays."""
    host = (urlparse((api_base or "").strip()).hostname or "").lower()
    if host == "api.openai.com" or host.endswith(".api.openai.com"):
        return "openai"
    if host == "api.anthropic.com":
        return "anthropic"
    if host == "generativelanguage.googleapis.com":
        return "gemini"
    if host == "api.deepseek.com":
        return "deepseek"
    return "relay"


def resolve_provider(provider_id: str, api_base: str) -> ProviderSpec:
    selected = (provider_id or "auto").strip().lower()
    if selected == "auto":
        selected = detect_provider(api_base)
    return PROVIDERS.get(selected, PROVIDERS["relay"])


def provider_connection_name(provider_id: str, api_base: str) -> str:
    """Describe the endpoint without calling a compatible relay official."""
    provider = resolve_provider(provider_id, api_base)
    if provider.id == "relay":
        return provider.label
    base = validate_api_base(api_base or provider.default_base)
    if base.rstrip("/") == provider.default_base.rstrip("/"):
        return provider.label
    return f"{provider.label.removesuffix(' 官方')} 协议服务"


def models_endpoint(provider_id: str, api_base: str) -> str:
    provider = resolve_provider(provider_id, api_base)
    base = validate_api_base(api_base or provider.default_base)
    return f"{base}/models"


def discovery_headers(provider_id: str, api_base: str, api_key: str) -> dict[str, str]:
    provider = resolve_provider(provider_id, api_base)
    key = (api_key or "").strip()
    if not key:
        raise ModelDiscoveryError("请先填写 API Key，再读取可用模型")
    headers = {"Accept": "application/json"}
    if provider.id == "anthropic":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif provider.id == "gemini":
        headers["x-goog-api-key"] = key
    else:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def routing_model_name(provider_id: str, api_base: str, model_id: str) -> str:
    provider = resolve_provider(provider_id, api_base)
    raw = (model_id or "").strip()
    if provider.id == "gemini" and raw.startswith("models/"):
        raw = raw.removeprefix("models/")
    prefix = provider.model_prefix
    if raw.startswith(f"{prefix}/"):
        return raw
    return f"{prefix}/{raw}"


def provider_model_name(provider_id: str, api_base: str, routing_model: str) -> str:
    """Return the provider-native model ID shown in the picker."""
    provider = resolve_provider(provider_id, api_base)
    raw = (routing_model or "").strip()
    prefix = f"{provider.model_prefix}/"
    if raw.startswith(prefix):
        return raw.removeprefix(prefix)
    return raw


def runtime_api_base(provider_id: str, api_base: str) -> str | None:
    """Let LiteLLM use its built-in endpoint for untouched official URLs."""
    provider = resolve_provider(provider_id, api_base)
    base = validate_api_base(api_base, allow_empty=True)
    if provider.id != "relay" and base == provider.default_base.rstrip("/"):
        return None
    if provider.id == "anthropic" and base:
        parsed = urlparse(base)
        path = parsed.path.rstrip("/")
        if path.endswith("/v1"):
            path = path[:-len("/v1")].rstrip("/")
            return urlunparse(parsed._replace(path=path))
    return base or None


def model_display_name(model: str) -> str:
    """Turn a LiteLLM route into a compact user-facing model name."""
    raw = (model or "").strip().rsplit("/", 1)[-1]
    if not raw:
        return "复盘模型"
    lowered = raw.lower()
    claude = re.fullmatch(r"claude-(opus|sonnet|haiku)-(\d+)-(\d+)", lowered)
    if claude:
        return f"Claude {claude.group(1).title()} {claude.group(2)}.{claude.group(3)}"
    deepseek = re.fullmatch(r"deepseek-(v?\d+(?:\.\d+)?)-(.*)", lowered)
    if deepseek:
        version = deepseek.group(1).upper()
        return f"DeepSeek {version} {deepseek.group(2).replace('-', ' ').title()}".strip()
    gpt = re.fullmatch(r"gpt-(\d+(?:\.\d+)?)(?:-(.*))?", lowered)
    if gpt:
        suffix = f" {gpt.group(2).replace('-', ' ').title()}" if gpt.group(2) else ""
        return f"GPT-{gpt.group(1)}{suffix}"
    gemini = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)(?:-(.*))?", lowered)
    if gemini:
        suffix = f" {gemini.group(2).replace('-', ' ').title()}" if gemini.group(2) else ""
        return f"Gemini {gemini.group(1)}{suffix}"
    return raw


_NON_TEXT_MODEL_MARKERS = (
    "embedding",
    "moderation",
    "realtime",
    "transcribe",
    "speech",
    "whisper",
    "tts",
    "dall-e",
    "sora",
    "image",
    "computer-use",
)


def _is_text_generation_model(model_id: str) -> bool:
    lowered = model_id.lower()
    return bool(lowered) and not any(marker in lowered for marker in _NON_TEXT_MODEL_MARKERS)


def parse_model_response(
    provider_id: str,
    api_base: str,
    payload: Mapping[str, Any],
) -> tuple[ModelOption, ...]:
    """Parse OpenAI/Anthropic ``data`` or Gemini ``models`` responses."""
    provider = resolve_provider(provider_id, api_base)
    rows: Any = payload.get("models") if provider.id == "gemini" else payload.get("data")
    if not isinstance(rows, list):
        raise ModelDiscoveryError("模型接口返回了无法识别的数据格式")

    parsed: list[ModelOption] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if provider.id == "gemini":
            methods = row.get("supportedGenerationMethods") or row.get("supported_actions") or []
            if methods and not any(str(method).lower() == "generatecontent" for method in methods):
                continue
            raw_id = str(row.get("baseModelId") or row.get("name") or "").strip()
            raw_id = raw_id.removeprefix("models/")
            display_name = str(row.get("displayName") or raw_id).strip()
            context_window = _optional_int(row.get("inputTokenLimit"))
            max_output = _optional_int(row.get("outputTokenLimit"))
        else:
            raw_id = str(row.get("id") or "").strip()
            display_name = str(row.get("display_name") or raw_id).strip()
            context_window = _optional_int(row.get("max_input_tokens"))
            max_output = _optional_int(row.get("max_tokens"))
        if not raw_id or raw_id in seen or not _is_text_generation_model(raw_id):
            continue
        seen.add(raw_id)
        parsed.append(
            ModelOption(
                model_id=raw_id,
                routing_model=routing_model_name(provider.id, api_base, raw_id),
                display_name=display_name or raw_id,
                owner=str(row.get("owned_by") or provider.label).strip(),
                context_window=context_window,
                max_output_tokens=max_output,
            )
        )
    if not parsed:
        raise ModelDiscoveryError("接口已连接，但没有返回可用于文本复盘的模型")
    return tuple(parsed)


def _optional_int(value: Any) -> int | None:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


class ModelCatalog:
    def __init__(self, session: Any = None):
        self._session = session or requests

    def discover(
        self,
        provider_id: str,
        api_base: str,
        api_key: str,
        *,
        consent_version: int = 0,
        consent_scope: str = "",
        timeout: float = 10.0,
        total_timeout: float = _DEFAULT_DISCOVERY_TOTAL_TIMEOUT,
        cancelled: Callable[[], bool] | None = None,
    ) -> DiscoveryResult:
        self._raise_if_cancelled(cancelled)
        provider = resolve_provider(provider_id, api_base)
        base = (api_base or provider.default_base).strip()
        from .outbound_privacy import require_remote_data_consent

        require_remote_data_consent(
            provider_id=provider.id,
            api_base=base,
            consent_version=consent_version,
            consent_scope=consent_scope,
        )
        endpoint = models_endpoint(provider.id, base)
        headers = discovery_headers(provider.id, base, api_key)
        payload = self._discover_payload(
            provider.id,
            endpoint,
            headers,
            timeout=timeout,
            deadline=time.monotonic() + max(0.1, float(total_timeout)),
            cancelled=cancelled,
        )
        self._raise_if_cancelled(cancelled)
        return DiscoveryResult(
            provider_id=provider.id,
            provider_name=provider_connection_name(provider.id, base),
            protocol=provider.protocol,
            endpoint=endpoint,
            models=parse_model_response(provider.id, base, payload),
        )

    def _discover_payload(
        self,
        provider_id: str,
        endpoint: str,
        headers: Mapping[str, str],
        *,
        timeout: float,
        deadline: float,
        cancelled: Callable[[], bool] | None = None,
    ) -> Mapping[str, Any]:
        if provider_id not in {"anthropic", "gemini"}:
            return self._request_payload(
                endpoint,
                headers,
                timeout=timeout,
                deadline=deadline,
                cancelled=cancelled,
            )

        collection_key = "models" if provider_id == "gemini" else "data"
        params: dict[str, Any] = {
            "pageSize": 1000,
        } if provider_id == "gemini" else {
            "limit": 1000,
        }
        rows: list[Any] = []
        seen_cursors: set[str] = set()

        for _ in range(_MAX_DISCOVERY_PAGES):
            self._raise_if_cancelled(cancelled)
            payload = self._request_payload(
                endpoint,
                headers,
                timeout=timeout,
                deadline=deadline,
                params=params,
                cancelled=cancelled,
            )
            page_rows = payload.get(collection_key)
            if not isinstance(page_rows, list):
                raise ModelDiscoveryError("模型接口返回了无法识别的数据格式")
            rows.extend(page_rows)

            if provider_id == "gemini":
                cursor = str(payload.get("nextPageToken") or "").strip()
                cursor_param = "pageToken"
            else:
                if not payload.get("has_more"):
                    return {collection_key: rows}
                cursor = str(payload.get("last_id") or "").strip()
                cursor_param = "after_id"

            if not cursor:
                if provider_id == "anthropic":
                    raise ModelDiscoveryError("模型列表缺少下一页游标，请稍后重试")
                return {collection_key: rows}
            if cursor in seen_cursors:
                raise ModelDiscoveryError("模型列表分页游标重复，请稍后重试")
            seen_cursors.add(cursor)
            params[cursor_param] = cursor

        raise ModelDiscoveryError("模型列表页数异常，请改用手动模型名称")

    @staticmethod
    def _remaining_timeout(per_request_timeout: float, deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ModelDiscoveryError(
                "读取模型目录超时。可以重试，或直接填写模型名称继续。"
            )
        return max(0.05, min(float(per_request_timeout), remaining))

    def _request_payload(
        self,
        endpoint: str,
        headers: Mapping[str, str],
        *,
        timeout: float,
        deadline: float,
        params: Mapping[str, Any] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> Mapping[str, Any]:
        for attempt in range(1, _MAX_DISCOVERY_ATTEMPTS + 1):
            self._raise_if_cancelled(cancelled)
            request_kwargs: dict[str, Any] = {
                "headers": headers,
                "timeout": self._remaining_timeout(timeout, deadline),
                "allow_redirects": False,
            }
            if (urlparse(endpoint).hostname or "").lower() in _LOOPBACK_HOSTS:
                # A loopback model service must not be diverted through a desktop
                # HTTP proxy, which otherwise turns a healthy local relay into a
                # misleading 502 response.
                request_kwargs["proxies"] = {
                    "http": None,
                    "https": None,
                    "all": None,
                }
            if params is not None:
                request_kwargs["params"] = dict(params)
            try:
                response = self._session.get(endpoint, **request_kwargs)
            except requests.RequestException as exc:
                if attempt < _MAX_DISCOVERY_ATTEMPTS:
                    self._wait_before_retry(
                        attempt,
                        deadline,
                        cancelled=cancelled,
                    )
                    continue
                raise ModelDiscoveryError(
                    "无法连接模型服务，自动重试后仍未恢复。"
                    "请检查地址、网络或中转站状态"
                ) from exc
            self._raise_if_cancelled(cancelled)
            status = int(getattr(response, "status_code", 0) or 0)
            if (
                status in _TRANSIENT_DISCOVERY_STATUS_CODES
                and attempt < _MAX_DISCOVERY_ATTEMPTS
            ):
                self._wait_before_retry(
                    attempt,
                    deadline,
                    cancelled=cancelled,
                )
                continue
            if 300 <= status < 400:
                raise ModelDiscoveryError(
                    "模型服务要求跳转。请填写跳转后的最终 API Base；"
                    "为保护 API Key，debrief 不会自动携带密钥跳转。"
                )
            if status in {401, 403}:
                raise ModelDiscoveryError("API Key 无效，或当前账号没有读取模型的权限")
            if status == 404:
                raise ModelDiscoveryError("该地址没有提供模型列表接口，可以改用手动模型名称")
            if status == 429:
                raise ModelDiscoveryError(
                    "模型服务请求较多，自动重试后仍未恢复。"
                    "可以稍后重试，或直接填写模型名称继续。"
                )
            if status in _TRANSIENT_DISCOVERY_STATUS_CODES:
                raise ModelDiscoveryError(
                    "模型服务暂时不可用，自动重试后仍未恢复。"
                    "可以稍后重试，或直接填写模型名称继续。"
                )
            if status >= 400:
                raise ModelDiscoveryError(f"模型服务返回 HTTP {status}")
            try:
                payload = response.json()
            except (TypeError, ValueError) as exc:
                raise ModelDiscoveryError("模型服务返回的不是有效 JSON") from exc
            if not isinstance(payload, Mapping):
                raise ModelDiscoveryError("模型接口返回了无法识别的数据格式")
            return payload

        raise ModelDiscoveryError("模型服务暂时不可用，请稍后重试")

    @staticmethod
    def _raise_if_cancelled(
        cancelled: Callable[[], bool] | None,
    ) -> None:
        if cancelled is not None and cancelled():
            raise ModelDiscoveryError("已停止读取模型目录")

    @classmethod
    def _wait_before_retry(
        cls,
        attempt: int,
        deadline: float,
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> None:
        delay = _DISCOVERY_RETRY_DELAYS[
            min(attempt - 1, len(_DISCOVERY_RETRY_DELAYS) - 1)
        ]
        remaining = deadline - time.monotonic()
        if remaining <= delay:
            raise ModelDiscoveryError(
                "读取模型目录超时。可以重试，或直接填写模型名称继续。"
            )
        if cancelled is None:
            time.sleep(delay)
            return
        wake_at = time.monotonic() + delay
        while True:
            cls._raise_if_cancelled(cancelled)
            remaining_delay = wake_at - time.monotonic()
            if remaining_delay <= 0:
                return
            time.sleep(min(0.05, remaining_delay))

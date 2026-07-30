"""LLM 路由层 —— LiteLLM 多 provider 抽象。

复制自 screen-copilot 并精简：
- 去掉 ask_with_image / ask_with_images（debrief 不需要 vision）
- 保留 ask_with_messages 流式输出
- 保留 update_config 运行时热切换
- 未配置时保持断开，由用户选择官方服务或自己的中转站
"""
from __future__ import annotations

import asyncio
import os
import threading
from dataclasses import dataclass, replace
from types import ModuleType
from typing import AsyncIterator, Awaitable, Callable

from loguru import logger

from .model_catalog import (
    ensure_loopback_proxy_bypass,
    resolve_provider,
    runtime_api_base,
    validate_api_base,
)
from .outbound_privacy import (
    RemoteDataConsentRequired,
    require_remote_data_consent,
    sanitize_model_messages,
)


_LITELLM: ModuleType | None = None
RetryCallback = Callable[[dict], None]
TransportClose = Callable[[], Awaitable[None]]

_TRANSIENT_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}
_TRANSIENT_EXCEPTION_NAMES = {
    "APIConnectionError",
    "APITimeoutError",
    "InternalServerError",
    "RateLimitError",
    "ServiceUnavailableError",
}


def _stream_close_timeout_seconds() -> float:
    try:
        configured = float(os.getenv("DEBRIEF_LLM_CLOSE_TIMEOUT", "1.0"))
    except (TypeError, ValueError):
        configured = 1.0
    return min(5.0, max(0.05, configured))


class LLMStreamTimeout(TimeoutError):
    """A bounded stream timeout with enough context for honest recovery copy."""

    def __init__(self, phase: str, *, emitted_content: bool) -> None:
        super().__init__(f"LLM stream timed out during {phase}")
        self.phase = phase
        self.emitted_content = emitted_content


class LLMRedirectBlocked(RuntimeError):
    """A provider redirect that was stopped before credentials or source moved."""


class _RequestCoordinator:
    """Serialize provider calls shared by the main router and all snapshots."""

    def __init__(self) -> None:
        self._lease = threading.Lock()
        self._state_lock = threading.Lock()
        self._active_priority = 0
        self._active_loop: asyncio.AbstractEventLoop | None = None
        self._active_task: asyncio.Task | None = None
        self._preemption_requested_for: asyncio.Task | None = None

    async def acquire(self, priority: int = 0) -> None:
        while not self._lease.acquire(blocking=False):
            active_loop = None
            active_task = None
            with self._state_lock:
                if (
                    priority > self._active_priority
                    and self._active_loop is not None
                    and self._active_task is not None
                    and self._preemption_requested_for is not self._active_task
                ):
                    active_loop = self._active_loop
                    active_task = self._active_task
                    self._preemption_requested_for = active_task
            if active_loop is not None and active_task is not None:
                try:
                    active_loop.call_soon_threadsafe(active_task.cancel)
                    logger.info(
                        "前台模型任务正在接管通道，取消低优先级后台请求"
                    )
                except RuntimeError:
                    pass
            await asyncio.sleep(0.02)
        with self._state_lock:
            self._active_priority = int(priority)
            self._active_loop = asyncio.get_running_loop()
            self._active_task = asyncio.current_task()
            self._preemption_requested_for = None

    def release(self) -> None:
        with self._state_lock:
            self._active_priority = 0
            self._active_loop = None
            self._active_task = None
            self._preemption_requested_for = None
        self._lease.release()


def _get_litellm() -> ModuleType:
    """Load the large provider catalog only when the first model call starts."""
    global _LITELLM
    if _LITELLM is None:
        # The bundled cost map is pinned by uv.lock; avoid an unrelated
        # network request when the user starts a configured model call.
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        litellm.suppress_debug_info = True
        _LITELLM = litellm
    return _LITELLM


def _build_no_redirect_client(
    litellm_module: ModuleType,
    config: "LLMConfig",
    *,
    data_endpoint: str,
    timeout: float,
) -> tuple[object | None, TransportClose | None]:
    """Create one event-loop-bound transport for the supported provider."""
    if not isinstance(litellm_module, ModuleType) or litellm_module.__name__ != "litellm":
        return None, None

    provider = resolve_provider(config.provider, data_endpoint)
    from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

    handler = AsyncHTTPHandler(timeout=timeout)
    handler.client.follow_redirects = False
    if provider.id in {"openai", "relay"}:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=config.api_key or "__debrief_missing_key__",
            base_url=data_endpoint,
            http_client=handler.client,
            max_retries=0,
        )
        return client, handler.close

    return handler, handler.close


def _get_thinking_extra_body(model: str, *, json_mode: bool = False) -> dict | None:
    """Keep structured output deterministic and honor the Gemini opt-out."""
    lowered = (model or "").lower()
    if json_mode and lowered.startswith("deepseek/deepseek-v4-"):
        return {"thinking": {"type": "disabled"}}
    if os.environ.get("SC_DISABLE_THINKING", "0") != "1":
        return None
    if "gemini" not in lowered:
        return None
    return {
        "google": {
            "thinking_config": {
                "include_thoughts": False,
                "thinking_budget": 0,
            }
        }
    }


def _stream_delta_text(chunk: object) -> tuple[str, str]:
    """Return visible output and provider reasoning from object or dict chunks."""
    try:
        choices = (
            chunk.get("choices", [])
            if isinstance(chunk, dict)
            else getattr(chunk, "choices", [])
        )
        choice = choices[0]
        delta = (
            choice.get("delta", {})
            if isinstance(choice, dict)
            else getattr(choice, "delta", None)
        )
        if delta is None:
            return "", ""
        if isinstance(delta, dict):
            content = delta.get("content")
            reasoning = delta.get("reasoning_content")
        else:
            content = getattr(delta, "content", None)
            reasoning = getattr(delta, "reasoning_content", None)
    except (AttributeError, IndexError, KeyError, TypeError):
        return "", ""
    return str(content or ""), str(reasoning or "")


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _bounded_env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def _exception_status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _transient_failure_kind(exc: BaseException) -> str | None:
    status = _exception_status_code(exc)
    if status is not None:
        if status == 429:
            return "rate_limit"
        if status in _TRANSIENT_STATUS_CODES:
            return "service_unavailable"
        return None
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return "timeout" if isinstance(exc, TimeoutError) else "connection"
    if type(exc).__name__ in _TRANSIENT_EXCEPTION_NAMES:
        return "connection"
    return None


@dataclass
class LLMConfig:
    model: str
    api_key: str | None = None
    api_base: str | None = None
    provider: str = "auto"
    data_endpoint: str | None = None
    remote_data_consent_version: int = 0
    remote_data_consent_scope: str = ""
    max_tokens: int = 16000
    model_max_output_tokens: int | None = None
    temperature: float = 0.3

    @classmethod
    def from_env(cls, prefix: str = "") -> "LLMConfig":
        return cls(
            model=os.getenv(f"{prefix}MODEL", ""),
            api_key=os.getenv(f"{prefix}API_KEY"),
            api_base=os.getenv(f"{prefix}API_BASE") or None,
            provider=os.getenv(f"{prefix}MODEL_PROVIDER", "auto"),
            data_endpoint=os.getenv(f"{prefix}API_BASE"),
            remote_data_consent_version=int(
                os.getenv(f"{prefix}REMOTE_DATA_CONSENT_VERSION", "0")
            ),
            remote_data_consent_scope=os.getenv(
                f"{prefix}REMOTE_DATA_CONSENT_SCOPE", ""
            ),
            max_tokens=int(os.getenv(f"{prefix}MAX_TOKENS", "16000")),
            model_max_output_tokens=(
                int(os.getenv(f"{prefix}MODEL_MAX_OUTPUT_TOKENS", "0")) or None
            ),
            temperature=float(os.getenv(f"{prefix}TEMPERATURE", "0.3")),
        )


class LLMRouter:
    def __init__(
        self,
        config: LLMConfig,
        *,
        request_coordinator: _RequestCoordinator | None = None,
    ):
        self.config = config
        self._request_coordinator = request_coordinator or _RequestCoordinator()
        if not config.api_key:
            from loguru import logger
            logger.warning(
                "LLMRouter 初始化时 api_key 为空，模型任务会保持在待配置状态。"
                "请在设置中的模型链路或环境变量 API_KEY 里配置密钥。"
            )

    def update_config(self, new_config: LLMConfig) -> None:
        logger.info("LLMRouter 配置切换: model={} → {}", self.config.model, new_config.model)
        self.config = new_config

    def snapshot(self) -> "LLMRouter":
        """Freeze provider credentials and model selection for one background task."""
        return LLMRouter(
            replace(self.config),
            request_coordinator=self._request_coordinator,
        )

    async def ask_with_messages(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
        retry_callback: RetryCallback | None = None,
        request_priority: int = 0,
    ) -> AsyncIterator[str]:
        """Run one provider stream after prior project/model work has released it."""
        await self._request_coordinator.acquire(priority=request_priority)
        try:
            async for chunk in self._ask_with_messages_uncoordinated(
                messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
                retry_callback=retry_callback,
            ):
                yield chunk
        finally:
            self._request_coordinator.release()

    async def _ask_with_messages_uncoordinated(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
        retry_callback: RetryCallback | None = None,
    ) -> AsyncIterator[str]:
        """流式 yield 增量文本，并在首个字符前恢复短暂连接故障。

        temperature / max_tokens 缺省走 self.config; 调用方有特殊需求时 (如 tagline
        需要更高 temp 避免 stream 提前结束) 可以单独覆盖.
        json_mode=True 时强制 LLM 出 JSON (DeepSeek/OpenAI 兼容的 response_format).

        重试始终保持原 provider/model。流一旦输出过字符就不再重试，避免重复内容。
        """
        configured_api_base = str(self.config.api_base or "").strip()
        configured_data_endpoint = str(self.config.data_endpoint or "").strip()
        if not configured_api_base and not configured_data_endpoint:
            raise RemoteDataConsentRequired(
                "模型服务数据端点未配置，无法发送项目数据"
            )
        data_endpoint = validate_api_base(
            configured_data_endpoint or configured_api_base
        )
        expected_api_base = runtime_api_base(
            self.config.provider,
            data_endpoint,
        )
        if configured_api_base:
            supplied_api_base = validate_api_base(configured_api_base)
            if expected_api_base is None:
                same_official_route = (
                    supplied_api_base == data_endpoint
                    and runtime_api_base(
                        self.config.provider,
                        supplied_api_base,
                    )
                    is None
                )
                if not same_official_route:
                    raise RemoteDataConsentRequired(
                        "模型服务地址与已确认的数据发送范围不一致，请重新选择复盘模型"
                    )
                request_api_base = None
            elif supplied_api_base != expected_api_base:
                raise RemoteDataConsentRequired(
                    "模型服务地址与已确认的数据发送范围不一致，请重新选择复盘模型"
                )
            else:
                request_api_base = supplied_api_base
        else:
            request_api_base = expected_api_base
        ensure_loopback_proxy_bypass(data_endpoint)
        require_remote_data_consent(
            provider_id=self.config.provider,
            api_base=data_endpoint,
            consent_version=self.config.remote_data_consent_version,
            consent_scope=self.config.remote_data_consent_scope,
        )
        safe_messages, redaction = sanitize_model_messages(messages)
        if redaction.total:
            logger.info(
                "模型请求已遮盖 {} 处敏感内容: {}",
                redaction.total,
                ",".join(redaction.kinds),
            )
        legacy_timeout_s = _bounded_env_float(
            "DEBRIEF_LLM_TIMEOUT", 360.0, 0.01, 3600.0,
        )
        total_timeout_s = _bounded_env_float(
            "DEBRIEF_LLM_TOTAL_TIMEOUT", legacy_timeout_s, 0.01, 3600.0,
        )
        first_token_timeout_s = min(
            total_timeout_s,
            _bounded_env_float(
                "DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", 90.0, 0.01, 600.0,
            ),
        )
        idle_timeout_s = min(
            total_timeout_s,
            _bounded_env_float(
                "DEBRIEF_LLM_IDLE_TIMEOUT", 60.0, 0.01, 600.0,
            ),
        )
        configured_max_tokens = max(1, int(self.config.max_tokens or 16000))
        requested_max_tokens = (
            configured_max_tokens
            if max_tokens is None
            else max(1, int(max_tokens))
        )
        model_max_output_tokens = int(
            self.config.model_max_output_tokens or 0
        )
        effective_max_tokens = min(requested_max_tokens, configured_max_tokens)
        if model_max_output_tokens > 0:
            effective_max_tokens = min(
                effective_max_tokens,
                model_max_output_tokens,
            )
        kwargs: dict = {
            "model": model or self.config.model,
            "messages": safe_messages,
            "stream": True,
            # Retry only in this router so attempt caps and UI progress events
            # match the actual provider requests.
            "num_retries": 0,
            "max_tokens": effective_max_tokens,
            "temperature": temperature if temperature is not None else self.config.temperature,
            # Let the provider transport live for the full request. First-token
            # and stream-idle limits are enforced separately below.
            "timeout": total_timeout_s,
        }
        if self.config.api_key:
            kwargs["api_key"] = self.config.api_key
        if request_api_base is not None:
            kwargs["api_base"] = request_api_base
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        extra = _get_thinking_extra_body(kwargs["model"], json_mode=json_mode)
        if extra:
            kwargs["extra_body"] = extra

        max_attempts = _bounded_env_int("DEBRIEF_LLM_MAX_ATTEMPTS", 3, 1, 5)
        retry_base_s = _bounded_env_float("DEBRIEF_LLM_RETRY_BASE_SECONDS", 0.6, 0.0, 5.0)
        attempt = 1

        while True:
            response = None
            transport_close: TransportClose | None = None
            emitted_content = False
            received_activity = False
            failure: Exception | None = None
            try:
                litellm = _get_litellm()
                client, transport_close = _build_no_redirect_client(
                    litellm,
                    self.config,
                    data_endpoint=data_endpoint,
                    timeout=total_timeout_s,
                )
                if client is not None:
                    kwargs["client"] = client
                loop = asyncio.get_running_loop()
                total_deadline = loop.time() + total_timeout_s
                try:
                    response = await asyncio.wait_for(
                        litellm.acompletion(**kwargs),
                        timeout=min(first_token_timeout_s, total_timeout_s),
                    )
                except TimeoutError as exc:
                    raise LLMStreamTimeout(
                        "connection", emitted_content=False,
                    ) from exc

                iterator = response.__aiter__()
                first_content_deadline = loop.time() + first_token_timeout_s
                idle_deadline: float | None = None
                while True:
                    now = loop.time()
                    phase = "idle" if received_activity else "first_token"
                    phase_deadline = idle_deadline or first_content_deadline
                    wait_s = min(total_deadline, phase_deadline) - now
                    if wait_s <= 0:
                        if total_deadline <= phase_deadline:
                            phase = "total"
                        raise LLMStreamTimeout(
                            phase, emitted_content=emitted_content,
                        )
                    try:
                        chunk = await asyncio.wait_for(
                            anext(iterator), timeout=wait_s,
                        )
                    except StopAsyncIteration:
                        break
                    except TimeoutError as exc:
                        now = loop.time()
                        if total_deadline <= now:
                            phase = "total"
                        raise LLMStreamTimeout(
                            phase, emitted_content=emitted_content,
                        ) from exc
                    delta, reasoning = _stream_delta_text(chunk)
                    if delta:
                        emitted_content = True
                        yield delta
                    if delta or reasoning:
                        received_activity = True
                        idle_deadline = loop.time() + idle_timeout_s
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                failure = exc
            finally:
                close = getattr(response, "aclose", None)
                if callable(close):
                    try:
                        await asyncio.wait_for(
                            close(),
                            timeout=_stream_close_timeout_seconds(),
                        )
                    except TimeoutError:
                        logger.warning(
                            "关闭 LLM 流超时；释放模型通道以便后续任务恢复"
                        )
                    except Exception as exc:
                        logger.warning("关闭 LLM 流失败: {}", exc)
                kwargs.pop("client", None)
                if transport_close is not None:
                    try:
                        await asyncio.wait_for(
                            transport_close(),
                            timeout=_stream_close_timeout_seconds(),
                        )
                    except TimeoutError:
                        logger.warning(
                            "关闭模型网络连接超时；连接已从当前任务解除"
                        )
                    except Exception as exc:
                        logger.warning("关闭模型网络连接失败: {}", exc)

            if failure is None:
                return

            status_code = _exception_status_code(failure)
            if status_code is not None and 300 <= status_code < 400:
                raise LLMRedirectBlocked(
                    "模型服务要求跳转。请在设置中填写跳转后的最终 API Base；"
                    "为保护 API Key 和项目代码，debrief 已阻止自动跳转。"
                ) from failure

            failure_kind = _transient_failure_kind(failure)
            if emitted_content or failure_kind is None or attempt >= max_attempts:
                raise failure

            delay_s = min(4.0, retry_base_s * (2 ** (attempt - 1)))
            event = {
                "model": kwargs["model"],
                "attempt": attempt,
                "next_attempt": attempt + 1,
                "max_attempts": max_attempts,
                "delay_seconds": delay_s,
                "kind": failure_kind,
                "status_code": _exception_status_code(failure),
            }
            logger.warning(
                "LLM 瞬时故障，保持 model={} 并重试 {}/{}: kind={} status={}",
                kwargs["model"],
                attempt + 1,
                max_attempts,
                failure_kind,
                event["status_code"],
            )
            if retry_callback is not None:
                try:
                    retry_callback(event)
                except Exception:
                    logger.exception("LLM retry callback failed")
            attempt += 1
            if delay_s:
                await asyncio.sleep(delay_s)

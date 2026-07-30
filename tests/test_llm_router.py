from __future__ import annotations

import asyncio
import os
import sys
import threading
from types import ModuleType, SimpleNamespace

import pytest

from debrief.core.llm_router import (
    LLMConfig,
    LLMRedirectBlocked,
    LLMRouter,
    _RequestCoordinator,
    _build_no_redirect_client,
    _get_litellm,
    _stream_delta_text,
)
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    RemoteDataConsentRequired,
    remote_data_scope,
)


class _Stream:
    def __init__(self, chunks: list[str], failure: Exception | None = None):
        self._chunks = chunks
        self._failure = failure
        self.closed = False

    async def __aiter__(self):
        for text in self._chunks:
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content=text))]
            )
        if self._failure is not None:
            raise self._failure

    async def aclose(self) -> None:
        self.closed = True


class _HTTPError(RuntimeError):
    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


_TEST_DATA_ENDPOINT = "https://relay.example.com/v1"


def _consented_config(model: str, **kwargs) -> LLMConfig:
    endpoint = str(
        kwargs.get("data_endpoint")
        or kwargs.get("api_base")
        or _TEST_DATA_ENDPOINT
    )
    provider = str(kwargs.get("provider") or "relay")
    kwargs.setdefault("provider", provider)
    kwargs.setdefault("data_endpoint", endpoint)
    kwargs.setdefault(
        "remote_data_consent_version",
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
    )
    kwargs.setdefault(
        "remote_data_consent_scope",
        remote_data_scope(provider, endpoint),
    )
    return LLMConfig(model=model, **kwargs)


def test_litellm_uses_the_pinned_local_cost_catalog_by_default(monkeypatch) -> None:
    from debrief.core import llm_router

    fake_litellm = ModuleType("litellm")
    monkeypatch.delenv("LITELLM_LOCAL_MODEL_COST_MAP", raising=False)
    monkeypatch.setitem(sys.modules, "litellm", fake_litellm)
    monkeypatch.setattr(llm_router, "_LITELLM", None)

    assert llm_router._get_litellm() is fake_litellm
    assert os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("relay", "openai/local-model"),
        ("openai", "openai/gpt-5-mini"),
        ("deepseek", "deepseek/deepseek-chat"),
        ("anthropic", "anthropic/claude-sonnet-4-5"),
        ("gemini", "gemini/gemini-2.5-flash"),
    ],
)
def test_supported_provider_transports_disable_redirects(
    provider: str,
    model: str,
) -> None:
    endpoint = {
        "relay": "https://relay.example.com/v1",
        "openai": "https://api.openai.com/v1",
        "deepseek": "https://api.deepseek.com/v1",
        "anthropic": "https://api.anthropic.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
    }[provider]

    async def exercise() -> None:
        client, close = _build_no_redirect_client(
            _get_litellm(),
            _consented_config(
                model=model,
                provider=provider,
                api_key="secret",
                api_base=endpoint,
                data_endpoint=endpoint,
            ),
            data_endpoint=endpoint,
            timeout=5.0,
        )
        assert client is not None
        assert close is not None
        http_client = getattr(client, "client", None) or getattr(client, "_client", None)
        assert http_client is not None
        assert http_client.follow_redirects is False
        await close()

    asyncio.run(exercise())


def test_llm_router_applies_a_finite_request_timeout(monkeypatch) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)

        async def chunks():
            if False:
                yield None

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TIMEOUT", "17")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    asyncio.run(consume())

    assert captured["timeout"] == 17.0


@pytest.mark.parametrize(
    ("provider", "data_endpoint", "expected_api_base"),
    [
        ("anthropic", "https://api.anthropic.com/v1", None),
        (
            "anthropic",
            "https://claude-relay.example.com/v1",
            "https://claude-relay.example.com",
        ),
        (
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta",
            None,
        ),
        (
            "gemini",
            "https://gemini-relay.example.com/v1beta",
            "https://gemini-relay.example.com/v1beta",
        ),
    ],
)
def test_llm_router_separates_consent_endpoint_from_native_runtime_base(
    monkeypatch,
    provider: str,
    data_endpoint: str,
    expected_api_base: str | None,
) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Stream([])

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    model = {
        "anthropic": "anthropic/claude-sonnet-4-5",
        "gemini": "gemini/gemini-2.5-flash",
    }[provider]
    router = LLMRouter(
        _consented_config(
            model=model,
            provider=provider,
            api_key="secret",
            api_base=expected_api_base,
            data_endpoint=data_endpoint,
        )
    )

    async def consume() -> None:
        async for _ in router.ask_with_messages(
            [{"role": "user", "content": "hello"}],
            json_mode=True,
        ):
            pass

    asyncio.run(consume())

    if expected_api_base is None:
        assert "api_base" not in captured
    else:
        assert captured["api_base"] == expected_api_base


def test_deepseek_v4_json_mode_disables_thinking(monkeypatch) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Stream(['{"ok":true}'])

    endpoint = "https://api.deepseek.com/v1"
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(
        model="deepseek/deepseek-v4-pro",
        provider="deepseek",
        api_key="secret",
        api_base=endpoint,
        data_endpoint=endpoint,
    ))

    async def consume() -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "return json"}],
                json_mode=True,
            )
        ])

    assert asyncio.run(consume()) == '{"ok":true}'
    assert captured["response_format"] == {"type": "json_object"}
    assert captured["extra_body"] == {"thinking": {"type": "disabled"}}


def test_stream_delta_text_supports_object_and_dict_reasoning_chunks() -> None:
    object_chunk = SimpleNamespace(
        choices=[SimpleNamespace(
            delta=SimpleNamespace(content=None, reasoning_content="thinking")
        )]
    )
    dict_chunk = {
        "choices": [{
            "delta": {"content": "answer", "reasoning_content": "reason"}
        }]
    }

    assert _stream_delta_text(object_chunk) == ("", "thinking")
    assert _stream_delta_text(dict_chunk) == ("answer", "reason")


def test_reasoning_activity_uses_idle_timeout_until_content_arrives(monkeypatch) -> None:
    async def fake_completion(**_kwargs):
        async def chunks():
            for _ in range(3):
                await asyncio.sleep(0.008)
                yield SimpleNamespace(
                    choices=[SimpleNamespace(
                        delta=SimpleNamespace(
                            content=None,
                            reasoning_content="thinking",
                        )
                    )]
                )
            await asyncio.sleep(0.008)
            yield SimpleNamespace(
                choices=[SimpleNamespace(
                    delta=SimpleNamespace(content="answer", reasoning_content=None)
                )]
            )

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TOTAL_TIMEOUT", "0.2")
    monkeypatch.setenv("DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", "0.01")
    monkeypatch.setenv("DEBRIEF_LLM_IDLE_TIMEOUT", "0.02")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    async def consume() -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
            )
        ])

    assert asyncio.run(consume()) == "answer"


def test_llm_router_explains_blocked_provider_redirect(monkeypatch) -> None:
    async def fake_completion(**kwargs):
        raise _HTTPError(307)

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages(
            [{"role": "user", "content": "hello"}]
        ):
            pass

    with pytest.raises(LLMRedirectBlocked, match="已阻止自动跳转"):
        asyncio.run(consume())


def test_router_snapshots_wait_for_cancelled_stream_to_close_before_next_request(
    monkeypatch,
) -> None:
    first_entered = asyncio.Event()
    release_first = asyncio.Event()
    release_close = asyncio.Event()
    calls: list[str] = []

    class _BlockingStream:
        closed = False

        async def __aiter__(self):
            first_entered.set()
            await release_first.wait()
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="old"))]
            )

        async def aclose(self) -> None:
            await release_close.wait()
            self.closed = True

    first_stream = _BlockingStream()

    async def fake_completion(**kwargs):
        calls.append(str(kwargs["model"]))
        if len(calls) == 1:
            return first_stream
        return _Stream(["new"])

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/old", api_key="secret"))
    old_router = router.snapshot()
    router.update_config(_consented_config(model="openai/new", api_key="secret"))
    new_router = router.snapshot()

    async def consume(active_router: LLMRouter) -> str:
        return "".join([
            chunk
            async for chunk in active_router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
            )
        ])

    async def exercise() -> None:
        old_task = asyncio.create_task(consume(old_router))
        await asyncio.wait_for(first_entered.wait(), timeout=1)
        new_task = asyncio.create_task(consume(new_router))
        await asyncio.sleep(0.04)
        assert calls == ["openai/old"]

        old_task.cancel()
        await asyncio.sleep(0.04)
        assert calls == ["openai/old"]
        assert not first_stream.closed

        release_close.set()
        with pytest.raises(asyncio.CancelledError):
            await old_task
        assert await asyncio.wait_for(new_task, timeout=1) == "new"

    asyncio.run(exercise())

    assert calls == ["openai/old", "openai/new"]
    assert first_stream.closed


def test_foreground_request_preempts_low_priority_background_stream(
    monkeypatch,
) -> None:
    background_entered = asyncio.Event()
    calls: list[int] = []

    class _BackgroundStream:
        async def __aiter__(self):
            background_entered.set()
            await asyncio.Event().wait()
            if False:
                yield None

        async def aclose(self) -> None:
            return None

    async def fake_completion(**_kwargs):
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            return _BackgroundStream()
        return _Stream(["foreground"])

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/test", api_key="secret"))

    async def consume(priority: int) -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
                request_priority=priority,
            )
        ])

    async def exercise() -> None:
        background = asyncio.create_task(consume(-10))
        await asyncio.wait_for(background_entered.wait(), timeout=1)
        foreground = asyncio.create_task(consume(0))

        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(background, timeout=1)
        assert await asyncio.wait_for(foreground, timeout=1) == "foreground"

    asyncio.run(exercise())

    assert calls == [1, 2]


def test_request_coordinator_preempts_background_work_across_worker_threads() -> None:
    coordinator = _RequestCoordinator()
    background_entered = threading.Event()
    background_cancelled = threading.Event()

    async def hold_background_lease() -> None:
        await coordinator.acquire(priority=-10)
        background_entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            background_cancelled.set()
            raise
        finally:
            coordinator.release()

    def run_background() -> None:
        try:
            asyncio.run(hold_background_lease())
        except asyncio.CancelledError:
            pass

    thread = threading.Thread(target=run_background, daemon=True)
    thread.start()
    assert background_entered.wait(timeout=1)

    async def take_foreground_lease() -> None:
        await coordinator.acquire(priority=0)
        coordinator.release()

    asyncio.run(asyncio.wait_for(take_foreground_lease(), timeout=1))
    thread.join(timeout=1)

    assert background_cancelled.is_set()
    assert not thread.is_alive()


def test_stuck_stream_close_cannot_permanently_block_the_next_model_request(
    monkeypatch,
) -> None:
    first_entered = asyncio.Event()
    close_started = asyncio.Event()
    calls: list[str] = []

    class _NeverClosingStream:
        async def __aiter__(self):
            first_entered.set()
            await asyncio.Event().wait()
            if False:
                yield None

        async def aclose(self) -> None:
            close_started.set()
            await asyncio.Event().wait()

    async def fake_completion(**kwargs):
        calls.append(str(kwargs["model"]))
        if len(calls) == 1:
            return _NeverClosingStream()
        return _Stream(["new"])

    monkeypatch.setenv("DEBRIEF_LLM_CLOSE_TIMEOUT", "0.05")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/old", api_key="secret"))
    old_router = router.snapshot()
    router.update_config(_consented_config(model="openai/new", api_key="secret"))
    new_router = router.snapshot()

    async def consume(active_router: LLMRouter) -> str:
        return "".join([
            chunk
            async for chunk in active_router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
            )
        ])

    async def exercise() -> None:
        old_task = asyncio.create_task(consume(old_router))
        await asyncio.wait_for(first_entered.wait(), timeout=1)
        new_task = asyncio.create_task(consume(new_router))
        old_task.cancel()
        await asyncio.wait_for(close_started.wait(), timeout=1)
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(old_task, timeout=1)
        assert await asyncio.wait_for(new_task, timeout=1) == "new"

    asyncio.run(exercise())

    assert calls == ["openai/old", "openai/new"]


def test_llm_router_never_exceeds_the_configured_output_limit(monkeypatch) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)

        async def chunks():
            if False:
                yield None

        return chunks()

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(
        _consented_config(
            model="test/model",
            api_key="secret",
            max_tokens=4096,
        )
    )

    async def consume() -> None:
        async for _ in router.ask_with_messages(
            [{"role": "user", "content": "build a course"}],
            max_tokens=16000,
        ):
            pass

    asyncio.run(consume())

    assert captured["max_tokens"] == 4096


def test_llm_router_never_exceeds_the_discovered_model_output_limit(
    monkeypatch,
) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)

        async def chunks():
            if False:
                yield None

        return chunks()

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(
        _consented_config(
            model="test/model",
            api_key="secret",
            max_tokens=16000,
            model_max_output_tokens=1024,
        )
    )

    async def consume() -> None:
        async for _ in router.ask_with_messages(
            [{"role": "user", "content": "build a course"}],
            max_tokens=8000,
        ):
            pass

    asyncio.run(consume())

    assert captured["max_tokens"] == 1024


def test_llm_router_active_stream_can_outlive_legacy_timeout(monkeypatch) -> None:
    async def fake_completion(**_kwargs):
        async def chunks():
            for text in ("a", "b", "c", "d"):
                await asyncio.sleep(0.02)
                yield SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content=text))]
                )

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TIMEOUT", "0.03")
    monkeypatch.setenv("DEBRIEF_LLM_TOTAL_TIMEOUT", "0.3")
    monkeypatch.setenv("DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", "0.05")
    monkeypatch.setenv("DEBRIEF_LLM_IDLE_TIMEOUT", "0.05")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    async def consume() -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
            )
        ])

    assert asyncio.run(consume()) == "abcd"


def test_llm_router_times_out_while_waiting_for_first_token(monkeypatch) -> None:
    async def fake_completion(**_kwargs):
        async def chunks():
            await asyncio.sleep(0.05)
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="late"))]
            )

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TOTAL_TIMEOUT", "0.2")
    monkeypatch.setenv("DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", "0.01")
    monkeypatch.setenv("DEBRIEF_LLM_MAX_ATTEMPTS", "1")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(TimeoutError, match="first_token") as captured:
        asyncio.run(consume())
    assert not captured.value.emitted_content


def test_llm_router_reports_idle_timeout_after_partial_stream(monkeypatch) -> None:
    async def fake_completion(**_kwargs):
        async def chunks():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="partial"))]
            )
            await asyncio.sleep(0.05)
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="late"))]
            )

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TOTAL_TIMEOUT", "0.2")
    monkeypatch.setenv("DEBRIEF_LLM_FIRST_TOKEN_TIMEOUT", "0.05")
    monkeypatch.setenv("DEBRIEF_LLM_IDLE_TIMEOUT", "0.01")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="test/model", api_key="secret"))

    received: list[str] = []

    async def consume() -> None:
        async for chunk in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            received.append(chunk)

    with pytest.raises(TimeoutError, match="idle") as captured:
        asyncio.run(consume())
    assert captured.value.emitted_content
    assert received == ["partial"]


def test_llm_router_never_sends_credentials_to_public_http(monkeypatch) -> None:
    called = False

    async def fake_completion(**_kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(
        LLMConfig(
            model="openai/custom",
            api_key="secret",
            api_base="http://relay.example.com/v1",
        )
    )

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(RuntimeError, match="必须使用 HTTPS"):
        asyncio.run(consume())
    assert not called


def test_llm_router_blocks_remote_data_before_loading_provider_without_consent(
    monkeypatch,
) -> None:
    called = False

    def load_provider():
        nonlocal called
        called = True

    monkeypatch.setattr("debrief.core.llm_router._get_litellm", load_provider)
    router = LLMRouter(LLMConfig(
        model="openai/custom",
        api_key="secret",
        provider="relay",
        api_base="https://relay.example.com/v1",
        data_endpoint="https://relay.example.com/v1",
    ))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(RemoteDataConsentRequired, match="确认项目数据"):
        asyncio.run(consume())
    assert not called


def test_llm_router_blocks_missing_data_endpoint_before_loading_provider(
    monkeypatch,
) -> None:
    called = False

    def load_provider():
        nonlocal called
        called = True

    monkeypatch.setattr("debrief.core.llm_router._get_litellm", load_provider)
    router = LLMRouter(LLMConfig(model="openai/custom", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(RemoteDataConsentRequired, match="数据端点未配置"):
        asyncio.run(consume())
    assert not called


def test_llm_router_rejects_consent_for_a_different_request_endpoint(
    monkeypatch,
) -> None:
    called = False
    consented_endpoint = "https://trusted.example.com/v1"

    def load_provider():
        nonlocal called
        called = True

    monkeypatch.setattr("debrief.core.llm_router._get_litellm", load_provider)
    router = LLMRouter(LLMConfig(
        model="openai/custom",
        api_key="secret",
        provider="relay",
        api_base="https://untrusted.example.com/v1",
        data_endpoint=consented_endpoint,
        remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_consent_scope=remote_data_scope(
            "relay",
            consented_endpoint,
        ),
    ))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(RemoteDataConsentRequired, match="发送范围不一致"):
        asyncio.run(consume())
    assert not called


def test_llm_router_redacts_a_copy_before_remote_model_call(monkeypatch) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Stream([])

    endpoint = "https://relay.example.com/v1"
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(LLMConfig(
        model="openai/custom",
        api_key="secret",
        provider="relay",
        api_base=endpoint,
        data_endpoint=endpoint,
        remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_consent_scope=remote_data_scope("relay", endpoint),
    ))
    messages = [{
        "role": "user",
        "content": [{
            "type": "text",
            "text": (
                "read /Users/alice/app.py with api_key=sk-abcdefghijklmnop "
                "and postgresql://student:private-pass@db.example.com/course"
            ),
        }],
    }]

    async def consume() -> None:
        async for _ in router.ask_with_messages(messages):
            pass

    asyncio.run(consume())

    sent_text = captured["messages"][0]["content"][0]["text"]
    assert "sk-abcdefghijklmnop" not in sent_text
    assert "/Users/alice" not in sent_text
    assert "private-pass" not in sent_text
    assert "db.example.com/course" in sent_text
    assert "sk-abcdefghijklmnop" in messages[0]["content"][0]["text"]


def test_llm_router_redacts_provider_and_environment_tokens_before_remote_call(
    monkeypatch,
) -> None:
    captured: dict = {}

    async def fake_completion(**kwargs):
        captured.update(kwargs)
        return _Stream([])

    endpoint = "https://relay.example.com/v1"
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(LLMConfig(
        model="openai/custom",
        api_key="router-secret",
        provider="relay",
        api_base=endpoint,
        data_endpoint=endpoint,
        remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_consent_scope=remote_data_scope("relay", endpoint),
    ))
    groq_token = "gsk_" + "abcdefghijklmnopqrstuvwxyz123456"
    xai_token = "xai-" + "abcdefghijklmnopqrstuvwxyz123456"
    custom_token = "custom-token-value-123456"
    messages = [{
        "role": "user",
        "content": (
            f"GROQ_API_KEY={groq_token}\n"
            f"XAI_API_KEY={xai_token}\n"
            f"CUSTOM_REPLAY_TOKEN={custom_token}"
        ),
    }]

    async def consume() -> None:
        async for _ in router.ask_with_messages(messages):
            pass

    asyncio.run(consume())

    sent_text = captured["messages"][0]["content"]
    assert groq_token not in sent_text
    assert xai_token not in sent_text
    assert custom_token not in sent_text
    assert sent_text.count("<redacted:") == 3
    assert groq_token in messages[0]["content"]


@pytest.mark.parametrize(
    ("status_code", "failure_kind"),
    [(429, "rate_limit"), (503, "service_unavailable")],
)
def test_llm_router_retries_transient_failure_on_same_model_before_first_token(
    monkeypatch, status_code: int, failure_kind: str,
) -> None:
    calls: list[dict] = []
    stream = _Stream(["ok"])

    async def fake_completion(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise _HTTPError(status_code)
        return stream

    monkeypatch.setenv("DEBRIEF_LLM_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/selected", api_key="secret"))
    events: list[dict] = []

    async def consume() -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
                retry_callback=events.append,
            )
        ])

    assert asyncio.run(consume()) == "ok"
    assert [call["model"] for call in calls] == ["openai/selected", "openai/selected"]
    assert [call["num_retries"] for call in calls] == [0, 0]
    assert events == [{
        "model": "openai/selected",
        "attempt": 1,
        "next_attempt": 2,
        "max_attempts": 3,
        "delay_seconds": 0.0,
        "kind": failure_kind,
        "status_code": status_code,
    }]
    assert stream.closed


def test_llm_router_recovers_from_timeout_before_first_token(monkeypatch) -> None:
    calls = 0

    async def fake_completion(**_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(0.03)
        return _Stream(["recovered"])

    monkeypatch.setenv("DEBRIEF_LLM_TIMEOUT", "0.01")
    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/selected", api_key="secret"))

    async def consume() -> str:
        return "".join([
            chunk
            async for chunk in router.ask_with_messages(
                [{"role": "user", "content": "hello"}],
            )
        ])

    assert asyncio.run(consume()) == "recovered"
    assert calls == 2


def test_llm_router_does_not_retry_auth_failure(monkeypatch) -> None:
    calls = 0

    async def fake_completion(**_kwargs):
        nonlocal calls
        calls += 1
        raise _HTTPError(401)

    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/selected", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(_HTTPError, match="401"):
        asyncio.run(consume())
    assert calls == 1


def test_llm_router_does_not_retry_after_partial_stream(monkeypatch) -> None:
    calls = 0
    stream = _Stream(["partial"], _HTTPError(503))

    async def fake_completion(**_kwargs):
        nonlocal calls
        calls += 1
        return stream

    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/selected", api_key="secret"))
    chunks: list[str] = []

    async def consume() -> None:
        async for chunk in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            chunks.append(chunk)

    with pytest.raises(_HTTPError, match="503"):
        asyncio.run(consume())
    assert chunks == ["partial"]
    assert calls == 1
    assert stream.closed


def test_llm_router_stops_after_configured_attempt_limit(monkeypatch) -> None:
    calls = 0

    async def fake_completion(**_kwargs):
        nonlocal calls
        calls += 1
        raise ConnectionError("offline")

    monkeypatch.setenv("DEBRIEF_LLM_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("DEBRIEF_LLM_RETRY_BASE_SECONDS", "0")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(_consented_config(model="openai/selected", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(ConnectionError, match="offline"):
        asyncio.run(consume())
    assert calls == 2

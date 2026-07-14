from __future__ import annotations

import asyncio
import os
import sys
from types import ModuleType, SimpleNamespace

import pytest

from debrief.core.llm_router import LLMConfig, LLMRouter


def test_litellm_uses_the_pinned_local_cost_catalog_by_default(monkeypatch) -> None:
    from debrief.core import llm_router

    fake_litellm = ModuleType("litellm")
    monkeypatch.delenv("LITELLM_LOCAL_MODEL_COST_MAP", raising=False)
    monkeypatch.setitem(sys.modules, "litellm", fake_litellm)
    monkeypatch.setattr(llm_router, "_LITELLM", None)

    assert llm_router._get_litellm() is fake_litellm
    assert os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"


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
    router = LLMRouter(LLMConfig(model="test/model", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    asyncio.run(consume())

    assert captured["timeout"] == 17.0


def test_llm_router_timeout_bounds_the_whole_stream(monkeypatch) -> None:
    async def fake_completion(**_kwargs):
        async def chunks():
            await asyncio.sleep(1)
            yield None

        return chunks()

    monkeypatch.setenv("DEBRIEF_LLM_TIMEOUT", "0.01")
    monkeypatch.setattr(
        "debrief.core.llm_router._get_litellm",
        lambda: SimpleNamespace(acompletion=fake_completion),
    )
    router = LLMRouter(LLMConfig(model="test/model", api_key="secret"))

    async def consume() -> None:
        async for _ in router.ask_with_messages([{"role": "user", "content": "hello"}]):
            pass

    with pytest.raises(TimeoutError):
        asyncio.run(consume())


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

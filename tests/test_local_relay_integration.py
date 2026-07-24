from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
from openai import AsyncOpenAI

from debrief.core.llm_router import LLMConfig, LLMRouter
from debrief.core.model_catalog import (
    ModelCatalog,
    runtime_api_base,
    validate_api_base,
)
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)


class _CatalogSession:
    def __init__(self, transport: httpx.MockTransport):
        self._client = httpx.Client(transport=transport)

    def get(self, url: str, **kwargs):
        return self._client.get(url, **kwargs)

    def close(self) -> None:
        self._client.close()


def _sse_response(content: str) -> bytes:
    rows: list[bytes] = []
    split_at = max(1, len(content) // 2)
    for delta, finish_reason in (
        (content[:split_at], None),
        (content[split_at:], None),
        (None, "stop"),
    ):
        chunk = {
            "id": "chatcmpl-local",
            "object": "chat.completion.chunk",
            "created": 1783876500,
            "model": "local-model",
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": delta} if delta is not None else {},
                    "finish_reason": finish_reason,
                }
            ],
        }
        rows.append(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
    rows.append(b"data: [DONE]\n\n")
    return b"".join(rows)


def test_openai_compatible_relay_generates_course_and_backend_queue(
    monkeypatch,
    tmp_path,
) -> None:
    captured: list[dict] = []
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))

    def catalog_handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "method": request.method,
                "path": request.url.path,
                "authorization": request.headers.get("Authorization"),
            }
        )
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {
                        "id": "local-model",
                        "object": "model",
                        "owned_by": "debrief-test-relay",
                    }
                ],
            },
        )

    pasted_endpoint = "https://relay.local/v1/chat/completions"
    api_base = validate_api_base(pasted_endpoint)
    catalog_session = _CatalogSession(httpx.MockTransport(catalog_handler))
    try:
        discovered = ModelCatalog(catalog_session).discover(
            "auto",
            pasted_endpoint,
            "sk-local-only",
        )
    finally:
        catalog_session.close()
    option = discovered.models[0]
    skeleton_json = json.dumps(
        {
            "lessons": [
                {
                    "id": "lesson_01",
                    "title": "变量入口",
                    "part": 1,
                    "concept_refs": ["variable"],
                    "estimated_minutes": 5,
                    "user_code_refs": [{"file": "app.py", "lines": [1]}],
                }
            ]
        },
        ensure_ascii=False,
    )

    async def completion_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        captured.append(
            {
                "method": request.method,
                "path": request.url.path,
                "authorization": request.headers.get("Authorization"),
                "payload": payload,
            }
        )
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            content=_sse_response(skeleton_json),
        )

    project = tmp_path / "relay-project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    progress_events: list[dict] = []

    async def exercise_router():
        import litellm
        from debrief.engine.curriculum_planner import generate_skeleton

        async_http = httpx.AsyncClient(
            transport=httpx.MockTransport(completion_handler)
        )
        openai_client = AsyncOpenAI(
            api_key="sk-local-only",
            base_url=api_base,
            http_client=async_http,
        )

        async def actual_completion(**kwargs):
            return await litellm.acompletion(client=openai_client, **kwargs)

        monkeypatch.setattr(
            "debrief.core.llm_router._get_litellm",
            lambda: SimpleNamespace(acompletion=actual_completion),
        )
        router = LLMRouter(
            LLMConfig(
                model=option.routing_model,
                api_key="sk-local-only",
                api_base=runtime_api_base(discovered.provider_id, api_base),
                data_endpoint=api_base,
                remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
                remote_data_consent_scope=remote_data_scope(
                    discovered.provider_id,
                    api_base,
                ),
                max_tokens=256,
            )
        )
        try:
            return await generate_skeleton(
                router,
                project_id=77,
                project_path=str(project),
                concepts=[{"name": "variable", "kind": "syntax"}],
                progress=progress_events.append,
            )
        finally:
            await openai_client.close()

    curriculum = asyncio.run(exercise_router())

    assert curriculum is not None
    assert curriculum.skeleton[0].title == "变量入口"
    assert discovered.provider_id == "relay"
    assert option.model_id == "local-model"
    assert option.routing_model == "openai/local-model"
    assert [request["path"] for request in captured] == [
        "/v1/models",
        "/v1/chat/completions",
    ]
    assert all(
        request["authorization"] == "Bearer sk-local-only"
        for request in captured
    )
    completion = captured[1]["payload"]
    assert completion["model"] == "local-model"
    assert completion["stream"] is True
    assert completion["response_format"] == {"type": "json_object"}
    assert [event["active_index"] for event in progress_events[:3]] == [0, 1, 2]
    assert progress_events[-1]["queue"][-1] == {
        "code": "04",
        "label": "解析缓存",
        "state": "active",
    }

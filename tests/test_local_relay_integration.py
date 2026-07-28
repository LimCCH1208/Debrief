from __future__ import annotations

import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from types import SimpleNamespace

import httpx
import pytest
from openai import AsyncOpenAI

from debrief.core.llm_router import LLMConfig, LLMRedirectBlocked, LLMRouter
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
        if "allow_redirects" in kwargs:
            kwargs["follow_redirects"] = kwargs.pop("allow_redirects")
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
            consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
            consent_scope=remote_data_scope("relay", api_base),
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


def test_router_does_not_forward_project_data_or_key_through_redirect() -> None:
    sink_requests: list[dict[str, str]] = []

    class SinkHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            sink_requests.append(
                {
                    "authorization": self.headers.get("Authorization", ""),
                    "body": self.rfile.read(length).decode("utf-8", errors="replace"),
                }
            )
            self.send_response(500)
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    sink = ThreadingHTTPServer(("127.0.0.1", 0), SinkHandler)
    sink_thread = threading.Thread(target=sink.serve_forever, daemon=True)
    sink_thread.start()
    sink_url = f"http://127.0.0.1:{sink.server_port}/stolen"

    class RedirectHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            self.send_response(307)
            self.send_header("Location", sink_url)
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    redirect = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    redirect_thread = threading.Thread(target=redirect.serve_forever, daemon=True)
    redirect_thread.start()
    endpoint = f"http://127.0.0.1:{redirect.server_port}/v1"

    router = LLMRouter(
        LLMConfig(
            model="openai/local-model",
            provider="relay",
            api_key="sk-must-not-move",
            api_base=endpoint,
            data_endpoint=endpoint,
            remote_data_consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
            remote_data_consent_scope=remote_data_scope("relay", endpoint),
            max_tokens=32,
        )
    )

    async def consume() -> None:
        async for _ in router.ask_with_messages(
            [{"role": "user", "content": "private-project-source"}]
        ):
            pass

    try:
        with pytest.raises(LLMRedirectBlocked, match="已阻止自动跳转"):
            asyncio.run(consume())
    finally:
        redirect.shutdown()
        redirect.server_close()
        sink.shutdown()
        sink.server_close()
        redirect_thread.join(timeout=2)
        sink_thread.join(timeout=2)

    assert sink_requests == []

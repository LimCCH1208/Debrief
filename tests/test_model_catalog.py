from __future__ import annotations

import os

import pytest
import requests

from debrief.core.model_catalog import (
    ModelCatalog,
    ModelDiscoveryError,
    detect_provider,
    discovery_headers,
    ensure_loopback_proxy_bypass,
    models_endpoint,
    model_display_name,
    parse_model_response,
    provider_connection_name,
    provider_model_name,
    resolve_provider,
    runtime_api_base,
    routing_model_name,
    validate_api_base,
)
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    RemoteDataConsentRequired,
    remote_data_scope,
)


def test_detects_official_hosts_and_relay() -> None:
    assert detect_provider("https://api.openai.com/v1") == "openai"
    assert detect_provider("https://api.anthropic.com/v1") == "anthropic"
    assert detect_provider("https://generativelanguage.googleapis.com/v1beta") == "gemini"
    assert detect_provider("https://api.deepseek.com/v1") == "deepseek"
    assert detect_provider("https://relay.example.com/v1") == "relay"


def test_connection_name_does_not_call_compatible_relays_official() -> None:
    assert provider_connection_name("gemini", "") == "Gemini 官方"
    assert provider_connection_name(
        "gemini",
        "https://gemini-relay.example.com/v1",
    ) == "Gemini 协议服务"
    assert provider_connection_name(
        "anthropic",
        "https://claude-relay.example.com/v1",
    ) == "Claude 协议服务"
    assert provider_connection_name(
        "relay",
        "https://relay.example.com/v1",
    ) == "自定义中转站"


def test_builds_models_endpoint_from_chat_api_base() -> None:
    assert models_endpoint("relay", "https://relay.example.com/v1") == "https://relay.example.com/v1/models"
    assert models_endpoint("openai", "") == "https://api.openai.com/v1/models"
    assert models_endpoint("gemini", "") == "https://generativelanguage.googleapis.com/v1beta/models"
    assert models_endpoint("auto", "https://api.anthropic.com/v1/models") == "https://api.anthropic.com/v1/models"
    assert models_endpoint(
        "relay",
        "https://relay.example.com/v1/chat/completions",
    ) == "https://relay.example.com/v1/models"


def test_model_credentials_require_https_except_for_loopback_relays() -> None:
    with pytest.raises(ModelDiscoveryError, match="必须使用 HTTPS"):
        validate_api_base("http://relay.example.com/v1")

    assert validate_api_base("http://127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1"
    assert models_endpoint("relay", "http://localhost:8080/v1") == "http://localhost:8080/v1/models"


def test_loopback_proxy_bypass_preserves_existing_hosts(monkeypatch) -> None:
    monkeypatch.setenv("NO_PROXY", "intranet.example")
    monkeypatch.delenv("no_proxy", raising=False)

    ensure_loopback_proxy_bypass("http://127.0.0.1:8080/v1")

    assert set(os.environ["NO_PROXY"].split(",")) == {
        "intranet.example",
        "localhost",
        "127.0.0.1",
        "::1",
    }
    assert set(os.environ["no_proxy"].split(",")) == {
        "localhost",
        "127.0.0.1",
        "::1",
    }


def test_model_api_base_rejects_embedded_credentials_and_url_suffixes() -> None:
    with pytest.raises(ModelDiscoveryError, match="用户名或密码"):
        validate_api_base("https://user:secret@relay.example.com/v1")
    with pytest.raises(ModelDiscoveryError, match="查询参数"):
        validate_api_base("https://relay.example.com/v1?token=secret")


@pytest.mark.parametrize(
    ("endpoint", "expected"),
    [
        (
            "https://relay.example.com/v1/chat/completions",
            "https://relay.example.com/v1",
        ),
        ("https://relay.example.com/v1/responses", "https://relay.example.com/v1"),
        ("https://api.anthropic.com/v1/messages", "https://api.anthropic.com/v1"),
        ("https://api.deepseek.com/v1/models", "https://api.deepseek.com/v1"),
    ],
)
def test_model_api_base_accepts_and_normalizes_common_resource_urls(
    endpoint: str,
    expected: str,
) -> None:
    assert validate_api_base(endpoint) == expected


def test_uses_provider_specific_auth_headers() -> None:
    assert discovery_headers("openai", "", "sk-openai") == {
        "Accept": "application/json",
        "Authorization": "Bearer sk-openai",
    }
    assert discovery_headers("anthropic", "", "sk-ant") == {
        "Accept": "application/json",
        "x-api-key": "sk-ant",
        "anthropic-version": "2023-06-01",
    }
    assert discovery_headers("gemini", "", "gem-key")["x-goog-api-key"] == "gem-key"


def test_parses_openai_compatible_relay_models_and_filters_non_text() -> None:
    models = parse_model_response(
        "relay",
        "https://relay.example.com/v1",
        {
            "data": [
                {"id": "gpt-5-mini", "owned_by": "openai"},
                {"id": "claude-sonnet-4", "owned_by": "anthropic"},
                {"id": "text-embedding-3-small", "owned_by": "openai"},
            ]
        },
    )

    assert [model.model_id for model in models] == ["gpt-5-mini", "claude-sonnet-4"]
    assert [model.routing_model for model in models] == [
        "openai/gpt-5-mini",
        "openai/claude-sonnet-4",
    ]


def test_parses_anthropic_and_gemini_metadata() -> None:
    anthropic = parse_model_response(
        "anthropic",
        "",
        {"data": [{"id": "claude-opus-4-6", "display_name": "Claude Opus 4.6", "max_tokens": 64000}]},
    )
    gemini = parse_model_response(
        "gemini",
        "",
        {
            "models": [
                {
                    "name": "models/gemini-3.5-flash",
                    "baseModelId": "gemini-3.5-flash",
                    "displayName": "Gemini 3.5 Flash",
                    "supportedGenerationMethods": ["generateContent"],
                    "inputTokenLimit": 1000000,
                },
                {
                    "name": "models/gemini-embedding-001",
                    "supportedGenerationMethods": ["embedContent"],
                },
            ]
        },
    )

    assert anthropic[0].routing_model == "anthropic/claude-opus-4-6"
    assert anthropic[0].max_output_tokens == 64000
    assert gemini[0].routing_model == "gemini/gemini-3.5-flash"
    assert gemini[0].context_window == 1000000


def test_routes_official_and_relay_model_names() -> None:
    assert routing_model_name("deepseek", "", "deepseek-v4-pro") == "deepseek/deepseek-v4-pro"
    assert routing_model_name("openai", "", "gpt-5-mini") == "openai/gpt-5-mini"
    assert routing_model_name("relay", "", "anthropic/claude-opus-4-6") == "openai/anthropic/claude-opus-4-6"
    assert provider_model_name("deepseek", "", "deepseek/deepseek-v4-pro") == "deepseek-v4-pro"
    assert provider_model_name("auto", "https://api.deepseek.com/v1", "deepseek/deepseek-v4-pro") == "deepseek-v4-pro"
    assert provider_model_name("relay", "", "openai/anthropic/claude-opus-4-6") == "anthropic/claude-opus-4-6"
    assert runtime_api_base("deepseek", "https://api.deepseek.com/v1") is None
    assert runtime_api_base("anthropic", "https://api.anthropic.com/v1") is None
    assert runtime_api_base(
        "anthropic",
        "https://claude-relay.example.com/v1",
    ) == "https://claude-relay.example.com"
    assert runtime_api_base(
        "anthropic",
        "https://claude-relay.example.com/v1/messages",
    ) == "https://claude-relay.example.com"
    assert runtime_api_base("relay", "https://relay.example.com/v1") == "https://relay.example.com/v1"
    assert runtime_api_base(
        "relay",
        "https://relay.example.com/v1/chat/completions",
    ) == "https://relay.example.com/v1"
    assert model_display_name("anthropic/claude-opus-4-6") == "Claude Opus 4.6"
    assert model_display_name("deepseek/deepseek-v4-pro") == "DeepSeek V4 Pro"
    assert model_display_name("openai/gpt-5-mini") == "GPT-5 Mini"
    assert model_display_name("gemini/gemini-3.5-flash") == "Gemini 3.5 Flash"
    assert model_display_name("openai/custom-recap") == "custom-recap"


class _Response:
    def __init__(self, status_code: int, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _Session:
    def __init__(self, response: _Response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class _SequenceSession:
    def __init__(self, responses: list[object]):
        self.responses = iter(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        return response


def _discover(
    catalog: ModelCatalog,
    provider_id: str,
    api_base: str,
    api_key: str,
    **kwargs,
):
    provider = resolve_provider(provider_id, api_base)
    base = (api_base or provider.default_base).strip()
    return catalog.discover(
        provider_id,
        api_base,
        api_key,
        consent_version=CURRENT_REMOTE_DATA_CONSENT_VERSION,
        consent_scope=remote_data_scope(provider.id, base),
        **kwargs,
    )


def test_catalog_discovers_models_with_selected_protocol() -> None:
    session = _Session(_Response(200, {"data": [{"id": "deepseek-v4-flash", "owned_by": "deepseek"}]}))
    result = _discover(
        ModelCatalog(session),
        "auto",
        "https://api.deepseek.com/v1",
        "sk-local",
    )

    assert result.provider_id == "deepseek"
    assert result.provider_name == "DeepSeek 官方"
    assert result.protocol == "OpenAI 兼容"
    assert result.models[0].routing_model == "deepseek/deepseek-v4-flash"
    assert session.calls[0][0] == "https://api.deepseek.com/v1/models"
    assert session.calls[0][1]["headers"]["Authorization"] == "Bearer sk-local"
    assert session.calls[0][1]["allow_redirects"] is False


def test_catalog_bypasses_desktop_proxy_for_loopback_model_service() -> None:
    session = _Session(
        _Response(200, {"data": [{"id": "local-teacher", "owned_by": "local"}]})
    )

    result = _discover(
        ModelCatalog(session),
        "relay",
        "http://127.0.0.1:8080/v1",
        "local-key",
    )

    assert result.models[0].model_id == "local-teacher"
    assert session.calls[0][1]["proxies"] == {
        "http": None,
        "https": None,
        "all": None,
    }


def test_catalog_labels_custom_provider_protocol_endpoint_as_compatible() -> None:
    session = _Session(
        _Response(
            200,
            {
                "models": [
                    {
                        "name": "models/gemini-2.5-flash",
                        "supportedGenerationMethods": ["generateContent"],
                    }
                ]
            },
        )
    )

    result = _discover(
        ModelCatalog(session),
        "gemini",
        "https://gemini-relay.example.com/v1",
        "gem-key",
    )

    assert result.provider_id == "gemini"
    assert result.provider_name == "Gemini 协议服务"


def test_catalog_reads_all_gemini_model_pages() -> None:
    session = _SequenceSession(
        [
            _Response(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-3.5-flash",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/gemini-embedding-001",
                            "supportedGenerationMethods": ["embedContent"],
                        },
                    ],
                    "nextPageToken": "page-two",
                },
            ),
            _Response(
                200,
                {
                    "models": [
                        {
                            "name": "models/gemini-3.5-pro",
                            "supportedGenerationMethods": ["generateContent"],
                        }
                    ]
                },
            ),
        ]
    )

    result = _discover(ModelCatalog(session), "gemini", "", "gem-key")

    assert [model.model_id for model in result.models] == ["gemini-3.5-flash", "gemini-3.5-pro"]
    assert session.calls[0][1]["params"] == {"pageSize": 1000}
    assert session.calls[1][1]["params"] == {"pageSize": 1000, "pageToken": "page-two"}


def test_catalog_reads_all_anthropic_model_pages() -> None:
    session = _SequenceSession(
        [
            _Response(
                200,
                {
                    "data": [{"id": "claude-opus-4-6"}],
                    "has_more": True,
                    "last_id": "claude-opus-4-6",
                },
            ),
            _Response(
                200,
                {
                    "data": [{"id": "claude-sonnet-4-6"}],
                    "has_more": False,
                    "last_id": "claude-sonnet-4-6",
                },
            ),
        ]
    )

    result = _discover(ModelCatalog(session), "anthropic", "", "ant-key")

    assert [model.model_id for model in result.models] == ["claude-opus-4-6", "claude-sonnet-4-6"]
    assert session.calls[0][1]["params"] == {"limit": 1000}
    assert session.calls[1][1]["params"] == {"limit": 1000, "after_id": "claude-opus-4-6"}


def test_catalog_applies_one_total_deadline_across_official_pages(monkeypatch) -> None:
    clock = [100.0]

    class _SlowPagedSession:
        def __init__(self) -> None:
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            clock[0] += 0.11
            page = len(self.calls)
            return _Response(
                200,
                {
                    "models": [{"name": f"models/gemini-page-{page}"}],
                    "nextPageToken": f"page-{page + 1}",
                },
            )

    monkeypatch.setattr(
        "debrief.core.model_catalog.time.monotonic",
        lambda: clock[0],
    )
    session = _SlowPagedSession()

    with pytest.raises(ModelDiscoveryError, match="读取模型目录超时"):
        _discover(
            ModelCatalog(session),
            "gemini",
            "",
            "gem-key",
            timeout=10.0,
            total_timeout=0.2,
        )

    assert len(session.calls) == 2
    assert session.calls[0][1]["timeout"] == pytest.approx(0.2)
    assert session.calls[1][1]["timeout"] == pytest.approx(0.09)


def test_catalog_rejects_repeated_official_pagination_cursor() -> None:
    session = _SequenceSession(
        [
            _Response(200, {"models": [], "nextPageToken": "same-page"}),
            _Response(200, {"models": [], "nextPageToken": "same-page"}),
        ]
    )

    with pytest.raises(ModelDiscoveryError, match="分页游标重复"):
        _discover(ModelCatalog(session), "gemini", "", "gem-key")


def test_catalog_rejects_missing_anthropic_pagination_cursor() -> None:
    session = _Session(_Response(200, {"data": [{"id": "claude-opus-4-6"}], "has_more": True}))

    with pytest.raises(ModelDiscoveryError, match="缺少下一页游标"):
        _discover(ModelCatalog(session), "anthropic", "", "ant-key")


def test_catalog_does_not_follow_relay_pagination_metadata() -> None:
    session = _Session(
        _Response(
            200,
            {
                "data": [{"id": "relay-text-model"}],
                "has_more": True,
                "nextPageToken": "relay-owned-token",
            },
        )
    )

    result = _discover(
        ModelCatalog(session),
        "relay",
        "https://relay.example.com/v1",
        "secret",
    )

    assert [model.model_id for model in result.models] == ["relay-text-model"]
    assert len(session.calls) == 1
    assert "params" not in session.calls[0][1]


@pytest.mark.parametrize("status", [429, 503])
def test_catalog_retries_transient_status_and_recovers(monkeypatch, status: int) -> None:
    delays = []
    monkeypatch.setattr(
        "debrief.core.model_catalog.time.sleep",
        lambda seconds: delays.append(seconds),
    )
    session = _SequenceSession(
        [
            _Response(status, {}),
            _Response(200, {"data": [{"id": "recovered-model"}]}),
        ]
    )

    result = _discover(
        ModelCatalog(session),
        "relay",
        "https://relay.example.com/v1",
        "secret",
    )

    assert [model.model_id for model in result.models] == ["recovered-model"]
    assert len(session.calls) == 2
    assert delays == [0.15]


def test_catalog_retries_transient_network_error_and_recovers(monkeypatch) -> None:
    delays = []
    monkeypatch.setattr(
        "debrief.core.model_catalog.time.sleep",
        lambda seconds: delays.append(seconds),
    )
    session = _SequenceSession(
        [
            requests.Timeout("temporary timeout"),
            _Response(200, {"data": [{"id": "recovered-model"}]}),
        ]
    )

    result = _discover(
        ModelCatalog(session),
        "relay",
        "https://relay.example.com/v1",
        "secret",
    )

    assert [model.model_id for model in result.models] == ["recovered-model"]
    assert len(session.calls) == 2
    assert delays == [0.15]


def test_catalog_retries_transient_status_at_most_three_times(monkeypatch) -> None:
    monkeypatch.setattr(
        "debrief.core.model_catalog.time.sleep",
        lambda _seconds: None,
    )
    session = _SequenceSession(
        [
            _Response(503, {}),
            _Response(503, {}),
            _Response(503, {}),
        ]
    )

    with pytest.raises(ModelDiscoveryError, match="自动重试后仍未恢复"):
        _discover(
            ModelCatalog(session),
            "relay",
            "https://relay.example.com/v1",
            "secret",
        )

    assert len(session.calls) == 3


def test_catalog_retries_transient_status_during_official_pagination(monkeypatch) -> None:
    monkeypatch.setattr(
        "debrief.core.model_catalog.time.sleep",
        lambda _seconds: None,
    )
    session = _SequenceSession(
        [
            _Response(
                200,
                {
                    "models": [{"name": "models/gemini-first"}],
                    "nextPageToken": "page-two",
                },
            ),
            _Response(503, {}),
            _Response(
                200,
                {
                    "models": [{"name": "models/gemini-second"}],
                },
            ),
        ]
    )

    result = _discover(ModelCatalog(session), "gemini", "", "gem-key")

    assert [model.model_id for model in result.models] == [
        "gemini-first",
        "gemini-second",
    ]
    assert session.calls[1][1]["params"]["pageToken"] == "page-two"
    assert session.calls[2][1]["params"]["pageToken"] == "page-two"


def test_catalog_stops_before_retry_when_discovery_is_cancelled() -> None:
    session = _SequenceSession(
        [
            _Response(503, {}),
            _Response(200, {"data": [{"id": "should-not-load"}]}),
        ]
    )
    checks = 0

    def cancelled() -> bool:
        nonlocal checks
        checks += 1
        return checks >= 3

    with pytest.raises(ModelDiscoveryError, match="已停止读取模型目录"):
        _discover(
            ModelCatalog(session),
            "relay",
            "https://relay.example.com/v1",
            "secret",
            cancelled=cancelled,
        )

    assert len(session.calls) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_catalog_returns_safe_auth_error(status: int) -> None:
    with pytest.raises(ModelDiscoveryError, match="API Key"):
        _discover(
            ModelCatalog(_Session(_Response(status, {}))),
            "relay", "https://relay.example.com/v1", "secret"
        )


def test_catalog_explains_missing_models_endpoint() -> None:
    with pytest.raises(ModelDiscoveryError, match="手动模型名称"):
        _discover(
            ModelCatalog(_Session(_Response(404, {}))),
            "relay", "https://relay.example.com/v1", "secret"
        )


@pytest.mark.parametrize("provider_id", ["relay", "anthropic", "gemini"])
def test_catalog_never_forwards_api_key_through_redirects(provider_id: str) -> None:
    session = _Session(_Response(307, {"location": "https://other.example.com/models"}))

    with pytest.raises(ModelDiscoveryError, match="不会自动携带密钥跳转"):
        _discover(
            ModelCatalog(session),
            provider_id,
            "https://relay.example.com/v1",
            "secret",
        )

    assert len(session.calls) == 1
    assert session.calls[0][1]["allow_redirects"] is False


def test_catalog_requires_consent_before_sending_api_key() -> None:
    session = _Session(_Response(200, {"data": [{"id": "model"}]}))

    with pytest.raises(RemoteDataConsentRequired, match="确认项目数据"):
        ModelCatalog(session).discover(
            "relay",
            "https://relay.example.com/v1",
            "secret",
        )

    assert session.calls == []

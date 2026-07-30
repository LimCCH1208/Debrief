from __future__ import annotations

import asyncio
import json

from debrief.core.model_catalog import DiscoveryResult, ModelDiscoveryError, ModelOption
from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)
from scripts.run_real_provider_smoke import run_real_provider_smoke


class _Config:
    def __init__(self, **overrides):
        self.values = {
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "secret-test-key",
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope(
                "deepseek",
                "https://api.deepseek.com/v1",
            ),
            **overrides,
        }

    def get(self, key, default=None):
        return self.values.get(key, default)

    def api_key_storage_label(self):
        return "test store"


class _Catalog:
    def __init__(self, failure=None):
        self.failure = failure
        self.calls = []

    def discover(
        self,
        provider,
        api_base,
        api_key,
        *,
        consent_version,
        consent_scope,
        timeout,
    ):
        self.calls.append(
            (
                provider,
                api_base,
                api_key,
                consent_version,
                consent_scope,
                timeout,
            )
        )
        if self.failure is not None:
            raise self.failure
        return DiscoveryResult(
            provider_id="deepseek",
            provider_name="DeepSeek 官方",
            protocol="OpenAI 兼容",
            endpoint="https://api.deepseek.com/v1/models",
            models=(
                ModelOption(
                    model_id="deepseek-v4-pro",
                    routing_model="deepseek/deepseek-v4-pro",
                    display_name="DeepSeek V4 Pro",
                ),
            ),
        )


def test_preview_never_contacts_the_provider() -> None:
    catalog = _Catalog()
    report, exit_code = asyncio.run(
        run_real_provider_smoke(_Config(), execute=False, catalog=catalog)
    )

    assert exit_code == 0
    assert report["status"] == "ready_for_explicit_execution"
    assert report["network_executed"] is False
    assert report["billing_request_count"] == 0
    assert catalog.calls == []


def test_execute_uses_one_synthetic_bounded_request() -> None:
    captured = {}

    class _Router:
        def __init__(self, config):
            captured["config"] = config

        async def ask_with_messages(self, messages, **kwargs):
            captured["messages"] = messages
            captured["kwargs"] = kwargs
            yield "ROUTE_"
            yield "OK"

    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            _Config(),
            execute=True,
            max_output_tokens=32,
            catalog=_Catalog(),
            router_factory=_Router,
        )
    )

    assert exit_code == 0
    assert report["accepted"] is True
    assert report["billing_request_count"] == 1
    assert report["project_data_sent"] is False
    assert report["response_content_recorded"] is False
    assert captured["kwargs"]["max_tokens"] == 32
    assert (
        captured["config"].remote_data_consent_version
        == CURRENT_REMOTE_DATA_CONSENT_VERSION
    )
    assert captured["config"].remote_data_consent_scope == remote_data_scope(
        "deepseek",
        "https://api.deepseek.com/v1",
    )
    payload = json.dumps(captured["messages"])
    assert "/Users/" not in payload
    assert "Synthetic input" in payload


def test_output_limit_remains_bounded_for_thinking_models() -> None:
    captured = {}

    class _Router:
        def __init__(self, config):
            captured["config"] = config

        async def ask_with_messages(self, _messages, **kwargs):
            captured["kwargs"] = kwargs
            yield "ROUTE_OK"

    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            _Config(),
            execute=True,
            max_output_tokens=10_000,
            catalog=_Catalog(),
            router_factory=_Router,
        )
    )

    assert exit_code == 0
    assert report["max_output_tokens"] == 512
    assert captured["config"].max_tokens == 512
    assert captured["kwargs"]["max_tokens"] == 512


def test_empty_thinking_response_is_classified_without_recording_content() -> None:
    class _Router:
        def __init__(self, _config):
            pass

        async def ask_with_messages(self, _messages, **_kwargs):
            if False:
                yield ""

    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            _Config(),
            execute=True,
            catalog=_Catalog(),
            router_factory=_Router,
        )
    )

    assert exit_code == 6
    assert report["status"] == "empty_visible_response"
    assert report["response_characters"] == 0
    assert report["response_content_recorded"] is False


def test_discovery_auth_failure_is_sanitized_and_stops_before_completion() -> None:
    secret = "secret-must-not-appear"
    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            _Config(api_key=secret),
            execute=True,
            catalog=_Catalog(ModelDiscoveryError("API Key 无效")),
        )
    )

    assert exit_code == 3
    assert report["status"] == "model_discovery_failed"
    assert report["failure_code"] == "authentication_failed"
    assert secret not in json.dumps(report)
    assert report["billing_request_count"] == 0


def test_missing_configured_model_stops_before_completion() -> None:
    config = _Config(model="deepseek/not-in-catalog")
    report, exit_code = asyncio.run(
        run_real_provider_smoke(config, execute=True, catalog=_Catalog())
    )

    assert exit_code == 4
    assert report["status"] == "configured_model_not_discovered"
    assert report["configured_model_discovered"] is False
    assert report["billing_request_count"] == 0


def test_missing_consent_fails_closed_before_network() -> None:
    catalog = _Catalog()
    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            _Config(
                remote_data_consent_version=0,
                remote_data_consent_scope="",
            ),
            execute=True,
            catalog=catalog,
        )
    )

    assert exit_code == 7
    assert report["status"] == "consent_required"
    assert report["network_executed"] is False
    assert report["billing_request_count"] == 0
    assert catalog.calls == []

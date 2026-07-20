from __future__ import annotations

import asyncio
import json

from debrief.core.model_catalog import DiscoveryResult, ModelDiscoveryError, ModelOption
from scripts.run_real_provider_smoke import run_real_provider_smoke


class _Config:
    def __init__(self, **overrides):
        self.values = {
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": "https://api.deepseek.com/v1",
            "api_key": "secret-test-key",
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

    def discover(self, provider, api_base, api_key, *, timeout):
        self.calls.append((provider, api_base, api_key, timeout))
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
    payload = json.dumps(captured["messages"])
    assert "/Users/" not in payload
    assert "Synthetic input" in payload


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

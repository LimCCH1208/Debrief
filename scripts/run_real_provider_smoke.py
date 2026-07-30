#!/usr/bin/env python3
"""Run one provider-neutral, synthetic model request without exposing secrets."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Callable
from urllib.parse import urlsplit

from debrief.core.llm_router import LLMConfig, LLMRouter
from debrief.core.model_catalog import (
    ModelCatalog,
    runtime_api_base,
)
from debrief.core.outbound_privacy import (
    RemoteDataConsentRequired,
    require_remote_data_consent,
)
from debrief.data.config_store import ConfigManager
from debrief.util.platform_paths import user_data_dir


_SYNTHETIC_MESSAGES = [
    {
        "role": "system",
        "content": "Transport acceptance fixture. Reply with exactly ROUTE_OK.",
    },
    {
        "role": "user",
        "content": "Synthetic input: 2 + 2 = 4. Return ROUTE_OK only.",
    },
]


def _status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def _failure_code(exc: BaseException) -> str:
    status = _status_code(exc)
    if status == 401 or "API Key" in str(exc):
        return "authentication_failed"
    if status == 402:
        return "insufficient_balance"
    if status == 429:
        return "rate_limited"
    if status is not None:
        return f"http_{status}"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return type(exc).__name__.lower()


def _base_report(config: Any, *, max_output_tokens: int) -> dict[str, Any]:
    provider = str(config.get("provider", "auto") or "auto")
    model = str(config.get("model", "") or "")
    api_base = str(config.get("api_base", "") or "")
    api_key = str(config.get("api_key", "") or "").strip()
    parsed = urlsplit(api_base)
    storage_label = getattr(config, "api_key_storage_label", lambda: "unknown")()
    return {
        "schema_version": 1,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "model": model,
        "endpoint_host": parsed.hostname or "",
        "endpoint_path": parsed.path or "",
        "credential_present": bool(api_key),
        "credential_storage": storage_label,
        "synthetic_fixture": True,
        "project_data_sent": False,
        "response_content_recorded": False,
        "max_output_tokens": max_output_tokens,
        "network_executed": False,
        "billing_request_count": 0,
        "accepted": False,
        "status": "not_run",
    }


async def run_real_provider_smoke(
    config: Any,
    *,
    execute: bool,
    max_output_tokens: int = 256,
    timeout_seconds: float = 30.0,
    catalog: Any | None = None,
    router_factory: Callable[[LLMConfig], Any] = LLMRouter,
) -> tuple[dict[str, Any], int]:
    """Return a sanitized report and process exit code for one live request."""
    max_output_tokens = max(8, min(512, int(max_output_tokens)))
    timeout_seconds = max(1.0, min(60.0, float(timeout_seconds)))
    report = _base_report(config, max_output_tokens=max_output_tokens)
    provider = str(config.get("provider", "auto") or "auto")
    model = str(config.get("model", "") or "")
    api_base = str(config.get("api_base", "") or "")
    api_key = str(config.get("api_key", "") or "").strip()
    consent_version = int(config.get("remote_data_consent_version", 0) or 0)
    consent_scope = str(config.get("remote_data_consent_scope", "") or "")

    missing = [
        name
        for name, value in (
            ("model", model),
            ("api_base", api_base),
            ("api_key", api_key),
        )
        if not value
    ]
    if missing:
        report.update(status="configuration_incomplete", missing=missing)
        return report, 2
    try:
        require_remote_data_consent(
            provider_id=provider,
            api_base=api_base,
            consent_version=consent_version,
            consent_scope=consent_scope,
        )
    except RemoteDataConsentRequired:
        report.update(status="consent_required")
        return report, 7
    if not execute:
        report.update(status="ready_for_explicit_execution")
        return report, 0

    report["network_executed"] = True
    started = time.monotonic()
    try:
        discovered = (catalog or ModelCatalog()).discover(
            provider,
            api_base,
            api_key,
            consent_version=consent_version,
            consent_scope=consent_scope,
            timeout=timeout_seconds,
        )
    except Exception as exc:
        report.update(
            status="model_discovery_failed",
            failure_code=_failure_code(exc),
            duration_ms=round((time.monotonic() - started) * 1000),
        )
        return report, 3

    routes = {option.routing_model for option in discovered.models}
    report.update(
        discovered_provider=discovered.provider_id,
        discovered_model_count=len(routes),
        configured_model_discovered=model in routes,
    )
    if model not in routes:
        report.update(status="configured_model_not_discovered")
        return report, 4

    retries: list[dict[str, Any]] = []
    router = router_factory(
        LLMConfig(
            model=model,
            api_key=api_key,
            provider=provider,
            api_base=runtime_api_base(provider, api_base),
            data_endpoint=api_base,
            remote_data_consent_version=consent_version,
            remote_data_consent_scope=consent_scope,
            max_tokens=max_output_tokens,
            temperature=0.0,
        )
    )
    chunks: list[str] = []
    first_chunk_ms: int | None = None
    old_timeout = os.environ.get("DEBRIEF_LLM_TIMEOUT")
    old_attempts = os.environ.get("DEBRIEF_LLM_MAX_ATTEMPTS")
    os.environ["DEBRIEF_LLM_TIMEOUT"] = str(timeout_seconds)
    os.environ["DEBRIEF_LLM_MAX_ATTEMPTS"] = "1"
    try:
        async for chunk in router.ask_with_messages(
            [dict(message) for message in _SYNTHETIC_MESSAGES],
            max_tokens=max_output_tokens,
            temperature=0.0,
            retry_callback=retries.append,
        ):
            if first_chunk_ms is None:
                first_chunk_ms = round((time.monotonic() - started) * 1000)
            chunks.append(str(chunk))
    except Exception as exc:
        report.update(
            status="completion_failed",
            failure_code=_failure_code(exc),
            retry_events=len(retries),
            duration_ms=round((time.monotonic() - started) * 1000),
            billing_request_count=1,
        )
        return report, 5
    finally:
        if old_timeout is None:
            os.environ.pop("DEBRIEF_LLM_TIMEOUT", None)
        else:
            os.environ["DEBRIEF_LLM_TIMEOUT"] = old_timeout
        if old_attempts is None:
            os.environ.pop("DEBRIEF_LLM_MAX_ATTEMPTS", None)
        else:
            os.environ["DEBRIEF_LLM_MAX_ATTEMPTS"] = old_attempts

    response = "".join(chunks).strip()
    accepted = "ROUTE_OK" in response.upper()
    status = (
        "passed"
        if accepted
        else "empty_visible_response"
        if not response
        else "unexpected_response"
    )
    report.update(
        status=status,
        accepted=accepted,
        response_chunks=len(chunks),
        response_characters=len(response),
        first_chunk_ms=first_chunk_ms,
        duration_ms=round((time.monotonic() - started) * 1000),
        retry_events=len(retries),
        billing_request_count=1,
    )
    return report, 0 if accepted else 6


def _write_report(report: dict[str, Any], output: Path | None) -> None:
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded, encoding="utf-8")
    print(encoded, end="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=user_data_dir() / "config.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--max-output-tokens", type=int, default=256)
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    args = parser.parse_args(argv)
    config = ConfigManager(args.config)
    report, exit_code = asyncio.run(
        run_real_provider_smoke(
            config,
            execute=args.execute,
            max_output_tokens=args.max_output_tokens,
            timeout_seconds=args.timeout_seconds,
        )
    )
    _write_report(report, args.output)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

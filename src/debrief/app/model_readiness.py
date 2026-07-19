"""Shared readiness check for model-backed application work."""
from __future__ import annotations

from ..core.outbound_privacy import consent_is_current


def has_model_credentials(config, router) -> bool:
    """Return whether either persisted or active routing has a key and model."""
    configured_key = str(config.get("api_key") or "").strip()
    configured_model = str(config.get("model") or "").strip()
    router_config = getattr(router, "config", None)
    routed_key = str(getattr(router_config, "api_key", "") or "").strip()
    routed_model = str(getattr(router_config, "model", "") or "").strip()
    credentials_ready = bool(configured_key or routed_key) and bool(
        configured_model or routed_model
    )
    return credentials_ready and consent_is_current(config)

"""Consent and redaction boundary for every remote model request."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .model_catalog import resolve_provider, validate_api_base


CURRENT_REMOTE_DATA_CONSENT_VERSION = 1


class RemoteDataConsentRequired(RuntimeError):
    """Raised before project data can reach an unapproved model endpoint."""


@dataclass(frozen=True)
class RedactionReport:
    total: int
    kinds: tuple[str, ...]


_REDACTION_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "private-key",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?"
            r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
            re.DOTALL,
        ),
        "<redacted:private-key>",
    ),
    (
        "authorization-token",
        re.compile(
            r"(?i)(\bAuthorization\s*[:=]\s*(?:Bearer|Basic)\s+)"
            r"[^\s\"']{8,}"
        ),
        r"\1<redacted:authorization-token>",
    ),
    (
        "api-key",
        re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{12,}\b"),
        "<redacted:api-key>",
    ),
    (
        "github-token",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"),
        "<redacted:github-token>",
    ),
    (
        "cloud-token",
        re.compile(
            r"\b(?:AKIA[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{30,}|"
            r"xox[baprs]-[A-Za-z0-9-]{16,}|npm_[A-Za-z0-9]{24,})\b"
        ),
        "<redacted:cloud-token>",
    ),
    (
        "service-token",
        re.compile(
            r"\b(?:glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{20,}|"
            r"pypi-[A-Za-z0-9_-]{20,}|(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}|"
            r"whsec_[A-Za-z0-9]{16,})\b"
        ),
        "<redacted:service-token>",
    ),
    (
        "model-token",
        re.compile(r"\b(?:gsk_[A-Za-z0-9_-]{20,}|xai-[A-Za-z0-9_-]{20,})\b"),
        "<redacted:model-token>",
    ),
    (
        "jwt",
        re.compile(
            r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\."
            r"[A-Za-z0-9_-]{10,}\b"
        ),
        "<redacted:jwt>",
    ),
    (
        "credential-url",
        re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@"),
        r"\1<redacted:credentials>@",
    ),
    (
        "quoted-secret",
        re.compile(
            r"""(?im)(["']?(?:api[_-]?key|access[_-]?token|"""
            r"""[_-]?auth[_-]?token|api[_-]?token|client[_-]?secret|"""
            r"""secret(?:[_-]?key)?|password|passwd|private[_-]?key)"""
            r"""["']?\s*[:=]\s*)(["'])(?!<redacted:)(.{4,}?)(\2)"""
        ),
        r"\1\2<redacted:secret>\4",
    ),
    (
        "environment-secret",
        re.compile(
            r"(?im)(\b(?:SECRET_KEY|[A-Za-z][A-Za-z0-9_]*(?:_SECRET_KEY|"
            r"_SECRET|_API_KEY|_ACCESS_KEY|_ACCESS_TOKEN|"
            r"_AUTH_TOKEN|_AUTHTOKEN|_API_TOKEN|_CLIENT_SECRET|"
            r"_PRIVATE_KEY|_PASSWORD|"
            r"_TOKEN))\b\s*[:=]\s*)([\"']?)(?!<redacted:)"
            r"([^\s,;\"'\]\}]{4,})([\"']?)"
        ),
        r"\1\2<redacted:secret>\4",
    ),
    (
        "named-secret",
        re.compile(
            r"(?im)(\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|"
            r"[_-]?auth[_-]?token|api[_-]?token|client[_-]?secret|secret(?:[_-]?key)?|"
            r"password|passwd|private[_-]?key)"
            r"\b\s*[:=]\s*)([\"']?)(?!<redacted:)"
            r"([^\s,;\"'\]\}]{4,})([\"']?)"
        ),
        r"\1\2<redacted:secret>\4",
    ),
    (
        "home-path",
        re.compile(
            r"/" + r"Users/[^/\s`\"']+|/home/[^/\s`\"']+|"
            + r"[A-Za-z]:\\" + r"Users\\[^\\\s`\"']+"
        ),
        "~",
    ),
)


def remote_data_scope(provider_id: str, api_base: str) -> str:
    """Return a stable consent scope for one exact provider endpoint."""
    base = validate_api_base(api_base)
    provider = resolve_provider(provider_id, base)
    parsed = urlsplit(base)
    endpoint = urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            "",
            "",
        )
    )
    return f"{provider.id}|{endpoint}"


def consent_is_current(config: Any) -> bool:
    """Check persisted consent and fail closed when consent fields are absent."""
    getter = getattr(config, "get", None)
    if not callable(getter):
        return False
    version = getter("remote_data_consent_version", None)
    stored_scope = getter("remote_data_consent_scope", None)
    try:
        expected = remote_data_scope(
            str(getter("provider", "auto") or "auto"),
            str(getter("api_base", "") or ""),
        )
        return (
            int(version or 0) == CURRENT_REMOTE_DATA_CONSENT_VERSION
            and str(stored_scope or "") == expected
        )
    except (TypeError, ValueError, RuntimeError):
        return False


def require_remote_data_consent(
    *,
    provider_id: str,
    api_base: str,
    consent_version: int,
    consent_scope: str,
) -> None:
    try:
        expected = remote_data_scope(provider_id, api_base)
    except RuntimeError as exc:
        raise RemoteDataConsentRequired("模型服务地址尚未通过数据外发确认") from exc
    if (
        int(consent_version or 0) != CURRENT_REMOTE_DATA_CONSENT_VERSION
        or str(consent_scope or "") != expected
    ):
        raise RemoteDataConsentRequired(
            "请在选择复盘大模型页面确认项目数据的发送范围"
        )


def redact_model_text(value: str) -> tuple[str, RedactionReport]:
    redacted = str(value or "")
    counts: dict[str, int] = {}
    for kind, pattern, replacement in _REDACTION_PATTERNS:
        redacted, count = pattern.subn(replacement, redacted)
        if count:
            counts[kind] = counts.get(kind, 0) + count
    return redacted, RedactionReport(
        total=sum(counts.values()),
        kinds=tuple(sorted(counts)),
    )


def sanitize_model_messages(
    messages: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], RedactionReport]:
    """Copy model messages and redact common credentials and home-directory identities."""
    sanitized: list[dict[str, Any]] = []
    total = 0
    kinds: set[str] = set()
    for message in messages:
        copied = dict(message)
        content = copied.get("content")
        if isinstance(content, (str, list, tuple, dict)):
            copied["content"], report = _sanitize_model_content(content)
            total += report.total
            kinds.update(report.kinds)
        sanitized.append(copied)
    return sanitized, RedactionReport(total=total, kinds=tuple(sorted(kinds)))


def _sanitize_model_content(value: Any) -> tuple[Any, RedactionReport]:
    if isinstance(value, str):
        return redact_model_text(value)
    if isinstance(value, (list, tuple)):
        items = [_sanitize_model_content(item) for item in value]
        total = sum(report.total for _, report in items)
        kinds = sorted({kind for _, report in items for kind in report.kinds})
        values = [item for item, _ in items]
        sanitized = tuple(values) if isinstance(value, tuple) else values
        return sanitized, RedactionReport(total=total, kinds=tuple(kinds))
    if isinstance(value, dict):
        sanitized: dict[Any, Any] = {}
        total = 0
        kinds: set[str] = set()
        for key, item in value.items():
            sanitized[key], report = _sanitize_model_content(item)
            total += report.total
            kinds.update(report.kinds)
        return sanitized, RedactionReport(total=total, kinds=tuple(sorted(kinds)))
    return value, RedactionReport(total=0, kinds=())

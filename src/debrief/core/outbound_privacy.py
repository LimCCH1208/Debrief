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
        "bearer-token",
        re.compile(r"(?i)(\bAuthorization\s*[:=]\s*Bearer\s+)[^\s\"']{8,}"),
        r"\1<redacted:bearer-token>",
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
        "credential-url",
        re.compile(r"(?i)\b(https?://)[^\s/@:]+:[^\s/@]+@"),
        r"\1<redacted:credentials>@",
    ),
    (
        "named-secret",
        re.compile(
            r"(?im)(\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|"
            r"api[_-]?token|client[_-]?secret|password|passwd|private[_-]?key)"
            r"\b\s*[:=]\s*)([\"']?)([^\s,;\"'\]\}]{4,})([\"']?)"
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
    """Check persisted consent while tolerating narrow legacy test doubles."""
    getter = getattr(config, "get", None)
    if not callable(getter):
        return False
    version = getter("remote_data_consent_version", None)
    stored_scope = getter("remote_data_consent_scope", None)
    if version is None and stored_scope is None:
        return True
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
        if isinstance(content, str):
            copied["content"], report = redact_model_text(content)
            total += report.total
            kinds.update(report.kinds)
        sanitized.append(copied)
    return sanitized, RedactionReport(total=total, kinds=tuple(sorted(kinds)))

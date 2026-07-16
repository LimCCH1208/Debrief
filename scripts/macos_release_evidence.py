"""Validate and fingerprint Apple notarization evidence for a Mac release."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterator


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not valid JSON: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} must contain a JSON object: {path}")
    return data


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def verify_notary_report(path: Path) -> dict[str, Any]:
    data = _load_json_object(path, "notary submission report")
    if data.get("status") != "Accepted":
        raise ValueError(
            f"notary submission status is {data.get('status')!r}, not 'Accepted'"
        )
    if not str(data.get("id") or "").strip():
        raise ValueError("accepted notarization response has no submission id")
    return data


def verify_notary_log(
    path: Path,
    app_bundle: str,
    *,
    expected_submission_id: str | None = None,
) -> dict[str, Any]:
    data = _load_json_object(path, "notary log")
    if data.get("status") != "Accepted":
        raise ValueError(f"notary log status is {data.get('status')!r}, not 'Accepted'")

    if expected_submission_id is not None:
        log_submission_id = str(data.get("jobId") or data.get("id") or "").strip()
        if log_submission_id != expected_submission_id:
            raise ValueError(
                "notary log submission id does not match the accepted submission report"
            )

    issues = data.get("issues") or []
    if issues:
        raise ValueError(f"notary log contains {len(issues)} issue(s)")

    tickets = data.get("ticketContents")
    if not tickets:
        raise ValueError("notary log contains no ticket contents")

    expected = app_bundle.casefold()
    covered_paths = tuple(_strings(tickets))
    if not any(expected in value.casefold() for value in covered_paths):
        raise ValueError(f"notary ticket does not cover {app_bundle}")
    return data

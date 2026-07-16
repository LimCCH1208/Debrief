#!/usr/bin/env python3
"""Fail unless an Apple notary log covers the distributed app bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterator


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def verify_notary_log(path: Path, app_bundle: str) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("status") != "Accepted":
        raise ValueError(f"notary log status is {data.get('status')!r}, not 'Accepted'")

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

    print(f"notary ticket covers {app_bundle}; issues: 0")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("app_bundle")
    args = parser.parse_args()
    try:
        verify_notary_log(args.log, args.app_bundle)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

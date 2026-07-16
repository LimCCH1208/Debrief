#!/usr/bin/env python3
"""Fail unless an Apple notary log covers the distributed app bundle."""

from __future__ import annotations

import argparse
from pathlib import Path

from macos_release_evidence import verify_notary_log


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("app_bundle")
    args = parser.parse_args()
    try:
        verify_notary_log(args.log, args.app_bundle)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"notary ticket covers {args.app_bundle}; issues: 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

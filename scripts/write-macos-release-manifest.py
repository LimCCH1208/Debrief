#!/usr/bin/env python3
"""Write the provenance record for a verified signed macOS release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile


_REQUIRED_NATIVE_CRASH_PROCESSES = {
    "debrief",
    "debrief-exercise-worker",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(args: argparse.Namespace) -> None:
    if not args.dmg.is_file():
        raise ValueError(f"release artifact does not exist: {args.dmg}")
    if args.notary_status != "Accepted":
        raise ValueError("release manifest requires an Accepted notarization")
    if not args.submission_id.strip():
        raise ValueError("release manifest requires a notarization submission id")
    if not args.team_id.strip():
        raise ValueError("release manifest requires a signing team id")
    if not args.native_crash_report.is_file():
        raise ValueError("release manifest requires a native crash gate report")
    try:
        crash_gate = json.loads(args.native_crash_report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("native crash gate report is not valid JSON") from exc
    crash_processes = {
        str(process).strip()
        for process in crash_gate.get("processes", [])
        if str(process).strip()
    }
    if (
        crash_gate.get("passed") is not True
        or crash_gate.get("new_crash_reports") != []
        or str(crash_gate.get("expected_build") or "") != args.build
        or not _REQUIRED_NATIVE_CRASH_PROCESSES.issubset(crash_processes)
    ):
        raise ValueError("native crash gate report does not prove a clean release run")

    data = {
        "schema_version": 2,
        "product": "debrief",
        "release_channel": "direct",
        "artifact": args.dmg.name,
        "version": args.version,
        "build": args.build,
        "arch": args.arch,
        "bundle_id": args.bundle_id,
        "git_commit": args.git_commit,
        "signature": {
            "type": "Developer ID Application",
            "team_id": args.team_id,
            "hardened_runtime": True,
            "secure_timestamp": True,
        },
        "notarization": {
            "status": args.notary_status,
            "submission_id": args.submission_id,
            "ticket_covers": ["debrief.app"],
            "stapled": True,
        },
        "verification": {
            "dmg_gatekeeper": True,
            "app_gatekeeper": True,
            "exercise_sandbox": True,
            "course_quest": True,
            "product_flow": True,
            "native_crash_reports": True,
        },
        "native_crash_report": args.native_crash_report.name,
        "native_crash_processes": sorted(crash_processes),
        "sha256": _sha256(args.dmg),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        dir=args.output.parent,
        encoding="utf-8",
        prefix=f".{args.output.name}.",
        delete=False,
    ) as target:
        json.dump(data, target, ensure_ascii=True, indent=2, sort_keys=True)
        target.write("\n")
        temporary = Path(target.name)
    os.replace(temporary, args.output)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dmg", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--build", required=True)
    parser.add_argument("--arch", required=True)
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--git-commit", required=True)
    parser.add_argument("--team-id", required=True)
    parser.add_argument("--notary-status", required=True)
    parser.add_argument("--submission-id", required=True)
    parser.add_argument("--native-crash-report", required=True, type=Path)
    args = parser.parse_args()
    try:
        write_manifest(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

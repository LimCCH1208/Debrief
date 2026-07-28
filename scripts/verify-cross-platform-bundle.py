#!/usr/bin/env python3
"""Verify the unsigned PyInstaller bundle on Windows, macOS, and Linux."""
from __future__ import annotations

import argparse
import json
import os
import platform
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import tomllib


ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 60
QA_CREDENTIAL_SERVICE = "com.debrief.qa.bundle-smoke"
QA_CREDENTIAL_ACCOUNT = "isolated-startup"


def _executable(dist_dir: Path | None = None) -> Path:
    name = "debrief.exe" if os.name == "nt" else "debrief"
    bundle_dir = Path(dist_dir) if dist_dir is not None else ROOT / "dist"
    return bundle_dir / "debrief" / name


def _verify_build_provenance(bundle: Path) -> dict[str, object]:
    matches = list(bundle.rglob("debrief-build-provenance.json"))
    if not matches:
        raise SystemExit("frozen bundle is missing its build provenance")
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in matches]
    report = reports[0]
    if any(candidate != report for candidate in reports[1:]):
        raise SystemExit("frozen bundle contains conflicting build provenance copies")
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    expected_version = str(metadata["project"]["version"])
    if report.get("schema_version") != 1 or report.get("product") != "debrief":
        raise SystemExit("frozen bundle build provenance has an invalid schema or product")
    if report.get("version") != expected_version:
        raise SystemExit("frozen bundle version does not match pyproject.toml")
    build = str(report.get("build") or "")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", build):
        raise SystemExit("frozen bundle build provenance has an invalid build number")
    for field in ("source_commit", "repository_commit"):
        if not re.fullmatch(r"[0-9a-f]{40,64}", str(report.get(field) or "")):
            raise SystemExit(f"frozen bundle build provenance has an invalid {field}")

    manifest_path = ROOT / "PUBLIC_SOURCE_MANIFEST.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = {
            "build": str(manifest.get("public_build_floor") or ""),
            "source_commit": str(manifest.get("source_commit") or ""),
            "public_source_snapshot": True,
        }
        for field, value in expected.items():
            if report.get(field) != value:
                raise SystemExit(
                    f"frozen bundle provenance {field} does not match public source manifest"
                )
    expected_build = os.environ.get("DEBRIEF_BUILD_NUMBER", "").strip()
    expected_source = os.environ.get("DEBRIEF_SOURCE_COMMIT", "").strip()
    if expected_build and build != expected_build:
        raise SystemExit("frozen bundle build does not match DEBRIEF_BUILD_NUMBER")
    if expected_source and report.get("source_commit") != expected_source:
        raise SystemExit("frozen bundle source does not match DEBRIEF_SOURCE_COMMIT")
    return report


def _verify_font_report(path: Path) -> None:
    if not path.is_file():
        raise SystemExit("frozen app did not write the bundled-font report")
    report = json.loads(path.read_text(encoding="utf-8"))
    bundled = set(report.get("bundled_families") or ())
    selected = str(report.get("selected_family") or "")
    inherited = {
        str(report.get("application_family") or ""),
        str(report.get("window_family") or ""),
        str(report.get("shell_command_family") or ""),
    }
    if inherited != {selected}:
        raise SystemExit(
            "frozen app replaced the selected UI font after startup: "
            f"selected={selected!r}, inherited={sorted(inherited)!r}"
        )
    if not str(report.get("window_resolved_family") or ""):
        raise SystemExit("frozen app did not resolve a window UI font")
    system = platform.system().lower()
    if "Noto Sans CJK SC" not in bundled:
        raise SystemExit("frozen app did not load the bundled CJK UI font")
    if system == "linux" and selected != "Noto Sans CJK SC":
        raise SystemExit(f"Linux did not select the bundled CJK UI font: {selected}")
    if system == "windows" and selected not in {
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
    }:
        raise SystemExit(f"Windows selected an unreadable CJK UI font: {selected}")
    if system == "darwin" and selected not in {
        "PingFang SC",
        ".AppleSystemUIFont",
        "Noto Sans CJK SC",
    }:
        raise SystemExit(f"macOS selected an unreadable CJK UI font: {selected}")


def _timeout_output(error: subprocess.TimeoutExpired) -> str:
    output = error.stdout or ""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    executable = _executable(args.dist_dir)
    if not executable.is_file():
        raise SystemExit(f"cross-platform bundle executable is missing: {executable}")
    provenance = _verify_build_provenance(executable.parent)

    with tempfile.TemporaryDirectory(prefix="debrief-bundle-smoke-") as data_dir:
        font_report = Path(data_dir) / "font-report.json"
        env = dict(os.environ)
        env.update({
            "DEBRIEF_DATA_DIR": data_dir,
            "DEBRIEF_FONT_REPORT": str(font_report),
            "DEBRIEF_KEYCHAIN_SERVICE": QA_CREDENTIAL_SERVICE,
            "DEBRIEF_KEYCHAIN_ACCOUNT": QA_CREDENTIAL_ACCOUNT,
            "DEBRIEF_SMOKE_EXIT_MS": "1200",
            "HOME": data_dir,
            "USERPROFILE": data_dir,
            "APPDATA": str(Path(data_dir) / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(Path(data_dir) / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(Path(data_dir) / ".config"),
            "XDG_DATA_HOME": str(Path(data_dir) / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
        })
        env.pop("DEBRIEF_USE_KEYCHAIN", None)
        startup_started = time.monotonic()
        try:
            startup = subprocess.run(
                [str(executable)],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=STARTUP_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            sys.stderr.write(_timeout_output(error))
            raise SystemExit(
                "native credential-store startup did not exit within "
                f"{STARTUP_TIMEOUT_SECONDS} seconds"
            ) from None
        startup_seconds = time.monotonic() - startup_started
        if startup.returncode != 0:
            sys.stderr.write(startup.stdout)
            raise SystemExit(
                f"native credential-store startup failed with exit code {startup.returncode}"
            )
        _verify_font_report(font_report)
        print(
            "native credential-store startup smoke passed: "
            f"{startup_seconds:.3f}s"
        )

        env["DEBRIEF_USE_KEYCHAIN"] = "0"
        env.pop("DEBRIEF_FONT_REPORT", None)
        env.pop("DEBRIEF_SMOKE_EXIT_MS", None)
        for mode in (
            "--exercise-sandbox-contract-smoke",
            "--quest-flow-smoke",
            "--curriculum-cache-smoke",
            "--product-flow-smoke",
        ):
            result = subprocess.run(
                [str(executable), mode],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=180,
                check=False,
            )
            if result.returncode != 0:
                sys.stderr.write(result.stdout)
                raise SystemExit(f"{mode} failed with exit code {result.returncode}")
        live_model = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "run_live_model_flow_smoke.py"),
                str(executable),
            ],
            cwd=ROOT,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=720,
            check=False,
        )
        if live_model.returncode != 0:
            sys.stderr.write(live_model.stdout)
            raise SystemExit(
                f"cross-platform live model flow failed with exit code {live_model.returncode}"
            )
    print(
        "cross-platform bundle smoke passed: "
        f"{executable} build={provenance['build']} source={provenance['source_commit']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Verify the unsigned PyInstaller bundle on Windows, macOS, and Linux."""
from __future__ import annotations

import argparse
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def _executable(dist_dir: Path | None = None) -> Path:
    name = "debrief.exe" if os.name == "nt" else "debrief"
    bundle_dir = Path(dist_dir) if dist_dir is not None else ROOT / "dist"
    return bundle_dir / "debrief" / name


def _verify_font_report(path: Path) -> None:
    if not path.is_file():
        raise SystemExit("frozen app did not write the bundled-font report")
    report = json.loads(path.read_text(encoding="utf-8"))
    bundled = set(report.get("bundled_families") or ())
    selected = str(report.get("selected_family") or "")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    executable = _executable(args.dist_dir)
    if not executable.is_file():
        raise SystemExit(f"cross-platform bundle executable is missing: {executable}")

    with tempfile.TemporaryDirectory(prefix="debrief-bundle-smoke-") as data_dir:
        font_report = Path(data_dir) / "font-report.json"
        env = dict(os.environ)
        env.update({
            "DEBRIEF_DATA_DIR": data_dir,
            "DEBRIEF_FONT_REPORT": str(font_report),
            "DEBRIEF_SMOKE_EXIT_MS": "350",
            "HOME": data_dir,
            "USERPROFILE": data_dir,
            "APPDATA": str(Path(data_dir) / "AppData" / "Roaming"),
            "LOCALAPPDATA": str(Path(data_dir) / "AppData" / "Local"),
            "XDG_CONFIG_HOME": str(Path(data_dir) / ".config"),
            "XDG_DATA_HOME": str(Path(data_dir) / ".local" / "share"),
            "QT_QPA_PLATFORM": "offscreen",
        })
        env.pop("DEBRIEF_USE_KEYCHAIN", None)
        startup = subprocess.run(
            [str(executable)],
            cwd=ROOT,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=30,
            check=False,
        )
        if startup.returncode != 0:
            sys.stderr.write(startup.stdout)
            raise SystemExit(
                f"native credential-store startup failed with exit code {startup.returncode}"
            )
        _verify_font_report(font_report)

        env["DEBRIEF_USE_KEYCHAIN"] = "0"
        env.pop("DEBRIEF_FONT_REPORT", None)
        env.pop("DEBRIEF_SMOKE_EXIT_MS", None)
        for mode in (
            "--exercise-sandbox-contract-smoke",
            "--quest-flow-smoke",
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
    print(f"cross-platform bundle smoke passed: {executable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fail QA when an installed macOS app burns CPU or grows at rest."""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path


def _bundle_details(app: Path) -> tuple[Path, str]:
    if app.suffix == ".app":
        plist_path = app / "Contents" / "Info.plist"
        with plist_path.open("rb") as stream:
            plist = plistlib.load(stream)
        executable = app / "Contents" / "MacOS" / str(plist["CFBundleExecutable"])
        return executable, str(plist.get("CFBundleVersion", ""))
    return app, ""


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expected-build", default="")
    parser.add_argument("--warmup-seconds", type=float, default=4.0)
    parser.add_argument("--sample-seconds", type=float, default=8.0)
    parser.add_argument("--max-cpu-percent", type=float, default=8.0)
    parser.add_argument("--max-rss-mb", type=float, default=380.0)
    parser.add_argument("--max-rss-growth-mb", type=float, default=24.0)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if sys.platform != "darwin":
        raise SystemExit("macOS is required")
    app = args.app.resolve()
    executable, build = _bundle_details(app)
    if not executable.is_file():
        raise SystemExit(f"app executable does not exist: {executable}")
    if args.expected_build and build != args.expected_build:
        raise SystemExit(f"unexpected app build: {build or 'unknown'}")

    args.data_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    app_report = args.data_dir / "runtime-budget.json"
    app_report.unlink(missing_ok=True)
    command = [
        str(executable),
        "--qa-data-dir", str(args.data_dir),
        "--runtime-budget-report", str(app_report),
        "--runtime-budget-warmup-ms", str(int(args.warmup_seconds * 1000)),
        "--runtime-budget-sample-ms", str(int(args.sample_seconds * 1000)),
    ]
    environment = dict(os.environ)
    environment.update({
        "DEBRIEF_REDUCE_MOTION": "0",
        "QT_ACCESSIBILITY_REDUCE_MOTION": "0",
        "DEBRIEF_RUNTIME_BUDGET_ACTIVE": "1",
    })
    process = subprocess.Popen(
        command,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    result: dict[str, object] = {
        "schema": 1,
        "app": str(app),
        "build": build,
        "mode": "native-foreground-motion-idle",
        "warmup_seconds": args.warmup_seconds,
        "sample_seconds": args.sample_seconds,
        "limits": {
            "cpu_percent_one_core": args.max_cpu_percent,
            "rss_mb": args.max_rss_mb,
            "rss_growth_mb": args.max_rss_growth_mb,
        },
    }
    failures: list[str] = []
    try:
        stdout, stderr = process.communicate(
            timeout=args.warmup_seconds + args.sample_seconds + 12.0
        )
        if process.returncode != 0:
            failures.append(f"open exited with {process.returncode}: {stderr.strip()}")
        if not app_report.is_file():
            failures.append("app did not write a foreground runtime budget report")
            measurements: dict[str, object] = {}
        else:
            measurements = json.loads(app_report.read_text(encoding="utf-8"))
        result["measurements"] = measurements
        cpu_percent = float(measurements.get("cpu_percent_one_core", 0.0))
        rss_peak_mb = float(measurements.get("rss_peak_mb", 0.0))
        rss_growth_mb = float(measurements.get("rss_growth_mb", 0.0))
        if measurements.get("foreground_motion_forced") is not True:
            failures.append("runtime budget did not force the foreground motion workload")
        if int(measurements.get("active_visual_timers", 0)) < 1:
            failures.append("runtime budget did not exercise active visual motion")
        if cpu_percent > args.max_cpu_percent:
            failures.append(f"idle CPU {cpu_percent:.2f}% > {args.max_cpu_percent:.2f}%")
        if rss_peak_mb > args.max_rss_mb:
            failures.append(f"peak RSS {rss_peak_mb:.1f}MB > {args.max_rss_mb:.1f}MB")
        if rss_growth_mb > args.max_rss_growth_mb:
            failures.append(
                f"RSS growth {rss_growth_mb:.1f}MB > {args.max_rss_growth_mb:.1f}MB"
            )
        result["exit_code"] = process.returncode
        result["stderr_tail"] = stderr.splitlines()[-12:]
        result["stdout_tail"] = stdout.splitlines()[-6:]
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        subprocess.run(["pkill", "-f", str(args.data_dir)], check=False)
        failures.append("app did not exit within the foreground idle deadline")
        result["exit_code"] = None
    except Exception as exc:
        failures.append(str(exc))
    finally:
        if process.poll() is None:
            process.kill()

    result["failures"] = failures
    result["passed"] = not failures
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    measurements = result.get("measurements", {})
    print(json.dumps({"passed": result["passed"], **measurements}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

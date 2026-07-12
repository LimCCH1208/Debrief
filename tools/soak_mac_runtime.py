#!/usr/bin/env python3
"""Run a repeatable offscreen macOS UI soak without external model requests."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import resource
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path


ROUTES = ("agent", "curriculum", "split", "knowledge", "calendar")


def _peak_rss_mb() -> float:
    value = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return value / (1024.0 * 1024.0) if sys.platform == "darwin" else value / 1024.0


def _current_rss_mb() -> float:
    if sys.platform != "darwin":
        return _peak_rss_mb()

    class ProcTaskInfo(ctypes.Structure):
        _fields_ = [
            ("virtual_size", ctypes.c_uint64),
            ("resident_size", ctypes.c_uint64),
            ("total_user", ctypes.c_uint64),
            ("total_system", ctypes.c_uint64),
            ("threads_user", ctypes.c_uint64),
            ("threads_system", ctypes.c_uint64),
            ("policy", ctypes.c_int32),
            ("faults", ctypes.c_int32),
            ("pageins", ctypes.c_int32),
            ("cow_faults", ctypes.c_int32),
            ("messages_sent", ctypes.c_int32),
            ("messages_received", ctypes.c_int32),
            ("syscalls_mach", ctypes.c_int32),
            ("syscalls_unix", ctypes.c_int32),
            ("csw", ctypes.c_int32),
            ("threadnum", ctypes.c_int32),
            ("numrunning", ctypes.c_int32),
            ("priority", ctypes.c_int32),
        ]

    info = ProcTaskInfo()
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    libproc.proc_pidinfo.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    size = ctypes.sizeof(info)
    read = libproc.proc_pidinfo(os.getpid(), 4, 0, ctypes.byref(info), size)
    if read != size:
        raise OSError(ctypes.get_errno(), "proc_pidinfo failed")
    return info.resident_size / (1024.0 * 1024.0)


def _seed_project(data_dir: Path) -> tuple[object, object, int]:
    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        save_curriculum,
    )

    project = data_dir / "soak-project"
    project.mkdir(parents=True, exist_ok=True)
    (project / "main.py").write_text(
        "async def replay(agent, project):\n"
        "    trace = await agent.read_history(project)\n"
        "    return trace\n",
        encoding="utf-8",
    )
    db = DB(data_dir / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    db.add_concepts(project_id, [
        {"name": "async", "file": "main.py", "line": 1, "kind": "syntax"},
        {"name": "await", "file": "main.py", "line": 2, "kind": "syntax"},
        {"name": "return", "file": "main.py", "line": 3, "kind": "syntax"},
    ])
    spec = LessonSpec(
        id="lesson_01",
        title="等待读取完成后，代码从哪里继续",
        part=2,
        concept_refs=["async", "await"],
        user_code_refs=[CodeRef(file="main.py", lines=[1, 2, 3])],
        status="current",
    )
    detail = LessonDetail(
        content_md=(
            "## 0. 接上一课\n从代码执行顺序继续。\n\n"
            "## 1. 你将学会\n看出等待点和恢复位置。\n\n"
            "## 2. 它是什么 (用类比复盘)\n等待结果回来再继续。\n\n"
            "## 3. 用法逐步拆\n先找 await，再看结果交给谁。\n\n"
            "## 4. 你的项目里在哪用了\nmain.py 第 2 行。\n\n"
            "## 5. 容易踩的坑\n暂停当前任务，不是关闭程序。\n\n"
            "## 6. 关键点总结\n- 找等待对象\n- 找恢复位置"
        ),
        user_code_refs=spec.user_code_refs,
        exercises=[Exercise(
            type="predict_output",
            intro="read_history 完成后，结果交给谁？",
            code="trace = await agent.read_history(project)",
            expected_output="trace",
            hint="看等号左侧",
            explanation="返回值会赋给 trace。",
        )],
    )
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at=datetime.now().isoformat(timespec="seconds"),
        skeleton=[spec],
        details={spec.id: detail},
    ))
    return ConfigManager(data_dir / "config.json"), db, project_id


def _expected_widget(window, route: str):
    if route == "agent":
        return window._agent_page
    if route == "curriculum":
        return window._curriculum_view
    if route == "split":
        return window._split_view
    if route == "knowledge":
        return window._knowledge_tree_view
    if route == "calendar":
        return window._calendar_panel
    raise KeyError(route)


def run_soak(
    *,
    duration_seconds: float,
    route_interval_ms: int,
    sample_interval_seconds: float,
    max_growth_mb: float,
    data_dir: Path,
) -> dict:
    managed_env = (
        "QT_QPA_PLATFORM",
        "DEBRIEF_REDUCE_MOTION",
        "QT_LOGGING_RULES",
        "DEBRIEF_DATA_DIR",
        "HOME",
    )
    previous_env = {key: os.environ.get(key) for key in managed_env}
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false;qt.gui.imageio=false")
    os.environ["DEBRIEF_DATA_DIR"] = str(data_dir)
    os.environ["HOME"] = str(data_dir / "home")
    Path(os.environ["HOME"]).mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from PySide6.QtWidgets import QApplication
    from debrief.ui.main_window import MainWindow

    config, db, project_id = _seed_project(data_dir)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(config, db)
    window.show()
    app.processEvents()

    started = time.monotonic()
    deadline = started + duration_seconds
    next_sample = started
    route_index = 0
    cycles = 0
    samples: list[dict[str, float]] = []
    errors: list[str] = []
    uncaught: list[str] = []
    original_hook = sys.excepthook

    def capture_exception(exc_type, exc, _traceback) -> None:
        uncaught.append(f"{exc_type.__name__}: {exc}")

    sys.excepthook = capture_exception
    try:
        while time.monotonic() < deadline and not errors and not uncaught:
            route = ROUTES[route_index % len(ROUTES)]
            route_index += 1
            window._on_navigation_selected(route)
            app.processEvents()
            if window._app_nav._current_key != route:
                errors.append(f"route key mismatch: expected {route}, got {window._app_nav._current_key}")
                break
            if window._stack.currentWidget() is not _expected_widget(window, route):
                errors.append(f"route widget mismatch: {route}")
                break
            cycles += 1
            now = time.monotonic()
            if now >= next_sample:
                samples.append({
                    "elapsed_seconds": round(now - started, 3),
                    "current_rss_mb": round(_current_rss_mb(), 3),
                    "peak_rss_mb": round(_peak_rss_mb(), 3),
                })
                next_sample = now + sample_interval_seconds
            QTimer.singleShot(route_interval_ms, lambda: None)
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(route_interval_ms / 1000.0)
    finally:
        sys.excepthook = original_hook
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()
        for key, value in previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    if not samples:
        samples.append({
            "elapsed_seconds": 0.0,
            "current_rss_mb": round(_current_rss_mb(), 3),
            "peak_rss_mb": round(_peak_rss_mb(), 3),
        })
    warmup_index = min(len(samples) - 1, max(0, len(samples) // 5))
    baseline = samples[warmup_index]["current_rss_mb"]
    peak = max(sample["peak_rss_mb"] for sample in samples)
    final = samples[-1]["current_rss_mb"]
    growth = final - baseline
    passed = not errors and not uncaught and growth <= max_growth_mb
    return {
        "passed": passed,
        "duration_seconds": round(time.monotonic() - started, 3),
        "route_interval_ms": route_interval_ms,
        "route_transitions": cycles,
        "project_id": project_id,
        "baseline_after_warmup_mb": round(baseline, 3),
        "final_rss_mb": round(final, 3),
        "peak_rss_mb": round(peak, 3),
        "growth_after_warmup_mb": round(growth, 3),
        "max_growth_mb": max_growth_mb,
        "errors": errors + uncaught,
        "samples": samples,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=4.0)
    parser.add_argument("--route-interval-ms", type=int, default=900)
    parser.add_argument("--sample-interval-seconds", type=float, default=60.0)
    parser.add_argument("--max-growth-mb", type=float, default=96.0)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.hours <= 0 or args.route_interval_ms < 50 or args.sample_interval_seconds <= 0:
        parser.error("hours and sample interval must be positive; route interval must be at least 50ms")

    from loguru import logger
    logger.remove()
    logger.add(sys.stderr, level="WARNING")

    owned_temp = None
    if args.data_dir is None:
        owned_temp = tempfile.TemporaryDirectory(prefix="debrief-soak-")
        data_dir = Path(owned_temp.name)
    else:
        data_dir = args.data_dir.expanduser().resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
    result = run_soak(
        duration_seconds=args.hours * 3600.0,
        route_interval_ms=args.route_interval_ms,
        sample_interval_seconds=args.sample_interval_seconds,
        max_growth_mb=args.max_growth_mb,
        data_dir=data_dir,
    )
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print(payload)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload + "\n", encoding="utf-8")
    if owned_temp is not None:
        owned_temp.cleanup()
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

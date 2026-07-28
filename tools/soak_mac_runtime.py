#!/usr/bin/env python3
"""Run a repeatable offscreen macOS UI soak without external model requests."""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import os
import resource
import sys
import tempfile
import time
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace


ROUTES = ("agent", "curriculum", "split", "knowledge", "calendar")
DEFAULT_ROUTE_INTERVAL_MS = 5000
FULL_WORKFLOW_INTERVALS_SECONDS = {
    "workers": 180.0,
    "grade": 90.0,
    "signal": 90.0,
    "settings": 3600.0,
    "model": 3600.0,
}


class _ProcTaskInfo(ctypes.Structure):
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


_LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True) if sys.platform == "darwin" else None
if _LIBPROC is not None:
    _LIBPROC.proc_pidinfo.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_int,
    ]


def _peak_rss_mb() -> float:
    value = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return value / (1024.0 * 1024.0) if sys.platform == "darwin" else value / 1024.0


def _current_rss_mb() -> float:
    if sys.platform != "darwin":
        return _peak_rss_mb()

    info = _ProcTaskInfo()
    size = ctypes.sizeof(info)
    read = _LIBPROC.proc_pidinfo(os.getpid(), 4, 0, ctypes.byref(info), size)
    if read != size:
        raise OSError(ctypes.get_errno(), "proc_pidinfo failed")
    return info.resident_size / (1024.0 * 1024.0)


class _ScriptedTeachingRouter:
    """Deterministic local model route that still exercises production workers."""

    def __init__(self, lesson_payload: dict):
        self.config = SimpleNamespace(model="openai/gpt-5.2")
        self._lesson_payload = lesson_payload
        self.calls = 0

    async def ask_with_messages(self, messages, **_kwargs):
        self.calls += 1
        prompt = "\n".join(str(message.get("content") or "") for message in messages)
        await asyncio.sleep(0)
        if "debrief 复盘路线规划器" in prompt:
            payload = {
                "lessons": [
                    {
                        "id": "lesson_01",
                        "title": "等待读取完成后，代码从哪里继续",
                        "part": 2,
                        "prereqs": [],
                        "concept_refs": ["async", "await"],
                        "user_code_refs": [{"file": "main.py", "lines": [1, 2, 3]}],
                        "estimated_minutes": 6,
                    },
                    {
                        "id": "lesson_02",
                        "title": "返回值如何回到调用它的位置",
                        "part": 2,
                        "prereqs": ["lesson_01"],
                        "concept_refs": ["return"],
                        "user_code_refs": [{"file": "main.py", "lines": [3]}],
                        "estimated_minutes": 5,
                    },
                    {
                        "id": "lesson_03",
                        "title": "把读取、等待和返回串成完整复盘路线",
                        "part": 4,
                        "prereqs": ["lesson_01", "lesson_02"],
                        "concept_refs": ["async", "await", "return"],
                        "user_code_refs": [{"file": "main.py", "lines": [1, 2, 3]}],
                        "estimated_minutes": 7,
                    },
                ],
            }
        elif "任务: 按 lesson 骨架生成详情" in prompt:
            payload = self._lesson_payload
        elif "debrief 练习校准伙伴" in prompt:
            payload = {
                "grade": "wrong",
                "feedback": "先看 await 右侧，再沿等号确认返回值交给谁。",
            }
        elif "同一个知识目标" in prompt:
            payload = {
                "type": "predict_output",
                "intro": "只观察：这里只定义异步函数，会不会立刻打印内容？",
                "code": (
                    "async def read_memory(): return 'ready'\n"
                    "async def main(): return await read_memory()"
                ),
                "options": [],
                "expected_output": "无输出",
                "hint": "先分清定义函数和调用函数。",
                "explanation": (
                    "先看到两行都只是在定义异步函数，再确认代码没有调用 main；"
                    "所以 await 尚未执行，屏幕不会输出内容。"
                ),
                "concept_refs": ["await"],
            }
        else:
            raise RuntimeError("scripted teaching route received an unknown prompt")
        yield json.dumps(payload, ensure_ascii=False)


def _seed_project(data_dir: Path) -> tuple[object, object, int, object, object]:
    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        lesson_detail_quality_issues,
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
        content_md="""## 0. 从这里开始
这是第一关。先从真实代码里的等待点出发，追踪结果返回后程序从哪里继续。

## 1. 你将学会
学完后，你能找到 await，说明程序正在等谁、结果交给谁，以及结果回来后从哪里继续。

## 2. 它是什么 (用类比复盘)
把它想成餐厅出单。服务员先把订单交给厨房，厨房接着做菜；等待期间，别桌的服务仍可继续。最后菜品回到服务员手里，原订单才进入上菜步骤。
- 服务员手里的订单 → 当前任务
- 厨房做菜的动作 → 异步工作在执行
- 菜品回到前台 → await 取得结果后继续
类比只帮助建立直觉，真正执行规则是：await 暂停当前任务，直到右侧工作返回结果。

## 3. 用法逐步拆
例子 1：先看 result = await load()。程序先调用 load，再等待结果，所以执行后 result 装的是返回值。你可以这样判断：先找右侧等谁，再看左侧谁接结果。

例子 2：现在下一行多了 show(result)。因为 await 没拿到结果前不会越过去，所以执行后 show 只能使用已经就绪的 result。你可以这样判断：从等待点往下一行看，那里是恢复后的第一步。

例子 3：最后连续读取项目和日志。代码先等项目，再等日志，所以执行后两个返回值分别装进各自变量。你可以这样判断：逐个圈出 await，再沿等号追踪每个结果。

这三个例子逐次增加一个变化。面对自己的项目时，也先找等待对象、接收变量和恢复位置，再用运行结果验证判断。

## 4. 你的项目里在哪用了
main.py 第 2 行等待 read_history 完成，再把返回值交给 trace。这里同时给出了等待对象、接收变量和恢复位置。

## 5. 容易踩的坑
不要把 await 理解为让整个应用冻结；暂停的是当前任务。也不要忽略等号左侧，否则会丢掉结果去向。

## 6. 关键点总结
- 右侧是等待对象
- 左侧接收返回值
- 下一行是恢复位置
- 用实际结果验证判断
""" + ("回到证据，先预测，再运行验证，最后解释原因。" * 10),
        user_code_refs=spec.user_code_refs,
        exercises=[Exercise(
            type="predict_output",
            checkpoint_role="understanding",
            concept_refs=["async", "await"],
            intro="read_history 完成后，结果交给谁？",
            code=(
                "async def replay(agent, project):\n"
                "    trace = await agent.read_history(project)\n"
                "    return trace"
            ),
            expected_output="trace",
            hint="看等号左侧",
            explanation="先等待 read_history 返回，再看等号左侧，所以返回值会赋给 trace。",
        ), Exercise(
            type="mcq",
            checkpoint_role="transfer",
            concept_refs=["async", "await"],
            intro="换到加载头像的新场景，哪一步最能说明 await 结束后从哪里继续？",
            code="avatar = await load_avatar()\nrender(avatar)",
            options=["A. 只找到 await", "B. 指出随后执行 render(avatar)", "C. 说应用永久停止", "D. 忽略 avatar"],
            expected_output="B",
            hint="回看等待点后面的第一行",
            explanation="先等 load_avatar 返回，再把结果交给 avatar，所以随后才执行 render(avatar)。",
        )],
    )
    issues = lesson_detail_quality_issues(detail, spec)
    if issues:
        raise RuntimeError("soak lesson fixture failed teaching gate: " + "; ".join(issues))
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at=datetime.now().isoformat(timespec="seconds"),
        skeleton=[spec],
        details={spec.id: detail},
    ))
    return ConfigManager(data_dir / "config.json"), db, project_id, spec, detail


def _wait_worker(app, worker, *, timeout_seconds: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    worker.start()
    while worker.isRunning() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.001)
    if worker.isRunning():
        worker.request_stop()
        worker.wait(1000)
        raise TimeoutError(f"{type(worker).__name__} did not finish in time")
    worker.wait(1000)
    app.processEvents()


def _wait_panel_task(app, panel, *, timeout_seconds: float = 8.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while panel.isRunning() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.001)
    if panel.isRunning():
        panel.request_stop()
        panel.wait(1000)
        raise TimeoutError(f"{type(panel).__name__} task did not finish in time")
    panel.wait(1000)
    app.processEvents()


def _is_outer_sandbox_safe_block(state: str, receipt: str) -> bool:
    return (
        state == "安全拦截"
        and "sandbox-exec:" in receipt
        and "Operation not permitted" in receipt
        and "exit_code=125" in receipt
    )


def _run_panel_task_roundtrip(app, window) -> dict[str, int]:
    """Exercise the production chat and sandbox panel QThread lifecycles."""

    async def build_stream(_retry_callback):
        yield "本地复盘线程"
        await asyncio.sleep(0)
        yield "已完成"

    window._chat_panel.start_stream(build_stream, model="openai/gpt-5.2")
    _wait_panel_task(app, window._chat_panel)
    chat_text = window._chat_panel._view.toPlainText()
    if "本地复盘线程已完成" not in chat_text or "AI 复盘中断" in chat_text:
        raise RuntimeError("chat panel did not complete the scripted stream")
    window._chat_panel.clear()

    window._exercise._editor.setPlainText("print(6 * 7)")
    window._exercise._on_run()
    _wait_panel_task(app, window._exercise)
    receipt_deadline = time.monotonic() + 1.0
    while (
        window._exercise._output_state_node.text() in {"等待代码", "运行中"}
        and time.monotonic() < receipt_deadline
    ):
        app.processEvents()
        time.sleep(0.001)
    receipt = window._exercise._output.toPlainText()
    state = window._exercise._output_state_node.text()
    sandbox_successes = int(state == "通过" and "42" in receipt)
    sandbox_safe_blocks = int(_is_outer_sandbox_safe_block(state, receipt))
    if not sandbox_successes and not sandbox_safe_blocks:
        detail = " ".join(receipt.split())[-240:] or "<empty>"
        raise RuntimeError(
            f"exercise panel did not return the sandbox receipt: state={state!r}, receipt={detail!r}"
        )
    return {
        "panel_tasks": 2,
        "chat_successes": 1,
        "sandbox_successes": sandbox_successes,
        "sandbox_safe_blocks": sandbox_safe_blocks,
    }


def _run_worker_roundtrip(
    app,
    *,
    router,
    project_id: int,
    project_path: str,
    concepts: list[dict],
) -> dict[str, int]:
    """Run the real skeleton, lesson, grade, and retry QThreads once."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from debrief.app.workers import (
        CurriculumSkeletonWorker,
        ExerciseRetryWorker,
        GradeWorker,
        LessonDetailWorker,
    )

    progress_events: list[dict] = []
    failures: list[str] = []
    skeleton_results: list[object] = []
    skeleton = CurriculumSkeletonWorker(
        router,
        project_id,
        project_path,
        concepts,
        user_profile=None,
    )
    skeleton.progress.connect(progress_events.append)
    skeleton.finished_ok.connect(skeleton_results.append)
    skeleton.finished_err.connect(failures.append)
    _wait_worker(app, skeleton)
    if failures or not skeleton_results:
        raise RuntimeError("skeleton worker failed: " + "; ".join(failures))
    curriculum = skeleton_results[0]

    lesson_results: list[object] = []
    lesson = LessonDetailWorker(router, curriculum, "lesson_01", None)
    lesson.progress.connect(progress_events.append)
    lesson.finished_ok.connect(lambda _lesson_id, detail: lesson_results.append(detail))
    lesson.finished_err.connect(lambda _lesson_id, error: failures.append(error))
    _wait_worker(app, lesson)
    if failures or not lesson_results:
        raise RuntimeError("lesson worker failed: " + "; ".join(failures))
    detail = lesson_results[0]
    exercise = detail.exercises[0]

    grade_results: list[tuple[str, str]] = []
    grade = GradeWorker(router, "lesson_01#0", exercise, "wrong answer")
    grade.progress.connect(progress_events.append)
    grade.finished_ok.connect(
        lambda _lesson_key, result, feedback: grade_results.append((result, feedback))
    )
    grade.finished_err.connect(lambda _lesson_key, error: failures.append(error))
    _wait_worker(app, grade)
    if failures or not grade_results or grade_results[0][0] != "wrong":
        raise RuntimeError("grade worker failed: " + "; ".join(failures))

    retry_results: list[object] = []
    retry = ExerciseRetryWorker(
        router,
        "lesson_01#0",
        curriculum,
        "lesson_01",
        exercise,
        "wrong answer",
        grade_results[0][1],
    )
    retry.progress.connect(progress_events.append)
    retry.finished_ok.connect(lambda _lesson_key, new_exercise: retry_results.append(new_exercise))
    retry.finished_err.connect(lambda _lesson_key, error: failures.append(error))
    _wait_worker(app, retry)
    if failures or not retry_results:
        raise RuntimeError("retry worker failed: " + "; ".join(failures))

    workers = (skeleton, lesson, grade, retry)
    for worker in workers:
        worker.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    return {
        "workers": len(workers),
        "progress_events": len(progress_events),
        "model_calls": 4,
    }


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
    max_widget_growth: int = 96,
    workflow_mode: str = "full",
) -> dict:
    if workflow_mode not in {
        "full", "routes", "lesson", "lesson-idle", "grade", "signal",
        "settings", "model", "workers",
    }:
        raise ValueError(f"unsupported workflow mode: {workflow_mode}")
    managed_env = (
        "QT_QPA_PLATFORM",
        "DEBRIEF_REDUCE_MOTION",
        "QT_LOGGING_RULES",
        "DEBRIEF_DATA_DIR",
        "DEBRIEF_USE_KEYCHAIN",
        "HOME",
    )
    previous_env = {key: os.environ.get(key) for key in managed_env}
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false;qt.gui.imageio=false")
    os.environ["DEBRIEF_DATA_DIR"] = str(data_dir)
    os.environ["DEBRIEF_USE_KEYCHAIN"] = "0"
    os.environ["HOME"] = str(data_dir / "home")
    Path(os.environ["HOME"]).mkdir(parents=True, exist_ok=True)

    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from PySide6.QtWidgets import QApplication, QDialog, QWidget
    from debrief.ui.main_window import MainWindow

    config, db, project_id, _spec, fixture_detail = _seed_project(data_dir)
    scripted_router = _ScriptedTeachingRouter(asdict(fixture_detail))
    app = QApplication.instance() or QApplication([])
    window = MainWindow(config, db)
    window._project_id = project_id
    window._project_root = data_dir / "soak-project"
    window.show()
    app.processEvents()

    if workflow_mode in {"full", "settings"}:
        QTimer.singleShot(0, lambda: window._settings_dialog.reject())
        window._open_settings()
        app.processEvents()

    def live_widget_count() -> int:
        return 1 + len(window.findChildren(QWidget))

    initial_live_widgets = live_widget_count()

    started = time.monotonic()
    deadline = started + duration_seconds
    minimum_worker_roundtrips = 2 if workflow_mode == "workers" else 0
    hard_deadline = deadline + max(30.0, duration_seconds)
    next_sample = started
    route_index = 0
    cycles = 0
    curriculum_cycles = 0
    samples: list[dict[str, float]] = []
    errors: list[str] = []
    uncaught: list[str] = []
    workflow_counts = {
        "lesson_load_cycles": 0,
        "lesson_feedback_cycles": 0,
        "learning_signal_cycles": 0,
        "settings_cycles": 0,
        "model_picker_cycles": 0,
        "worker_roundtrips": 0,
        "worker_threads": 0,
        "worker_progress_events": 0,
        "worker_model_calls": 0,
        "panel_task_roundtrips": 0,
        "panel_threads": 0,
        "panel_chat_successes": 0,
        "panel_sandbox_successes": 0,
        "panel_sandbox_safe_blocks": 0,
    }
    full_next_due = {
        name: started for name in FULL_WORKFLOW_INTERVALS_SECONDS
    }
    retained_dialogs = 0
    original_hook = sys.excepthook

    def capture_exception(exc_type, exc, traceback_object) -> None:
        uncaught.append("".join(traceback.format_exception(exc_type, exc, traceback_object)).strip())

    sys.excepthook = capture_exception
    try:
        while (
            (
                time.monotonic() < deadline
                or workflow_counts["worker_roundtrips"] < minimum_worker_roundtrips
            )
            and time.monotonic() < hard_deadline
            and not errors
            and not uncaught
        ):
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
            if route == "curriculum":
                curriculum_cycles += 1
                workflow_now = time.monotonic()
                if (
                    workflow_mode == "lesson-idle"
                    and window._curriculum_view._lesson_page._lesson_id != "lesson_01"
                ):
                    window._curriculum_view.show_lesson("lesson_01")
                    workflow_counts["lesson_load_cycles"] += 1
                run_workers = (
                    workflow_mode == "workers"
                    or (
                        workflow_mode == "full"
                        and workflow_counts["lesson_feedback_cycles"] >= 2
                        and workflow_counts["learning_signal_cycles"] >= 2
                        and workflow_now >= full_next_due["workers"]
                    )
                )
                if run_workers:
                    try:
                        worker_result = _run_worker_roundtrip(
                            app,
                            router=scripted_router,
                            project_id=project_id,
                            project_path=str(data_dir / "soak-project"),
                            concepts=[
                                {"name": "async", "kind": "syntax"},
                                {"name": "await", "kind": "syntax"},
                            ],
                        )
                        workflow_counts["worker_roundtrips"] += 1
                        workflow_counts["worker_threads"] += worker_result["workers"]
                        workflow_counts["worker_progress_events"] += worker_result["progress_events"]
                        workflow_counts["worker_model_calls"] += worker_result["model_calls"]
                        panel_result = _run_panel_task_roundtrip(app, window)
                        workflow_counts["panel_task_roundtrips"] += 1
                        workflow_counts["panel_threads"] += panel_result["panel_tasks"]
                        workflow_counts["panel_chat_successes"] += panel_result["chat_successes"]
                        workflow_counts["panel_sandbox_successes"] += panel_result["sandbox_successes"]
                        workflow_counts["panel_sandbox_safe_blocks"] += panel_result["sandbox_safe_blocks"]
                        if workflow_mode == "full":
                            full_next_due["workers"] = (
                                workflow_now + FULL_WORKFLOW_INTERVALS_SECONDS["workers"]
                            )
                    except Exception as exc:
                        errors.append(f"worker roundtrip failed: {type(exc).__name__}: {exc}")
                        break
                grade_due = (
                    workflow_mode in {"lesson", "grade"}
                    or (
                        workflow_mode == "full"
                        and (
                            workflow_counts["lesson_feedback_cycles"] < 2
                            or workflow_now >= full_next_due["grade"]
                        )
                    )
                )
                if grade_due:
                    if (
                        workflow_mode == "lesson"
                        or window._curriculum_view._lesson_page._lesson_id != "lesson_01"
                    ):
                        window._curriculum_view.show_lesson("lesson_01")
                        workflow_counts["lesson_load_cycles"] += 1
                    grade = "wrong" if workflow_counts["lesson_feedback_cycles"] % 2 == 0 else "correct"
                    window._curriculum_view._lesson_page.apply_grade_indexed(
                        0,
                        grade,
                        "先回到等号两边逐步核对。" if grade == "wrong" else "等待对象和结果去向都判断正确。",
                        "trace",
                        "先等待右侧返回，再把结果交给左侧 trace。",
                    )
                    workflow_counts["lesson_feedback_cycles"] += 1
                    if workflow_mode == "full":
                        full_next_due["grade"] = (
                            workflow_now + FULL_WORKFLOW_INTERVALS_SECONDS["grade"]
                        )
                signal_due = (
                    workflow_mode in {"lesson", "signal"}
                    or (
                        workflow_mode == "full"
                        and (
                            workflow_counts["learning_signal_cycles"] < 2
                            or workflow_now >= full_next_due["signal"]
                        )
                    )
                )
                if signal_due:
                    grade = "wrong" if workflow_counts["learning_signal_cycles"] % 2 == 0 else "correct"
                    window._curriculum_view.show_learning_event(
                        "answer_wrong" if grade == "wrong" else "answer_correct"
                    )
                    workflow_counts["learning_signal_cycles"] += 1
                    if workflow_mode == "full":
                        full_next_due["signal"] = (
                            workflow_now + FULL_WORKFLOW_INTERVALS_SECONDS["signal"]
                        )

                def reject_active_modal() -> None:
                    modal = QApplication.activeModalWidget()
                    if isinstance(modal, QDialog):
                        modal.reject()

                settings_due = (
                    (workflow_mode == "settings" and curriculum_cycles % 2 == 0)
                    or (
                        workflow_mode == "full"
                        and (
                            workflow_counts["settings_cycles"] == 0
                            or workflow_now >= full_next_due["settings"]
                        )
                    )
                )
                if settings_due:
                    QTimer.singleShot(0, reject_active_modal)
                    window._open_settings()
                    workflow_counts["settings_cycles"] += 1
                    if workflow_mode == "full":
                        full_next_due["settings"] = (
                            workflow_now + FULL_WORKFLOW_INTERVALS_SECONDS["settings"]
                        )
                model_due = (
                    (workflow_mode == "model" and curriculum_cycles % 2 == 0)
                    or (
                        workflow_mode == "full"
                        and (
                            workflow_counts["model_picker_cycles"] == 0
                            or workflow_now >= full_next_due["model"]
                        )
                    )
                )
                if model_due:
                    QTimer.singleShot(0, reject_active_modal)
                    window._open_model_picker()
                    workflow_counts["model_picker_cycles"] += 1
                    if workflow_mode == "full":
                        full_next_due["model"] = (
                            workflow_now + FULL_WORKFLOW_INTERVALS_SECONDS["model"]
                        )
                app.processEvents()
                QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            now = time.monotonic()
            if now >= next_sample:
                samples.append({
                    "elapsed_seconds": round(now - started, 3),
                    "current_rss_mb": round(_current_rss_mb(), 3),
                    "peak_rss_mb": round(_peak_rss_mb(), 3),
                    "live_widgets": live_widget_count(),
                    "route_transitions": cycles,
                })
                next_sample = now + sample_interval_seconds
            app.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(route_interval_ms / 1000.0)
        if workflow_counts["worker_roundtrips"] < minimum_worker_roundtrips:
            errors.append(
                "worker soak did not complete its minimum roundtrips: "
                f"{workflow_counts['worker_roundtrips']} < "
                f"{minimum_worker_roundtrips}"
            )
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        window._discard_settings_dialog()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        retained_dialogs = len(window.findChildren(QDialog))
        if retained_dialogs:
            errors.append(f"retained dialogs after workflow cycles: {retained_dialogs}")
    finally:
        sys.excepthook = original_hook
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        window = None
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
            "live_widgets": initial_live_widgets,
            "route_transitions": cycles,
        })
    warmup_index = next(
        (
            index
            for index, sample in enumerate(samples)
            if int(sample["route_transitions"]) >= len(ROUTES)
        ),
        len(samples) - 1,
    )
    baseline = samples[warmup_index]["current_rss_mb"]
    peak = max(sample["peak_rss_mb"] for sample in samples)
    final = samples[-1]["current_rss_mb"]
    growth = final - baseline
    baseline_widgets = int(samples[warmup_index]["live_widgets"])
    final_widgets = int(samples[-1]["live_widgets"])
    widget_growth = final_widgets - baseline_widgets
    if widget_growth > max_widget_growth:
        errors.append(
            f"live widget growth exceeded limit: {widget_growth} > {max_widget_growth}"
        )
    passed = not errors and not uncaught and growth <= max_growth_mb
    return {
        "passed": passed,
        "duration_seconds": round(time.monotonic() - started, 3),
        "route_interval_ms": route_interval_ms,
        "route_transitions": cycles,
        "workflow_mode": workflow_mode,
        "project_id": project_id,
        "baseline_after_warmup_mb": round(baseline, 3),
        "final_rss_mb": round(final, 3),
        "peak_rss_mb": round(peak, 3),
        "growth_after_warmup_mb": round(growth, 3),
        "max_growth_mb": max_growth_mb,
        "baseline_after_warmup_widgets": baseline_widgets,
        "final_live_widgets": final_widgets,
        "widget_growth_after_warmup": widget_growth,
        "max_widget_growth": max_widget_growth,
        "widget_scope": "soak_window",
        "workflow_counts": workflow_counts,
        "full_workflow_intervals_seconds": (
            dict(FULL_WORKFLOW_INTERVALS_SECONDS) if workflow_mode == "full" else {}
        ),
        "retained_dialogs": retained_dialogs,
        "errors": errors + uncaught,
        "samples": samples,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=4.0)
    parser.add_argument("--route-interval-ms", type=int, default=DEFAULT_ROUTE_INTERVAL_MS)
    parser.add_argument("--sample-interval-seconds", type=float, default=60.0)
    parser.add_argument("--max-growth-mb", type=float, default=96.0)
    parser.add_argument("--max-widget-growth", type=int, default=96)
    parser.add_argument(
        "--workflow",
        choices=(
            "full", "routes", "lesson", "lesson-idle", "grade", "signal",
            "settings", "model", "workers",
        ),
        default="full",
    )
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
        max_widget_growth=args.max_widget_growth,
        workflow_mode=args.workflow,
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

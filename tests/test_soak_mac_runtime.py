from __future__ import annotations

import importlib.util
import inspect
import json
import os
from pathlib import Path


def _load_soak_module():
    path = Path(__file__).resolve().parents[1] / "tools" / "soak_mac_runtime.py"
    spec = importlib.util.spec_from_file_location("soak_mac_runtime", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mac_runtime_soak_cycles_every_primary_route(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("HOME", "/tmp/original-soak-home")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    module = _load_soak_module()

    result = module.run_soak(
        duration_seconds=1.2,
        route_interval_ms=50,
        sample_interval_seconds=0.1,
        max_growth_mb=256.0,
        data_dir=tmp_path,
    )

    assert result["passed"] is True, json.dumps(result, ensure_ascii=False, indent=2)
    assert result["route_transitions"] >= 5
    assert result["errors"] == []
    assert result["peak_rss_mb"] > 0
    assert result["workflow_counts"]["lesson_feedback_cycles"] >= 2
    assert result["workflow_counts"]["learning_signal_cycles"] >= 2
    assert result["workflow_counts"]["settings_cycles"] >= 1
    assert result["workflow_counts"]["model_picker_cycles"] >= 1
    assert result["retained_dialogs"] == 0
    assert result["widget_growth_after_warmup"] <= result["max_widget_growth"]
    assert all(sample["live_widgets"] > 0 for sample in result["samples"])
    assert any(
        sample["route_transitions"] >= len(module.ROUTES)
        for sample in result["samples"]
    )
    assert result["full_workflow_intervals_seconds"] == module.FULL_WORKFLOW_INTERVALS_SECONDS
    assert os.environ["HOME"] == "/tmp/original-soak-home"
    assert "DEBRIEF_REDUCE_MOTION" not in os.environ


def test_mac_runtime_soak_cycles_real_teaching_workers(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    module = _load_soak_module()

    result = module.run_soak(
        duration_seconds=0.8,
        route_interval_ms=50,
        sample_interval_seconds=0.1,
        max_growth_mb=256.0,
        data_dir=tmp_path,
        workflow_mode="workers",
    )

    counts = result["workflow_counts"]
    assert result["passed"] is True, json.dumps(result, ensure_ascii=False, indent=2)
    assert result["errors"] == []
    assert counts["worker_roundtrips"] >= 2
    assert counts["worker_threads"] == counts["worker_roundtrips"] * 4
    assert counts["worker_model_calls"] == counts["worker_roundtrips"] * 4
    assert counts["worker_progress_events"] >= counts["worker_roundtrips"] * 8
    assert counts["panel_task_roundtrips"] == counts["worker_roundtrips"]
    assert counts["panel_threads"] == counts["worker_roundtrips"] * 2
    assert counts["panel_chat_successes"] == counts["panel_task_roundtrips"]
    assert (
        counts["panel_sandbox_successes"] + counts["panel_sandbox_safe_blocks"]
        == counts["panel_task_roundtrips"]
    )


def test_lesson_idle_soak_loads_detail_once_without_grading(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    module = _load_soak_module()

    result = module.run_soak(
        duration_seconds=0.8,
        route_interval_ms=50,
        sample_interval_seconds=0.1,
        max_growth_mb=256.0,
        data_dir=tmp_path,
        workflow_mode="lesson-idle",
    )

    counts = result["workflow_counts"]
    assert result["passed"] is True, json.dumps(result, ensure_ascii=False, indent=2)
    assert result["errors"] == []
    assert counts["lesson_load_cycles"] == 1
    assert counts["lesson_feedback_cycles"] == 0
    assert counts["learning_signal_cycles"] == 0


def test_mac_rss_sampler_reuses_one_libproc_binding() -> None:
    module = _load_soak_module()
    libproc = module._LIBPROC
    info_type = module._ProcTaskInfo

    readings = [module._current_rss_mb() for _ in range(20)]

    assert module._LIBPROC is libproc
    assert module._ProcTaskInfo is info_type
    assert all(reading > 0 for reading in readings)


def test_soak_pacing_does_not_enqueue_noop_qt_timers() -> None:
    module = _load_soak_module()

    source = inspect.getsource(module.run_soak)

    assert "QTimer.singleShot(route_interval_ms" not in source
    assert module.DEFAULT_ROUTE_INTERVAL_MS == 5000


def test_worker_soak_has_a_bounded_minimum_roundtrip_gate() -> None:
    module = _load_soak_module()
    source = inspect.getsource(module.run_soak)

    assert 'minimum_worker_roundtrips = 2 if workflow_mode == "workers" else 0' in source
    assert "hard_deadline = deadline + max(30.0, duration_seconds)" in source
    assert "worker soak did not complete its minimum roundtrips" in source


def test_soak_accepts_known_outer_macos_sandbox_blocks() -> None:
    module = _load_soak_module()

    assert module._is_outer_sandbox_safe_block(
        "安全拦截",
        "sandbox-exec: sandbox_apply: Operation not permitted exit_code=125",
    )
    assert module._is_outer_sandbox_safe_block(
        "安全拦截",
        "sandbox-exec: execvp() of '/tmp/python' failed: Operation not permitted exit_code=125",
    )
    assert not module._is_outer_sandbox_safe_block(
        "退出码 1",
        "NameError: missing_name exit_code=1",
    )

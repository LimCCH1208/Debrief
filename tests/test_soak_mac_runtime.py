from __future__ import annotations

import importlib.util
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
        duration_seconds=0.8,
        route_interval_ms=50,
        sample_interval_seconds=0.1,
        max_growth_mb=256.0,
        data_dir=tmp_path,
    )

    assert result["passed"] is True
    assert result["route_transitions"] >= 5
    assert result["errors"] == []
    assert result["peak_rss_mb"] > 0
    assert os.environ["HOME"] == "/tmp/original-soak-home"
    assert "DEBRIEF_REDUCE_MOTION" not in os.environ

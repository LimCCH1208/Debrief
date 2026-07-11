from __future__ import annotations


def test_curriculum_cache_honors_debrief_data_dir(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import cache_path

    data_dir = tmp_path / "isolated-debrief"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))

    assert cache_path(7) == data_dir / "curriculum" / "curriculum_7.json"

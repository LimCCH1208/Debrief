import os
from pathlib import Path

import pytest


def test_packaged_quest_flow_smoke_contract(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    user_data = tmp_path / "user-data"
    user_data.mkdir()
    sentinel = user_data / "onboarding_seen.json"
    sentinel.write_text('{"curriculum_v1": false}', encoding="utf-8")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(user_data))

    from debrief.ui.quest_flow_smoke import run_packaged_quest_flow_smoke

    assert run_packaged_quest_flow_smoke() == 0
    assert os.environ["DEBRIEF_DATA_DIR"] == str(user_data)
    assert sentinel.read_text(encoding="utf-8") == '{"curriculum_v1": false}'


def test_quest_flow_smoke_restores_data_dir_after_failure(
    monkeypatch,
    tmp_path: Path,
) -> None:
    user_data = tmp_path / "user-data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(user_data))

    from debrief.ui.quest_flow_smoke import _with_isolated_data_dir

    @_with_isolated_data_dir
    def failing_smoke() -> None:
        isolated = Path(os.environ["DEBRIEF_DATA_DIR"])
        assert isolated != user_data
        (isolated / "probe.txt").write_text("isolated", encoding="utf-8")
        raise RuntimeError("expected")

    with pytest.raises(RuntimeError, match="expected"):
        failing_smoke()

    assert os.environ["DEBRIEF_DATA_DIR"] == str(user_data)
    assert not user_data.exists()

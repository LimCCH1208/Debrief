def test_packaged_quest_flow_smoke_contract(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from debrief.ui.quest_flow_smoke import run_packaged_quest_flow_smoke

    assert run_packaged_quest_flow_smoke() == 0

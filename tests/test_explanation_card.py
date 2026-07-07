from __future__ import annotations


def test_explanation_card_tracks_completed_choices(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.explanation_card import ExplanationCard, _ExpansionChoiceButton

    app = QApplication.instance() or QApplication([])
    card = ExplanationCard()
    emitted: list[str] = []
    card.expansion_requested.connect(emitted.append)
    card.show()
    app.processEvents()

    try:
        card._on_clicked("principle")
        card._on_clicked("principle")

        assert emitted == ["principle"]
        assert card.completed_count() == 1
        assert card.uses_source_ports()
        assert card._rail.uses_source_ports()
        assert all(isinstance(button, _ExpansionChoiceButton) for button in card._buttons.values())
        assert all(button.uses_source_port() for button in card._buttons.values())
        assert not card._buttons["principle"].isEnabled()
        assert card._buttons["principle"].accessibleName() == "已展开原理"
        assert card._progress_label.text() == "PATH 1/3"

        card.disable_all()
        assert all(not button.isEnabled() for button in card._buttons.values())
    finally:
        card.close()


def test_explanation_card_rail_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.explanation_card import ExplanationCard

    app = QApplication.instance() or QApplication([])
    card = ExplanationCard()
    card.show()
    app.processEvents()

    try:
        assert card._progress_label.text() == "PATH 0/3"
        assert not card._rail._timer.isActive()

        card._rail.set_animation_phase(0.42)
        assert card._rail._phase == 0.42
    finally:
        card.close()

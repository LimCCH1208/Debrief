from __future__ import annotations


def test_explanation_card_tracks_completed_choices(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.explanation_card import ExplanationCard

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
        assert not card._buttons["principle"].isEnabled()
        assert card._progress_label.text() == "1/3"

        card.disable_all()
        assert all(not button.isEnabled() for button in card._buttons.values())
    finally:
        card.close()

from __future__ import annotations


class _DummyCurriculumView:
    def __init__(self) -> None:
        self.applied: list[tuple[str, str, str]] = []

    def apply_grade(self, lesson_id: str, grade: str, feedback: str) -> None:
        self.applied.append((lesson_id, grade, feedback))


class _DummyMainWindow:
    def __init__(self, home_widget) -> None:
        self._curriculum_view = _DummyCurriculumView()
        self._curriculum = None
        self._db = None
        self._project_id = None
        self._total_xp = 0
        self._home_widget = home_widget


def test_curriculum_grade_keeps_reward_visible(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import variable_reward
    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    mw = _DummyMainWindow(widget)
    monkeypatch.setattr(
        variable_reward,
        "roll",
        lambda: {"title": "Clean Solve", "xp": 20},
    )

    CurriculumController(mw).on_grade_ok("lesson-1#0", "correct", "答对了")

    assert mw._total_xp == 10
    assert widget._xp_label.text() == "10 XP"
    assert widget._detail_label.text() == "Clean +20 XP"

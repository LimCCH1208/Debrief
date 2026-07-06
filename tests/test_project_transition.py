from __future__ import annotations


def test_project_transition_exposes_learning_handoff_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.project_transition import ProjectTransitionOverlay, _HandoffStage, _TransitionStepRail

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 620)
    host.show()
    overlay = ProjectTransitionOverlay(host)
    overlay.begin("/tmp/debrief", previous_path="/tmp/old-ai-helper")
    app.processEvents()

    try:
        assert overlay.accessibleName() == "项目切换复盘转场"
        assert "old-ai-helper" in overlay.accessibleDescription()
        assert "debrief" in overlay.accessibleDescription()
        assert overlay._step.text() == "当前阶段 · 读取项目记忆"
        assert isinstance(overlay._step_rail, _TransitionStepRail)
        assert overlay._step_rail.accessibleName() == "项目转场步骤轨道"
        assert overlay._step_rail.accessibleDescription() == "1/4 · 读取项目记忆"
        assert isinstance(overlay._stage, _HandoffStage)
        assert overlay._stage.accessibleName() == "项目学习轨道投影舱"
        assert "old-ai-helper" in overlay._stage.accessibleDescription()
        assert "debrief" in overlay._stage.accessibleDescription()
        assert "学习轨道" in overlay._stage.accessibleDescription()
        assert not overlay._stage._timer.isActive()
        assert not overlay._step_timer.isActive()

        overlay._advance_step()
        assert overlay._step.text() == "当前阶段 · 定位知识负债"
        assert overlay._step_rail.accessibleDescription() == "2/4 · 定位知识负债"
    finally:
        host.close()


def test_project_transition_finish_hides_under_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.project_transition import ProjectTransitionOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 620)
    host.show()
    overlay = ProjectTransitionOverlay(host)
    overlay.begin("/tmp/debrief")
    app.processEvents()

    try:
        assert overlay.isVisible()
        assert overlay.accessibleName() == "项目复盘转场"
        assert overlay.accessibleDescription() == "正在接入项目 debrief"
        overlay.finish("课程 cockpit 准备就绪")
        app.processEvents()
        assert not overlay.isVisible()
    finally:
        host.close()

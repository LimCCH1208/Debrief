from __future__ import annotations

from pathlib import Path


def test_project_transition_exposes_learning_handoff_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.project_transition import (
        ProjectTransitionOverlay,
        _HandoffStage,
        _SourceFieldDiagram,
    )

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
        assert overlay._title.property("debriefPixelTitle") is True
        assert not overlay.uses_source_ports()
        assert overlay.uses_open_transition_canvas()
        assert overlay.uses_flat_black_field()
        assert overlay._panel.uses_open_transition_band()
        assert isinstance(overlay._stage, _HandoffStage)
        assert overlay._stage.accessibleName() == "项目源线接入舱"
        assert not overlay._stage.uses_source_ports()
        assert overlay._stage.uses_open_stage()
        assert isinstance(overlay._field, _SourceFieldDiagram)
        assert overlay._field.accessibleName() == "项目源线转场图谱"
        assert not overlay._field.uses_source_ports()
        assert overlay._field.uses_linear_signal_nodes()
        assert overlay._field._previous == "old-ai-helper"
        assert overlay._field._current == "debrief"
        assert overlay._field._stage_index == 0
        assert overlay._panel.minimumWidth() == 0
        assert overlay._panel.maximumWidth() == 1280
        assert overlay._panel.minimumHeight() == 320
        assert overlay._stage.minimumHeight() == 96
        assert "old-ai-helper" in overlay._stage.accessibleDescription()
        assert "debrief" in overlay._stage.accessibleDescription()
        assert "项目源线" in overlay._stage.accessibleDescription()
        assert not overlay._stage._timer.isActive()
        assert not overlay._step_timer.isActive()
        assert not overlay._ambient_timer.isActive()

        overlay._advance_step()
        assert overlay._step.text() == "当前阶段 · 定位知识负债"
        assert overlay._field._stage_index == 1
        overlay.set_progress("正在提取学习概念 · 25 / 100 个文件")
        assert overlay._step.text() == "正在提取学习概念 · 25 / 100 个文件"
        assert overlay._field._stage_index == 1
        assert "25 / 100" in overlay.accessibleDescription()
        host.resize(720, 520)
        app.processEvents()
        assert overlay.size() == host.size()
    finally:
        host.close()


def test_project_transition_uses_open_linear_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/project_transition.py"
    ).read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "drawRoundedRect" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "glass" not in source
    assert "slab" not in source
    assert "pill" not in source
    assert "Pill" not in source
    assert "border-radius" not in source
    assert "cubicTo" not in source
    assert "源场" not in source
    assert "uses_source_ports" in source
    assert "uses_open_transition_canvas" in source
    assert "uses_open_transition_band" in source
    assert "uses_linear_signal_nodes" in source
    assert "_paint_source_scan_spine" not in source
    assert "_paint_source_port" not in source
    assert "_paint_corner_brackets" not in source
    assert "_TransitionStepRail" not in source
    assert "def _apply_ready" in source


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
        overlay.finish("复盘路线准备就绪")
        app.processEvents()
        assert not overlay.isVisible()
        assert overlay._field._stage_index == 3
        assert "项目证据、知识负债和复盘节点已经接入" in overlay._subtitle.text()
        assert "复盘路线准备就绪" in overlay.accessibleDescription()
    finally:
        host.close()


def test_project_transition_runs_selective_motion_only_while_active(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.project_transition import ProjectTransitionOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1200, 760)
    host.show()
    overlay = ProjectTransitionOverlay(host)
    overlay.begin("/tmp/debrief", previous_path="/tmp/async-lab")
    app.processEvents()

    try:
        assert overlay._step_timer.isActive()
        assert overlay._ambient_timer.isActive()
        assert not overlay._finish_timer.isActive()
        assert overlay.graphicsEffect() is None
        overlay._advance_ambient()
        assert overlay._stage._phase == 0.0
        assert overlay._field._phase == overlay._ambient_phase
        overlay.abort()
        assert not overlay._step_timer.isActive()
        assert not overlay._ambient_timer.isActive()
        assert not overlay._finish_timer.isActive()
    finally:
        host.close()


def test_project_transition_completion_uses_one_shot_hide_without_offscreen_effect(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.project_transition import ProjectTransitionOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 620)
    host.show()
    overlay = ProjectTransitionOverlay(host)
    overlay._finish_timer.setInterval(20)
    overlay.begin("/tmp/debrief")
    overlay.finish()

    try:
        assert overlay.isVisible()
        assert overlay._finish_timer.isActive()
        assert overlay.graphicsEffect() is None
        QTest.qWait(40)
        assert not overlay.isVisible()
        assert not overlay._finish_timer.isActive()
    finally:
        host.close()


def test_project_transition_uses_replay_route_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/project_transition.py"
    ).read_text(encoding="utf-8")

    assert "编排复盘路线" in source
    assert "打开复盘路线" in source
    assert "复盘路线准备就绪" in source
    assert "修复路径" not in source
    assert "课程 cockpit" not in source

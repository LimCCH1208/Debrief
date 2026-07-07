from __future__ import annotations


def test_app_navigation_rail_switches_active_view(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import AppNavigationRail

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    seen: list[str] = []
    rail.view_selected.connect(seen.append)
    rail.show()
    app.processEvents()

    try:
        assert rail.accessibleName() == "debrief 主导航"
        assert rail._buttons["agent"].isChecked()
        assert rail._buttons["agent"].uses_source_aperture()
        assert "Agent source-port" in rail._buttons["agent"].accessibleDescription()

        rail.set_current("knowledge")
        assert rail._buttons["knowledge"].isChecked()
        assert not rail._buttons["agent"].isChecked()
        assert rail._strip.accessibleName() == "应用视图路线信号"
        assert "概念地图" in rail._strip.accessibleDescription()
        assert "当前视图: 概念地图" in rail._buttons["knowledge"].accessibleDescription()
        assert "可切换: 项目记忆" in rail._buttons["agent"].accessibleDescription()

        rail._buttons["curriculum"].click()
        assert seen == ["curriculum"]
        rail._buttons["calendar"].click()
        assert seen == ["curriculum", "calendar"]

        rail.set_project_context("demo-app")
        assert rail._context_label.text() == "demo-app"
    finally:
        rail.close()


def test_app_navigation_rail_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import AppNavigationRail

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    rail.show()
    app.processEvents()

    try:
        assert not rail._timer.isActive()
        rail.set_current("calendar")
        assert "当前视图: 复盘历史" in rail._buttons["calendar"].accessibleDescription()
    finally:
        rail.close()

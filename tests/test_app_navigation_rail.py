from __future__ import annotations

from pathlib import Path


def test_app_navigation_rail_switches_active_view(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import (
        AppNavigationRail,
        _DISABLED_GLYPH_OPACITY,
        _DISABLED_LABEL_ALPHA,
    )

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    seen: list[str] = []
    rail.view_selected.connect(seen.append)
    rail.show()
    app.processEvents()

    try:
        assert rail.accessibleName() == "debrief 主导航"
        assert not rail.uses_source_ports()
        assert not rail.uses_route_coordinate_cells()
        assert rail.uses_transparent_icon_dock()
        assert rail.uses_reference_site_black_field()
        assert not rail.uses_twinkling_star_specks()
        assert not rail.uses_rotating_wire_geometry()
        assert rail.uses_active_cold_light_point()
        assert rail.uses_breathable_route_dock()
        assert not rail.uses_system_dock_light_path()
        assert not rail.uses_current_route_light_bridge()
        assert not rail.uses_active_route_aperture()
        assert not rail.uses_black_field_lumen()
        assert rail.uses_quiet_system_dock()
        assert rail.uses_spacious_system_dock()
        assert rail.uses_balanced_system_dock()
        assert rail.uses_cursor_scale_micro_symbols()
        assert not rail._mark.uses_source_ports()
        assert rail._mark.uses_unframed_pixel_mark()
        assert not rail._mark.uses_black_field_lumen()
        assert not rail._mark.uses_twinkling_star_specks()
        assert not rail._mark.uses_rotating_wire_geometry()
        assert not rail._mark.uses_dynamic_brand_mark()
        assert rail._mark.uses_quiet_system_dock()
        assert rail._mark.uses_cursor_scale_micro_symbols()
        assert rail._strip.uses_source_ports()
        assert not rail._strip.uses_black_field_lumen()
        assert rail._strip.uses_command_vector_specks()
        assert rail._strip.uses_progress_aperture_signal()
        assert not rail._strip.uses_twinkling_star_specks()
        assert not rail._strip.uses_rotating_wire_geometry()
        assert rail._strip.uses_quiet_system_dock()
        assert rail._strip.uses_spacious_system_dock()
        assert rail._strip.uses_balanced_system_dock()
        assert rail._strip.uses_cursor_scale_micro_symbols()
        assert rail._buttons["agent"].isChecked()
        assert all(not button.uses_source_port() for button in rail._buttons.values())
        assert all(button.uses_source_glyph() for button in rail._buttons.values())
        assert all(not button.uses_route_coordinate_cell() for button in rail._buttons.values())
        assert all(button.uses_transparent_icon_navigation() for button in rail._buttons.values())
        assert all(button.uses_weightless_command_node() for button in rail._buttons.values())
        assert all(button.uses_lit_status_point() for button in rail._buttons.values())
        assert all(not button.uses_twinkling_star_specks() for button in rail._buttons.values())
        assert all(not button.uses_rotating_micro_geometry() for button in rail._buttons.values())
        assert all(not button.uses_system_dock_lift() for button in rail._buttons.values())
        assert all(not button.uses_black_field_lumen() for button in rail._buttons.values())
        assert all(button.uses_quiet_system_dock() for button in rail._buttons.values())
        assert all(button.uses_spacious_system_dock() for button in rail._buttons.values())
        assert all(button.uses_balanced_system_dock() for button in rail._buttons.values())
        assert all(button.uses_cursor_scale_micro_symbols() for button in rail._buttons.values())
        assert all(button.uses_always_visible_route_label() for button in rail._buttons.values())
        assert all(button.uses_lucide_glyph() for button in rail._buttons.values())
        assert rail._buttons["curriculum"].icon().isNull()
        assert 112 <= rail.minimumHeight() <= 136
        assert 50 <= rail._strip.height() <= 58
        assert rail._strip.isHidden()
        assert not rail._timer.isActive()
        rail.resize(1200, 152)
        app.processEvents()
        button_widths = [button.width() for button in rail._buttons.values()]
        assert min(button_widths) >= 176
        assert max(button_widths) - min(button_widths) <= 1
        assert rail._buttons["calendar"].geometry().right() >= rail.width() - 32
        assert 88 <= rail._buttons["agent"].height() <= 96
        assert rail._buttons["agent"].text() == "项目记忆"
        assert rail._buttons["split"].text() == "代码证据"
        assert rail._buttons["curriculum"].text() == "课程闯关"
        assert rail._buttons["knowledge"].text() == "概念账本"
        assert rail._buttons["calendar"].text() == "复盘轨迹"
        assert not rail._buttons["split"].isEnabled()
        assert not rail._buttons["curriculum"].isEnabled()
        assert _DISABLED_GLYPH_OPACITY >= 0.28
        assert _DISABLED_LABEL_ALPHA >= 88
        assert "先在项目记忆中选择 Agent 项目" in rail._buttons["split"].accessibleDescription()
        assert "source-port" not in rail._buttons["agent"].accessibleDescription()
        assert "坐标" not in rail._buttons["agent"].accessibleDescription()

        rail._buttons["curriculum"].click()
        rail._buttons["calendar"].click()
        assert seen == []

        rail.set_project_context("demo-app")
        assert all(button.isEnabled() for button in rail._buttons.values())
        assert "透明图标导航" in rail._buttons["split"].accessibleDescription()
        rail.set_current("knowledge")
        assert rail._buttons["knowledge"].isChecked()
        assert not rail._buttons["agent"].isChecked()
        assert rail._strip.accessibleName() == "应用视图路线信号"
        assert "概念账本" in rail._strip.accessibleDescription()
        assert "当前视图: 概念账本" in rail._buttons["knowledge"].accessibleDescription()
        assert "坐标" not in rail._buttons["knowledge"].accessibleDescription()
        assert "可切换: 项目记忆" in rail._buttons["agent"].accessibleDescription()

        rail._buttons["curriculum"].click()
        assert seen == ["curriculum"]
        rail._buttons["calendar"].click()
        assert seen == ["curriculum", "calendar"]

        rail.set_current("agent")
        assert seen == ["curriculum", "calendar"]
        rail._buttons["agent"].click()
        assert seen == ["curriculum", "calendar", "agent"]
        rail._buttons["knowledge"].setChecked(True)
        assert seen == ["curriculum", "calendar", "agent", "knowledge"]

        assert rail._context_label.text() == "demo-app"
    finally:
        rail.close()


def test_app_navigation_rail_supports_arrow_key_navigation(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import AppNavigationRail

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    rail.set_project_context("demo-app")
    seen: list[str] = []
    rail.view_selected.connect(seen.append)
    rail.show()
    rail._buttons["agent"].setFocus()
    app.processEvents()

    try:
        QTest.keyClick(rail._buttons["agent"], Qt.Key.Key_Right)
        app.processEvents()
        assert app.focusWidget() is rail._buttons["curriculum"]
        assert seen == ["curriculum"]

        QTest.keyClick(rail._buttons["curriculum"], Qt.Key.Key_Right)
        app.processEvents()
        assert app.focusWidget() is rail._buttons["split"]
        assert seen == ["curriculum", "split"]
    finally:
        rail.close()


def test_app_navigation_rail_does_not_repeat_the_product_name_as_project_context(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import AppNavigationRail

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    rail.set_project_context(" debrief ")
    app.processEvents()

    try:
        assert rail._context_label.text() == "当前项目"
        assert rail._context_label.toolTip() == "debrief"
        assert "当前项目: debrief" in rail.accessibleDescription()
        assert all(button.isEnabled() for button in rail._buttons.values())
    finally:
        rail.close()


def test_app_navigation_rail_exposes_visible_ax_items_in_route_order(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication

    from debrief.ui.app_navigation_rail import AppNavigationRail

    app = QApplication.instance() or QApplication([])
    rail = AppNavigationRail()
    rail.show()
    app.processEvents()

    try:
        interface = QAccessible.queryAccessibleInterface(rail)
        visible_navigation_names = []
        for index in range(interface.childCount()):
            child = interface.child(index)
            name = child.text(QAccessible.Text.Name)
            if not child.state().invisible and name.startswith("导航:"):
                visible_navigation_names.append(name)
        assert visible_navigation_names == [
            "导航: 项目记忆",
            "导航: 课程闯关",
            "导航: 代码证据",
            "导航: 概念账本",
            "导航: 复盘轨迹",
        ]
    finally:
        rail.close()


def test_app_navigation_rail_never_loads_icon_files_while_painting(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import app_navigation_rail

    app = QApplication.instance() or QApplication([])
    rail = app_navigation_rail.AppNavigationRail()
    late_loads: list[tuple] = []
    monkeypatch.setattr(
        app_navigation_rail,
        "load_pixmap",
        lambda *args, **kwargs: late_loads.append((args, kwargs)),
    )
    rail.show()
    app.processEvents()

    try:
        rail.set_project_context("demo-app")
        rail.set_current("curriculum")
        rail.repaint()
        app.processEvents()
        assert late_loads == []
    finally:
        rail.close()


def test_app_navigation_rail_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/app_navigation_rail.py").read_text(encoding="utf-8")

    assert "_paint_signal_pixel" in source
    assert "_paint_route_port" in source
    assert "_paint_view_glyph" not in source
    assert "_paint_twinkling_star_specks" in source
    assert "_paint_rotating_wire_geometry" in source
    assert "_paint_black_field_lumen" in source
    assert "_paint_ambient_specks" not in source
    assert "_paint_wire_prism" not in source
    assert "_paint_progress_aperture" in source
    assert "_VIEW_COORDS" in source
    assert "COMMAND VECTOR" in source
    assert "uses_weightless_command_node" in source
    assert "uses_reference_site_black_field" in source
    assert "uses_lit_status_point" in source
    assert "uses_progress_aperture_signal" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_micro_geometry" in source
    assert "uses_active_cold_light_point" in source
    assert "uses_breathable_route_dock" in source
    assert "uses_system_dock_light_path" in source
    assert "uses_system_dock_lift" in source
    assert "uses_current_route_light_bridge" in source
    assert "_paint_current_route_light_bridge" in source
    assert "uses_active_route_aperture" in source
    assert "_paint_active_route_aperture" in source
    assert "uses_black_field_lumen" in source
    assert "uses_quiet_system_dock" in source
    assert "uses_spacious_system_dock" in source
    assert "uses_balanced_system_dock" in source
    assert "uses_cursor_scale_micro_symbols" in source
    assert "uses_always_visible_route_label" in source
    assert "uses_lucide_glyph" in source
    assert "load_pixmap" in source
    assert "_paint_system_dock_light_path" in source
    assert "uses_dynamic_brand_mark" in source
    assert "uses_source_ports" in source
    assert "uses_route_coordinate_cells" in source
    assert "代码问答" not in source
    assert "修复路径" not in source
    assert "概念地图" not in source
    assert "知识树" not in source
    assert "课程闯关" in source
    assert "概念账本" in source
    assert "复盘轨迹" in source
    assert "load_icon" not in source
    assert "setIcon" not in source
    assert "drawRoundedRect" not in source
    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "radius" not in source
    assert "border-radius" not in source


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
        rail.set_animation_phase(0.67)
        assert round(rail._mark._phase, 2) == 0.67
        assert round(rail._strip._phase, 2) == 0.67
        assert round(rail._buttons["agent"]._phase, 2) == 0.67
        rail.set_project_context("demo-app")
        rail.set_current("calendar")
        assert "当前视图: 复盘轨迹" in rail._buttons["calendar"].accessibleDescription()
    finally:
        rail.close()

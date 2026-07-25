from __future__ import annotations

import colorsys
import os
from pathlib import Path

from debrief.ui import theme


def _hex_to_rgb(value: str) -> tuple[float, float, float]:
    value = value.strip().lstrip("#")
    assert len(value) == 6
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _linear(channel: float) -> float:
    if channel <= 0.03928:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    r, g, b = (_linear(channel) for channel in _hex_to_rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    l1, l2 = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def _saturation(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    _h, _l, s = colorsys.rgb_to_hls(r, g, b)
    return s


def test_core_dark_theme_contrast() -> None:
    assert _contrast(theme.FG, theme.BG) >= 12
    assert _contrast(theme.FG_DIM, theme.BG_SURFACE) >= 4.5
    assert _contrast("#FFFFFF", theme.ACCENT_ACTION) >= 4.5
    assert _contrast(theme.ACCENT, theme.BG) >= 4.5


def test_secondary_text_remains_readable_on_learning_workspaces() -> None:
    for background in (
        theme.WORKSPACE_BG,
        theme.WORKSPACE_PANEL,
        theme.WORKSPACE_SURFACE,
        theme.WORKSPACE_ELEVATED,
    ):
        assert _contrast(theme.FG_DIM, background) >= 4.5


def test_support_palette_stays_muted_for_dark_ui() -> None:
    support_colors = [
        theme.ACCENT_MINT,
        theme.ACCENT_AMBER,
        theme.ACCENT_LILAC,
        theme.ACCENT_CYAN,
        theme.ACCENT_CORAL,
        theme.ACCENT_PLUM,
        theme.DEBT_PRIMARY,
        theme.DEBT_SECONDARY,
        theme.DEBT_MUTED,
        theme.DEBT_RISK,
    ]
    assert all(_saturation(color) <= 0.32 for color in support_colors)


def test_global_focus_color_stays_neutral() -> None:
    assert _saturation(theme.ACCENT) <= 0.08
    assert theme.ACCENT == "#A6AAA3"
    assert "126,174,211" not in theme.GLOBAL_QSS
    assert "126,174,211" not in theme.PRIMARY_BTN_QSS
    assert "126,174,211" not in theme.SECONDARY_BTN_QSS


def test_global_controls_default_to_black_field_surfaces() -> None:
    assert theme.BG == "#030403"
    assert theme.BG_EDITOR == "#171B1D"
    assert theme.BG_EDITOR != theme.BG
    assert theme.EDITOR_BG_QSS == "rgba(23,27,29,246)"
    assert theme.WORKSPACE_BG != theme.BG
    assert theme.WORKSPACE_SURFACE != theme.WORKSPACE_BG
    assert _contrast(theme.FG_DIM, theme.BG_PANEL) >= 4.5
    assert _contrast(theme.FG, theme.BG_EDITOR) >= 10
    assert _contrast(theme.FG_DIM, theme.BG_EDITOR) >= 4.5

    assert "QTreeView, QListView, QListWidget {\n    background: transparent;" in theme.GLOBAL_QSS
    assert "background: #181A1D" not in theme.GLOBAL_QSS
    assert "background: #202328" not in theme.GLOBAL_QSS
    assert "rgba(1,2,4" not in theme.GLOBAL_QSS
    assert f"background: {theme.ACCENT_ACTION};" not in theme.PRIMARY_BTN_QSS
    assert "color: white;" not in theme.PRIMARY_BTN_QSS
    assert "border-radius" not in theme.GLOBAL_QSS
    assert "border-radius" not in theme.PRIMARY_BTN_QSS
    assert "border-radius" not in theme.SECONDARY_BTN_QSS
    assert "QMenuBar" not in theme.GLOBAL_QSS
    assert "QMenu {" not in theme.GLOBAL_QSS


def test_section_title_helper_uses_source_lines_not_left_bars() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/visual_helpers.py").read_text(encoding="utf-8")
    from debrief.ui.visual_helpers import section_title_qss

    qss = section_title_qss()

    assert "source-line section title" in source
    assert "border-left" not in source
    assert "border-left" not in qss
    assert "border-top" in qss
    assert "border-bottom" in qss


def test_visual_helpers_use_shared_starfield_and_wire_geometry() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/visual_helpers.py").read_text(encoding="utf-8")

    assert "def paint_twinkling_star_specks" in source
    assert "def paint_rotating_wire_geometry" in source
    assert "def paint_black_field_lumen" in source
    assert "def paint_source_caret_emitter" in source
    assert "def paint_cursor_codex_reading_surface" in source
    assert "def paint_code_depth_field" in source
    assert "def paint_focus_coordinate_slice" in source
    assert "paint_micro_scene_accents" in source
    assert "def paint_ambient_specks" not in source
    assert "def paint_wire_prism" not in source
    assert "prism" not in source.lower()
    assert "paint_twinkling_star_specks(" in source[source.index("def paint_micro_scene_accents"):]
    assert "paint_rotating_wire_geometry(" in source[source.index("def paint_micro_scene_accents"):]


def test_reduce_motion_env(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    assert not theme.reduce_motion_enabled()

    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    assert theme.reduce_motion_enabled()

    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "false")
    monkeypatch.setenv("QT_ACCESSIBILITY_REDUCE_MOTION", "yes")
    assert theme.reduce_motion_enabled()


def test_project_handoff_rail_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _ProjectHandoffRail

    app = QApplication.instance() or QApplication([])
    rail = _ProjectHandoffRail()
    rail.set_paths("/tmp/debrief", "/tmp/previous")
    rail.show()
    app.processEvents()

    try:
        assert not rail._timer.isActive()
    finally:
        rail.hide()


def test_repair_context_ribbon_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.repair_context_ribbon import RepairContextRibbon

    app = QApplication.instance() or QApplication([])
    ribbon = RepairContextRibbon()
    ribbon.set_project("/tmp/debrief", 8)
    ribbon.set_code_context("src/app.py", 12, "def run():")
    ribbon.show()
    app.processEvents()

    try:
        assert not ribbon.uses_source_ports()
        assert not ribbon.uses_twinkling_star_specks()
        assert not ribbon.uses_rotating_wire_geometry()
        assert not ribbon.uses_replay_cue_route_copy()
        assert ribbon.height() == 46
        assert not hasattr(ribbon, "_timer")
        assert "复盘线索" in ribbon.toolTip()
        assert "复盘提问" not in ribbon.toolTip()
        assert "证据追问" not in ribbon.toolTip()
    finally:
        ribbon.hide()


def test_repair_context_ribbon_does_not_request_native_standard_icon(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QStyle

    from debrief.ui.repair_context_ribbon import RepairContextRibbon

    app = QApplication.instance() or QApplication([])

    def fail_standard_icon(*_args, **_kwargs):
        raise AssertionError("startup UI must not request a native standard icon")

    monkeypatch.setattr(QStyle, "standardIcon", fail_standard_icon)
    ribbon = RepairContextRibbon()
    try:
        assert not ribbon._return_button.icon().isNull()
    finally:
        ribbon.close()
        app.processEvents()


def test_repair_context_ribbon_stays_static(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.repair_context_ribbon import RepairContextRibbon

    app = QApplication.instance() or QApplication([])
    ribbon = RepairContextRibbon()
    ribbon.set_project("/tmp/debrief", 8)
    ribbon.show()
    app.processEvents()

    try:
        assert not ribbon.uses_source_ports()
        assert ribbon._code_label() == "代码证据待绑定"
        assert "代码证据待绑定" in ribbon.accessibleDescription()
        assert not hasattr(ribbon, "_timer")

        returned = []
        ribbon.return_requested.connect(lambda: returned.append(True))
        ribbon.set_course_return(
            "理解异步等待",
            button_text="返回课程闯关",
        )
        app.processEvents()
        assert ribbon.has_course_return()
        assert ribbon._return_button.text() == "返回课程闯关"
        assert ribbon._return_button.accessibleName() == "返回课程闯关"
        assert "理解异步等待" in ribbon._return_button.toolTip()
        ribbon._return_button.click()
        assert returned == [True]

        ribbon.clear_course_return()
        assert not ribbon.has_course_return()

        ribbon.set_debt_status("AI 复盘正在生成知识负债摘要")
        app.processEvents()
        assert not hasattr(ribbon, "_timer")

        ribbon.set_debt_status("8 个概念已接入复盘路线")
        app.processEvents()
        assert not hasattr(ribbon, "_timer")
    finally:
        ribbon.hide()


def test_repair_context_ribbon_keeps_static_linear_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/repair_context_ribbon.py"
    ).read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "QRadialGradient" not in source
    assert "drawRoundedRect" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "border-radius" not in source
    assert "_paint_source_scan_spine" not in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "QTimer" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_replay_cue_route_copy" in source
    assert "复盘线索" in source
    assert "复盘提问" not in source
    assert "证据追问" not in source


def test_chat_repair_lens_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import _ChatRepairLens

    app = QApplication.instance() or QApplication([])
    lens = _ChatRepairLens()
    lens.set_context("src/app.py", 12, "def run():")
    lens.show()
    app.processEvents()

    try:
        assert not lens._timer.isActive()
    finally:
        lens.hide()


def test_action_dock_rails_respect_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.concept_panel import _ConceptMasteryRail, _ConceptSeedTrace
    from debrief.ui.exercise_panel import _PracticeOutputSignal

    app = QApplication.instance() or QApplication([])
    strip = _PracticeOutputSignal()
    rail = _ConceptMasteryRail()
    trace = _ConceptSeedTrace()
    strip.set_mode("running", "运行中")
    rail.set_counts(2, 1, 1)
    strip.show()
    rail.show()
    trace.show()
    app.processEvents()

    try:
        assert not strip._timer.isActive()
        assert not rail._timer.isActive()
        assert not trace.uses_twinkling_star_specks()
        assert not trace.uses_rotating_wire_geometry()
    finally:
        strip.hide()
        rail.hide()
        trace.hide()


def test_shell_status_rail_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.shell_status_rail import ShellStatusRail

    app = QApplication.instance() or QApplication([])
    rail = ShellStatusRail()
    rail.set_status("AI 复盘正在把代码证据固化成练习")
    rail.set_debt("3 个知识负债等待修复")
    rail.show()
    app.processEvents()

    try:
        assert not rail._timer.isActive()
    finally:
        rail.hide()


def test_shell_status_rail_uses_selective_motion(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.shell_status_rail import ShellStatusRail

    app = QApplication.instance() or QApplication([])
    rail = ShellStatusRail()
    rail.show()
    app.processEvents()

    try:
        assert rail.accessibleName() == "debrief 命令状态坞"
        assert rail.uses_micro_scene_accents()
        assert not rail._timer.isActive()
        assert "静态命令状态" in rail.accessibleDescription()

        rail.set_status("AI 复盘正在把代码证据固化成练习")
        app.processEvents()
        assert rail._timer.isActive()
        assert "动态命令状态" in rail.accessibleDescription()
        assert "证据阶段 固化" in rail.accessibleDescription()

        rail.set_status("复盘轨迹页面已打开")
        app.processEvents()
        assert not rail._timer.isActive()

        rail.set_status("练习完成：概念已经固化")
        app.processEvents()
        assert not rail._timer.isActive()
    finally:
        rail.hide()


def test_shell_status_rail_uses_source_floor_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/shell_status_rail.py"
    ).read_text(encoding="utf-8")

    assert "_paint_source_floor" in source
    assert "_paint_source_scan_spine" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_ambient_specks" not in source
    assert "paint_wire_prism" not in source
    assert "uses_micro_scene_accents" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "聊天" not in source
    for term in (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QRadialGradient",
        "glow",
        "orbit",
        "material",
        "Material",
        "radius",
        "border-radius",
    ):
        assert term not in source


def test_font_stacks_do_not_include_missing_sf_mono_alias() -> None:
    assert "SF Mono" not in theme.FONT_MONO
    assert "SFMono" not in theme.FONT_MONO

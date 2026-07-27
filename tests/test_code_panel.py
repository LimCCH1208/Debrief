from __future__ import annotations

from pathlib import Path

from pygments.token import Token

from debrief.ui.code_panel import _code_metrics, _resolve_color


def test_python_highlighter_uses_restrained_semantic_palette() -> None:
    assert _resolve_color(Token.Keyword) == "#8FAFC0"
    assert _resolve_color(Token.String) == "#89B4A5"
    assert _resolve_color(Token.Number) == "#AAA4BC"
    assert _resolve_color(Token.Comment) == "#68717B"


def test_code_metrics_count_python_symbols() -> None:
    text = """
class Runner:
    def start(self):
        return 1

async def main():
    return Runner().start()
""".strip()

    assert _code_metrics(text) == {
        "lines": 6,
        "non_empty": 5,
        "symbols": 3,
        "classes": 1,
    }


def test_code_metrics_tolerate_syntax_error() -> None:
    assert _code_metrics("def broken(:\n") == {
        "lines": 1,
        "non_empty": 1,
        "symbols": 0,
        "classes": 0,
    }


def test_code_header_elides_long_paths_without_losing_full_identity(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import _MiddleElideLabel

    app = QApplication.instance() or QApplication([])
    path = "src/features/learning/routes/very_long_module_name/replay_session.py"
    label = _MiddleElideLabel(path)
    label.resize(190, 28)
    label.show()
    app.processEvents()

    try:
        assert label.full_text() == path
        assert label.accessibleName() == path
        assert label.toolTip() == path
        assert label.text() != path
        assert "…" in label.text()
        assert label.text().startswith("src/")
        assert label.text().endswith("session.py")
    finally:
        label.close()


def test_code_panel_initial_state_uses_evidence_intake_field(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.resize(760, 520)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_field.isVisible()
        assert not panel._header_evidence.isVisible()
        assert not panel._splitter.isVisible()
        assert panel._empty_field.accessibleName() == "代码证据接入空状态"
        assert panel._empty_field._status_node.text() == "证据待接入"
        assert panel._empty_field._status_node.accessibleName() == "代码证据接入状态源节点"
        assert panel._empty_field._signal.accessibleName() == "代码证据接入信号"
        assert panel._empty_field._signal.uses_source_ports()
        assert not panel._empty_field._signal.uses_black_field_lumen()
        assert not panel._empty_field._signal.uses_twinkling_star_specks()
        assert not panel._empty_field._signal.uses_rotating_wire_geometry()
        assert panel._empty_field._signal.uses_cursor_scale_micro_symbols()
        assert not panel.uses_code_evidence_plane()
        assert not panel.uses_black_field_lumen()
        assert panel.uses_segment_endpoint_language()
        assert panel.uses_cursor_scale_micro_symbols()
        assert panel._file_label.text() == "等待代码证据接入"
        assert "项目 -> 代码证据 -> 复盘路线" in panel._empty_field._detail.text()
        assert "复盘路线" in panel._empty_field._body.text()
        assert "理解线索" in panel._empty_field._body.text()
        assert "练习固化" in panel._empty_field._body.text()
        assert not panel._empty_field.uses_black_field_lumen()
        assert not panel._empty_field.uses_twinkling_star_specks()
        assert not panel._empty_field.uses_rotating_wire_geometry()
        assert panel._empty_field._title.property("debriefPixelTitle") is not True
        assert panel._empty_field.uses_cursor_scale_micro_symbols()
        assert panel._empty_field.uses_evidence_to_replay_route_copy()
        assert panel._route_strip.accessibleName() == "代码证据路径"
        assert "等待代码证据" in panel._route_strip.accessibleDescription()
        assert panel._route_strip.uses_source_ports()
        assert panel._route_strip.uses_black_field_lumen()
        assert panel._route_strip.uses_cursor_scale_micro_symbols()
    finally:
        panel.close()


def test_code_panel_no_source_project_uses_text_backed_intake(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel

    project = tmp_path / "notes-only"
    project.mkdir()
    (project / "README.md").write_text("not python", encoding="utf-8")

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.resize(760, 520)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_field.isVisible()
        assert not panel._splitter.isVisible()
        assert panel.current_file_rel() is None
        assert panel._empty_field._title.text() == "这个项目暂未找到代码证据"
        assert panel._empty_field._row_values["证据"].text() == "未发现源代码文件"
        assert "notes-only" in panel._empty_field.accessibleDescription()
        assert "复盘路线" in panel._empty_field._body.text()
        assert "理解线索" in panel._empty_field._body.text()
        assert "练习固化" in panel._empty_field._body.text()
    finally:
        panel.close()


def test_code_panel_project_opens_first_python_file(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.code_panel import (
        CodePanel,
        _CodeEvidenceRouteStrip,
        _CodeViewportShell,
        _FileEvidenceIndexShell,
        _FileEvidenceTreeDelegate,
    )

    project = tmp_path / "py-project"
    project.mkdir()
    (project / "app.py").write_text("class App:\n    pass\n", encoding="utf-8")

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.resize(760, 520)
    panel.show()
    app.processEvents()

    try:
        assert not panel._empty_field.isVisible()
        assert panel._header_evidence.isVisible()
        assert panel._splitter.isVisible()
        assert not panel.index_is_visible()
        assert panel._index_toggle.toolTip() == "展开代码文件索引"
        assert panel.current_file_rel() == "app.py"
        assert panel._file_label.text() == "app.py"
        assert panel._line_metric.text() == "2 行"
        assert panel._symbol_metric.text() == "1 个定义 · 1 类"
        assert "1 个代码定义" in panel._route_strip.accessibleDescription()
        assert isinstance(panel._route_strip, _CodeEvidenceRouteStrip)
        assert "app.py" in panel._route_strip.accessibleDescription()
        assert "第 1 行" in panel._route_strip.accessibleDescription()
        assert panel._route_strip.uses_source_ports()
        assert panel._route_strip.uses_segment_endpoint_language()
        assert not panel._route_strip.uses_motion_source_route()
        assert panel._route_strip.uses_black_field_lumen()
        assert not panel._route_strip.uses_twinkling_star_specks()
        assert panel._route_strip.uses_cursor_scale_micro_symbols()
        assert panel._route_strip.uses_minimal_route_symbols()
        panel._route_strip.set_visual_phase(0.42)
        assert round(panel._route_strip._phase, 2) == 0.42
        assert isinstance(panel._tree_shell, _FileEvidenceIndexShell)
        assert panel._tree_shell.accessibleName() == "代码文件证据索引"
        assert panel._tree_shell.uses_source_ports()
        assert panel._tree_shell.uses_black_field_lumen()
        assert panel._tree_shell.uses_twinkling_star_specks()
        assert panel._tree_shell.uses_rotating_wire_geometry()
        assert panel._tree_shell.uses_cursor_scale_micro_symbols()
        assert panel._tree_shell.uses_minimal_index_symbols()
        panel._index_toggle.click()
        app.processEvents()
        assert panel.index_is_visible()
        assert panel._index_toggle.toolTip() == "收起代码文件索引"
        panel._index_toggle.click()
        app.processEvents()
        assert not panel.index_is_visible()
        assert isinstance(panel._code_shell, _CodeViewportShell)
        assert panel._code_shell.accessibleName() == "代码证据视口"
        assert "app.py" in panel._code_shell.accessibleDescription()
        assert "第 1 行" in panel._code_shell.accessibleDescription()
        assert panel._code_shell.uses_source_ports()
        assert panel._code_shell.uses_code_reading_field()
        assert not panel._code_shell.uses_calibrated_code_depth()
        assert not panel._code_shell.uses_focus_coordinate_slice()
        assert panel._code_shell.uses_black_field_lumen()
        assert panel._code_shell.uses_line_progress_readout()
        assert not panel._code_shell.uses_learning_focus_aperture()
        assert panel._code_shell.uses_quiet_code_reading_viewport()
        assert panel._code_shell.uses_quiet_learning_editor_surface()
        assert panel._code_shell.uses_cursor_scale_micro_symbols()
        assert panel._code_shell.uses_minimal_viewport_symbols()
        assert not panel.uses_code_evidence_plane()
        assert not panel.uses_black_field_lumen()
        assert panel.uses_segment_endpoint_language()
        assert panel.uses_quiet_learning_editor_surface()
        assert not panel._route_strip.isVisible()
        assert not panel._symbol_metric.isVisible()
        assert panel._line_metric.isVisible()
        panel.resize(900, 520)
        app.processEvents()
        assert panel._route_strip.isVisible()
        assert panel._symbol_metric.isVisible()
        assert not panel.uses_micro_motion_details()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert panel.uses_cursor_scale_micro_symbols()
        assert panel.uses_minimal_code_header_symbols()
        assert panel._header.uses_minimal_code_header_symbols()
        assert not panel._code_shell.uses_micro_motion_details()
        assert not panel._code_shell.uses_twinkling_star_specks()
        assert not panel._code_shell.uses_rotating_wire_geometry()
        assert "QScrollBar:horizontal" in panel._code.styleSheet()
        assert panel._code.uses_source_scrollbar()
        assert panel._code.font().pointSize() == 12
        assert panel._code.uses_black_field_viewport()
        assert panel._code.uses_cursor_codex_viewport()
        assert panel._code.uses_cursor_codex_reading_surface()
        assert panel._code.uses_cursor_scale_micro_symbols()
        assert panel._code.uses_quiet_code_reading_viewport()
        assert panel._code.uses_quiet_learning_editor_surface()
        assert panel._code.uses_indent_guides()
        assert not panel._code.uses_calibrated_code_depth()
        assert not panel._code.uses_focus_coordinate_slice()
        assert panel._code.uses_code_focus_field()
        assert not panel._code.uses_code_reading_beam()
        assert not panel._code.uses_learning_focus_aperture()
        assert not panel._code.uses_micro_motion_details()
        assert not panel._code.uses_source_caret_emitter()
        assert not panel._code.uses_lesson_relay_lane()
        assert not panel._code.uses_twinkling_star_specks()
        assert not panel._code.uses_rotating_wire_geometry()
        assert theme.EDITOR_BG_QSS in panel._code.styleSheet()
        assert "rgba(1,2,4" not in panel._code.styleSheet()
        assert "#010203" not in panel._code.styleSheet()
        assert "#010204" not in panel.styleSheet()
        assert isinstance(panel._tree.itemDelegate(), _FileEvidenceTreeDelegate)
        assert panel._tree.itemDelegate().uses_cursor_scale_micro_symbols()
        assert panel._tree.itemDelegate().uses_open_file_signal_node()
        assert panel._tree.minimumWidth() == 160
        assert panel._tree.maximumWidth() == 320
        assert "QTreeView::item:selected { background: transparent;" in panel._tree.styleSheet()
        assert "QTreeView::branch { background: transparent; image: none; border: none; }" in panel._tree.styleSheet()
        assert "height: 36px" in panel._tree.styleSheet()
        assert panel._tree.indentation() == 10
        assert panel._tree.uniformRowHeights()
        assert panel._tree.currentIndex().isValid()
        assert panel._tree.currentIndex().data() == "app.py"
        assert panel._tree.selectionModel().hasSelection()
    finally:
        panel.close()


def test_code_panel_rejects_file_outside_current_project(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel

    project = tmp_path / "project"
    project.mkdir()
    source = project / "app.py"
    source.write_text("inside = True\n", encoding="utf-8")
    outside = tmp_path / "outside.py"
    outside.write_text("secret = True\n", encoding="utf-8")
    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    focused: list[tuple[str, int, str]] = []
    panel.line_focused.connect(
        lambda file_rel, line, text: focused.append((file_rel, line, text))
    )

    try:
        assert panel.open_file(outside, line=1) is None
        assert panel.current_file_rel() == "app.py"
        assert panel._code.toPlainText() == "inside = True\n"
        assert focused == []
    finally:
        panel.close()


def test_code_panel_uses_stable_lazy_tree_without_background_file_model(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import (
        CodePanel,
        _StablePythonTreeModel,
        _TREE_LOADED_ROLE,
    )

    project = tmp_path / "project"
    nested = project / "feature" / "inner"
    ignored = project / "node_modules"
    agent_temp = project / "vendor"
    nested.mkdir(parents=True)
    ignored.mkdir()
    agent_temp.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    (project / "route.ts").write_text("export const route = () => 1;\n", encoding="utf-8")
    (nested / "worker.py").write_text("result = 2\n", encoding="utf-8")
    (ignored / "noise.py").write_text("ignore = True\n", encoding="utf-8")
    (agent_temp / "copied.py").write_text("ignore = True\n", encoding="utf-8")

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.show()
    app.processEvents()

    try:
        model = panel._tree_model
        assert isinstance(model, _StablePythonTreeModel)
        names = [
            model.index(row, 0).data(Qt.ItemDataRole.DisplayRole)
            for row in range(model.rowCount())
        ]
        assert names == ["feature", "app.py", "route.ts"]
        feature = model.index(0, 0)
        assert feature.data(_TREE_LOADED_ROLE) is False
        assert model.rowCount(feature) == 1  # inert expansion placeholder

        panel._tree.expand(feature)
        app.processEvents()
        assert feature.data(_TREE_LOADED_ROLE) is True
        assert model.index(0, 0, feature).data() == "inner"
        assert panel.current_file_rel() == "app.py"

        panel.clear_project()
        assert panel.project_root() is None
        assert panel._tree_model is None
        assert panel._tree.model() is None
    finally:
        panel.close()


def test_code_panel_tree_reuses_git_aware_project_evidence(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.engine import project_scanner
    from debrief.ui.code_panel import CodePanel

    project = tmp_path / "project"
    project.mkdir()
    (project / ".git").mkdir()
    tracked = project / ".codex-temp" / "core" / "route.ts"
    tracked.parent.mkdir(parents=True)
    tracked.write_text("export const route = () => 1;\n", encoding="utf-8")
    entry = project / "app.py"
    entry.write_text("print('tracked')\n", encoding="utf-8")
    ignored = project / "temp" / "copied.py"
    ignored.parent.mkdir()
    ignored.write_text("print('ignored')\n", encoding="utf-8")

    class _Result:
        returncode = 0
        stdout = b".codex-temp/core/route.ts\0app.py\0"

    monkeypatch.setattr(project_scanner.shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(
        project_scanner.subprocess,
        "run",
        lambda *_args, **_kwargs: _Result(),
    )

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.show()
    app.processEvents()

    try:
        model = panel._tree_model
        names = [
            model.index(row, 0).data(Qt.ItemDataRole.DisplayRole)
            for row in range(model.rowCount())
        ]
        assert names == [".codex-temp", "app.py"]
        assert "temp" not in names
    finally:
        panel.close()


def test_code_panel_opens_typescript_with_language_highlighting(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel, PygmentsHighlighter

    project = tmp_path / "project"
    source = project / "src"
    source.mkdir(parents=True)
    route = source / "route.ts"
    route.write_text(
        'import api from "client";\nexport const buildRoute = async () => api();\n',
        encoding="utf-8",
    )
    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.show()
    app.processEvents()

    try:
        assert panel.current_file_rel() == "src/route.ts"
        assert isinstance(panel._code._highlighter, PygmentsHighlighter)
        assert "TypeScript" in panel._code._highlighter._lexer.name
        assert panel._symbol_metric.text().startswith("1 个定义")
    finally:
        panel.close()


def test_code_panel_opens_declared_entry_before_extension_source(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel

    project = tmp_path / "project"
    entry = project / "src" / "sample" / "cli.py"
    extension = project / "Resources" / "background.js"
    entry.parent.mkdir(parents=True)
    extension.parent.mkdir()
    entry.write_text("def main():\n    return 0\n", encoding="utf-8")
    extension.write_text('"use strict";\n', encoding="utf-8")
    (project / "pyproject.toml").write_text(
        """
[project]
name = "sample"
version = "0.1.0"

[project.scripts]
sample = "sample.cli:main"
""".strip(),
        encoding="utf-8",
    )

    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.show()
    app.processEvents()

    try:
        assert panel.current_file_rel() == "src/sample/cli.py"
        assert panel._tree.currentIndex().data() == "cli.py"
        assert "def main" in panel._code.toPlainText()
    finally:
        panel.close()


def test_code_panel_opens_selected_file_from_keyboard(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_panel import CodePanel

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("value = 1\n", encoding="utf-8")
    (project / "worker.py").write_text("result = 2\n", encoding="utf-8")
    app = QApplication.instance() or QApplication([])
    panel = CodePanel()
    panel.set_project(project)
    panel.show()
    app.processEvents()

    try:
        model = panel._tree_model
        assert model is not None
        worker = next(
            model.index(row, 0)
            for row in range(model.rowCount())
            if model.index(row, 0).data() == "worker.py"
        )
        panel._tree.setCurrentIndex(worker)
        panel._tree.setFocus()
        QTest.keyClick(panel._tree, Qt.Key.Key_Return)
        app.processEvents()
        assert panel.current_file_rel() == "worker.py"
        assert panel._code.toPlainText() == "result = 2\n"
    finally:
        panel.close()


def test_code_panel_source_avoids_qfilesystemmodel_ax_race() -> None:
    source = Path("src/debrief/ui/code_panel.py").read_text(encoding="utf-8")

    assert "QFileSystemModel(" not in source
    assert "QFileSystemModel," not in source
    assert "QFileInfoGatherer" not in source
    assert "_StablePythonTreeModel" in source


def test_code_panel_evidence_index_avoids_round_glow_language() -> None:
    source = Path("src/debrief/ui/code_panel.py").read_text(encoding="utf-8")

    assert "_FileEvidenceTreeDelegate" in source
    assert "line_scan" in source
    assert "uses_open_file_signal_node" in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_code_evidence_plane" in source
    assert "_paint_signal_specks" in source
    assert "_paint_wire_volume" not in source
    assert "_wire_volume_rect" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "uses_motion_source_route" in source
    assert "uses_micro_motion_details" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_cursor_codex_viewport" in source
    assert "uses_cursor_codex_reading_surface" in source
    assert "uses_cursor_scale_micro_symbols" in source
    assert "uses_minimal_code_header_symbols" in source
    assert "uses_minimal_index_symbols" in source
    assert "uses_minimal_route_symbols" in source
    assert "uses_minimal_viewport_symbols" in source
    assert "uses_quiet_code_reading_viewport" in source
    assert "uses_quiet_learning_editor_surface" in source
    assert "uses_calibrated_code_depth" in source
    assert "uses_focus_coordinate_slice" in source
    assert "uses_code_focus_field" in source
    assert "uses_code_reading_beam" in source
    assert "paint_code_reading_beam" in source
    assert "paint_cursor_codex_reading_surface" in source
    assert "paint_code_depth_field" in source
    assert "paint_focus_coordinate_slice" in source
    assert "_paint_learning_focus_aperture" in source
    assert "uses_learning_focus_aperture" in source
    assert "uses_source_caret_emitter" in source
    assert "paint_source_caret_emitter" in source
    assert "uses_lesson_relay_lane" in source
    assert "_paint_lesson_relay_lane" in source
    assert "_paint_line_progress_readout" in source
    assert "uses_line_progress_readout" in source
    assert "EDITOR_BG_QSS" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "CODE EVIDENCE" not in source
    assert "FILE INDEX" not in source
    assert "PY SOURCE" not in source
    assert "READING VIEWPORT" not in source
    assert "LEARNING COORD" not in source
    assert "source branch" not in source
    assert "python evidence" not in source
    assert "showDecorationSelected" not in source
    assert "super().paint(painter, opt, index)" not in source
    assert "index_scan" not in source
    assert "viewport_spine" not in source
    assert "spine = QRectF" not in source
    assert "border-left" not in source
    assert "drawEllipse" not in source
    assert "drawRoundedRect" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "border-radius" not in source
    assert "radius" not in source
    assert "badge" not in source
    assert "Badge" not in source
    assert "card" not in source
    assert "Card" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "#010203" not in source
    assert "#010204" not in source
    assert "rgba(1,2,4" not in source
    assert "追问" not in source
    assert "问答" not in source
    assert "uses_evidence_to_replay_route_copy" in source
    assert "复盘路线" in source
    assert "理解线索" in source
    assert "练习固化" in source

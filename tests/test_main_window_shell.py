from __future__ import annotations

from pathlib import Path


def test_main_window_mounts_learning_pulse(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.home_widget import HomeWidget
    from debrief.ui.main_window import MainWindow
    from debrief.ui.shell_status_rail import ShellStatusFloor

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert window._home_widget is not None
        assert window._home_widget.accessibleName() == "学习进度脉冲"
        assert isinstance(window._shell_floor, ShellStatusFloor)
        assert window._shell_floor.accessibleName() == "debrief 底部源场"
        assert window._shell_floor.findChild(HomeWidget) is window._home_widget

        window._home_widget.update_state(210)
        assert window._home_widget._rank_label.text() == "7 kyu"
    finally:
        window.close()


def test_main_window_mounts_app_navigation_rail(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.app_navigation_rail import AppNavigationRail
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert window._app_nav is not None
        assert window._app_nav.accessibleName() == "debrief 主导航"
        assert window._shell_root.findChild(AppNavigationRail) is window._app_nav
        assert window._app_nav._buttons["agent"].isChecked()

        window._on_navigation_selected("split")
        assert "先在" in window._status_label.text()
        assert window._app_nav._buttons["agent"].isChecked()
    finally:
        window.close()


def test_main_window_opens_calendar_as_shell_page(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        window._open_calendar()
        app.processEvents()

        assert window._calendar_panel is not None
        assert window._calendar_panel.accessibleName() == "复盘历史页面"
        assert window._stack.currentWidget() is window._calendar_panel
        assert window._app_nav._buttons["calendar"].isChecked()
        assert not window._app_nav._buttons["agent"].isChecked()
        assert "复盘轨迹" in window._status_label.text()
    finally:
        window.close()


def test_main_window_uses_debt_insight_banner_for_missing_key(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.debt_insight_banner import DebtInsightBanner
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert isinstance(window._debt_banner, DebtInsightBanner)
        window._import_ctrl.kick_debt_generation()
        app.processEvents()

        assert not window._debt_banner.isHidden()
        assert window._debt_banner._title.text() == "模型链路未连接"
        assert not window._debt_banner._action.isHidden()

        window._show_page(window._split_view, duration_ms=0)
        app.processEvents()
        assert window._debt_banner.isVisible()
    finally:
        window.close()


def test_main_window_uses_custom_shell_footer_instead_of_native_statusbar() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/main_window.py").read_text(encoding="utf-8")

    assert "ShellStatusFloor" in source
    assert "QStatusBar" not in source
    assert "setStatusBar" not in source
    assert "border-top: 1px solid" not in source

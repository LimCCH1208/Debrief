from __future__ import annotations


def test_main_window_mounts_learning_pulse(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.home_widget import HomeWidget
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert window._home_widget is not None
        assert window._home_widget.accessibleName() == "学习进度脉冲"
        assert window.statusBar().findChild(HomeWidget) is window._home_widget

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

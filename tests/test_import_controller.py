from __future__ import annotations

from pathlib import Path


class _Signal:
    def __init__(self) -> None:
        self._callbacks = []

    def connect(self, callback) -> None:
        self._callbacks.append(callback)

    def emit(self, *args) -> None:
        for callback in list(self._callbacks):
            callback(*args)


class _ImportWorker:
    instances = []

    def __init__(self, root: Path, _db) -> None:
        self.root = root
        self.progress = _Signal()
        self.finished_ok = _Signal()
        self.finished_err = _Signal()
        self.finished = _Signal()
        self.running = False
        self.instances.append(self)

    def start(self) -> None:
        self.running = True

    def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
        return self.running


class _Status:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:  # noqa: N802 - Qt compatibility
        self.text = text


class _MainWindow:
    def __init__(self) -> None:
        self._db = object()
        self._status_label = _Status()
        self._project_root = None
        self._import_worker = None


class _ProjectDB:
    def __init__(self, project: dict | None):
        self.project = project
        self.paths: list[str] = []

    def get_project_by_path(self, path: str):
        self.paths.append(path)
        if self.project and path == self.project["path"]:
            return self.project
        return None


def test_import_controller_retains_worker_and_deduplicates_replay_clicks(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    first = tmp_path / "first"
    second = tmp_path / "second"
    for root in (first, second):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")

    mw = _MainWindow()
    controller = ImportController(mw)
    completed = []
    controller.on_import_done = lambda *args: completed.append(args)

    controller.import_project(first)
    active = _ImportWorker.instances[0]
    controller.import_project(first)
    assert len(_ImportWorker.instances) == 1
    assert mw._import_worker is active
    assert "请稍候" in mw._status_label.text

    controller.import_project(second)
    assert len(_ImportWorker.instances) == 1
    assert controller._queued_import_root == second

    active.finished_ok.emit(1, {"files": 1})
    assert completed and mw._import_worker is active

    active.running = False
    active.finished.emit()
    app.processEvents()
    assert len(_ImportWorker.instances) == 2
    assert _ImportWorker.instances[1].root == second
    assert mw._import_worker is _ImportWorker.instances[1]


def test_agent_project_selection_reuses_existing_index_without_rescan(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "large-project"
    project.mkdir()
    existing = {"id": 42, "name": project.name, "path": str(project)}
    mw = _MainWindow()
    mw._db = _ProjectDB(existing)
    controller = ImportController(mw)
    loaded: list[tuple[dict, bool]] = []
    imported: list[Path] = []
    controller.load_project_from_db = (
        lambda row, *, show_course=False: loaded.append((row, show_course))
    )
    controller.import_project = imported.append

    controller.on_agent_project_selected(str(project))

    assert loaded == [(existing, True)]
    assert imported == []
    assert "本地索引恢复" in mw._status_label.text
    assert "重新扫描" in mw._status_label.text


def test_agent_project_selection_imports_a_new_project(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "new-project"
    project.mkdir()
    mw = _MainWindow()
    mw._db = _ProjectDB(None)
    controller = ImportController(mw)
    imported: list[Path] = []
    controller.import_project = imported.append

    controller.on_agent_project_selected(str(project))

    assert imported == [project]

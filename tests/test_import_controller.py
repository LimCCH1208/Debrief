from __future__ import annotations

from pathlib import Path
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject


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
        self.stop_requested = False
        self.instances.append(self)

    def start(self) -> None:
        self.running = True

    def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
        return self.running

    def request_stop(self) -> None:
        self.stop_requested = True


class _Status:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:  # noqa: N802 - Qt compatibility
        self.text = text


class _Config:
    def __init__(self) -> None:
        self.values = {}

    def get(self, key: str, default=None):
        return self.values.get(key, default)

    def set(self, key: str, value) -> None:
        self.values[key] = value


class _MainWindow(QObject):
    def __init__(self) -> None:
        super().__init__()
        self._db = object()
        self._status_label = _Status()
        self._project_root = None
        self._import_worker = None


def test_activating_project_updates_footer_memory_state(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "async-lab"
    project.mkdir()
    memory = _Status()
    curriculum = SimpleNamespace(reset_project_context=lambda: None)
    mw = SimpleNamespace(
        _project_epoch=0,
        _curriculum_ctrl=curriculum,
        _current_session_id=9,
        _current_ctx=object(),
        _curriculum=object(),
        _debt_full_text="old",
        _debt_expanded=True,
        _chat_panel=None,
        _code_panel=None,
        _debt_banner=None,
        _project_id=None,
        _project_root=None,
        _cfg=_Config(),
        _db=SimpleNamespace(
            list_concepts=lambda _project_id: [
                {"name": "entry point"},
                {"name": "Entry Point", "file_path": "second.py", "line": 8},
                {"name": "async task"},
            ]
        ),
        _debt_label=memory,
    )

    concepts = ImportController(mw)._activate_project_context(project, 42)

    assert len(concepts) == 3
    assert memory.text == "async-lab · 3 个概念"


class _ProjectDB:
    def __init__(self, project: dict | None):
        self.project = project
        self.paths: list[str] = []

    def get_project_by_path(self, path: str):
        self.paths.append(path)
        if self.project and path == self.project["path"]:
            return self.project
        return None


class _Recorder:
    def __init__(self) -> None:
        self.calls = []

    def clear(self) -> None:
        self.calls.append(("clear",))

    def clear_project(self) -> None:
        self.calls.append(("clear_project",))

    def set_current_context(self, file_path, line, line_text) -> None:
        self.calls.append(("set_current_context", file_path, line, line_text))

    def set_project(self, root: Path) -> None:
        self.calls.append(("set_project", root))

    def set_concepts(self, concepts) -> None:
        self.calls.append(("set_concepts", concepts))


class _Transition:
    def __init__(self) -> None:
        self.aborted = []
        self.begun = []
        self.progress = []

    def begin(self, path: Path, *, previous_path: Path | None = None) -> None:
        self.begun.append((path, previous_path))

    def abort(self, message: str) -> None:
        self.aborted.append(message)

    def set_progress(self, message: str) -> None:
        self.progress.append(message)


def test_active_import_progress_updates_status_and_transition() -> None:
    from debrief.app.import_controller import ImportController

    mw = _MainWindow()
    mw._project_transition = _Transition()
    controller = ImportController(mw)
    active_worker = object()
    controller._active_import_worker = active_worker

    controller._on_import_worker_progress(
        active_worker,
        "正在提取学习概念 · 25 / 100 个文件",
    )
    controller._on_import_worker_progress(
        object(),
        "旧项目的迟到进度",
    )

    assert mw._status_label.text == "正在提取学习概念 · 25 / 100 个文件"
    assert mw._project_transition.progress == [
        "正在提取学习概念 · 25 / 100 个文件"
    ]


class _ProjectContextRecorder:
    def __init__(self) -> None:
        self.calls = []

    def set_project_context(self, *paths) -> None:
        self.calls.append(paths)


class _RepairRibbonRecorder:
    def __init__(self) -> None:
        self.calls = []

    def set_project(self, path, concept_count: int = 0) -> None:
        self.calls.append((path, concept_count))


class _FailingCurriculumController:
    def show_curriculum(self, **_options) -> None:
        raise RuntimeError("curriculum unavailable")


class _ImportedProjectDB:
    def list_concepts(self, _project_id: int):
        return []


class _ImportedProjectMainWindow(_MainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._db = _ImportedProjectDB()
        self._current_session_id = 9
        self._current_ctx = object()
        self._curriculum = object()
        self._chat_panel = _Recorder()
        self._code_panel = _Recorder()
        self._concept_panel = _Recorder()
        self._curriculum_ctrl = _FailingCurriculumController()
        self._project_transition = _Transition()


def test_import_controller_prioritizes_the_latest_project_selection(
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
    assert active.stop_requested is True

    active.finished_ok.emit(1, {"files": 1})
    assert completed == []
    assert mw._import_worker is active

    active.running = False
    active.finished.emit()
    app.processEvents()
    assert completed == []
    assert len(_ImportWorker.instances) == 2
    assert _ImportWorker.instances[1].root == second
    assert mw._import_worker is _ImportWorker.instances[1]

    replacement = _ImportWorker.instances[1]
    replacement.finished_ok.emit(2, {"files": 1})
    replacement.running = False
    replacement.finished.emit()
    app.processEvents()
    assert completed == [(second, 2, {"files": 1})]


def test_real_import_qthreads_survive_repeated_queued_project_switches(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    first = tmp_path / "first"
    second = tmp_path / "second"
    for root in (first, second):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")

    class _DB:
        def __init__(self) -> None:
            self.next_id = 0

        def import_project_snapshot(self, *_args):
            self.next_id += 1
            return self.next_id, 1, 0

    def scan(root: Path):
        time.sleep(0.01)
        return [root / "main.py"]

    monkeypatch.setattr(workers.project_scanner, "list_code_files", scan)
    monkeypatch.setattr(workers.project_scanner, "project_display_name", lambda root: root.name)
    monkeypatch.setattr(
        workers.concept_extractor,
        "extract_all",
        lambda files, root, **_kwargs: [
            {"name": "value", "file": str(files[0]), "line": 1}
        ],
    )
    monkeypatch.setattr(workers.concept_extractor, "select_learning_concepts", lambda rows: rows)
    monkeypatch.setattr(
        workers.conversation_parser,
        "parse_project_agent_history",
        lambda _root, **_kwargs: ({}, 0),
    )

    mw = _MainWindow()
    mw._db = _DB()
    controller = ImportController(mw)
    completed: list[Path] = []
    errors: list[str] = []
    controller.on_import_done = lambda root, *_args: completed.append(root)
    controller.on_import_err = errors.append

    for cycle in range(12):
        controller.import_project(first)
        controller.import_project(second)
        deadline = time.monotonic() + 2.0
        expected = cycle + 1
        while len(completed) < expected and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.001)
        assert len(completed) == expected
        assert controller._active_import_worker is None
        assert mw._import_worker is None

    app.processEvents()
    assert completed == [second] * 12
    assert errors == []


def test_import_worker_preserves_mastered_concepts_when_rebuilding_index(
    monkeypatch, tmp_path
) -> None:
    from debrief.app import workers

    project = tmp_path / "project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("print('ok')\n", encoding="utf-8")
    extracted = [
        {
            "name": f"candidate_{index:03d}",
            "file": "src/main.py",
            "line": index + 1,
            "kind": "function_def",
        }
        for index in range(320)
    ]
    extracted.extend([
        {
            "name": "zz_mastered",
            "file": "src/main.py",
            "line": 400,
            "kind": "function_def",
        },
        {
            "name": "zzzz_pending_concept_should_be_last",
            "file": "src/main.py",
            "line": 401,
            "kind": "function_def",
        },
    ])

    class _DB:
        imported: list[dict] = []

        def get_project_by_path(self, path):
            assert path == str(project)
            return {"id": 7}

        def list_concepts(self, project_id):
            assert project_id == 7
            return [
                {"name": "zz_mastered", "status": "mastered"},
                {
                    "name": "zzzz_pending_concept_should_be_last",
                    "status": "pending",
                },
            ]

        def import_project_snapshot(self, _path, _name, concepts, _histories):
            self.imported = concepts
            return 7, 0, 0

    db = _DB()
    monkeypatch.setattr(
        workers.project_scanner,
        "list_code_files",
        lambda _root: [source],
    )
    monkeypatch.setattr(
        workers.project_scanner,
        "project_display_name",
        lambda _root: "project",
    )
    monkeypatch.setattr(
        workers.concept_extractor,
        "extract_all",
        lambda *_args, **_kwargs: extracted,
    )
    monkeypatch.setattr(
        workers.conversation_parser,
        "parse_project_agent_history",
        lambda _root, **_kwargs: ({}, 0),
    )

    workers.ImportWorker(project, db).run()
    names = {item["name"] for item in db.imported}

    assert len(names) == 320
    assert "zz_mastered" in names
    assert "zzzz_pending_concept_should_be_last" not in names


def test_import_worker_reports_verified_project_folder_move(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app import workers
    from debrief.data.db import DB

    previous = tmp_path / "project"
    previous.mkdir()
    source = previous / "main.py"
    source.write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.db")
    monkeypatch.setattr(
        workers.concept_extractor,
        "extract_all",
        lambda *_args, **_kwargs: [
            {
                "name": "value",
                "file": "main.py",
                "line": 1,
                "kind": "variable",
            }
        ],
    )
    monkeypatch.setattr(
        workers.concept_extractor,
        "select_learning_concepts",
        lambda rows, **_kwargs: list(rows),
    )
    monkeypatch.setattr(
        workers.conversation_parser,
        "parse_project_agent_history",
        lambda _root, **_kwargs: ({}, 0),
    )

    first_results = []
    first_worker = workers.ImportWorker(previous, db)
    first_worker.finished_ok.connect(
        lambda project_id, summary: first_results.append((project_id, summary))
    )
    first_worker.run()
    current = tmp_path / "renamed-project"
    previous.rename(current)

    restored_results = []
    restored_worker = workers.ImportWorker(current, db)
    restored_worker.finished_ok.connect(
        lambda project_id, summary: restored_results.append((project_id, summary))
    )
    restored_worker.run()

    assert len(first_results) == 1
    assert len(restored_results) == 1
    assert restored_results[0][0] == first_results[0][0]
    assert restored_results[0][1]["relocated_from"] == str(previous)


def test_import_worker_stops_before_the_first_database_write(monkeypatch, tmp_path) -> None:
    from debrief.app import workers

    class _DB:
        def import_project_snapshot(self, *_args):
            raise AssertionError("cancelled import must not write to the database")

    worker = workers.ImportWorker(tmp_path, _DB())
    interrupted = False

    def stop_after_scan(_root):
        nonlocal interrupted
        interrupted = True
        return []

    monkeypatch.setattr(workers.project_scanner, "list_python_files", stop_after_scan)
    monkeypatch.setattr(worker, "isInterruptionRequested", lambda: interrupted)

    worker.run()


def test_import_worker_stops_before_later_database_writes(monkeypatch, tmp_path) -> None:
    from debrief.app import workers

    calls = []
    worker = workers.ImportWorker(tmp_path, object())
    interrupted = False

    class _DB:
        def import_project_snapshot(self, *_args):
            calls.append("snapshot")
            return 1, 0, 0

    worker._db = _DB()
    monkeypatch.setattr(workers.project_scanner, "list_python_files", lambda _root: [])
    monkeypatch.setattr(workers.project_scanner, "project_display_name", lambda _root: "project")
    def interrupt_after_concepts(*_args):
        nonlocal interrupted
        interrupted = True
        return []

    monkeypatch.setattr(workers.concept_extractor, "extract_all", interrupt_after_concepts)
    monkeypatch.setattr(
        workers.conversation_parser,
        "parse_project_agent_history",
        lambda _root, **_kwargs: ([], 0),
    )
    monkeypatch.setattr(worker, "isInterruptionRequested", lambda: interrupted)

    worker.run()

    assert calls == []


def test_agent_project_selection_reuses_existing_index_without_rescan(
    monkeypatch, tmp_path
) -> None:
    from debrief.app import import_controller
    from debrief.app.import_controller import ImportController

    project = tmp_path / "large-project"
    project.mkdir()
    (project / "main.py").write_text("print('ready')\n", encoding="utf-8")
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
    times = iter((10.0, 10.1, 10.6))
    monkeypatch.setattr(import_controller, "monotonic", lambda: next(times))

    controller.on_agent_project_selected(str(project))
    controller.on_agent_project_selected(str(project))
    controller.on_agent_project_selected(str(project))

    assert loaded == [(existing, True), (existing, True)]
    assert imported == []
    assert "本地索引恢复" in mw._status_label.text
    assert "重新扫描" in mw._status_label.text


def test_agent_project_selection_imports_a_new_project(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "new-project"
    project.mkdir()
    (project / "main.py").write_text("print('ready')\n", encoding="utf-8")
    mw = _MainWindow()
    mw._db = _ProjectDB(None)
    controller = ImportController(mw)
    imported: list[Path] = []
    controller.import_project = imported.append

    controller.on_agent_project_selected(str(project))

    assert imported == [project]


def test_current_project_rescan_does_not_cover_local_refresh_with_transition(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    project = tmp_path / "current"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    mw = _MainWindow()
    mw._project_root = project.resolve()
    mw._project_transition = _Transition()

    ImportController(mw).import_project(project)

    assert mw._project_transition.begun == []
    assert _ImportWorker.instances[-1].root == project.resolve()


def test_switching_projects_keeps_the_project_handoff_transition(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    previous = tmp_path / "previous"
    project = tmp_path / "next"
    for root in (previous, project):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")
    mw = _MainWindow()
    mw._project_root = previous.resolve()
    mw._project_transition = _Transition()

    ImportController(mw).import_project(project)

    assert mw._project_transition.begun == [
        (project.resolve(), previous.resolve()),
    ]


def test_existing_project_selection_supersedes_an_active_import(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    scanning = tmp_path / "scanning"
    existing_path = tmp_path / "existing"
    for root in (scanning, existing_path):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")
    existing = {"id": 42, "name": existing_path.name, "path": str(existing_path)}

    mw = _MainWindow()
    mw._db = _ProjectDB(existing)
    controller = ImportController(mw)
    loaded: list[tuple[dict, bool]] = []
    completed = []
    controller.load_project_from_db = (
        lambda row, *, show_course=False: loaded.append((row, show_course))
    )
    resumed: list[str] = []
    controller._resume_course_lesson = resumed.append
    controller.on_import_done = lambda *args: completed.append(args)

    controller.import_project(scanning)
    active = _ImportWorker.instances[0]
    # QThread.start() may return just before isRunning() turns true.
    active.running = False
    controller.on_agent_course_resume_requested(
        str(existing_path),
        "lesson-two",
    )

    assert active.stop_requested is True
    assert controller._queued_import_root is None
    assert controller._queued_existing_project == (existing_path, existing)
    assert controller._queued_resume_lesson_id == "lesson-two"
    assert "正在切换" in mw._status_label.text

    active.finished_ok.emit(1, {"files": 1})
    active.running = False
    active.finished.emit()
    app.processEvents()

    assert completed == []
    assert loaded == [(existing, True)]
    assert resumed == ["lesson-two"]
    assert len(_ImportWorker.instances) == 1
    assert controller._active_import_worker is None
    assert controller._pending_import_root is None
    assert controller._queued_existing_project is None
    assert controller._queued_resume_lesson_id == ""
    assert "继续课程闯关" in mw._status_label.text


def test_delayed_project_restore_cannot_override_a_newer_selection(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    scanning = tmp_path / "scanning"
    stale_path = tmp_path / "stale"
    latest_path = tmp_path / "latest"
    for root in (scanning, stale_path, latest_path):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")
    stale = {"id": 41, "name": stale_path.name, "path": str(stale_path)}
    latest = {"id": 42, "name": latest_path.name, "path": str(latest_path)}

    class _IndexedProjects:
        def get_project_by_path(self, path: str):
            return {
                str(stale_path): stale,
                str(latest_path): latest,
            }.get(path)

    mw = _MainWindow()
    mw._db = _IndexedProjects()
    controller = ImportController(mw)
    loaded: list[int] = []
    controller.load_project_from_db = (
        lambda row, *, show_course=False: loaded.append(int(row["id"]))
    )

    controller.import_project(scanning)
    active = _ImportWorker.instances[0]
    controller.on_agent_project_selected(str(stale_path))
    active.running = False
    active.finished.emit()

    controller.on_agent_project_selected(str(latest_path))
    assert loaded == [42]
    app.processEvents()

    assert loaded == [42]


def test_missing_agent_project_opens_recovery_instead_of_silently_stopping(
    tmp_path,
) -> None:
    from debrief.app.import_controller import ImportController

    missing = tmp_path / "moved-project"
    mw = _MainWindow()
    controller = ImportController(mw)
    issues = []
    controller._show_project_issue = lambda title, detail, **kwargs: issues.append(
        (title, detail, kwargs)
    )

    controller.on_agent_project_selected(str(missing))

    assert issues == [
        (
            "项目线索已失效",
            f"找不到: {missing}",
            {
                "path_text": str(missing),
                "recovery": (
                    "这个 agent 记忆里的路径可能已经移动或删除。"
                    "可以拖入新的项目文件夹重新建立复盘路径。"
                ),
                "failed_step": 0,
            },
        )
    ]


@pytest.mark.parametrize("stale_kind", ["file", "empty-directory"])
def test_invalid_indexed_agent_project_does_not_restore_stale_course(
    tmp_path,
    stale_kind,
) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "stale-project"
    if stale_kind == "file":
        project.write_text("not a project directory\n", encoding="utf-8")
    else:
        project.mkdir()
    existing = {"id": 42, "name": project.name, "path": str(project)}
    mw = _MainWindow()
    mw._db = _ProjectDB(existing)
    controller = ImportController(mw)
    loaded: list[dict] = []
    imported: list[Path] = []
    issues = []
    controller.load_project_from_db = (
        lambda row, *, show_course=False: loaded.append(row)
    )
    controller.import_project = imported.append
    controller._show_project_issue = lambda title, detail, **kwargs: issues.append(
        (title, detail, kwargs)
    )

    controller.on_agent_project_selected(str(project))

    assert loaded == []
    assert imported == []
    assert len(issues) == 1
    assert issues[0][0] == "项目线索已失效"
    assert issues[0][2]["path_text"] == str(project)
    assert issues[0][2]["failed_step"] == 0


def test_startup_restore_rejects_an_empty_indexed_project(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "empty-project"
    project.mkdir()
    existing = {"id": 42, "name": project.name, "path": str(project)}
    mw = _MainWindow()
    controller = ImportController(mw)
    issues = []
    controller._show_project_issue = lambda title, detail, **kwargs: issues.append(
        (title, detail, kwargs)
    )

    controller.load_project_from_db(existing, show_course=True)

    assert mw._project_root is None
    assert len(issues) == 1
    assert "没有可复盘的代码或文档" in issues[0][1]


def test_delayed_lesson_resume_is_discarded_after_project_switch(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    resumed: list[str] = []
    mw = _MainWindow()
    mw._project_id = 1
    mw._project_root = first
    mw._curriculum_view = SimpleNamespace(
        resume_course_lesson=resumed.append,
    )
    controller = ImportController(mw)
    controller._next_project_request_epoch()

    try:
        controller._resume_course_lesson("shared-lesson")
        controller._next_project_request_epoch()
        mw._project_id = 2
        mw._project_root = second
        app.processEvents()

        assert resumed == []
    finally:
        mw.deleteLater()
        QCoreApplication.sendPostedEvents(
            None,
            QEvent.Type.DeferredDelete,
        )


def test_latest_new_import_replaces_a_queued_existing_project(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)

    scanning = tmp_path / "scanning"
    existing_path = tmp_path / "existing"
    latest = tmp_path / "latest"
    for root in (scanning, existing_path, latest):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")
    existing = {"id": 42, "name": existing_path.name, "path": str(existing_path)}

    mw = _MainWindow()
    mw._db = _ProjectDB(existing)
    controller = ImportController(mw)
    loaded = []
    controller.load_project_from_db = lambda *args, **kwargs: loaded.append(args)

    controller.import_project(scanning)
    active = _ImportWorker.instances[0]
    controller.on_agent_project_selected(str(existing_path))
    controller.import_project(latest)

    assert controller._queued_existing_project is None
    assert controller._queued_resume_lesson_id == ""
    assert controller._queued_import_root == latest

    active.running = False
    active.finished.emit()
    app.processEvents()

    assert loaded == []
    assert len(_ImportWorker.instances) == 2
    assert _ImportWorker.instances[1].root == latest


def test_import_done_course_failure_preserves_index_and_shows_recovery(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "indexed-project"
    project.mkdir()
    mw = _ImportedProjectMainWindow()
    controller = ImportController(mw)
    controller._pending_import_root = project
    issues = []
    controller._show_project_issue = lambda title, detail, **kwargs: issues.append(
        (title, detail, kwargs)
    )

    controller.on_import_done(
        project,
        42,
        {"files": 3, "concepts_total": 2, "history_items": 1},
    )

    assert mw._project_id == 42
    assert mw._project_root == project
    assert ("clear_project",) in mw._code_panel.calls
    assert ("set_current_context", None, None, None) in mw._chat_panel.calls
    assert "项目索引已保留" in mw._status_label.text
    assert "查看日志" not in mw._status_label.text
    assert mw._project_transition.aborted == ["复盘路线打开失败"]
    assert issues[0][0] == "课程路线暂时没有打开"
    assert "已经完成索引" in issues[0][1]
    assert "不会重新扫描" in issues[0][2]["recovery"]
    assert issues[0][2]["failed_step"] == 2
    assert controller._pending_import_root is None


def test_import_done_keeps_the_footer_summary_concise(tmp_path) -> None:
    from debrief.app.import_controller import ImportController

    project = tmp_path / "indexed-project"
    project.mkdir()
    mw = _ImportedProjectMainWindow()
    mw._concepts = []
    mw._curriculum_ctrl = SimpleNamespace(show_curriculum=lambda **_options: None)
    mw._remember_workspace_view = lambda _view: None
    mw._db = SimpleNamespace(get_project_by_path=lambda _path: None)
    del mw._project_transition
    controller = ImportController(mw)
    controller._activate_project_context = lambda _root, _project_id: []
    controller.kick_debt_generation = lambda: None

    controller.on_import_done(
        project,
        42,
        {
            "files": 555,
            "concepts_total": 798,
            "history_items": 1427,
            "history_sources": 3,
        },
    )

    assert mw._status_label.text == (
        "已导入 indexed-project · 555 文件 · 1427 条 Agent 轨迹 · 3 个来源"
    )
    assert "798 概念" not in mw._status_label.text
    assert "正在编排复盘路线" not in mw._status_label.text


def test_import_done_restores_course_cache_after_verified_project_move(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app import import_controller
    from debrief.app.import_controller import ImportController

    previous = tmp_path / "project"
    current = tmp_path / "renamed-project"
    current.mkdir()
    mw = _ImportedProjectMainWindow()
    mw._concepts = []
    mw._curriculum_ctrl = SimpleNamespace(show_curriculum=lambda **_options: None)
    mw._remember_workspace_view = lambda _view: None
    mw._db = SimpleNamespace(get_project_by_path=lambda _path: None)
    transition_finished = []
    mw._project_transition = SimpleNamespace(
        finish=transition_finished.append,
    )
    controller = ImportController(mw)

    def activate(root, project_id):
        mw._project_root = root
        mw._project_id = project_id
        return []

    controller._activate_project_context = activate
    controller.kick_debt_generation = lambda: None
    relocated = []
    monkeypatch.setattr(
        import_controller.curriculum_planner,
        "relocate_curriculum_project_path",
        lambda project_id, old_path, new_path: relocated.append(
            (project_id, str(old_path), Path(new_path))
        ) or True,
    )

    controller.on_import_done(
        current,
        42,
        {
            "files": 5,
            "history_items": 3,
            "history_sources": 1,
            "relocated_from": str(previous),
        },
    )

    assert relocated == [(42, str(previous), current)]
    assert mw._status_label.text == (
        "已识别移动后的 renamed-project · 原有课程与学习进度已恢复"
    )
    assert transition_finished == ["原有课程与学习进度已恢复"]


def test_failed_import_restores_the_active_project_presentation(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    app = QApplication.instance() or QApplication([])
    _ImportWorker.instances.clear()
    monkeypatch.setattr(workers, "ImportWorker", _ImportWorker)
    current = tmp_path / "current"
    failed = tmp_path / "failed"
    for root in (current, failed):
        root.mkdir()
        (root / "main.py").write_text("value = 1\n", encoding="utf-8")

    mw = _MainWindow()
    mw._project_root = current
    mw._concepts = [{"name": "entry"}]
    mw._curriculum_view = _ProjectContextRecorder()
    mw._repair_ribbon = _RepairRibbonRecorder()
    mw._project_transition = _Transition()
    controller = ImportController(mw)
    issues = []
    controller._show_project_issue = lambda *args, **kwargs: issues.append((args, kwargs))

    controller.import_project(failed)
    worker = _ImportWorker.instances[0]
    assert mw._curriculum_view.calls[-1] == (failed, current)
    assert mw._repair_ribbon.calls[-1] == (failed, 0)

    worker.finished_err.emit("scan failed")
    worker.running = False
    worker.finished.emit()
    app.processEvents()

    assert mw._project_root == current
    assert mw._curriculum_view.calls[-1] == (current,)
    assert mw._repair_ribbon.calls[-1] == (current, 1)
    assert mw._project_transition.aborted == ["项目导入失败"]
    assert issues[0][0][0] == "项目接入失败"
    assert mw._status_label.text == (
        "current 仍是当前项目 · 新项目接入失败，可重新选择"
    )


def test_debt_generation_waits_when_api_key_has_no_model(monkeypatch) -> None:
    from debrief.app import workers
    from debrief.app.import_controller import ImportController

    class _Banner:
        def __init__(self) -> None:
            self.config_missing = False
            self.shown = False

        def set_config_missing(self) -> None:
            self.config_missing = True

        def show(self) -> None:
            self.shown = True

    class _UnexpectedWorker:
        def __init__(self, *_args) -> None:
            raise AssertionError("an incomplete model route must not create DebtWorker")

    monkeypatch.setattr(workers, "DebtWorker", _UnexpectedWorker)
    banner = _Banner()
    mw = SimpleNamespace(
        _cfg={"api_key": "saved-key", "model": ""},
        _router=SimpleNamespace(config=SimpleNamespace(api_key="saved-key", model="")),
        _debt_banner=banner,
        _debt_worker=None,
        _concepts=[{"name": "async", "kind": "concept"}],
    )

    ImportController(mw).kick_debt_generation()

    assert banner.config_missing
    assert banner.shown
    assert mw._debt_worker is None


def test_debt_generation_starts_after_model_route_is_complete(monkeypatch, tmp_path) -> None:
    from debrief.app import workers
    from debrief.app.import_controller import ImportController
    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )

    class _DebtWorker:
        def __init__(self, router, concepts, project_name) -> None:
            self.args = (router, concepts, project_name)
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.started = False

        def start(self) -> None:
            self.started = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.started

    class _Banner:
        def set_generating(self) -> None:
            pass

        def show(self) -> None:
            pass

    monkeypatch.setattr(workers, "DebtWorker", _DebtWorker)
    project = tmp_path / "ready-project"
    project.mkdir()
    endpoint = "https://relay.example.com/v1"
    router = SimpleNamespace(config=SimpleNamespace(api_key="saved-key", model="openai/selected"))
    concepts = [{"name": "async", "kind": "concept"}]
    mw = SimpleNamespace(
        _cfg={
            "api_key": "saved-key",
            "model": "openai/selected",
            "provider": "relay",
            "api_base": endpoint,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope("relay", endpoint),
        },
        _router=router,
        _debt_banner=_Banner(),
        _debt_worker=None,
        _debt_full_text="",
        _concepts=concepts,
        _project_root=project,
    )

    ImportController(mw).kick_debt_generation()

    assert mw._debt_worker.started
    assert mw._debt_worker.args == (router, concepts, "ready-project")


def test_debt_result_from_previous_project_cannot_write_into_current_project(
    monkeypatch, tmp_path
) -> None:
    from debrief.app import workers
    from debrief.app.import_controller import ImportController
    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )

    class _DebtWorker:
        def __init__(self, *_args) -> None:
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.started = False

        def start(self) -> None:
            self.started = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.started

    class _DB:
        def __init__(self) -> None:
            self.writes: list[tuple[int, str]] = []

        def set_debt_summary(self, project_id: int, summary: str) -> None:
            self.writes.append((project_id, summary))

    class _Banner:
        def set_generating(self) -> None:
            pass

        def show(self) -> None:
            pass

        def set_summary(self, *_args, **_kwargs) -> None:
            raise AssertionError("stale project summary must not reach the current UI")

        def hide(self) -> None:
            pass

    monkeypatch.setattr(workers, "DebtWorker", _DebtWorker)
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    endpoint = "https://relay.example.com/v1"
    router = SimpleNamespace(
        config=SimpleNamespace(api_key="saved-key", model="openai/selected")
    )
    db = _DB()
    mw = SimpleNamespace(
        _cfg={
            "api_key": "saved-key",
            "model": "openai/selected",
            "provider": "relay",
            "api_base": endpoint,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope("relay", endpoint),
        },
        _router=router,
        _db=db,
        _project_epoch=0,
        _project_id=1,
        _project_root=first,
        _debt_banner=_Banner(),
        _debt_worker=None,
        _debt_full_text="",
        _debt_expanded=False,
        _concepts=[{"name": "async", "kind": "concept"}],
    )
    controller = ImportController(mw)
    controller.kick_debt_generation()
    stale_worker = mw._debt_worker

    mw._project_epoch = 1
    mw._project_id = 2
    mw._project_root = second
    stale_worker.finished_ok.emit("first project debt")

    assert db.writes == []
    assert mw._debt_full_text == ""


def test_debt_result_from_previous_model_cannot_write_into_current_project(
    monkeypatch, tmp_path
) -> None:
    from debrief.app import workers
    from debrief.app.import_controller import ImportController
    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )

    class _DebtWorker:
        def __init__(self, *_args) -> None:
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.started = False

        def start(self) -> None:
            self.started = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.started

    class _DB:
        def __init__(self) -> None:
            self.writes: list[tuple[int, str]] = []

        def set_debt_summary(self, project_id: int, summary: str) -> None:
            self.writes.append((project_id, summary))

    class _Banner:
        def set_generating(self) -> None:
            pass

        def show(self) -> None:
            pass

        def set_summary(self, *_args, **_kwargs) -> None:
            raise AssertionError("stale model summary must not reach the current UI")

        def hide(self) -> None:
            pass

    monkeypatch.setattr(workers, "DebtWorker", _DebtWorker)
    project = tmp_path / "project"
    project.mkdir()
    endpoint = "https://relay.example.com/v1"
    router = SimpleNamespace(
        config=SimpleNamespace(api_key="saved-key", model="openai/selected")
    )
    db = _DB()
    mw = SimpleNamespace(
        _cfg={
            "api_key": "saved-key",
            "model": "openai/selected",
            "provider": "relay",
            "api_base": endpoint,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope("relay", endpoint),
        },
        _router=router,
        _db=db,
        _project_epoch=0,
        _model_epoch=4,
        _project_id=1,
        _project_root=project,
        _debt_banner=_Banner(),
        _debt_worker=None,
        _debt_full_text="",
        _debt_expanded=False,
        _concepts=[{"name": "async", "kind": "concept"}],
    )
    controller = ImportController(mw)
    controller.kick_debt_generation()
    stale_worker = mw._debt_worker

    mw._model_epoch = 5
    stale_worker.finished_ok.emit("old model debt")

    assert db.writes == []
    assert mw._debt_full_text == ""

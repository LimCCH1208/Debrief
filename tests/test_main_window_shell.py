from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import threading
import time
from types import SimpleNamespace


def test_initial_window_geometry_stays_inside_small_and_offset_screens() -> None:
    from PySide6.QtCore import QRect

    from debrief.ui.main_window import _initial_window_geometry

    small = QRect(0, 25, 1159, 743)
    fitted = _initial_window_geometry(small)
    assert fitted == QRect(32, 61, 1095, 671)
    assert small.contains(fitted)

    secondary = QRect(-1920, 40, 1920, 1040)
    fitted = _initial_window_geometry(secondary)
    assert fitted.size().width() == 1400
    assert fitted.size().height() == 900
    assert secondary.contains(fitted)


def test_main_window_starts_agent_scan_after_shell_construction(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    started: list[bool] = []
    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: started.append(True))
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))

    try:
        assert started == [True]
    finally:
        window.close()


def test_main_window_preserves_launcher_selected_ui_font(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    previous_font = QFont(app.font())
    selected_font = QFont("DejaVu Sans", 11)
    app.setFont(selected_font)
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        db,
        restore_workspace=False,
    )

    try:
        assert window.font().family() == selected_font.family()
        assert window._shell_commands.font().family() == selected_font.family()
    finally:
        window.close()
        db.close()
        app.setFont(previous_font)


def test_agent_refresh_queues_one_followup_scan(monkeypatch) -> None:
    from debrief.ui import main_window
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

    class _Worker:
        instances = []

        def __init__(self, *, icons) -> None:
            self.icons = icons
            self.running = False
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.finished = _Signal()
            self.instances.append(self)

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.running

        def start(self) -> None:
            self.running = True

    active = _Worker(icons={"cached": Path("/tmp/icon.png")})
    active.running = True
    window = SimpleNamespace(
        _closing=False,
        _agent_scan_worker=active,
        _agent_scan_refresh_pending=False,
    )
    window._refresh_agents = lambda: MainWindow._refresh_agents(window)
    monkeypatch.setattr(main_window.agent_icons, "ensure_all_icons", lambda **_kwargs: {})
    monkeypatch.setattr(main_window, "AgentScanWorker", _Worker)

    MainWindow._refresh_agents(window)

    assert window._agent_scan_refresh_pending
    assert _Worker.instances == [active]

    active.running = False
    MainWindow._on_agent_scan_finished(window, active)

    assert len(_Worker.instances) == 2
    assert window._agent_scan_worker is _Worker.instances[1]
    assert window._agent_scan_worker.running
    assert not window._agent_scan_refresh_pending


def test_agent_refresh_preserves_open_detail_context(monkeypatch) -> None:
    from debrief.engine.agent_discovery import AgentInfo
    from debrief.ui import main_window
    from debrief.ui.main_window import MainWindow

    class _AgentView:
        _active_id = "codex"

        def __init__(self) -> None:
            self._agents = {}
            self.restored = []

        def is_showing_overview(self) -> bool:
            return False

        def set_agents(self, agents, **_kwargs) -> None:
            self._agents = {agent.id: agent for agent in agents}

        def restore_agent_detail(self, agent_id: str) -> bool:
            self.restored.append(agent_id)
            return agent_id in self._agents

    worker = SimpleNamespace(project_indexes={})
    view = _AgentView()
    window = SimpleNamespace(
        _agent_scan_worker=worker,
        _agent_view=view,
        _collect_project_learning_states=lambda _agents: {},
        _sync_resume_course_entry=lambda: None,
        _reset_agent_overview_scroll=lambda: None,
    )
    monkeypatch.setattr(
        main_window,
        "schedule_owned_callback",
        lambda *_args, **_kwargs: None,
    )

    MainWindow._on_agents_discovered(
        window,
        [AgentInfo(id="codex", name="Codex", icon_path=None)],
        worker,
    )

    assert view.restored == ["codex"]


def test_agent_refresh_failure_preserves_last_good_result() -> None:
    from debrief.ui.main_window import MainWindow

    class _AgentView:
        def __init__(self) -> None:
            self.set_calls = []

        def set_agents(self, agents) -> None:
            self.set_calls.append(agents)

    status = SimpleNamespace(text="", setText=lambda text: setattr(status, "text", text))
    worker = object()
    view = _AgentView()
    window = SimpleNamespace(
        _agent_scan_worker=worker,
        _agent_scan_completed=True,
        _agent_view=view,
        _status_label=status,
    )

    MainWindow._on_agent_scan_failed(window, "temporary read failure", worker)

    assert view.set_calls == []
    assert "已保留上一次扫描结果" in status.text


def test_first_agent_scan_failure_exposes_retryable_error_state() -> None:
    from debrief.ui.main_window import MainWindow

    class _AgentView:
        def __init__(self) -> None:
            self.scan_failures = 0

        def show_scan_failure(self) -> None:
            self.scan_failures += 1

    status = SimpleNamespace(text="", setText=lambda text: setattr(status, "text", text))
    worker = object()
    view = _AgentView()
    window = SimpleNamespace(
        _agent_scan_worker=worker,
        _agent_scan_completed=False,
        _agent_view=view,
        _status_label=status,
    )

    MainWindow._on_agent_scan_failed(window, "permission denied", worker)

    assert view.scan_failures == 1
    assert "扫描失败" in status.text
    assert "选择项目文件夹" in status.text


def test_opening_project_memory_requests_fresh_agent_discovery() -> None:
    from debrief.ui.main_window import MainWindow

    class _AgentView:
        _agents = {}

        def show_overview(self) -> None:
            pass

    class _ScrollBar:
        def setValue(self, _value: int) -> None:  # noqa: N802 - Qt compatibility
            pass

    class _AgentPage:
        def verticalScrollBar(self) -> _ScrollBar:  # noqa: N802 - Qt compatibility
            return _ScrollBar()

    refreshes = []
    window = SimpleNamespace(
        _agent_view=_AgentView(),
        _agent_page=_AgentPage(),
        _agent_scan_completed=True,
        _collect_project_learning_states=lambda _agents: {},
        _sync_resume_course_entry=lambda: None,
        _status_label=SimpleNamespace(setText=lambda _text: None),
        _show_page=lambda _page: None,
        _refresh_agents=lambda: refreshes.append(True),
    )

    MainWindow._show_agent_view(window)

    assert refreshes == [True]


def test_project_memory_entry_uses_persisted_course_status(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from types import SimpleNamespace

    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo, AgentProject
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec, save_curriculum
    from debrief.ui.main_window import MainWindow

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-21T00:00:00",
        skeleton=[
            LessonSpec(id="one", title="项目入口", status="current"),
            LessonSpec(id="two", title="调用顺序"),
        ],
    ))
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="one",
        part=1,
        state="observing",
        micro_goal="找到变化位置",
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="two",
        part=1,
        state="locked-risk",
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="stale_old_route",
        part=1,
        state="archived",
    )
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id="one",
        beat="waiting_model_grade",
    )
    agents = [AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project),
                name="project",
                last_active="2026-07-21T00:00:00",
            )
        ],
    )]

    try:
        owner = SimpleNamespace(_db=db)
        status = MainWindow._collect_project_learning_states(
            owner,
            agents,
        )[str(project)]
        assert status["phase"] == "waiting_model"
        assert status["action_label"] == "继续第 1 关"
        assert status["status_label"] == "关卡待生成"
        assert status["detail"] == "第 1/2 关 · 路线已保留，当前关卡待生成"
        assert status["answer_saved"] is False
    finally:
        db.close()


def test_project_memory_names_api_key_recovery_instead_of_waiting_model() -> None:
    from debrief.ui.main_window import MainWindow

    owner = SimpleNamespace(
        _cfg=SimpleNamespace(
            api_key_recovery_message=lambda: (
                "旧版安全槽位无法由当前版本读取，请重新验证 API Key。"
            )
        )
    )
    status = MainWindow._course_status_with_model_recovery(
        owner,
        {
            "phase": "waiting_model",
            "action_label": "继续第 1 关",
            "status_label": "等待模型",
            "detail": "第 1/5 关 · 答案已保存",
            "position": 1,
            "total": 5,
            "lesson_cached": True,
            "answer_saved": True,
        },
    )

    assert status["phase"] == "waiting_model"
    assert status["action_label"] == "继续第 1 关"
    assert status["status_label"] == "API Key 待验证"
    assert status["detail"] == "第 1/5 关 · 答案已保存，不会丢失"
    assert status["model_recovery_required"] is True


def test_project_memory_does_not_claim_an_uncached_answer_is_saved() -> None:
    from debrief.ui.main_window import MainWindow

    owner = SimpleNamespace(
        _cfg=SimpleNamespace(
            api_key_recovery_message=lambda: (
                "旧版安全槽位无法由当前版本读取，请重新验证 API Key。"
            )
        )
    )
    status = MainWindow._course_status_with_model_recovery(
        owner,
        {
            "phase": "waiting_model",
            "action_label": "继续第 1 关",
            "status_label": "关卡待生成",
            "detail": "第 1/14 关 · 路线已保留，当前关卡待生成",
            "position": 1,
            "total": 14,
            "lesson_cached": False,
            "answer_saved": False,
        },
    )

    assert status["status_label"] == "API Key 待验证"
    assert status["detail"] == "第 1/14 关 · 路线已保留，当前关卡待生成"
    assert "答案已保存" not in status["detail"]


def test_project_memory_names_changed_source_instead_of_missing_course(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from types import SimpleNamespace

    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo, AgentProject
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        save_curriculum,
    )
    from debrief.ui.main_window import MainWindow

    project = tmp_path / "project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("print('before')\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(
                id="one",
                title="项目入口",
                status="current",
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    ))
    source.write_text("print('after')\n", encoding="utf-8")
    agents = [AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project),
                name="project",
                last_active="2026-07-24T00:00:00",
            )
        ],
    )]

    try:
        owner = SimpleNamespace(_db=db)
        status = MainWindow._collect_project_learning_states(owner, agents)[str(project)]
        assert status["phase"] == "source_changed"
        assert status["action_label"] == "更新课程"
        assert status["status_label"] == "代码已更新"
        assert status["detail"] == "1 个课程证据文件已变化 · 学习进度会保留"
        assert status["source_change_count"] == 1
    finally:
        db.close()


def test_project_memory_names_prompt_upgrade_instead_of_missing_course(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from types import SimpleNamespace

    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo, AgentProject
    from debrief.engine.curriculum_planner import (
        CURRICULUM_PROMPT_VERSION,
        Curriculum,
        LessonSpec,
        save_curriculum,
    )
    from debrief.ui.main_window import MainWindow

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-27T00:00:00",
        prompt_version=CURRICULUM_PROMPT_VERSION - 1,
        skeleton=[
            LessonSpec(id=f"lesson-{index}", title=f"第 {index} 关")
            for index in range(1, 15)
        ],
    ))
    agents = [AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[AgentProject(
            path=str(project),
            name="project",
            last_active="2026-07-27T00:00:00",
        )],
    )]

    try:
        owner = SimpleNamespace(_db=db)
        status = MainWindow._collect_project_learning_states(owner, agents)[str(project)]
        assert status["phase"] == "prompt_upgrade"
        assert status["action_label"] == "更新课程"
        assert status["status_label"] == "课程待更新"
        assert status["detail"] == (
            "14 关课程和学习进度已保留 · 打开后按新版教学标准更新"
        )
        assert status["total"] == 14
    finally:
        db.close()


def test_project_memory_ignores_course_cache_owned_by_reused_project_id(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from types import SimpleNamespace

    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo, AgentProject
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec, save_curriculum
    from debrief.ui.main_window import MainWindow

    project = tmp_path / "current-project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "current-project")
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "unrelated-old-project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="old", title="不应显示的课程", status="completed")],
    ))
    agents = [AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[AgentProject(
            path=str(project),
            name="current-project",
            last_active="2026-07-22T00:00:00",
        )],
    )]

    try:
        owner = SimpleNamespace(_db=db)
        status = MainWindow._collect_project_learning_states(owner, agents)[str(project)]
        assert status["phase"] == "new"
        assert status["status_label"] == "尚未生成"
        assert status["action_label"] == "生成课程"
    finally:
        db.close()


def test_main_window_resyncs_shell_motion_after_becoming_visible(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QShowEvent
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )

    try:
        window.showEvent(QShowEvent())
        assert window._shell_motion_sync_timer.isActive()
    finally:
        window.close()
        assert not window._shell_motion_sync_timer.isActive()


def test_course_checkpoint_runtime_is_persisted_through_main_window(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    saved: list[tuple[tuple, dict]] = []
    record_exercise_attempt = db.record_exercise_attempt
    monkeypatch.setattr(
        db,
        "record_exercise_attempt",
        lambda *args, **kwargs: (
            saved.append((args, kwargs))
            or record_exercise_attempt(*args, **kwargs)
        ),
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)

    try:
        project = tmp_path / "project"
        project.mkdir()
        window._project_id = db.upsert_project(str(project), "project")
        window._project_root = project
        window._curriculum = Curriculum(
            project_id=window._project_id,
            project_path=str(project),
            generated_at="2026-07-20T00:00:00",
            skeleton=[LessonSpec(id="lesson-1", title="输出")],
            details={
                "lesson-1": LessonDetail(
                    exercises=[Exercise(code="print(4)", expected_output="4")]
                )
            },
        )
        window._curriculum_ctrl.on_exercise_runtime_started("lesson-1#0")
        window._curriculum_ctrl.on_exercise_runtime_recorded(
            "lesson-1#0", "print(4)", "4\n", "", 0, 12
        )
        assert len(saved) == 1
        args, kwargs = saved[0]
        assert args == (
            None,
            "print(4)",
            "4\n",
            "",
            0,
            12,
        )
        assert kwargs["project_id"] == window._project_id
        assert kwargs["lesson_id"] == "lesson-1#0"
        session_id = window._current_session_id
        assert isinstance(session_id, int)
        session = db._conn.execute(
            "SELECT project_id FROM session WHERE id = ?",
            (session_id,),
        ).fetchone()
        assert session is not None
        assert int(session["project_id"]) == window._project_id
        assert window._current_session_id == session_id
        attempts = db.list_exercise_attempts_for_project(window._project_id)
        assert len(attempts) == 1
        assert attempts[0]["session_id"] == session_id
        assert attempts[0]["project_id"] == window._project_id
        assert attempts[0]["lesson_id"] == "lesson-1#0"
        assert attempts[0]["code"] == "print(4)"
    finally:
        window.close()


def test_course_checkpoint_runtime_reports_database_failure_without_orphan_session(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)

    try:
        project = tmp_path / "project"
        project.mkdir()
        window._project_id = db.upsert_project(str(project), "project")
        window._project_root = project

        def fail_receipt(*_args, **_kwargs):
            raise sqlite3.OperationalError("disk full")

        monkeypatch.setattr(db, "record_exercise_attempt", fail_receipt)

        persisted = window._on_exercise_finished(
            "print(4)", "4\n", "", 0, 12, "lesson-1#0"
        )
        session_count = db._conn.execute(
            "SELECT COUNT(*) FROM session WHERE project_id = ?",
            (window._project_id,),
        ).fetchone()[0]
    finally:
        window.close()

    assert persisted is False
    assert window._current_session_id is None
    assert session_count == 0


def test_freeform_exercise_result_is_discarded_after_project_switch() -> None:
    from types import SimpleNamespace

    from debrief.ui.main_window import MainWindow

    persisted: list[tuple] = []
    window = SimpleNamespace(
        _project_epoch=7,
        _project_id=11,
        _current_session_id=23,
        _current_ctx=None,
        _freeform_exercise_owner=None,
        _persist_exercise_attempt=lambda *args, **_kwargs: persisted.append(args),
    )

    MainWindow._on_freeform_exercise_started(window, "print(4)")
    window._project_epoch = 8
    window._project_id = 12
    MainWindow._on_freeform_exercise_finished(
        window, "print(4)", "4\n", "", 0, 12
    )

    assert persisted == []
    assert window._freeform_exercise_owner is None


def test_freeform_exercise_result_uses_its_starting_session() -> None:
    from types import SimpleNamespace

    from debrief.ui.main_window import MainWindow

    persisted: list[tuple] = []
    window = SimpleNamespace(
        _project_epoch=7,
        _project_id=11,
        _current_session_id=23,
        _current_ctx=None,
        _freeform_exercise_owner=None,
        _persist_exercise_attempt=lambda *args, **_kwargs: persisted.append(args),
    )

    MainWindow._on_freeform_exercise_started(window, "print(4)")
    window._current_session_id = 24
    MainWindow._on_freeform_exercise_finished(
        window, "print(4)", "4\n", "", 0, 12
    )

    assert persisted == [(23, "print(4)", "4\n", "", 0, 12, 11)]


def test_freeform_exercise_result_keeps_its_starting_code_location() -> None:
    from types import SimpleNamespace

    from debrief.ui.main_window import MainWindow
    from debrief.util.line_context import LineContext

    persisted: list[tuple[tuple, dict]] = []
    window = SimpleNamespace(
        _project_epoch=7,
        _project_id=11,
        _current_session_id=23,
        _current_ctx=LineContext("src/first.py", 7, "print(4)"),
        _freeform_exercise_owner=None,
        _persist_exercise_attempt=(
            lambda *args, **kwargs: persisted.append((args, kwargs))
        ),
    )

    MainWindow._on_freeform_exercise_started(window, "print(4)")
    window._current_ctx = LineContext("src/second.py", 19, "print(5)")
    MainWindow._on_freeform_exercise_finished(
        window, "print(4)", "4\n", "", 0, 12
    )

    assert persisted == [
        (
            (23, "print(4)", "4\n", "", 0, 12, 11),
            {"file_path": "src/first.py", "line": 7},
        )
    ]


def test_freeform_exercise_does_not_claim_a_location_selected_after_start() -> None:
    from types import SimpleNamespace

    from debrief.ui.main_window import MainWindow
    from debrief.util.line_context import LineContext

    persisted: list[dict] = []
    window = SimpleNamespace(
        _project_epoch=7,
        _project_id=11,
        _current_session_id=23,
        _current_ctx=None,
        _freeform_exercise_owner=None,
        _persist_exercise_attempt=(
            lambda *_args, **kwargs: persisted.append(kwargs)
        ),
    )

    MainWindow._on_freeform_exercise_started(window, "print(4)")
    window._current_ctx = LineContext("src/later.py", 21, "print(5)")
    MainWindow._on_freeform_exercise_finished(
        window, "print(4)", "4\n", "", 0, 12
    )

    assert persisted == [{"file_path": None, "line": None}]


def test_agent_scan_resets_overview_scroll_without_moving_agent_detail(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.agent_discovery import AgentInfo
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window._agent_view.set_agents(
        [AgentInfo(id="codex", name="Codex", icon_path=None, projects=[])]
    )
    app.processEvents()

    try:
        outer = window._agent_page.verticalScrollBar()
        inner = window._agent_view._source_scroller.verticalScrollBar()
        outer.setRange(0, 200)
        inner.setRange(0, 300)
        outer.setValue(120)
        inner.setValue(180)

        window._reset_agent_overview_scroll()
        assert outer.value() == 0
        assert inner.value() == 0

        window._agent_view.open_agent("codex")
        outer.setValue(80)
        window._reset_agent_overview_scroll()
        assert outer.value() == 80
    finally:
        window.close()


def test_agent_status_distinguishes_unlinked_records_from_no_usage(monkeypatch) -> None:
    from debrief.engine.agent_discovery import AgentInfo
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(
        "debrief.ui.main_window.schedule_owned_callback",
        lambda *_args, **_kwargs: None,
    )

    class _Status:
        text = ""

        def setText(self, text: str) -> None:  # noqa: N802 - Qt compatibility
            self.text = text

    status = _Status()
    window = type(
        "Window",
        (),
        {
            "_agent_view": type(
                "AgentView",
                (),
                {
                    "_agents": {
                        "hermes": AgentInfo(
                            id="hermes",
                            name="Hermes",
                            icon_path=None,
                            has_local_records=True,
                        ),
                        "gemini_cli": AgentInfo(
                            id="gemini_cli",
                            name="Gemini CLI",
                            icon_path=None,
                        ),
                    }
                },
            )(),
            "_status_label": status,
        },
    )()

    MainWindow._on_agent_opened(window, "hermes", "Hermes")
    assert "已发现本地开发记录" in status.text
    assert "暂未关联到有效项目" in status.text

    MainWindow._on_agent_opened(window, "gemini_cli", "Gemini CLI")
    assert "未发现本地开发记录" in status.text


def test_main_window_refuses_to_close_until_workers_stop() -> None:
    from debrief.ui.main_window import MainWindow

    class _Status:
        def __init__(self) -> None:
            self.text = ""

        def setText(self, text: str) -> None:  # noqa: N802 - Qt compatibility
            self.text = text

    class _Event:
        ignored = False

        def ignore(self) -> None:
            self.ignored = True

    window = type("Window", (), {"_closing": False, "_status_label": _Status()})()
    window.shutdown_startup_workers = lambda: False
    event = _Event()

    MainWindow.closeEvent(window, event)

    assert event.ignored
    assert not window._closing
    assert "安全退出" in window._status_label.text


def test_empty_agent_folder_button_uses_the_normal_import_path(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication, QFileDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    project = tmp_path / "chosen-project"
    project.mkdir()
    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(
        QFileDialog,
        "getExistingDirectory",
        lambda *_args, **_kwargs: str(project),
    )

    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    imported: list[Path] = []
    window._import_ctrl.import_project = imported.append

    try:
        window._agent_view._empty_state._browse.click()
        app.processEvents()
        assert imported == [project]
    finally:
        window.close()


def test_main_window_shutdown_uses_one_total_wait_budget(monkeypatch) -> None:
    from debrief.ui import main_window

    class _Worker:
        def __init__(self) -> None:
            self.wait_calls = []

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return True

        def requestInterruption(self) -> None:  # noqa: N802 - Qt compatibility
            pass

        def wait(self, wait_ms: int) -> bool:
            self.wait_calls.append(wait_ms)
            return False

    first = _Worker()
    second = _Worker()
    window = type("Window", (), {
        "_agent_scan_worker": first,
        "_tagline_worker": second,
        "_import_worker": None,
        "_debt_worker": None,
        "_curriculum_worker": None,
        "_lesson_workers": {},
        "_grade_workers": {},
        "_curriculum_ctrl": type("Controller", (), {"_retry_workers": {}})(),
    })()
    ticks = iter((0.0, 0.0, 0.06))
    monkeypatch.setattr(main_window.time, "monotonic", lambda: next(ticks))

    assert not main_window.MainWindow.shutdown_startup_workers(window, wait_ms=100)
    assert first.wait_calls == [100]
    assert second.wait_calls == [40]


def test_tagline_refresh_is_bounded_to_one_small_startup_batch(monkeypatch) -> None:
    from debrief.ui import main_window

    class _Signal:
        def connect(self, _callback) -> None:
            pass

    class _Worker:
        def __init__(self, _router, paths: list[str]) -> None:
            self.paths = paths
            self.one_done = _Signal()
            self.started = False

        def start(self) -> None:
            self.started = True

    paths = [f"/project/{index}" for index in range(7)]
    window = type(
        "Window",
        (),
        {
            "_project_id": None,
            "_import_ctrl": type("Controller", (), {"_pending_import_root": None})(),
            "_tagline_worker": None,
            "_agent_view": type(
                "AgentView", (), {"all_project_paths": lambda self: paths}
            )(),
            "_cfg": object(),
            "_router": object(),
            "_on_tagline_done": lambda self, path, tagline: None,
        },
    )()
    monkeypatch.setattr(main_window.project_namer, "load_cache", lambda: {})
    monkeypatch.setattr(main_window, "has_model_credentials", lambda *_args: True)
    monkeypatch.setattr(main_window, "TaglineWorker", _Worker)

    main_window.MainWindow._kick_off_tagline_worker(window)

    assert window._tagline_worker.paths == paths[:3]
    assert window._tagline_worker.started


def test_main_window_shutdown_includes_chat_and_exercise_tasks() -> None:
    from debrief.ui.main_window import MainWindow

    class _Task:
        def __init__(self) -> None:
            self.stop_requested = False
            self.wait_calls: list[int] = []

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            self.stop_requested = True

        def wait(self, wait_ms: int) -> bool:
            self.wait_calls.append(wait_ms)
            return True

    chat = _Task()
    exercise = _Task()
    curriculum_view = _Task()
    inline = _Task()
    chat_controller = type(
        "ChatController",
        (),
        {"_stop_inline_threads": lambda self: (inline,)},
    )()
    window = type(
        "Window",
        (),
        {
            "_agent_scan_worker": None,
            "_tagline_worker": None,
            "_import_worker": None,
            "_debt_worker": None,
            "_curriculum_worker": None,
            "_lesson_workers": {},
            "_grade_workers": {},
            "_curriculum_ctrl": type("Controller", (), {"_retry_workers": {}})(),
            "_chat_ctrl": chat_controller,
            "_chat_panel": chat,
            "_exercise": exercise,
            "_curriculum_view": curriculum_view,
        },
    )()

    assert MainWindow.shutdown_startup_workers(window, wait_ms=100)
    assert chat.stop_requested
    assert exercise.stop_requested
    assert inline.stop_requested
    assert chat.wait_calls
    assert exercise.wait_calls
    assert inline.wait_calls


def test_project_switch_retires_running_model_tasks_and_resets_controllers() -> None:
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

    class _Task:
        def __init__(self) -> None:
            self.stop_requested = False
            self.project_reset = False
            self.finished = _Signal()

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            self.stop_requested = True

        def reset_project_context(self) -> None:
            self.project_reset = True

    class _ChatTask(_Task):
        def __init__(self) -> None:
            super().__init__()
            self.retired_for_project = False

        def retire_for_project_change(self) -> bool:
            self.retired_for_project = True
            return True

    class _Controller:
        def __init__(self, retry, progress) -> None:
            self._retry_workers = {"lesson-1#0": retry}
            self._progress_workers = {"lesson-1#0:correct": progress}
            self.reset = False

        def reset_project_context(self) -> None:
            self.reset = True

    class _ChatController:
        def __init__(self) -> None:
            self.reset = False

        def reset_project_context(self) -> None:
            self.reset = True

    skeleton = _Task()
    debt = _Task()
    lesson = _Task()
    grade = _Task()
    retry = _Task()
    progress = _Task()
    daily = _Task()
    daily_extra = _Task()
    chat = _ChatTask()
    exercise = _Task()
    curriculum_view = _Task()
    curriculum_controller = _Controller(retry, progress)
    chat_controller = _ChatController()
    window = type(
        "Window",
        (),
        {
            "_project_epoch": 3,
            "_retired_project_workers": [],
            "_curriculum_worker": skeleton,
            "_debt_worker": debt,
            "_last_daily_worker": daily,
            "_daily_workers": {daily, daily_extra},
            "_daily_workers_by_key": {
                (1, "2026-07-20"): daily,
                (1, "2026-07-21"): daily_extra,
            },
            "_lesson_workers": {"lesson-1": lesson},
            "_grade_workers": {"lesson-1#0": grade},
            "_curriculum_ctrl": curriculum_controller,
            "_chat_ctrl": chat_controller,
            "_chat_panel": chat,
            "_exercise": exercise,
            "_curriculum_view": curriculum_view,
            "_current_lesson_id": "lesson-1",
            "_prune_retired_project_workers": lambda self: None,
        },
    )()

    MainWindow._retire_project_tasks(window)

    assert window._project_epoch == 4
    assert all(
        task.stop_requested
        for task in (
            skeleton,
            debt,
            daily,
            daily_extra,
            lesson,
            grade,
            retry,
            progress,
        )
    )
    assert chat.retired_for_project and not chat.stop_requested
    assert exercise.stop_requested and curriculum_view.stop_requested
    assert curriculum_view.project_reset
    assert window._curriculum_worker is None
    assert window._debt_worker is None
    assert window._last_daily_worker is None
    assert window._daily_workers == set()
    assert window._daily_workers_by_key == {}
    assert window._lesson_workers == {}
    assert window._grade_workers == {}
    assert curriculum_controller._retry_workers == {}
    assert curriculum_controller._progress_workers == {}
    assert curriculum_controller.reset
    assert chat_controller.reset
    assert window._current_lesson_id is None
    assert set(window._retired_project_workers) == {
        skeleton,
        debt,
        daily,
        daily_extra,
        lesson,
        grade,
        retry,
        progress,
    }


def test_model_switch_retires_old_course_tasks_and_resumes_visible_grade() -> None:
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

    class _Task:
        def __init__(self, *, answer: str = "", user_facing: bool = True) -> None:
            self._answer = answer
            self._user_facing = user_facing
            self._debrief_request_pending = True
            self.stop_requested = False
            self.finished = _Signal()

        def isFinished(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return False

        def request_stop(self) -> None:
            self.stop_requested = True

    class _ChatPanel:
        def __init__(self) -> None:
            self.retired = False

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def retire_for_model_change(self) -> None:
            self.retired = True

    class _ChatController:
        def __init__(self) -> None:
            self.retired = False

        def retire_model_context(self) -> None:
            self.retired = True

    lesson = _Task()
    prefetch = _Task(user_facing=False)
    grade = _Task(answer="42")
    second_grade = _Task(answer="24")
    retry = _Task()
    progress = _Task()
    debt = _Task()
    daily = _Task()
    daily_extra = _Task()
    chat_panel = _ChatPanel()
    chat_controller = _ChatController()
    controller = type(
        "Controller",
        (),
        {
            "_retry_workers": {"lesson-1#0": retry},
            "_progress_workers": {"lesson-1#0:correct": progress},
            "_pending_model_skeleton": False,
            "_pending_model_submission": None,
            "_pending_model_submissions": {},
            "_pending_model_retry_key": None,
            "_pending_model_lesson_id": None,
            "_remember_pending_model_submission": (
                lambda self, key, answer: (
                    self._pending_model_submissions.__setitem__(key, answer),
                    setattr(
                        self,
                        "_pending_model_submission",
                        self._pending_model_submission or (key, answer),
                    ),
                )
            ),
            "_persist_waiting_model_submission": lambda self, lesson_id, index: None,
        },
    )()
    window = type(
        "Window",
        (),
        {
            "_curriculum_ctrl": controller,
            "_chat_panel": chat_panel,
            "_chat_ctrl": chat_controller,
            "_curriculum_worker": None,
            "_debt_worker": debt,
            "_last_daily_worker": daily,
            "_daily_workers": {daily, daily_extra},
            "_daily_workers_by_key": {
                (1, "2026-07-20"): daily,
                (1, "2026-07-21"): daily_extra,
            },
            "_lesson_workers": {"lesson-1": lesson, "lesson-2": prefetch},
            "_grade_workers": {
                "lesson-1#0": grade,
                "lesson-2#1": second_grade,
            },
            "_retired_project_workers": [],
            "_prune_retired_project_workers": lambda self: None,
        },
    )()

    assert MainWindow._retire_course_tasks_for_model_change(window)

    assert controller._pending_model_submission == ("lesson-1#0", "42")
    assert controller._pending_model_submissions == {
        "lesson-1#0": "42",
        "lesson-2#1": "24",
    }
    assert controller._pending_model_lesson_id == "lesson-1"
    assert chat_panel.retired
    assert chat_controller.retired
    assert all(
        task.stop_requested
        for task in (
            lesson,
            prefetch,
            grade,
            second_grade,
            retry,
            debt,
            daily,
            daily_extra,
        )
    )
    assert window._debt_worker is None
    assert window._last_daily_worker is None
    assert window._daily_workers == set()
    assert window._daily_workers_by_key == {}
    assert window._lesson_workers == {}
    assert window._grade_workers == {}
    assert controller._retry_workers == {}
    assert controller._progress_workers == {"lesson-1#0:correct": progress}
    assert not progress.stop_requested
    assert set(window._retired_project_workers) == {
        lesson,
        prefetch,
        grade,
        second_grade,
        retry,
        debt,
        daily,
        daily_extra,
    }


def test_main_window_shutdown_stops_a_running_import_qthread(monkeypatch, tmp_path) -> None:
    from debrief.app import workers
    from debrief.ui.main_window import MainWindow

    entered_scan = threading.Event()
    worker = workers.ImportWorker(tmp_path, object())

    def wait_for_interruption(_root):
        entered_scan.set()
        while not worker.isInterruptionRequested():
            time.sleep(0.001)
        return []

    monkeypatch.setattr(workers.project_scanner, "list_code_files", wait_for_interruption)
    window = type(
        "Window",
        (),
        {
            "_agent_scan_worker": None,
            "_tagline_worker": None,
            "_import_worker": worker,
            "_debt_worker": None,
            "_curriculum_worker": None,
            "_lesson_workers": {},
            "_grade_workers": {},
            "_curriculum_ctrl": type("Controller", (), {"_retry_workers": {}})(),
        },
    )()

    worker.start()
    assert entered_scan.wait(1)
    assert MainWindow.shutdown_startup_workers(window, wait_ms=1000)
    assert not worker.isRunning()


def test_main_window_mounts_learning_pulse(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.learning_progress import record_grade
    from debrief.ui.home_widget import HomeWidget
    from debrief.ui.main_window import MainWindow
    from debrief.ui.shell_status_rail import ShellStatusFloor, ShellStatusRail

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    record_grade(db, project_id=project_id, lesson_key="lesson-1#0", grade="correct")
    db.upsert_user_concept_v3("函数入口", 3, source_project_id=project_id)
    db.upsert_user_concept_v3("异步等待", 2, source_project_id=project_id)
    db.schedule_concept_review(
        project_id,
        "异步等待",
        2,
        practiced_at="2026-01-01T09:00:00",
    )
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert window._home_widget is not None
        assert window._home_widget.accessibleName() == "学习进度脉冲"
        assert isinstance(window._shell_floor, ShellStatusFloor)
        assert window._shell_floor.accessibleName() == "debrief 底部源场"
        assert window._shell_floor.maximumHeight() <= 28
        assert window._shell_floor.uses_quiet_system_chrome()
        assert isinstance(window._shell_status, ShellStatusRail)
        assert window._shell_status.maximumHeight() <= 26
        assert window._shell_status.uses_twinkling_star_specks()
        assert window._shell_status.uses_rotating_wire_geometry()
        assert window._shell_status.uses_quiet_status_footer()
        assert window._shell_status.uses_quiet_system_chrome()
        assert window._shell_floor.findChild(HomeWidget) is window._home_widget
        assert window._total_xp == 10
        assert window._home_widget._xp_label.text() == "10 XP"
        assert window._home_widget._detail_label.text() == "1 掌握 · 1 待复习"
        assert "1 掌握 · 1 待复习" in window._home_widget.accessibleDescription()

        window._home_widget.update_state(210)
        assert window._home_widget._rank_label.text() == "7 kyu"
    finally:
        window.close()


def test_main_window_mounts_app_navigation_rail(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QScrollArea, QSizePolicy

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.app_navigation_rail import AppNavigationRail
    from debrief.ui.main_window import MainWindow, _AppShellRoot
    from debrief.ui.shell_command_rail import ShellCommandRail
    from debrief.util.line_context import LineContext

    class PaintProbe(QObject):
        def __init__(self):
            super().__init__()
            self.count = 0

        def eventFilter(self, watched, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Type.Paint:
                self.count += 1
            return super().eventFilter(watched, event)

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(cfg, db)
    window.show()
    app.processEvents()

    try:
        assert window._app_nav is not None
        assert window._app_nav.accessibleName() == "debrief 主导航"
        assert isinstance(window._agent_page, QScrollArea)
        assert window._agent_page.accessibleName() == "项目记忆页面"
        assert "可上下滚动" in window._agent_page.accessibleDescription()
        assert window._agent_page.widget() is window._agent_view
        assert window._agent_page.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert window._agent_page.verticalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAsNeeded
        assert window._stack.currentWidget() is window._agent_page
        assert window.height() <= 900
        assert window._agent_page.verticalScrollBar().maximum() > 0
        assert window._stack.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Ignored
        assert isinstance(window._shell_root, _AppShellRoot)
        assert window._shell_root._scene_key == "agent"
        assert window._shell_root.uses_preserved_agent_homepage_canvas()
        assert window._shell_root.uses_reference_site_digital_backdrop()
        assert window._shell_root.uses_nothing_pixel_code_texture()
        assert window._shell_root.uses_vercel_particle_network()
        assert window._shell_root.uses_endel_breathing_lumen()
        assert window._shell_root.uses_neuralink_laboratory_restraint()
        assert window._shell_root.uses_application_activity_motion_gate()
        assert window._shell_root.ambient_refresh_interval_ms() == 3000
        assert not window._shell_root._timer.isActive()
        assert isinstance(window._shell_commands, ShellCommandRail)
        assert window._shell_commands.accessibleName() == "debrief 顶部命令源线"
        assert not window._shell_commands.uses_source_ports()
        assert not window._shell_commands.uses_source_command_runway()
        assert not window._shell_commands.uses_command_dock_light_path()
        assert window._shell_commands.uses_spacious_command_nodes()
        assert not window._shell_commands.uses_micro_scene_accents()
        assert not window._shell_commands.uses_twinkling_star_specks()
        assert not window._shell_commands.uses_rotating_wire_geometry()
        assert window._shell_commands.uses_quiet_system_chrome()
        assert not window._app_nav.uses_twinkling_star_specks()
        assert not window._app_nav.uses_rotating_wire_geometry()
        assert window._app_nav.uses_active_cold_light_point()
        assert window._app_nav.uses_breathable_route_dock()
        assert window._shell_root.findChild(AppNavigationRail) is window._app_nav
        assert window._shell_root.findChild(ShellCommandRail) is window._shell_commands
        assert window._app_nav._buttons["agent"].isChecked()

        window._agent_view._scene_stack.setCurrentWidget(
            window._agent_view._detail_scene
        )
        assert (
            window._agent_view._scene_stack.currentWidget()
            is window._agent_view._detail_scene
        )
        window._on_navigation_selected("split")
        assert window._status_label.text() == "先在项目记忆中选择 Agent 项目，再进入项目页面。"
        assert window._stack.currentWidget() is window._agent_page
        assert window._app_nav._buttons["agent"].isChecked()
        assert (
            window._agent_view._scene_stack.currentWidget()
            is window._agent_view._overview_scene
        )

        project = tmp_path / "demo-project"
        project.mkdir()
        (project / "main.py").write_text("value = 1\n", encoding="utf-8")
        window._project_root = project
        window._project_id = 1
        window._on_navigation_selected("split")
        assert window._stack.currentWidget() is window._split_view
        assert window._app_nav._buttons["split"].isChecked()
        assert window._evidence_tools.uses_exclusive_workspaces()
        assert window._evidence_tools._buttons["review"].toolTip() == "查看项目代码与逐行复盘"
        assert window._evidence_tools._buttons["practice"].toolTip() == "跳到练习验证台"
        assert window._evidence_tools._buttons["concepts"].toolTip() == "跳到当前项目的概念索引"
        assert window._active_evidence_tool == "review"
        assert window._evidence_tools._buttons["review"].isChecked()
        assert len(window._evidence_content.accessible_sections()) == 1
        assert window._evidence_content.current_workspace() is window._evidence_primary_workspace
        assert window._evidence_primary_workspace.accessibleName() == "代码证据与行级复盘工作区"
        assert window._evidence_primary_workspace.accessibleDescription()
        assert window._code_panel._tree.accessibleName() == "代码文件证据树"
        assert window._code_panel._code.accessibleName() == "代码证据阅读器"
        assert window._chat_panel._input.accessibleName() == "代码证据复盘输入框"
        assert window._chat_panel._send_btn.accessibleName() == "发送复盘线索"
        assert window._chat_panel._quick_btn.accessibleName().startswith("复盘")
        assert "行" in window._chat_panel._quick_btn.accessibleName()

        command_paint = PaintProbe()
        nav_paint = PaintProbe()
        window._shell_commands.installEventFilter(command_paint)
        window._app_nav.installEventFilter(nav_paint)
        with monkeypatch.context() as paint_patch:
            paint_patch.setattr(
                window._shell_commands,
                "repaint",
                lambda: (_ for _ in ()).throw(
                    AssertionError("page switch must not force synchronous shell repaint")
                ),
            )
            window._show_page(window._agent_page, duration_ms=0)
            window._show_page(window._split_view, duration_ms=0)
        app.processEvents()
        QTest.qWait(120)
        assert command_paint.count >= 2
        assert nav_paint.count >= 2
        assert window._app_nav.isVisible()

        shell_repaints: list[bool] = []
        repaint_shell_chrome = window._repaint_shell_chrome

        def track_shell_repaint() -> None:
            shell_repaints.append(True)
            repaint_shell_chrome()

        monkeypatch.setattr(window, "_repaint_shell_chrome", track_shell_repaint)
        window._show_page(window._agent_page, duration_ms=0)
        shell_repaints.clear()
        window._show_page(window._split_view, duration_ms=24)
        QTest.qWait(80)
        app.processEvents()
        assert len(shell_repaints) >= 2

        command_paint.count = 0
        nav_paint.count = 0
        window._current_ctx = LineContext(
            file_rel="src/app.ts",
            line=1,
            line_text="console.log(42)",
        )
        window._evidence_tools._buttons["practice"].click()
        app.processEvents()
        QTest.qWait(120)
        assert window._active_evidence_tool == "practice"
        assert window._evidence_content.accessible_sections() == (window._exercise,)
        assert window._evidence_content.current_workspace() is window._exercise
        assert window._exercise._language_name == "TypeScript"
        assert window._exercise._runtime_contract.text().startswith("TYPESCRIPT")
        assert command_paint.count >= 1
        assert nav_paint.count >= 1

        window._evidence_tools._buttons["concepts"].click()
        app.processEvents()
        assert window._active_evidence_tool == "concepts"
        assert window._evidence_content.accessible_sections() == (window._concept_panel,)
        assert window._evidence_content.current_workspace() is window._concept_panel

        window._evidence_tools._buttons["concepts"].click()
        app.processEvents()
        assert window._active_evidence_tool == "concepts"
        assert window._evidence_tools._buttons["concepts"].isChecked()
        assert len(window._evidence_content.accessible_sections()) == 1

        # macOS AX changes a checkable tool's checked state directly instead
        # of sending a normal mouse click. That path must open the same mode.
        window._evidence_tools._buttons["practice"].setChecked(True)
        app.processEvents()
        assert window._active_evidence_tool == "practice"
        assert window._evidence_content.accessible_sections() == (window._exercise,)
        assert window._evidence_content.current_workspace() is window._exercise

        window._evidence_tools._buttons["review"].click()
        app.processEvents()
        assert window._active_evidence_tool == "review"
        assert window._evidence_content.accessible_sections() == (
            window._evidence_primary_workspace,
        )
        assert window._evidence_content.current_workspace() is window._evidence_primary_workspace

        # macOS Accessibility invokes a checkable tool button through its
        # checked state, so the toggled path must route the real page too.
        window._app_nav._buttons["agent"].setChecked(True)
        app.processEvents()
        assert window._stack.currentWidget() is window._agent_page
        assert window._app_nav._buttons["agent"].isChecked()
    finally:
        window.close()


def test_quest_beat_transition_repaints_global_shell(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    repaints: list[bool] = []
    window._shell_chrome_repaint_timer.timeout.connect(lambda: repaints.append(True))
    shell_floor = window._shell_floor
    del window._shell_floor
    window._repaint_shell_chrome()
    window._shell_floor = shell_floor
    window.show()
    QTest.qWait(50)
    repaints.clear()

    try:
        updates: list[str] = []

        def reject_repaint() -> None:
            raise AssertionError("synchronous repaint")

        child = next(
            item
            for item in window._shell_commands.findChildren(QWidget)
            if item.isVisible()
        )
        monkeypatch.setattr(window._shell_commands, "repaint", reject_repaint)
        monkeypatch.setattr(child, "repaint", reject_repaint)
        monkeypatch.setattr(
            window._shell_commands,
            "update",
            lambda: updates.append("chrome"),
        )
        monkeypatch.setattr(child, "update", lambda: updates.append("child"))
        window._repaint_shell_chrome()
        assert updates == ["chrome", "child"]

        window._curriculum_view._beat_overlay.blocking_changed.emit(False)
        QTest.qWait(50)
        app.processEvents()
        assert repaints == [True]
    finally:
        window.close()


def test_code_replay_completion_repaints_global_shell(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    repaints: list[bool] = []
    window._shell_chrome_repaint_timer.timeout.connect(lambda: repaints.append(True))
    window.show()
    QTest.qWait(50)
    repaints.clear()

    try:
        window._chat_panel.assistant_finished.emit("复盘完成")
        QTest.qWait(50)
        app.processEvents()
        assert repaints == [True]
    finally:
        window.close()


def test_main_window_tracks_agent_memory_page_navigation(monkeypatch, tmp_path) -> None:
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
        window._agent_page.verticalScrollBar().setValue(
            window._agent_page.verticalScrollBar().maximum()
        )
        window._agent_view.agent_opened.emit("hermes", "Hermes")
        app.processEvents()
        assert window._agent_page.verticalScrollBar().value() == 0
        assert window._status_label.text() == "Hermes 本机扫描完成 · 未发现本地开发记录。"

        window._agent_view._scene_stack.setCurrentWidget(window._agent_view._detail_scene)
        window._show_agent_view()
        app.processEvents()
        assert window._agent_view._scene_stack.currentWidget() is window._agent_view._overview_scene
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
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("print('ready')\n", encoding="utf-8")
    window._project_id = db.upsert_project(str(project), project.name)
    window._project_root = project
    window.show()
    app.processEvents()

    try:
        window._show_split_view()
        window._evidence_tools._buttons["practice"].click()
        app.processEvents()
        assert window._active_evidence_tool == "practice"
        assert window._evidence_content.current_workspace() is window._exercise

        window._open_calendar()
        app.processEvents()

        assert window._calendar_panel is not None
        assert window._calendar_panel.accessibleName() == "复盘轨迹页面"
        assert window._stack.currentWidget() is window._calendar_panel
        assert window._shell_root._scene_key == "calendar"
        assert window._app_nav._buttons["calendar"].isChecked()
        assert not window._app_nav._buttons["agent"].isChecked()
        assert window._status_label.text() == (
            "还没有复盘轨迹。可以从这里开始第一次代码复盘。"
        )

        window._calendar_panel._empty_trail._start_replay.click()
        app.processEvents()

        assert window._stack.currentWidget() is window._split_view
        assert window._app_nav._buttons["split"].isChecked()
        assert window._active_evidence_tool == "review"
        assert window._evidence_tools._buttons["review"].isChecked()
        assert (
            window._evidence_content.current_workspace()
            is window._evidence_primary_workspace
        )
        assert window._code_panel.project_root() == project
        assert window._status_label.text() == (
            "已打开当前项目代码证据。选择一行，再点击右侧的复盘命令。"
        )
    finally:
        window.close()


def test_page_switch_notifies_native_accessibility(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
    from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget

    from debrief.ui.main_window import _notify_accessibility_page_change

    app = QApplication.instance() or QApplication([])
    stack = QStackedWidget()
    page = QWidget()
    page.setAccessibleName("概念账本页面")
    page.setAccessibleDescription("共 2 个概念，1 个已固化")
    stack.addWidget(page)
    events: list[tuple[object, QAccessible.Event, str]] = []

    monkeypatch.setattr(QAccessible, "isActive", lambda: True)
    monkeypatch.setattr(
        QAccessible,
        "updateAccessibility",
        lambda event: events.append((
            event.object(),
            event.type(),
            event.message() if isinstance(event, QAccessibleAnnouncementEvent) else "",
        )),
    )

    _notify_accessibility_page_change(stack, page, announce=True)

    assert events == [
        (stack, QAccessible.Event.PageChanged, ""),
        (page, QAccessible.Event.Announcement, "概念账本页面。共 2 个概念，1 个已固化"),
    ]

    events.clear()
    _notify_accessibility_page_change(stack, page, settled=True)
    assert events == [
        (page, QAccessible.Event.VisibleDataChanged, ""),
    ]


def test_main_window_pages_expose_complete_accessible_route(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()
    announcements: list[str] = []
    monkeypatch.setattr(QAccessible, "isActive", lambda: True)
    monkeypatch.setattr(
        QAccessible,
        "updateAccessibility",
        lambda event: announcements.append(event.message())
        if isinstance(event, QAccessibleAnnouncementEvent)
        else None,
    )

    routes = (
        (window._show_agent_view, "项目记忆页面"),
        (window._curriculum_ctrl.show_curriculum, "课程闯关页面"),
        (window._show_split_view, "代码证据页面"),
        (window._show_knowledge_tree, "概念账本页面"),
        (window._open_calendar, "复盘轨迹页面"),
    )
    try:
        for show_route, expected_name in routes:
            show_route()
            app.processEvents()
            page = window._stack.currentWidget()
            assert page.accessibleName() == expected_name
            assert page.accessibleDescription()
            assert page.focusPolicy() == Qt.FocusPolicy.StrongFocus
        page_announcements = [
            message.split("。", 1)[0]
            for message in announcements
            if message.endswith("页面。") or "页面。" in message
        ]
        assert page_announcements == [
            expected_name for _show_route, expected_name in routes
        ]
        assert any("证据" in message for message in announcements)
    finally:
        window.close()


def test_main_window_coalesces_rapid_page_work(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.knowledge_tree_view import KnowledgeTreeView
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    entrances: list[bool] = []
    monkeypatch.setattr(KnowledgeTreeView, "play_entrance", lambda self: entrances.append(True))
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()

    try:
        for _ in range(40):
            window._show_knowledge_tree()
        assert window._knowledge_entrance_timer.isActive()
        assert len(window._page_anims) <= 1

        tree = window._knowledge_tree_view
        window._show_agent_view()
        assert not window._knowledge_entrance_timer.isActive()
        assert tree.graphicsEffect() is None
        QTest.qWait(100)
        assert entrances == []

        for _ in range(40):
            window._show_knowledge_tree()
        QTest.qWait(100)
        assert entrances == [True]
        assert not window._knowledge_entrance_timer.isActive()
        assert len(window._page_anims) <= 1
    finally:
        window.close()


def test_project_transition_owns_import_motion_without_a_second_page_effect(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()

    try:
        window._project_transition.begin(tmp_path / "project")
        window._show_page(window._curriculum_view)

        assert window._stack.currentWidget() is window._curriculum_view
        assert window._curriculum_view.graphicsEffect() is None
        assert window._page_animation_effect is None

        window._project_transition.abort()
        window._show_page(window._split_view)
        assert window._split_view.graphicsEffect() is not None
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
        assert window._debt_banner._title.text() == "模型链路待接入"
        assert window._debt_banner.uses_debt_telemetry_rail()
        assert not window._debt_banner._action.isHidden()

        window._show_page(window._split_view, duration_ms=0)
        app.processEvents()
        assert window._debt_banner.isVisible()
    finally:
        window.close()


def test_main_window_reports_verified_database_recovery_without_blocking(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    db.recovered_from_backup = tmp_path / "debrief.db.recovery.bak"
    db.preserved_corrupt_database = tmp_path / "debrief.db.corrupt-20260723"
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window.show()
    app.processEvents()

    try:
        notice = window._database_recovery_notice
        assert notice is not None
        assert notice.isVisible()
        assert notice.uses_nonblocking_recovery_feedback()
        assert notice._title.text() == "学习记录已恢复"
        assert "原损坏数据库已安全保留" in notice._detail.text()
        assert "最近恢复点恢复" in window._status_label.text()
        assert "debrief.db.corrupt-20260723" in notice._detail.toolTip()

        QTest.mouseClick(notice._dismiss_button, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert notice.isHidden()
        assert window._stack.currentWidget() is window._agent_page
    finally:
        window.close()


def test_main_window_reports_unrecoverable_database_isolation_without_blocking(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    db.started_fresh_after_corruption = True
    db.preserved_corrupt_database = tmp_path / "debrief.db.corrupt-20260723"
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window.show()
    app.processEvents()

    try:
        notice = window._database_recovery_notice
        assert notice is not None
        assert notice.isVisible()
        assert notice._title.text() == "旧学习记录暂未恢复"
        assert "没有找到可用恢复点" in notice._detail.text()
        assert "安全隔离" in window._status_label.text()
        assert window._stack.currentWidget() is window._agent_page
    finally:
        window.close()


def test_main_window_uses_custom_shell_footer_instead_of_native_statusbar() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/main_window.py").read_text(encoding="utf-8")

    assert "ShellStatusFloor" in source
    assert "QStatusBar" not in source
    assert "setStatusBar" not in source
    assert "border-top: 1px solid" not in source


def test_shell_status_footer_exposes_the_full_elided_text_as_a_tooltip(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.shell_status_rail import ShellStatusRail

    app = QApplication.instance() or QApplication([])
    rail = ShellStatusRail()
    full_status = "已导入 debrief · 555 文件 · 1427 条 Agent 轨迹 · 3 个来源"

    rail.set_status(full_status)
    app.processEvents()

    assert rail.toolTip() == full_status
    assert full_status in rail.accessibleDescription()


def test_main_window_uses_custom_shell_commands_instead_of_native_menus() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/main_window.py").read_text(encoding="utf-8")

    assert "ShellCommandRail" in source
    assert "menuBar" not in source
    assert "addMenu" not in source
    assert "QAction" not in source


def test_main_window_uses_calm_page_transition() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/main_window.py").read_text(encoding="utf-8")

    assert "duration_ms: int = 220" in source
    assert "setOpacity(0.68)" in source
    assert "setStartValue(0.68)" in source
    assert "QEasingCurve.Type.OutQuart" in source


def test_shell_command_rail_emits_global_actions(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.shell_command_rail import ShellCommandRail

    app = QApplication.instance() or QApplication([])
    rail = ShellCommandRail()
    settings: list[bool] = []
    reimports: list[bool] = []
    models: list[bool] = []
    rail.settings_requested.connect(lambda: settings.append(True))
    rail.model_requested.connect(lambda: models.append(True))
    rail.reimport_requested.connect(lambda: reimports.append(True))
    rail.show()
    app.processEvents()

    try:
        assert rail.accessibleDescription() == (
            "全局命令: 打开设置, 打开选择复盘大模型页面, 选择项目后可重新扫描; "
            "视图切换使用底部 debrief 导航"
        )
        assert rail._model_btn.text() == "选择模型"
        assert rail._model_btn.toolTip() == "尚未选择复盘大模型"
        rail.set_model_state(
            model_name="DeepSeek V4 Pro",
            configured=True,
            ready=False,
        )
        assert rail._model_btn.text() == "重新连接模型"
        assert "DeepSeek V4 Pro 的配置已保留" in rail._model_btn.toolTip()
        assert "重新连接复盘大模型" in rail.accessibleDescription()
        rail.set_model_state(
            model_name="DeepSeek V4 Pro",
            configured=True,
            ready=False,
            consent_ready=True,
            credential_recovery=True,
        )
        assert rail._model_btn.text() == "验证 API Key"
        assert rail._model_btn.accessibleName() == "重新验证复盘大模型 API Key"
        assert "数据授权和课程进度均已保留" in rail._model_btn.toolTip()
        rail.set_model_state(
            model_name="DeepSeek V4 Pro",
            configured=True,
            ready=False,
            credential_ready=True,
            consent_ready=False,
        )
        assert rail._model_btn.text() == "确认数据授权"
        assert "API Key 已保留" in rail._model_btn.toolTip()
        rail.set_model_state(
            model_name="DeepSeek V4 Pro",
            configured=True,
            ready=True,
        )
        assert rail._model_btn.text() == "DeepSeek V4 Pro"
        assert rail._model_btn.accessibleName() == (
            "当前复盘模型 DeepSeek V4 Pro，点击更换"
        )
        assert rail._model_btn.toolTip() == (
            "DeepSeek V4 Pro 已配置；发起复盘时验证连接，点击可更换模型"
        )
        assert "已连接" not in rail._model_btn.accessibleDescription()
        rail.set_model_state()
        assert not rail._reimport_btn.isEnabled()
        assert "先在项目记忆中选择 Agent 项目" in rail._reimport_btn.accessibleDescription()
        assert not rail._mark.uses_source_ports()
        assert rail._mark.uses_unframed_pixel_mark()
        assert not rail._mark.uses_twinkling_star_specks()
        assert not rail._mark.uses_rotating_wire_geometry()
        assert not rail._mark.uses_dynamic_command_mark()
        assert rail._mark.uses_quiet_top_command_line()
        assert rail._mark.uses_quiet_system_chrome()
        assert not rail._settings_btn.uses_source_port()
        assert not rail._model_btn.uses_source_port()
        assert not rail._reimport_btn.uses_source_port()
        assert not rail._settings_btn.uses_source_glyph()
        assert not rail._reimport_btn.uses_source_glyph()
        assert not rail._settings_btn.uses_source_command_cell()
        assert not rail._reimport_btn.uses_source_command_cell()
        assert rail._settings_btn.uses_unboxed_command_glyph()
        assert rail._reimport_btn.uses_unboxed_command_glyph()
        assert rail._settings_btn.uses_lucide_glyph()
        assert rail._reimport_btn.uses_lucide_glyph()
        assert rail._settings_btn.uses_spacious_command_node()
        assert rail._reimport_btn.uses_spacious_command_node()
        assert not rail._settings_btn.uses_command_focus_plane()
        assert not rail._reimport_btn.uses_command_focus_plane()
        assert rail._settings_btn.uses_quiet_top_command_line()
        assert rail._reimport_btn.uses_quiet_top_command_line()
        assert rail._settings_btn.uses_quiet_system_chrome()
        assert rail._reimport_btn.uses_quiet_system_chrome()
        assert 48 <= rail.minimumHeight() <= 52
        assert 112 <= rail._settings_btn.sizeHint().width() <= 128
        assert rail._settings_btn.sizeHint().height() == 42
        assert rail._settings_btn.minimumHeight() == 40
        assert "font-size: 15px" in rail._settings_btn.styleSheet()
        assert not rail._settings_btn.uses_twinkling_star_specks()
        assert not rail._reimport_btn.uses_twinkling_star_specks()
        assert not rail._settings_btn.uses_rotating_micro_geometry()
        assert not rail._reimport_btn.uses_rotating_micro_geometry()
        assert not rail.uses_micro_scene_accents()
        assert not rail.uses_twinkling_star_specks()
        assert not rail.uses_rotating_wire_geometry()
        assert rail.uses_quiet_top_command_line()
        assert rail.uses_quiet_system_chrome()
        assert rail._settings_btn.icon().isNull()
        assert rail._reimport_btn.icon().isNull()
        rail.set_animation_phase(0.41)
        assert round(rail._mark._phase, 2) == 0.41
        assert round(rail._settings_btn._phase, 2) == 0.41
        assert round(rail._model_btn._phase, 2) == 0.41
        assert round(rail._reimport_btn._phase, 2) == 0.41

        rail._settings_btn.click()
        rail._model_btn.click()
        rail._reimport_btn.click()

        assert settings == [True]
        assert models == [True]
        assert reimports == []

        rail.set_project_available(True)
        assert rail._reimport_btn.isEnabled()
        assert rail.accessibleDescription() == (
            "全局命令: 打开设置, 打开选择复盘大模型页面, 重新扫描当前项目; "
            "视图切换使用底部 debrief 导航"
        )
        rail._reimport_btn.click()
        assert reimports == [True]
    finally:
        rail.close()


def test_shell_command_rail_keeps_global_actions_visible_with_long_model_name(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.shell_command_rail import ShellCommandRail

    app = QApplication.instance() or QApplication([])
    rail = ShellCommandRail()
    model_name = "anthropic/claude-opus-4-6"
    rail.set_project_available(True)
    rail.set_model_state(
        model_name=model_name,
        configured=True,
        ready=True,
    )
    rail.resize(760, 52)
    rail.show()
    app.processEvents()

    try:
        assert not rail._route.isVisible()
        assert rail.layout().contentsMargins().right() == 16
        assert rail.layout().spacing() == 6
        assert rail._model_btn.width() <= 208
        assert rail._reimport_btn.width() >= 132
        assert rail._model_btn.accessibleName() == (
            f"当前复盘模型 {model_name}，点击更换"
        )
        for button in (
            rail._settings_btn,
            rail._model_btn,
            rail._reimport_btn,
        ):
            assert button.geometry().right() <= rail.width() - 16
            assert button.visibleRegion().boundingRect().width() == button.width()

        rail.resize(1200, 52)
        app.processEvents()

        assert rail._route.isVisible()
        assert rail.layout().contentsMargins().right() == 30
        assert rail.layout().spacing() == 12
        assert rail._reimport_btn.geometry().right() <= rail.width() - 30
    finally:
        rail.close()


def test_main_window_opens_model_picker_directly_and_refreshes_route(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication, QDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Picker:
        DialogCode = QDialog.DialogCode
        deleted = False

        def __init__(self, values, parent=None):
            self.values = values

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "relay",
                "model": "openai/test-model",
                "api_key": "",
                "api_base": "https://relay.example/v1",
                "model_max_output_tokens": 1024,
            }

        def deleteLater(self):
            type(self).deleted = True

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _Picker)
    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.set("api_key", "sk-existing", save=False)
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    refreshed = []
    resumed = []
    window._router.update_config = refreshed.append
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)

    try:
        window._curriculum_view.show_model_required("连接模型后继续")
        window._shell_commands._model_btn.click()
        assert cfg.get("provider") == "relay"
        assert cfg.get("model") == "openai/test-model"
        assert cfg.get("api_base") == "https://relay.example/v1"
        assert cfg.get("api_key") == "sk-existing"
        assert cfg.get("model_max_output_tokens") == 1024
        assert len(refreshed) == 1
        assert refreshed[0].model_max_output_tokens == 1024
        assert resumed == [True]
        assert window._status_label.text() == (
            "模型已接入 · API Key 仅本次使用 · 正在恢复当前关卡"
        )
        assert _Picker.deleted is True
    finally:
        window.close()


def test_cancelled_quest_model_recovery_keeps_course_map_context(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication, QDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _CancelledPicker:
        DialogCode = QDialog.DialogCode
        opened = 0
        deleted = False

        def __init__(self, values, parent=None):
            self.values = values

        def exec(self):
            type(self).opened += 1
            return QDialog.DialogCode.Rejected

        def deleteLater(self):
            type(self).deleted = True

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _CancelledPicker)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    lesson = LessonSpec(id="lesson-1", title="读懂程序入口", status="current")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-26T00:00:00",
        skeleton=[lesson],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._curriculum_view.set_model_ready(True)
    window._curriculum_view.set_curriculum(curriculum)
    window._curriculum_view.set_game_states(
        [{"lesson_id": lesson.id, "state": "available"}]
    )
    window._curriculum_view.show_course_map()

    try:
        window._curriculum_view._quest_map._launch_dock._start_button.click()
        app.processEvents()

        assert _CancelledPicker.opened == 1
        assert _CancelledPicker.deleted is True
        assert window._curriculum_ctrl._pending_model_lesson_id == lesson.id
        assert window._curriculum_view.needs_model_setup()
        assert (
            window._curriculum_view._body_stack.currentWidget()
            is window._curriculum_view._map_scroll
        )
        assert window._curriculum_view._active_lesson_id is None
        assert window._current_lesson_id is None
        assert not window._curriculum_view._beat_overlay.isVisible()
    finally:
        window.close()
        db.close()


def test_course_map_model_setup_resumes_the_exact_quest(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication, QDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _AcceptedPicker:
        DialogCode = QDialog.DialogCode

        def __init__(self, values, parent=None):
            self.values = values

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "relay",
                "model": "openai/test-model",
                "api_key": "sk-restored",
                "api_base": "https://relay.example/v1",
            }

        def deleteLater(self):
            pass

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _AcceptedPicker)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    lesson = LessonSpec(id="lesson-1", title="读懂程序入口", status="current")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-27T00:00:00",
        skeleton=[lesson],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._curriculum_view.set_curriculum(curriculum)
    window._curriculum_view.set_game_states(
        [{"lesson_id": lesson.id, "state": "available"}]
    )
    window._curriculum_view.show_course_map()
    resumed: list[str | None] = []
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(
        window._curriculum_ctrl._pending_model_lesson_id
    )

    try:
        window._curriculum_view._quest_map._launch_dock._start_button.click()
        app.processEvents()

        assert resumed == [lesson.id]
        assert window._curriculum_ctrl._pending_model_lesson_id == lesson.id
        assert window._status_label.text() == (
            "模型已接入 · API Key 仅本次使用 · 正在恢复当前关卡"
        )
    finally:
        window.close()
        db.close()


def test_course_recovery_retries_keychain_before_opening_model_picker(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from debrief.data.config_store import ConfigManager, MacKeychainSecretStore
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _RecoveringBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            if self.reads == 1:
                return "", -25293
            return "sk-restored-without-form", 0

    class _ForbiddenPicker:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("model picker should not open after Keychain recovery")

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _ForbiddenPicker)
    api_base = "https://api.deepseek.com/v1"
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "provider": "deepseek",
                "model": "deepseek/deepseek-chat",
                "api_base": api_base,
                "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
                "remote_data_consent_scope": remote_data_scope(
                    "deepseek", api_base
                ),
            }
        ),
        encoding="utf-8",
    )
    cfg = ConfigManager(
        path,
        secret_store=MacKeychainSecretStore(backend=_RecoveringBackend()),
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    resumed: list[bool] = []
    debt_refreshes: list[bool] = []
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)
    window._import_ctrl.kick_debt_generation = lambda: debt_refreshes.append(True)

    try:
        window._curriculum_view.show_model_required("重新验证后继续")
        window._curriculum_view.model_setup_requested.emit()
        app.processEvents()

        assert cfg.get("api_key") == "sk-restored-without-form"
        assert window._router.config.api_key == "sk-restored-without-form"
        assert resumed == [True]
        assert debt_refreshes == [True]
        assert window._status_label.text() == (
            "API Key 已从 macOS 钥匙串恢复 · 正在恢复当前关卡"
        )
    finally:
        window.close()


def test_course_keychain_recovery_keeps_qt_event_loop_responsive(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from debrief.data.config_store import ConfigManager, MacKeychainSecretStore
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    release = threading.Event()
    event_loop_ticks: list[bool] = []

    class _BlockedThenReadableBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            if self.reads == 1:
                return "", -25293
            release.wait(1)
            return "fixture-restored-with-responsive-ui", 0

    class _ForbiddenPicker:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("model picker should not open after Keychain recovery")

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _ForbiddenPicker)
    api_base = "https://api.deepseek.com/v1"
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "provider": "deepseek",
                "model": "deepseek/deepseek-chat",
                "api_base": api_base,
                "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
                "remote_data_consent_scope": remote_data_scope(
                    "deepseek", api_base
                ),
            }
        ),
        encoding="utf-8",
    )
    cfg = ConfigManager(
        path,
        secret_store=MacKeychainSecretStore(
            backend=_BlockedThenReadableBackend(),
        ),
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    resumed: list[bool] = []
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)

    def release_from_qt_event_loop() -> None:
        event_loop_ticks.append(True)
        release.set()

    try:
        window._curriculum_view.show_model_required("重新验证后继续")
        QTimer.singleShot(30, release_from_qt_event_loop)
        window._recover_or_open_model_picker()

        assert event_loop_ticks == [True]
        assert cfg.get("api_key") == "fixture-restored-with-responsive-ui"
        assert resumed == [True]
    finally:
        release.set()
        window.close()


def test_code_replay_keychain_recovery_stays_on_current_evidence(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from debrief.data.config_store import ConfigManager, MacKeychainSecretStore
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _RecoveringBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            if self.reads == 1:
                return "", -25293
            return "fixture-restored-credential", 0

    class _ForbiddenPicker:
        def __init__(self, *_args, **_kwargs):
            raise AssertionError("model picker should not open after Keychain recovery")

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _ForbiddenPicker)
    api_base = "https://api.deepseek.com/v1"
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "provider": "deepseek",
                "model": "deepseek/deepseek-chat",
                "api_base": api_base,
                "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
                "remote_data_consent_scope": remote_data_scope(
                    "deepseek", api_base
                ),
            }
        ),
        encoding="utf-8",
    )
    cfg = ConfigManager(
        path,
        secret_store=MacKeychainSecretStore(backend=_RecoveringBackend()),
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    window._project_id = 1
    window._project_root = project
    window._show_split_view()
    resumed: list[bool] = []
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)

    try:
        assert window._chat_ctrl.ensure_api_key() is True
        app.processEvents()

        assert cfg.get("api_key") == "fixture-restored-credential"
        assert window._router.config.api_key == "fixture-restored-credential"
        assert window._stack.currentWidget() is window._split_view
        assert resumed == []
        assert window._status_label.text() == (
            "API Key 已从 macOS 钥匙串恢复 · 可以继续当前代码复盘"
        )
    finally:
        window.close()


def test_unlock_activation_silently_recovers_keychain_and_resumes_course(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QSignalSpy
    from PySide6.QtWidgets import QApplication

    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from debrief.data.config_store import ConfigManager, MacKeychainSecretStore
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    class _LockedThenReadableBackend:
        def __init__(self):
            self.reads = 0

        def read(self):
            self.reads += 1
            if self.reads == 1:
                return "", -25293
            return "sk-restored-after-unlock", 0

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    api_base = "https://api.deepseek.com/v1"
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "provider": "deepseek",
                "model": "deepseek/deepseek-chat",
                "api_base": api_base,
                "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
                "remote_data_consent_scope": remote_data_scope(
                    "deepseek", api_base
                ),
            }
        ),
        encoding="utf-8",
    )
    backend = _LockedThenReadableBackend()
    cfg = ConfigManager(
        path,
        secret_store=MacKeychainSecretStore(backend=backend),
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    window._keychain_recovery_timer.stop()
    resumed: list[bool] = []
    debt_refreshes: list[bool] = []
    window._curriculum_view.show_model_required("解锁后继续当前关卡")
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)
    window._import_ctrl.kick_debt_generation = lambda: debt_refreshes.append(True)

    try:
        assert cfg.get("api_key") == ""
        assert cfg.api_key_recovery_message()
        assert backend.reads == 1

        window._on_application_state_changed(
            Qt.ApplicationState.ApplicationInactive
        )
        assert not window._keychain_recovery_timer.isActive()

        window._on_application_state_changed(
            Qt.ApplicationState.ApplicationActive
        )
        assert window._keychain_recovery_timer.isActive()
        window._keychain_recovery_timer.stop()
        recovered = QSignalSpy(window._keychain_recovery_done)
        window._retry_keychain_after_activation()
        assert recovered.wait(1000)
        app.processEvents()

        assert backend.reads == 2
        assert cfg.get("api_key") == "sk-restored-after-unlock"
        assert window._router.config.api_key == "sk-restored-after-unlock"
        assert resumed == [True]
        assert debt_refreshes == [True]
        assert window._status_label.text() == (
            "API Key 已从 macOS 钥匙串自动恢复 · 正在恢复当前关卡"
        )
        assert window._curriculum_view._model_ready is True
    finally:
        window.close()


def test_main_window_syncs_model_command_with_configuration(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    api_base = "https://api.deepseek.com/v1"
    cfg = ConfigManager(tmp_path / "config.json", secret_store=None)
    cfg.update(
        {
            "provider": "deepseek",
            "model": "deepseek/deepseek-v4-pro",
            "api_base": api_base,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope("deepseek", api_base),
        },
        save=False,
    )
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()

    try:
        assert window._shell_commands._model_btn.text() == "输入 API Key"
        assert "模型路线和数据授权已保留" in (
            window._shell_commands._model_btn.toolTip()
        )

        cfg.set("api_key", "sk-test-model-command", save=False)
        app.processEvents()
        assert window._shell_commands._model_btn.text() == "DeepSeek V4 Pro"

        cfg.update(
            {
                "provider": "auto",
                "model": "",
                "api_key": "",
                "api_base": "",
                "remote_data_consent_version": 0,
                "remote_data_consent_scope": "",
            },
            save=False,
        )
        app.processEvents()
        assert window._shell_commands._model_btn.text() == "选择模型"
    finally:
        window.close()


def test_main_window_marks_an_existing_course_for_the_new_model(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from types import SimpleNamespace

    from PySide6.QtWidgets import QApplication, QDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Picker:
        DialogCode = QDialog.DialogCode

        def __init__(self, values, parent=None):
            self.values = values

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "relay",
                "model": "openai/gpt-5-mini",
                "api_key": "sk-new",
                "api_base": "https://relay.example/v1",
            }

        def deleteLater(self):
            pass

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _Picker)
    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update(
        {
            "provider": "deepseek",
            "model": "deepseek/deepseek-chat",
            "api_key": "sk-old",
            "api_base": "https://api.deepseek.com/v1",
        }
    )
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    window._curriculum = SimpleNamespace(skeleton=[])
    notices: list[str] = []
    window._curriculum_view.show_model_route_changed = notices.append

    try:
        window._open_model_picker()
        assert notices == ["GPT-5 Mini"]
        assert window._status_label.text() == (
            "GPT-5 Mini 已接入 · API Key 仅本次使用 · 课程待应用"
        )
    finally:
        window.close()


def test_main_window_model_picker_resumes_persisted_grade_from_course_map(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication, QDialog

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Picker:
        DialogCode = QDialog.DialogCode

        def __init__(self, values, parent=None):
            self.values = values

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "relay",
                "model": "openai/test-model",
                "api_key": "sk-restored",
                "api_base": "https://relay.example/v1",
            }

        def deleteLater(self):
            pass

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "ModelPickerDialog", _Picker)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    resumed: list[bool] = []
    window._curriculum_ctrl._find_persisted_model_submission = (
        lambda: ("lesson-1#0", "42")
    )
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)

    try:
        assert not window._curriculum_view.needs_model_setup()
        window._open_model_picker()

        assert resumed == [True]
        assert window._status_label.text() == (
            "模型已接入 · API Key 仅本次使用 · 正在恢复当前关卡"
        )
    finally:
        window.close()


def test_main_window_refreshes_router_when_saved_model_link_changes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    refreshed = []
    window._router.update_config = refreshed.append

    try:
        cfg.update(
            {
                "model": "deepseek/deepseek-v4-pro",
                "api_key": "sk-local-test",
                "api_base": "https://api.deepseek.com/v1",
                "max_tokens": "8192",
                "temperature": "0.35",
            },
            save=False,
        )
        app.processEvents()

        assert len(refreshed) == 1
        assert refreshed[0].model == "deepseek/deepseek-v4-pro"
        assert refreshed[0].max_tokens == 8192
        assert refreshed[0].temperature == 0.35

        assert window._chat_panel._review_identity.uses_evidence_engine_identity()
        assert window._curriculum_view._learning_cue.accessibleName() == "debrief 教学提示"
        assert len(refreshed) == 1
    finally:
        window.close()


def test_api_key_only_change_advances_model_epoch_and_invalidates_old_workers(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update(
        {
            "provider": "relay",
            "model": "openai/test-model",
            "api_key": "sk-old",
            "api_base": "https://relay.example/v1",
        },
        save=False,
    )
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    worker = SimpleNamespace()
    window._curriculum_ctrl._stamp_project_worker(worker)
    old_epoch = window._model_epoch
    try:
        cfg.set("api_key", "sk-new", save=False)
        app.processEvents()

        assert window._model_epoch == old_epoch + 1
        assert window._router.config.api_key == "sk-new"
        assert not window._curriculum_ctrl._project_worker_is_current(worker)

        consent_worker = SimpleNamespace()
        window._curriculum_ctrl._stamp_project_worker(consent_worker)
        consent_epoch = window._model_epoch
        cfg.update(
            {
                "remote_data_consent_version": 1,
                "remote_data_consent_scope": "relay:https://relay.example/v1",
            },
            save=False,
        )
        app.processEvents()

        assert window._model_epoch == consent_epoch + 1
        assert not window._curriculum_ctrl._project_worker_is_current(consent_worker)
    finally:
        window.close()


def test_api_key_only_change_retires_and_resumes_the_active_course_task(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = ConfigManager(tmp_path / "config.json")
    cfg.update(
        {
            "provider": "relay",
            "model": "openai/test-model",
            "api_key": "sk-old",
            "api_base": "https://relay.example/v1",
        },
        save=False,
    )
    window = MainWindow(cfg, DB(tmp_path / "debrief.sqlite3"))
    previous_route = window._model_route_tuple()
    previous_execution = window._model_execution_tuple()
    retired: list[bool] = []
    resumed: list[bool] = []
    window._retire_course_tasks_for_model_change = lambda: retired.append(True) or True
    window._curriculum_ctrl.resume_after_model_setup = lambda: resumed.append(True)
    try:
        cfg.set("api_key", "sk-new", save=False)
        app.processEvents()
        window._apply_saved_model_configuration(
            previous_route,
            resume_course=False,
            previous_execution=previous_execution,
        )

        assert retired == [True]
        assert resumed == [True]
        assert "正在恢复当前关卡" in window._status_label.text()
    finally:
        window.close()


def test_main_window_public_import_entry_delegates_to_controller(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    imported = []
    window._import_ctrl.import_project = imported.append

    try:
        project = tmp_path / "project"
        window.import_project(project)
        assert imported == [project]
    finally:
        window.close()


def test_main_window_keeps_agent_home_then_opens_selected_project_course(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "course-project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "course-project")
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)

    try:
        assert window._code_panel.project_root() is None
        QTest.qWait(180)
        app.processEvents()
        assert window._project_id is None
        assert window._project_root is None
        assert window._stack.currentWidget() is window._agent_page
        assert window._app_nav._current_key == "agent"
        assert "选你的 agent" in window._status_label.text()
        assert window._code_panel.project_root() is None
        assert not window._shell_commands._reimport_btn.isEnabled()
        assert all(
            not window._app_nav._buttons[key].isEnabled()
            for key in ("curriculum", "split", "knowledge", "calendar")
        )

        window._import_ctrl.on_agent_project_selected(str(project))
        app.processEvents()
        assert window._project_id == project_id
        assert window._project_root == project
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._app_nav._current_key == "curriculum"
        assert "本地索引恢复" in window._status_label.text()
        assert window._code_panel.project_root() is None
        assert window._shell_commands._reimport_btn.isEnabled()
        assert all(button.isEnabled() for button in window._app_nav._buttons.values())

        window._show_split_view()
        assert window._code_panel.project_root() == project
        assert window._current_ctx.file_rel == "main.py"

        window._current_session_id = 99
        stale_context = object()
        window._current_ctx = stale_context
        window._curriculum = object()
        window._import_ctrl.load_project_from_db(
            db.get_project_by_path(str(project)),
            show_course=False,
        )
        assert window._current_session_id is None
        assert window._current_ctx is not stale_context
        assert window._current_ctx.file_rel == "main.py"
        assert window._curriculum is None
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()


def test_main_window_restarts_on_agent_chooser_without_selecting_a_project(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "resume-project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    db.upsert_project(str(project), project.name)
    config = ConfigManager(tmp_path / "config.json")
    config.update({"last_project_path": str(project), "last_view": "split"})
    window = MainWindow(config, db)

    try:
        QTest.qWait(20)
        app.processEvents()
        assert window._project_id is None
        assert window._project_root is None
        assert window._stack.currentWidget() is window._agent_page
        assert window._app_nav._current_key == "agent"
        assert window._code_panel.project_root() is None
        assert config.get("last_view") == "agent"
        assert config.get("last_project_path") == str(project)
        assert all(
            not window._app_nav._buttons[key].isEnabled()
            for key in ("curriculum", "split", "knowledge", "calendar")
        )
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()


def test_main_window_restart_exposes_last_course_without_auto_opening_it(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec, save_curriculum
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "resume-project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    save_curriculum(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(id="one", title="项目入口", status="completed"),
            LessonSpec(id="two", title="状态变化", status="current"),
            LessonSpec(id="three", title="结果验证"),
        ],
    ))
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="one",
        part=1,
        state="archived",
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="two",
        part=1,
        state="available",
        micro_goal="开始这条路径",
    )
    config = ConfigManager(tmp_path / "config.json")
    config.update({"last_project_path": str(project), "last_view": "curriculum"})
    window = MainWindow(config, db)

    try:
        QTest.qWait(20)
        app.processEvents()
        assert window._project_id is None
        assert window._project_root is None
        assert window._stack.currentWidget() is window._agent_page
        assert not window._agent_view._resume_course.isHidden()
        assert window._agent_view._resume_course._title.text() == (
            "继续 resume-project"
        )
        assert window._agent_view._resume_course._state.text() == "继续学习"
        assert window._agent_view._resume_course._detail.text() == (
            "已完成 1/3 关 · 第 2 关待开始"
        )
        assert window._agent_view._resume_course._button.text() == (
            "开始第 2 关  →"
        )
        assert config.get("last_view") == "agent"
        resumed: list[str] = []
        window._curriculum_view.resume_course_lesson = resumed.append
        window._agent_view._resume_course._button.click()
        QTest.qWait(40)
        app.processEvents()
        assert window._project_root == project
        assert resumed == ["two"]
        assert config.get("last_view") == "curriculum"
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()


def test_explicit_import_launch_skips_previous_workspace_restore(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "previous-project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    db.upsert_project(str(project), project.name)
    config = ConfigManager(tmp_path / "config.json")
    config.update({"last_project_path": str(project), "last_view": "curriculum"})
    window = MainWindow(config, db, restore_workspace=False)

    try:
        QTest.qWait(20)
        app.processEvents()
        assert window._project_id is None
        assert window._project_root is None
        assert window._stack.currentWidget() is window._agent_page
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()


def test_project_and_route_clicks_return_before_page_loading(monkeypatch, tmp_path) -> None:
    """Keep macOS accessibility actions outside project and route restoration."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "queued-course-project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)

    try:
        window._agent_view.project_selected.emit(str(project))
        assert window._project_id is None
        assert window._stack.currentWidget() is window._agent_page

        app.processEvents()
        assert window._project_id == project_id
        assert window._stack.currentWidget() is window._curriculum_view

        window._show_agent_view()
        window._app_nav.view_selected.emit("curriculum")
        assert window._stack.currentWidget() is window._agent_page

        app.processEvents()
        assert window._stack.currentWidget() is window._curriculum_view
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
        db.close()


def test_main_window_stops_visual_timers_on_hidden_routes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()

    routes = (
        (window._show_agent_view, 5),
        (window._curriculum_ctrl.show_curriculum, 3),
        (window._show_split_view, 3),
        (window._show_knowledge_tree, 4),
        (window._open_calendar, 3),
    )
    try:
        for show_route, timer_budget in routes:
            show_route()
            app.processEvents()
            active_timers = [timer for timer in window.findChildren(QTimer) if timer.isActive()]
            assert len(active_timers) <= timer_budget
            hidden_active = []
            for timer in active_timers:
                owner = timer.parent()
                while owner is not None and not isinstance(owner, QWidget):
                    owner = owner.parent()
                if owner is not None and not owner.isVisible():
                    hidden_active.append((type(owner).__name__, timer.interval()))
            assert hidden_active == []
    finally:
        window.close()


def test_code_evidence_returns_to_the_same_active_course_quest(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)

    class PaintProbe(QObject):
        def __init__(self):
            super().__init__()
            self.count = 0

        def eventFilter(self, watched, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Type.Paint:
                self.count += 1
            return super().eventFilter(watched, event)

    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-1",
        title="理解变量入口",
        status="current",
        user_code_refs=[CodeRef(file="main.py", lines=[1])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-13T00:00:00",
        skeleton=[spec],
        details={
            spec.id: LessonDetail(
                content_md="## 1. 你将学会\n变量会保存一个值。",
                user_code_refs=spec.user_code_refs,
                exercises=[Exercise(intro="value 是多少？", expected_output="1")],
            )
        },
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._curriculum_view.set_curriculum(curriculum)
    window._current_lesson_id = spec.id
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()
    command_paint = PaintProbe()
    nav_paint = PaintProbe()
    window._shell_commands.installEventFilter(command_paint)
    window._app_nav.installEventFilter(nav_paint)
    window._curriculum_view.show_lesson(spec.id)
    app.processEvents()
    assert command_paint.count >= 1
    assert nav_paint.count >= 1
    app.processEvents()
    lesson_surface = window._curriculum_view._lesson_page

    try:
        questions: list[tuple[str, str]] = []
        window._chat_ctrl.send_to_llm = (
            lambda question, *, mode="free", **_kwargs:
            questions.append((question, mode))
        )
        window._curriculum_ctrl.on_lesson_ask_chat(spec.id)
        assert window._stack.currentWidget() is window._split_view
        assert window._current_ctx is not None
        assert window._current_ctx.file_rel == "main.py"
        assert window._current_ctx.line == 1
        assert questions == [(
            "请结合当前定位的项目代码，继续讲解「理解变量入口」："
            "先说明这行证据与本关目标的关系，再告诉我下一步应该观察或验证什么。",
            "free",
        )]
        window._repair_ribbon._return_button.click()
        assert window._stack.currentWidget() is window._curriculum_view

        window._curriculum_ctrl.on_curriculum_code_ref("main.py", 1)
        app.processEvents()
        assert window._stack.currentWidget() is window._split_view
        assert window._repair_ribbon.has_course_return()
        assert "理解变量入口" in window._repair_ribbon._return_button.toolTip()

        window._repair_ribbon._return_button.click()
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._curriculum_view._active_lesson_id == spec.id
        assert window._curriculum_view._lesson_page is lesson_surface
        assert not window._repair_ribbon.has_course_return()
        assert window._status_label.text() == "已返回关卡：理解变量入口"
    finally:
        window.close()
        db.close()


def test_code_navigation_from_course_focuses_current_quest_evidence(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonDetail,
        LessonSpec,
    )
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    proxy_script = project / "scripts" / "ensure_proxy.sh"
    quest_evidence = (
        project / ".codex-temp" / "crypto-factor-lab" / "adaptive_parameter_lab.mjs"
    )
    proxy_script.parent.mkdir(parents=True)
    quest_evidence.parent.mkdir(parents=True)
    proxy_script.write_text("#!/bin/sh\necho proxy\n", encoding="utf-8")
    quest_evidence.write_text(
        "import fs from 'node:fs';\n\nconst value = 1;\nconsole.log(value);\n",
        encoding="utf-8",
    )
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-js-entry",
        title="从 JavaScript 项目入口读懂执行顺序",
        status="current",
        user_code_refs=[
            CodeRef(
                file=".codex-temp/crypto-factor-lab/adaptive_parameter_lab.mjs",
                lines=[4],
            )
        ],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[spec],
        details={
            spec.id: LessonDetail(
                content_md="## 1. 入口\n从项目入口观察执行顺序。",
                user_code_refs=spec.user_code_refs,
            )
        },
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._current_lesson_id = spec.id
    window._curriculum_view.set_curriculum(curriculum)
    window._curriculum_view.show_lesson(spec.id)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._on_navigation_selected("split")
        app.processEvents()

        assert window._stack.currentWidget() is window._split_view
        assert window._code_panel.current_file_rel() == (
            ".codex-temp/crypto-factor-lab/adaptive_parameter_lab.mjs"
        )
        assert window._code_panel._code.current_line_number() == 4
        assert window._current_ctx is not None
        assert window._current_ctx.file_rel == (
            ".codex-temp/crypto-factor-lab/adaptive_parameter_lab.mjs"
        )
        assert window._current_ctx.line == 4
        assert window._current_ctx.line_text == "console.log(value);"
        assert window._repair_ribbon.has_course_return()
        assert window._status_label.text() == (
            "已定位本关证据：adaptive_parameter_lab.mjs 第 4 行"
        )

        window._code_panel.open_file(proxy_script, line=2)
        window._chat_panel.add_user_replay_entry("复盘第 2 行")
        assert window._chat_panel.has_replay_context()
        window._repair_ribbon.clear_course_return()
        window._show_page(window._curriculum_view, duration_ms=0)
        window._on_navigation_selected("split")
        app.processEvents()

        assert window._stack.currentWidget() is window._split_view
        assert window._code_panel.current_file_rel() == "scripts/ensure_proxy.sh"
        assert window._code_panel._code.current_line_number() == 2
        assert window._current_ctx is not None
        assert window._current_ctx.file_rel == "scripts/ensure_proxy.sh"
        assert window._current_ctx.line == 2
        assert window._repair_ribbon.has_course_return()
        assert window._repair_ribbon._return_button.text() == "返回当前关卡"
        assert spec.title in window._repair_ribbon._return_button.toolTip()

        window._repair_ribbon._return_button.click()
        app.processEvents()
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._curriculum_view._active_lesson_id == spec.id
    finally:
        window.close()
        db.close()


def test_code_navigation_rejects_quest_evidence_outside_project(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "outside.py").write_text("secret = True\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-outside",
        title="项目边界",
        status="current",
        user_code_refs=[CodeRef(file="../outside.py", lines=[1])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[spec],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._current_lesson_id = spec.id
    window._curriculum_view.set_curriculum(curriculum)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._on_navigation_selected("split")
        app.processEvents()

        assert window._code_panel.current_file_rel() == "main.py"
        assert not window._repair_ribbon.has_course_return()
        assert "不在当前项目内" in window._status_label.text()
    finally:
        window.close()
        db.close()


def test_code_navigation_tolerates_invalid_cached_evidence_line(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    evidence = project / "entry.js"
    evidence.write_text("console.log('ready');\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-invalid-line",
        title="入口证据",
        status="current",
        user_code_refs=[CodeRef(file="entry.js", lines=["not-a-line"])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[spec],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._current_lesson_id = spec.id
    window._curriculum_view.set_curriculum(curriculum)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._on_navigation_selected("split")
        app.processEvents()

        assert window._code_panel.current_file_rel() == "entry.js"
        assert window._code_panel._code.current_line_number() == 1
        assert window._status_label.text() == "已定位本关证据：entry.js 第 1 行"
    finally:
        window.close()
        db.close()


def test_knowledge_concept_action_opens_exact_project_evidence(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "worker.py").write_text("first = 1\nsecond = 2\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window._project_id = project_id
    window._project_root = project
    window.show()
    app.processEvents()
    try:
        window._open_knowledge_concept_evidence({
            "concept_name": "异步任务",
            "file_path": "worker.py",
            "line": 2,
        })
        app.processEvents()
        assert window._stack.currentWidget() is window._split_view
        assert window._code_panel.current_file_rel() == "worker.py"
        assert window._code_panel._code.current_line_number() == 2
        assert window._current_ctx is not None
        assert window._current_ctx.file_rel == "worker.py"
        assert window._current_ctx.line == 2
        assert window._current_ctx.line_text == "second = 2"
        assert window._status_label.text() == "已定位 异步任务 · worker.py 第 2 行"
        assert not window._repair_ribbon.has_course_return()
    finally:
        window.close()
        db.close()


def test_course_concept_evidence_click_returns_to_same_course_map(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-entry",
        title="程序从哪里开始运行",
        status="current",
        concept_refs=["程序入口"],
        user_code_refs=[CodeRef(file="main.py", lines=[1])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-25T00:00:00",
        skeleton=[spec],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._curriculum_view.set_curriculum(curriculum)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._show_knowledge_tree()
        app.processEvents()
        assert window._knowledge_tree_view._back_btn.text() == "返回课程闯关"

        action = window._knowledge_tree_view._inspector._lens._action_button
        assert action.isEnabled()
        action.click()
        app.processEvents()

        assert window._stack.currentWidget() is window._split_view
        assert window._code_panel.current_file_rel() == "main.py"
        assert window._repair_ribbon.has_course_return()
        assert window._repair_ribbon._return_button.text() == "返回课程闯关"

        window._repair_ribbon._return_button.click()
        app.processEvents()
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._curriculum_view._body_stack.currentWidget() is (
            window._curriculum_view._map_scroll
        )
        assert window._curriculum_view._active_lesson_id is None
    finally:
        window.close()
        db.close()


def test_concept_evidence_from_lesson_code_preserves_course_return(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonDetail,
        LessonSpec,
    )
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("value = 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-entry",
        title="程序从哪里开始运行",
        status="current",
        concept_refs=["程序入口"],
        user_code_refs=[CodeRef(file="main.py", lines=[1])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-25T00:00:00",
        skeleton=[spec],
        details={
            spec.id: LessonDetail(
                content_md="## 1. 入口\n从第一行观察程序入口。",
                user_code_refs=spec.user_code_refs,
            )
        },
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._current_lesson_id = spec.id
    window._curriculum_view.set_curriculum(curriculum)
    window._curriculum_view.show_lesson(spec.id)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._curriculum_ctrl.on_curriculum_code_ref("main.py", 1)
        app.processEvents()
        assert window._stack.currentWidget() is window._split_view
        assert window._repair_ribbon.has_course_return()

        window._show_knowledge_tree()
        app.processEvents()
        assert window._knowledge_tree_view._back_btn.text() == "返回代码证据"

        window._open_knowledge_concept_evidence({
            "concept_name": "程序入口",
            "file_path": "main.py",
            "line": 1,
        })
        app.processEvents()
        assert window._stack.currentWidget() is window._split_view
        assert window._repair_ribbon.has_course_return()
        assert window._repair_ribbon._return_button.text() == "返回当前关卡"
        assert "程序从哪里开始运行" in (
            window._repair_ribbon._return_button.toolTip()
        )

        window._repair_ribbon._return_button.click()
        app.processEvents()
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._curriculum_view._active_lesson_id == spec.id
        assert window._status_label.text() == "已返回关卡：程序从哪里开始运行"
    finally:
        window.close()
        db.close()


def test_concept_evidence_returns_to_the_workspace_that_opened_the_ledger(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "worker.py").write_text(
        "first = 1\nsecond = 2\n",
        encoding="utf-8",
    )
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window._project_id = project_id
    window._project_root = project
    window.show()
    app.processEvents()

    try:
        cases = (
            (
                window._show_agent_view,
                lambda: window._agent_page,
                "返回项目记忆",
                "已返回项目记忆，保留刚才的浏览位置。",
            ),
            (
                window._open_calendar,
                lambda: window._calendar_panel,
                "返回复盘轨迹",
                "已返回复盘轨迹，保留刚才的浏览位置。",
            ),
        )
        for show_source, source_widget, button_text, status_text in cases:
            show_source()
            source = source_widget()
            window._show_knowledge_tree()
            app.processEvents()
            window._open_knowledge_concept_evidence({
                "concept_name": "异步任务",
                "file_path": "worker.py",
                "line": 2,
            })
            app.processEvents()

            assert window._stack.currentWidget() is window._split_view
            assert window._repair_ribbon._return_button.text() == button_text

            window._repair_ribbon._return_button.click()
            app.processEvents()

            assert window._stack.currentWidget() is source
            assert window._status_label.text() == status_text
    finally:
        window.close()
        db.close()


def test_course_concept_evidence_prefers_exact_line_in_lesson_file(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    (project / "a_helper.py").write_text(
        "from pathlib import Path\n",
        encoding="utf-8",
    )
    (project / "main.py").write_text(
        "import sys\n"
        "from typing import Any\n"
        "\n"
        "# project path\n"
        "from pathlib import Path\n"
        "\n"
        "def run():\n"
        "    return Path.cwd()\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "\n"
        "if __name__ == '__main__':\n"
        "    run()\n",
        encoding="utf-8",
    )
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    db.add_concepts(project_id, [
        {
            "name": "pathlib.Path",
            "file": "a_helper.py",
            "line": 1,
            "kind": "import",
        },
        {
            "name": "pathlib.Path",
            "file": "main.py",
            "line": 5,
            "kind": "import",
        },
    ])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    spec = LessonSpec(
        id="lesson-entry",
        title="从项目入口读懂执行顺序",
        status="current",
        concept_refs=["pathlib.Path"],
        user_code_refs=[CodeRef(file="main.py", lines=[14])],
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-28T00:00:00",
        skeleton=[spec],
    )
    window._project_id = project_id
    window._project_root = project
    window._curriculum = curriculum
    window._curriculum_view.set_curriculum(curriculum)
    window._repair_ribbon.set_project(project, 1)
    window._show_page(window._curriculum_view, duration_ms=0)
    window.show()
    app.processEvents()

    try:
        window._show_knowledge_tree()
        app.processEvents()
        action = window._knowledge_tree_view._inspector._lens._action_button
        assert action.text() == "查看概念证据"
        action.click()
        app.processEvents()

        assert window._stack.currentWidget() is window._split_view
        assert window._code_panel.current_file_rel() == "main.py"
        assert window._code_panel._code.current_line_number() == 5
        assert window._current_ctx is not None
        assert window._current_ctx.line_text == "from pathlib import Path"
        assert window._status_label.text() == "已定位 pathlib.Path · main.py 第 5 行"
    finally:
        window.close()
        db.close()


def test_knowledge_concept_action_rejects_evidence_outside_project_before_navigation(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("secret = True\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window._project_id = project_id
    window._project_root = project
    window.show()
    app.processEvents()
    try:
        window._show_page(window._curriculum_view, duration_ms=0)
        previous_page = window._stack.currentWidget()
        window._open_knowledge_concept_evidence({
            "concept_name": "越界概念",
            "file_path": str(outside),
            "line": 1,
        })
        app.processEvents()
        assert window._stack.currentWidget() is previous_page
        assert window._status_label.text() == "越界概念 的原始代码文件已移动或删除。"
    finally:
        window.close()
        db.close()


def test_main_window_reduced_motion_keeps_visual_timers_stopped(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.show()
    app.processEvents()

    routes = (
        window._show_agent_view,
        window._curriculum_ctrl.show_curriculum,
        window._show_split_view,
        window._show_knowledge_tree,
        window._open_calendar,
    )
    try:
        for show_route in routes:
            show_route()
            app.processEvents()
            assert [timer for timer in window.findChildren(QTimer) if timer.isActive()] == []
    finally:
        window.close()


def test_knowledge_tree_font_bump_runs_only_when_page_is_created(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import visual_helpers
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    calls: list[object] = []
    monkeypatch.setattr(
        visual_helpers,
        "bump_explicit_font_sizes",
        lambda widget, _pixels: calls.append(widget),
    )
    try:
        window._show_knowledge_tree()
        window._show_agent_view()
        window._show_knowledge_tree()
        app.processEvents()

        assert calls == [window._knowledge_tree_view]
    finally:
        window.close()


def test_knowledge_tree_returns_to_the_workspace_that_opened_it(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    window.show()
    app.processEvents()

    try:
        window._show_agent_view()
        window._agent_view._scene_stack.setCurrentWidget(
            window._agent_view._detail_scene
        )
        sources = (
            (window._agent_page, "项目记忆", "浏览位置"),
            (window._curriculum_view, "课程闯关", "学习位置"),
            (window._split_view, "代码证据", "复盘位置"),
        )
        window._open_calendar()
        sources += ((window._calendar_panel, "复盘轨迹", "浏览位置"),)

        for source, label, position in sources:
            window._show_page(source, duration_ms=0)
            window._show_knowledge_tree()
            app.processEvents()
            tree = window._knowledge_tree_view
            assert tree._back_btn.text() == f"返回{label}"

            window._show_knowledge_tree()
            assert tree._back_btn.text() == f"返回{label}"
            tree._back_btn.click()
            app.processEvents()

            assert window._stack.currentWidget() is source
            assert window._status_label.text() == (
                f"已返回{label}，保留刚才的{position}。"
            )

        window._show_page(window._agent_page, duration_ms=0)
        assert (
            window._agent_view._scene_stack.currentWidget()
            is window._agent_view._detail_scene
        )
    finally:
        window.close()


def test_knowledge_tree_does_not_restore_a_page_owned_by_an_old_project(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    calls: list[int | None] = []

    def show_current_project_course() -> None:
        calls.append(window._project_id)
        window._show_page(window._curriculum_view, duration_ms=0)

    monkeypatch.setattr(
        window._curriculum_ctrl,
        "show_curriculum",
        show_current_project_course,
    )
    try:
        window._project_id = 1
        window._show_page(window._split_view, duration_ms=0)
        window._show_knowledge_tree()
        window._project_id = 2

        window._knowledge_tree_view._back_btn.click()
        app.processEvents()

        assert calls == [2]
        assert window._stack.currentWidget() is window._curriculum_view
        assert window._status_label.text() == "项目已切换，已返回当前项目的课程闯关。"
    finally:
        window.close()


def test_main_window_reuses_cancelled_settings_dialog(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    try:
        QTimer.singleShot(0, lambda: window._settings_dialog.reject())
        window._open_settings()
        first = window._settings_dialog
        assert first is not None

        QTimer.singleShot(0, lambda: window._settings_dialog.reject())
        window._open_settings()
        assert window._settings_dialog is first

        QTimer.singleShot(0, lambda: window._settings_dialog.accept())
        window._open_settings()
        assert window._settings_dialog is None
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
    finally:
        window.close()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        db.close()


def test_completed_course_results_open_the_current_project_replay_trail(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    project = tmp_path / "completed-project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        db,
        restore_workspace=False,
    )
    project_id = db.upsert_project(str(project), project.name)
    window._project_root = project
    window._project_id = project_id
    db.record_learning_event(
        event_type="lesson_completed",
        evidence_key=f"project:{project_id}:lesson:lesson-1:completed",
        xp=30,
        meaningful=True,
        project_id=project_id,
        lesson_id="lesson-1",
        grade="pass",
        occurred_at="2026-07-29T09:30:00",
    )

    try:
        window._show_course_results()
        app.processEvents()

        assert window._calendar_panel is not None
        assert window._stack.currentWidget() is window._calendar_panel
        assert window._app_nav._buttons["calendar"].isChecked()
        assert window._status_label.text() == (
            "复盘轨迹已更新。点一个日期查看当天总结。"
        )
        assert window._calendar_panel._empty_trail.isHidden()
        assert "2026-07-29" in window._calendar_panel._rows_by_day
        evidence = window._calendar_panel._evidence_by_day["2026-07-29"]
        assert evidence[0]["evidence_type"] == "learning"
        assert "完成关卡" in evidence[0]["content"]
    finally:
        window.close()
        app.processEvents()
        db.close()


def test_shell_command_rail_uses_static_lucide_commands() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/shell_command_rail.py"
    ).read_text(encoding="utf-8")

    assert "_paint_command_glyph" not in source
    assert "_paint_signal_pixel" not in source
    assert "_paint_command_dock_light_path" not in source
    assert "load_pixmap" in source
    assert "uses_unboxed_command_glyph" in source
    assert "uses_lucide_glyph" in source
    assert "uses_source_glyph" in source
    assert "uses_source_command_runway" in source
    assert "uses_source_command_cell" in source
    assert "uses_command_dock_light_path" in source
    assert "uses_command_focus_plane" in source
    assert "uses_spacious_command_nodes" in source
    assert "uses_spacious_command_node" in source
    assert "uses_quiet_top_command_line" in source
    assert "uses_quiet_system_chrome" in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "paint_ambient_specks" not in source
    assert "paint_wire_prism" not in source
    assert "uses_micro_scene_accents" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_dynamic_command_mark" in source
    assert "uses_rotating_micro_geometry" in source
    assert "/CONFIG" not in source
    assert "/RESCAN" not in source
    assert "QTimer" not in source
    assert "load_icon" not in source
    assert "setIcon" not in source
    assert "drawRoundedRect" not in source
    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source

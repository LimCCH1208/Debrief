"""Frozen-App smoke for the complete project-learning navigation path."""
from __future__ import annotations


def run_packaged_product_flow_smoke() -> int:
    import os
    import sys
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from time import monotonic

    from PySide6.QtCore import (
        QEvent,
        QEventLoop,
        QObject,
        QTimer,
        Qt,
        Signal,
        qInstallMessageHandler,
    )
    from PySide6.QtGui import QFont, QKeyEvent
    from PySide6.QtWidgets import QApplication, QDialog, QToolButton

    from ..app import workers as workers_module
    from ..app.curriculum_controller import CurriculumController
    from ..core.model_catalog import DiscoveryResult, ModelOption
    from ..core.outbound_privacy import (
        CURRENT_REMOTE_DATA_CONSENT_VERSION,
        remote_data_scope,
    )
    from ..data.config_store import ConfigManager
    from ..data.db import DB
    from ..engine.agent_discovery import AgentInfo, AgentProject
    from ..engine.curriculum_planner import CodeRef, Exercise, LessonDetail
    from . import main_window as main_window_module
    from .lesson_page import _CodeRefBar
    from .main_window import MainWindow

    class _SmokeModelPicker:
        DialogCode = QDialog.DialogCode
        opened = 0

        def __init__(self, values, parent=None):
            type(self).opened += 1
            self.values = values

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected_values(self):
            return {
                "provider": "relay",
                "model": "openai/smoke-teaching-model",
                "api_key": "sk-smoke-only",
                "api_base": "https://relay.example/v1",
                "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
                "remote_data_consent_scope": remote_data_scope(
                    "relay", "https://relay.example/v1"
                ),
            }

        def deleteLater(self):
            pass

    class _DelayedProjectWorker(QObject):
        finished_ok = Signal(str)
        finished = Signal()

        def __init__(self) -> None:
            super().__init__()
            self.running = True
            self.stop_requested = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.running

        def request_stop(self) -> None:
            self.stop_requested = True
            self.running = False

    class _DelayedImportWorker(QObject):
        progress = Signal(str)
        finished_ok = Signal(int, dict)
        finished_err = Signal(str)
        finished = Signal()
        instances = []

        def __init__(self, root: Path, _database) -> None:
            super().__init__()
            self.root = root
            self.running = False
            self.stop_requested = False
            type(self).instances.append(self)

        def start(self) -> None:
            self.running = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.running

        def request_stop(self) -> None:
            self.stop_requested = True

        def wait(self, _wait_ms: int) -> bool:
            return not self.running

        def complete(self, project_id: int) -> None:
            self.finished_ok.emit(project_id, {"files": 1})
            self.running = False
            self.finished.emit()

    class _DelayedChatWorker:
        def __init__(self) -> None:
            self.stop_requested = False

        def request_stop(self) -> None:
            self.stop_requested = True

    class _DelayedChatThread:
        def __init__(self) -> None:
            self.running = True
            self.interrupted = False
            self.deleted = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt compatibility
            return self.running

        def requestInterruption(self) -> None:  # noqa: N802 - Qt compatibility
            self.interrupted = True

        def quit(self) -> None:
            self.running = False

        def wait(self, _wait_ms: int) -> bool:
            return not self.running

        def deleteLater(self) -> None:  # noqa: N802 - Qt compatibility
            self.deleted = True

    def wait_for_ui(milliseconds: int) -> None:
        loop = QEventLoop()
        QTimer.singleShot(milliseconds, loop.quit)
        loop.exec()

    def wait_until(predicate, description: str, *, timeout_ms: int = 5000) -> None:
        deadline = monotonic() + timeout_ms / 1000
        while not predicate():
            if monotonic() >= deadline:
                raise RuntimeError(f"timed out waiting for {description}")
            wait_for_ui(10)
            app.processEvents()

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    qt_messages: list[str] = []
    previous_qt_handler = None

    def capture_qt_message(kind, context, message: str) -> None:
        qt_messages.append(str(message))
        if previous_qt_handler is not None:
            previous_qt_handler(kind, context, message)
        else:
            sys.stderr.write(f"{message}\n")

    previous_qt_handler = qInstallMessageHandler(capture_qt_message)
    previous_data_dir = os.environ.get("DEBRIEF_DATA_DIR")
    previous_reduce_motion = os.environ.get("DEBRIEF_REDUCE_MOTION")

    try:
        with TemporaryDirectory(prefix="debrief-product-flow-") as temporary:
            root = Path(temporary)
            project = root / "async-lab"
            project.mkdir()
            (project / "app.py").write_text(
                "async def build_route(agent, project):\n"
                "    return await agent.read_history(project)\n",
                encoding="utf-8",
            )
            second_project = root / "state-lab"
            second_project.mkdir()
            (second_project / "state.py").write_text(
                "state = {'ready': True}\n",
                encoding="utf-8",
            )
            moved_project = root / "moved-lab"
            moved_project.mkdir()
            data_dir = root / "data"
            os.environ["DEBRIEF_DATA_DIR"] = str(data_dir)
            os.environ["DEBRIEF_REDUCE_MOTION"] = "1"

            project_record = AgentProject(
                path=str(project),
                name="async-lab",
                last_active="2026-07-16T12:00:00",
            )
            project_index = {
                "title": "async-lab",
                "tagline": "异步项目复盘课程",
                "detail": "从真实代码证据生成课程闯关路线。",
                "cues": ["异步入口", "等待链路", "返回值"],
                "tech": ["Python", "asyncio"],
            }
            database = DB(data_dir / "debrief.db")
            config = ConfigManager(data_dir / "config.json", secret_store=None)
            if database.get_project_by_path(str(project)) is not None:
                raise RuntimeError("smoke project was unexpectedly pre-indexed")

            original_refresh = MainWindow._refresh_agents
            original_model_picker = main_window_module.ModelPickerDialog
            picker_probe = original_model_picker({
                "provider": "auto",
                "model": "",
                "api_base": "https://relay.example.com/v1",
                "api_key": "sk-smoke-only",
            })
            try:
                picker_probe._apply_discovery_result(DiscoveryResult(
                    provider_id="relay",
                    provider_name="自定义中转站",
                    protocol="OpenAI 兼容",
                    endpoint="https://relay.example.com/v1/models",
                    models=(
                        ModelOption(
                            "smoke-model",
                            "openai/smoke-model",
                            "Smoke model",
                            "openai",
                        ),
                    ),
                ))
                picker_probe._api_base.setText("https://api.anthropic.com/v1")
                app.processEvents()
                if picker_probe._model_list.count() != 0:
                    raise RuntimeError("model picker kept a stale catalog after endpoint change")
                if picker_probe._manual_model.text():
                    raise RuntimeError("model picker kept a stale model after endpoint change")
                picker_probe._manual_model.setText("claude-sonnet-4-5")
                if picker_probe.selected_values()["provider"] != "anthropic":
                    raise RuntimeError("model picker kept a stale provider after endpoint change")
            finally:
                picker_probe.close()
                picker_probe.deleteLater()
            MainWindow._refresh_agents = lambda self: None
            main_window_module.ModelPickerDialog = _SmokeModelPicker
            first_window = None
            first_database = None
            window = None
            try:
                first_database = DB(data_dir / "first-run.db")
                first_window = MainWindow(
                    ConfigManager(data_dir / "first-run-config.json", secret_store=None),
                    first_database,
                )
                first_window.resize(1280, 820)
                first_window.show()
                app.processEvents()
                if first_window._stack.currentWidget() is not first_window._agent_page:
                    raise RuntimeError("first launch did not start on Agent project memory")
                if first_window._app_nav._current_key != "agent":
                    raise RuntimeError("first launch navigation did not select project memory")
                if first_window._shell_commands._reimport_btn.isEnabled():
                    raise RuntimeError("first launch enabled rescan before a project existed")
                if any(
                    first_window._app_nav._buttons[key].isEnabled()
                    for key in ("curriculum", "split", "knowledge", "calendar")
                ):
                    raise RuntimeError("first launch enabled project routes without a project")

                first_window._agent_view.set_agents([
                    AgentInfo(
                        id="gemini_cli",
                        name="Gemini CLI",
                        icon_path=None,
                        projects=[],
                    )
                ])
                first_window._agent_view.open_agent("gemini_cli")
                app.processEvents()
                empty_state = first_window._agent_view._empty_state
                if empty_state._title.text() != "未发现 Gemini CLI 项目记忆":
                    raise RuntimeError("empty Agent did not identify the missing project source")
                if "配置、会话记录和工作区数据" not in empty_state._body.text():
                    raise RuntimeError("empty Agent did not explain what the local scan checked")
                if empty_state._detail.text() != "本机未发现开发记录 · 0 个项目 · 可直接选择文件夹":
                    raise RuntimeError("empty Agent did not expose a truthful zero-result summary")
                if "未发现本地开发记录" not in first_window._status_label.text():
                    raise RuntimeError("empty Agent did not announce its zero-project status")

                first_window._agent_view.set_agents([
                    AgentInfo(
                        id="hermes",
                        name="Hermes",
                        icon_path=None,
                        projects=[],
                        has_local_records=True,
                    )
                ])
                first_window._agent_view.open_agent("hermes")
                app.processEvents()
                empty_state = first_window._agent_view._empty_state
                if "已发现本机 Hermes 的会话或工作区记录" not in empty_state._body.text():
                    raise RuntimeError("unlinked Agent records were reported as no local usage")
                if "项目可能已移动" not in empty_state._body.text():
                    raise RuntimeError("unlinked Agent records did not explain the recovery path")
                if "暂未关联到有效项目" not in first_window._status_label.text():
                    raise RuntimeError("unlinked Agent records were not announced in the shell")

                visible_agent_specs = (
                    ("hermes", "Hermes", 3, True),
                    ("claude_code", "Claude Code", 3, True),
                    ("cursor", "Cursor", 5, True),
                    ("vscode", "VSCode", 1, True),
                    ("codex", "Codex", 4, True),
                    ("openclaw", "OpenClaw", 0, True),
                    ("antigravity", "Antigravity", 0, True),
                    ("gemini_cli", "Gemini CLI", 0, False),
                    ("github_copilot", "GitHub Copilot", 0, True),
                )
                route_agents = []
                route_indexes = {}
                for agent_id, agent_name, project_count, has_local_records in visible_agent_specs:
                    agent_projects = []
                    for project_number in range(project_count):
                        route_project = (
                            root / f"agent-route-{agent_id}-{project_number + 1}"
                        )
                        route_project.mkdir()
                        route_indexes[str(route_project)] = {
                            "title": route_project.name,
                            "tagline": f"{agent_name} 本地项目记忆",
                            "detail": "验证 Agent 详情、项目归档与课程入口。",
                            "cues": ["项目入口", "课程状态"],
                            "tech": ["Python"],
                        }
                        agent_projects.append(
                            AgentProject(
                                path=str(route_project),
                                name=route_project.name,
                                last_active="2026-07-30T12:00:00",
                            )
                        )
                    route_agents.append(
                        AgentInfo(
                            id=agent_id,
                            name=agent_name,
                            icon_path=None,
                            projects=agent_projects,
                            has_local_records=has_local_records,
                        )
                    )

                first_window._agent_view.set_agents(
                    route_agents,
                    project_indexes=route_indexes,
                )
                app.processEvents()
                for agent_id, agent_name, project_count, has_local_records in visible_agent_specs:
                    source_cell = first_window._agent_view._source_cells.get(agent_id)
                    if source_cell is None or not source_cell.isEnabled():
                        raise RuntimeError(f"{agent_name} source entry is unavailable")
                    source_cell.click()
                    app.processEvents()
                    if first_window._agent_view.is_showing_overview():
                        raise RuntimeError(f"{agent_name} source entry did not open its detail")
                    if first_window._agent_view._active_id != agent_id:
                        raise RuntimeError(f"{agent_name} detail selected the wrong Agent")
                    expected_subtitle = f"{project_count} 条项目记忆"
                    if expected_subtitle not in first_window._agent_view._detail_subtitle.text():
                        raise RuntimeError(f"{agent_name} detail lost its project count")
                    if project_count:
                        if not first_window._agent_view._diagnosis.isVisible():
                            raise RuntimeError(f"{agent_name} hid its primary project route")
                        if first_window._agent_view._project_list.count() != project_count - 1:
                            raise RuntimeError(f"{agent_name} lost secondary project routes")
                    else:
                        if not first_window._agent_view._empty_state.isVisible():
                            raise RuntimeError(f"{agent_name} did not show its empty state")
                        expected_detail = (
                            "本机发现开发记录 · 0 个可关联项目"
                            if has_local_records
                            else "本机未发现开发记录 · 0 个项目"
                        )
                        if expected_detail not in first_window._agent_view._empty_state._detail.text():
                            raise RuntimeError(
                                f"{agent_name} empty state misreported local evidence"
                            )
                    first_window._agent_view._detail_back.click()
                    app.processEvents()
                    if not first_window._agent_view.is_showing_overview():
                        raise RuntimeError(f"{agent_name} detail could not return to all Agents")

                project_issues = []
                first_window._import_ctrl._show_project_issue = (
                    lambda title, detail, **kwargs: project_issues.append(
                        (title, detail, kwargs)
                    )
                )
                first_window._agent_view.set_agents([
                    AgentInfo(
                        id="codex",
                        name="Codex",
                        icon_path=None,
                        projects=[
                            project_record,
                            AgentProject(
                                path=str(moved_project),
                                name="moved-lab",
                                last_active="2026-07-15T12:00:00",
                            ),
                        ],
                    )
                ])
                first_window._agent_view.open_agent("codex")
                app.processEvents()
                moved_project.rmdir()
                stale_route = first_window._agent_view._project_list.route(0)
                stale_route._route_gate.click()
                app.processEvents()
                if not project_issues or project_issues[-1][0] != "项目线索已失效":
                    raise RuntimeError(
                        "moved Agent project was silently ignored instead of opening recovery"
                    )
                if project_issues[-1][2].get("path_text") != str(moved_project):
                    raise RuntimeError(
                        "moved Agent project recovery lost the original project path"
                    )
                first_window._on_navigation_selected("split")
                app.processEvents()
                if first_window._stack.currentWidget() is not first_window._agent_page:
                    raise RuntimeError("project route guard left the first-run Agent page")
                if "先在项目记忆中选择" not in first_window._status_label.text():
                    raise RuntimeError("project route guard did not explain the required next step")
                first_window.close()
                app.processEvents()
                if first_window.isVisible():
                    raise RuntimeError("first-run window did not close cleanly")
                first_database.close()
                first_database = None

                window = MainWindow(config, database)
            except BaseException:
                main_window_module.ModelPickerDialog = original_model_picker
                if first_window is not None:
                    first_window.close()
                    app.processEvents()
                if first_database is not None:
                    first_database.close()
                database.close()
                raise
            finally:
                MainWindow._refresh_agents = original_refresh
            try:
                window.resize(1280, 820)
                window.show()
                original_import_worker = workers_module.ImportWorker
                original_import_done = window._import_ctrl.on_import_done
                latest_imports = []

                def record_latest_import(*args) -> None:
                    latest_imports.append(args)
                    window._import_ctrl._pending_import_root = None

                try:
                    _DelayedImportWorker.instances.clear()
                    workers_module.ImportWorker = _DelayedImportWorker
                    window._import_ctrl.on_import_done = record_latest_import
                    window.import_project(project)
                    first_import = _DelayedImportWorker.instances[-1]
                    window.import_project(second_project)
                    if not first_import.stop_requested:
                        raise RuntimeError("new project selection did not cancel the old import")
                    first_import.complete(101)
                    app.processEvents()
                    if latest_imports:
                        raise RuntimeError("superseded import stole the visible project route")
                    wait_until(
                        lambda: len(_DelayedImportWorker.instances) == 2,
                        "latest queued project import",
                    )
                    replacement_import = _DelayedImportWorker.instances[-1]
                    if replacement_import.root.resolve() != second_project.resolve():
                        raise RuntimeError("latest project selection was not imported next")
                    replacement_import.complete(102)
                    app.processEvents()
                    if (
                        not latest_imports
                        or latest_imports[-1][0].resolve() != second_project.resolve()
                    ):
                        raise RuntimeError("latest project selection did not own completion")
                finally:
                    workers_module.ImportWorker = original_import_worker
                    window._import_ctrl.on_import_done = original_import_done

                window._agent_view.set_agents(
                    [
                        AgentInfo(
                            id="codex",
                            name="Codex",
                            icon_path=None,
                            projects=[project_record],
                        )
                    ],
                    project_indexes={str(project): project_index},
                )
                window._agent_view.open_agent("codex")
                app.processEvents()
                course_entry = next(
                    (
                        button
                        for button in window._agent_view.findChildren(QToolButton)
                        if button.accessibleName() == "生成课程: async-lab"
                    ),
                    None,
                )
                if course_entry is None or not course_entry.isEnabled():
                    raise RuntimeError("Agent project is missing its course entry action")
                course_entry.click()
                app.processEvents()
                if window._import_worker is None:
                    raise RuntimeError("first Agent course entry did not start project import")
                wait_until(
                    lambda: window._import_worker is None,
                    "first project import thread cleanup",
                )
                indexed_project = database.get_project_by_path(str(project.resolve()))
                if indexed_project is None:
                    raise RuntimeError("first project import did not publish its local index")
                project_id = int(indexed_project["id"])
                if (
                    window._project_id != project_id
                    or window._project_root is None
                    or window._project_root.resolve() != project.resolve()
                ):
                    raise RuntimeError("first project import did not bind the selected project")
                if window._stack.currentWidget() is not window._curriculum_view:
                    raise RuntimeError("first project import did not open the course map")
                if "已导入 async-lab" not in window._status_label.text():
                    raise RuntimeError("first project import did not report its indexed result")
                if window._import_ctrl._active_import_worker is not None:
                    raise RuntimeError("finished project import retained an active worker")
                if window._import_ctrl._active_import_root is not None:
                    raise RuntimeError("finished project import retained its active root")

                wait_for_ui(550)
                window._app_nav._buttons["agent"].click()
                app.processEvents()
                window._agent_view.open_agent("codex")
                app.processEvents()
                restored_course = next(
                    (
                        button
                        for button in window._agent_view.findChildren(QToolButton)
                        if button.accessibleName() == "开始第 1 关: async-lab"
                        and button.isVisible()
                    ),
                    None,
                )
                if restored_course is None or not restored_course.isEnabled():
                    raise RuntimeError("indexed Agent project lost its persisted course entry action")
                restored_course.click()
                app.processEvents()
                if window._import_worker is not None:
                    raise RuntimeError("indexed Agent project started an unnecessary rescan")
                if "本地索引恢复" not in window._status_label.text():
                    raise RuntimeError("indexed Agent project did not report local recovery")
                if window._stack.currentWidget() is not window._curriculum_view:
                    raise RuntimeError("indexed Agent project did not reopen the course map")

                second_project_id, _, _ = database.import_project_snapshot(
                    str(second_project),
                    second_project.name,
                    [{
                        "name": "state",
                        "file": "state.py",
                        "line": 1,
                        "kind": "assignment",
                    }],
                    {},
                )
                second_record = database.get_project_by_path(str(second_project))
                if second_record is None:
                    raise RuntimeError("project-switch fixture was not indexed")
                first_practice_draft = (
                    "async def inspect_route():\n"
                    "    return 'project-a-draft'\n"
                )
                window._show_page(window._split_view)
                window._toggle_evidence_tool("practice")
                window._exercise._editor.setPlainText(first_practice_draft)
                window._exercise.flush_draft()
                saved_first_draft = database.get_practice_draft(
                    project_id,
                    "Python",
                )
                if (saved_first_draft or {}).get("code") != first_practice_draft:
                    raise RuntimeError(
                        "first project practice draft did not reach local storage"
                    )
                window._chat_ctrl.on_line_focused(
                    "app.py",
                    1,
                    "async def build_route(agent, project):",
                )
                project_switch_session = database.create_session(project_id, "app.py", 1)
                database.add_message(
                    project_switch_session,
                    "user",
                    "切换项目之前的复盘线索",
                )
                window._current_session_id = project_switch_session
                window._chat_ctrl._active_session_id = project_switch_session
                window._chat_ctrl._active_project_epoch = window._project_epoch
                window._chat_ctrl._active_project_id = project_id
                window._chat_ctrl._active_model_epoch = window._model_epoch
                window._chat_panel.append_assistant_start()
                project_switch_chat_worker = _DelayedChatWorker()
                project_switch_chat_thread = _DelayedChatThread()
                window._chat_panel._worker = project_switch_chat_worker
                window._chat_panel._thread = project_switch_chat_thread
                project_switch_replies: list[str] = []
                window._chat_panel.assistant_finished.connect(project_switch_replies.append)
                stale_debt = _DelayedProjectWorker()
                window._import_ctrl._stamp_project_worker(stale_debt)
                stale_debt.finished_ok.connect(
                    lambda summary, worker=stale_debt: window._import_ctrl._dispatch_project_worker(
                        worker, window._import_ctrl.on_debt_ok, summary
                    )
                )
                window._debt_worker = stale_debt
                window._import_ctrl.load_project_from_db(second_record, show_course=True)
                app.processEvents()
                if not project_switch_chat_worker.stop_requested:
                    raise RuntimeError("project switch did not stop the old code replay worker")
                if not project_switch_chat_thread.interrupted:
                    raise RuntimeError("project switch did not interrupt the old code replay thread")
                if window._chat_panel._current_line is not None:
                    raise RuntimeError("project switch retained the previous code evidence line")
                if window._chat_panel._quick_btn.isEnabled():
                    raise RuntimeError("project switch kept the previous replay action enabled")
                window._chat_panel.append_assistant_chunk("上一个项目的迟到回复")
                window._chat_panel._on_stream_done("上一个项目的迟到回复")
                app.processEvents()
                if project_switch_replies:
                    raise RuntimeError("old project completion reached the new project replay")
                if "上一个项目的迟到回复" in window._chat_panel._view.toPlainText():
                    raise RuntimeError("old project text reached the new project replay surface")
                if any(
                    row.get("role") == "assistant"
                    and "上一个项目的迟到回复" in str(row.get("content") or "")
                    for row in database.list_messages(project_switch_session)
                ):
                    raise RuntimeError("old project reply was persisted after project switch")
                if window._chat_panel._thread is not None:
                    raise RuntimeError("retired project replay thread was not cleaned up")
                if not stale_debt.stop_requested:
                    raise RuntimeError("project switch did not cancel old model work")
                if window._project_id != second_project_id:
                    raise RuntimeError("project switch did not publish the new project context")
                window._toggle_evidence_tool("practice")
                if window._exercise.current_code():
                    raise RuntimeError(
                        "project switch leaked the first practice draft into the second project"
                    )
                second_practice_draft = "state = {'project': 'b'}\n"
                window._exercise._editor.setPlainText(second_practice_draft)
                window._exercise.flush_draft()
                saved_second_draft = database.get_practice_draft(
                    second_project_id,
                    "Python",
                )
                if (saved_second_draft or {}).get("code") != second_practice_draft:
                    raise RuntimeError(
                        "second project practice draft did not reach local storage"
                    )
                stale_debt.finished_ok.emit("async-lab stale debt")
                app.processEvents()
                refreshed_second = database.get_project_by_path(str(second_project)) or {}
                if refreshed_second.get("debt_summary") is not None:
                    raise RuntimeError("old project debt was written into the new project")
                if window._debt_full_text:
                    raise RuntimeError("old project debt reached the new project UI")
                stale_debt.finished.emit()
                app.processEvents()
                window._import_ctrl.load_project_from_db(indexed_project, show_course=True)
                app.processEvents()
                if window._project_id != project_id:
                    raise RuntimeError("project switch did not restore the original course")
                window._toggle_evidence_tool("practice")
                if window._exercise.current_code() != first_practice_draft:
                    raise RuntimeError(
                        "project switch did not restore the original practice draft"
                    )

                if window._curriculum is None or window._curriculum.outline_source != "local":
                    raise RuntimeError("unconfigured project did not expose its local course map")
                if len(window._curriculum.skeleton) < 4:
                    raise RuntimeError("local course map did not expose a complete multi-part route")
                original_lesson_ids = tuple(window._curriculum_view._lesson_rows)
                first_lesson_id = window._curriculum.skeleton[0].id
                quest_nodes = window._curriculum_view._quest_map._nodes
                available_ids = [
                    lesson_id for lesson_id, node in quest_nodes.items()
                    if node.isEnabled()
                ]
                if available_ids != [first_lesson_id]:
                    raise RuntimeError(
                        f"course map did not expose exactly one next quest: {available_ids}"
                    )
                if (
                    window._curriculum_view._body_stack.currentWidget()
                    is not window._curriculum_view._map_scroll
                ):
                    raise RuntimeError("course entry did not present the complete route first")
                if window._curriculum_view._active_lesson_id is not None:
                    raise RuntimeError("course entry opened a lesson without an explicit user action")

                resumed_lessons: list[tuple[str, bool]] = []
                window._curriculum_ctrl.kick_lesson_detail = (
                    lambda lesson_id, *, prefetch: resumed_lessons.append((lesson_id, prefetch))
                )
                window._curriculum_ctrl.prefetch_ahead = lambda *args, **kwargs: None
                if (
                    window._curriculum_view._quest_map._launch_dock._start_button.text()
                    != "选择复盘模型"
                ):
                    raise RuntimeError(
                        "uncached quest did not expose model setup as the single next action"
                    )
                quest_nodes[first_lesson_id].click()
                app.processEvents()
                wait_until(
                    lambda: resumed_lessons == [(first_lesson_id, False)],
                    "model recovery quest resume",
                )
                if _SmokeModelPicker.opened != 1:
                    raise RuntimeError(
                        "course quest did not open the unified model picker directly"
                    )
                if window._curriculum_view._active_lesson_id != first_lesson_id:
                    raise RuntimeError("model setup did not reopen the selected first quest")
                if (
                    window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                ):
                    raise RuntimeError("recovered first quest remained hidden behind the course map")
                if resumed_lessons != [(first_lesson_id, False)]:
                    raise RuntimeError("model setup did not resume the exact pending quest")
                if window._curriculum_view.needs_model_setup():
                    raise RuntimeError("course quest remained stuck on the model-required panel")
                if config.get("model") != "openai/smoke-teaching-model":
                    raise RuntimeError("selected teaching model was not persisted")
                if window._router.config.api_key != "sk-smoke-only":
                    raise RuntimeError("selected teaching credentials did not reach the model router")
                beat_overlay = window._curriculum_view._beat_overlay
                wait_until(
                    lambda: (
                        beat_overlay.is_blocking_beat()
                        and beat_overlay._continue_button.isVisible()
                    ),
                    "model recovery quest story",
                )
                beat_overlay._continue_button.click()
                app.processEvents()

                locked_lesson_id = window._curriculum.skeleton[1].id
                window._curriculum_view._open_lesson(locked_lesson_id)
                app.processEvents()
                if window._current_lesson_id != first_lesson_id:
                    raise RuntimeError("locked quest changed the active lesson")
                if window._curriculum_ctrl._pending_model_lesson_id is not None:
                    raise RuntimeError("locked quest started lesson generation")
                if (
                    window._curriculum_view._body_stack.currentWidget()
                    is window._curriculum_view._map_scroll
                ):
                    raise RuntimeError("locked quest moved away from the current lesson")

                expected_pages = {
                    "curriculum": lambda: window._curriculum_view,
                    "split": lambda: window._split_view,
                    "knowledge": lambda: window._knowledge_tree_view,
                    "calendar": lambda: window._calendar_panel,
                    "agent": lambda: window._agent_page,
                }
                for route, expected_page in expected_pages.items():
                    button = window._app_nav._buttons[route]
                    if not button.isEnabled():
                        raise RuntimeError(f"product route remained disabled: {route}")
                    button.click()
                    app.processEvents()
                    page = expected_page()
                    if page is None or window._stack.currentWidget() is not page:
                        raise RuntimeError(f"product route did not open its page: {route}")
                    if not window._app_nav._buttons[route].isChecked():
                        raise RuntimeError(f"product route did not update navigation state: {route}")

                code_project_root = window._code_panel.project_root()
                if code_project_root is None or code_project_root.resolve() != project.resolve():
                    raise RuntimeError("code evidence page did not bind the selected project")
                if "async def build_route" not in window._knowledge_tree_view.accessibleDescription():
                    raise RuntimeError("concept ledger did not load project knowledge")
                if window._calendar_panel._project_name != project.name:
                    raise RuntimeError("review trail did not retain the selected project")

                window._app_nav._buttons["curriculum"].click()
                app.processEvents()
                active_row = window._curriculum_view._lesson_rows.get(first_lesson_id)
                if active_row is None:
                    raise RuntimeError("current lesson row disappeared after route navigation")
                active_row.clicked.emit(first_lesson_id)
                app.processEvents()
                wait_until(
                    lambda: (
                        window._curriculum_view._active_lesson_id == first_lesson_id
                        and window._curriculum_view._body_stack.currentWidget()
                        is not window._curriculum_view._map_scroll
                    ),
                    "entered quest direct resume",
                )
                if beat_overlay.isVisible():
                    raise RuntimeError("entered quest replayed its dismissed story")
                if tuple(window._curriculum_view._lesson_rows) != original_lesson_ids:
                    raise RuntimeError("model recovery replaced the visible course map")

                first_spec = window._curriculum.skeleton[0]
                evidence = CodeRef(
                    file="app.py",
                    lines=[1],
                    why_relevant="项目入口定义了本关要验证的异步调用路径",
                )
                window._curriculum.details[first_lesson_id] = LessonDetail(
                    content_md=(
                        "## 1. 这一关学什么\n\n"
                        "先找到项目入口，再验证异步调用把结果交回哪里。"
                    ),
                    user_code_refs=[evidence],
                    exercises=[
                        Exercise(
                            type="predict_output",
                            intro="调用完成后会返回什么？",
                            code="result = await build_route(agent, project)",
                            expected_output="trace",
                            hint="沿着 return 语句寻找结果。",
                            explanation="await 等到调用完成，再把返回值交给 result。",
                        )
                    ],
                )
                window._current_lesson_id = first_lesson_id
                window._curriculum_view.show_lesson(first_lesson_id)
                app.processEvents()
                lesson_surface = window._curriculum_view._lesson_page
                evidence_bars = lesson_surface.findChildren(_CodeRefBar)
                if len(evidence_bars) != 1:
                    raise RuntimeError("generated lesson did not expose one project evidence action")
                evidence_event = QKeyEvent(
                    QEvent.Type.KeyPress,
                    Qt.Key.Key_Return,
                    Qt.KeyboardModifier.NoModifier,
                )
                evidence_bars[0].keyPressEvent(evidence_event)
                if not evidence_event.isAccepted():
                    raise RuntimeError("project evidence action rejected keyboard activation")
                app.processEvents()
                if window._stack.currentWidget() is not window._split_view:
                    raise RuntimeError("lesson evidence action did not open code replay")
                if not window._repair_ribbon.has_course_return():
                    raise RuntimeError("code replay lost the route back to the active quest")
                if first_spec.title not in window._repair_ribbon._return_button.toolTip():
                    raise RuntimeError("course return action lost the active quest title")
                window._repair_ribbon._return_button.click()
                app.processEvents()
                if window._stack.currentWidget() is not window._curriculum_view:
                    raise RuntimeError("course return action did not restore the curriculum page")
                if window._curriculum_view._active_lesson_id != first_lesson_id:
                    raise RuntimeError("course return action restored the wrong quest")
                if window._curriculum_view._lesson_page is not lesson_surface:
                    raise RuntimeError("course return rebuilt and lost the active lesson surface")
                if window._repair_ribbon.has_course_return():
                    raise RuntimeError("course return action remained visible after returning")
                if window._curriculum_view._map_btn.isHidden():
                    raise RuntimeError("active quest did not expose a route back to the course map")
                if window._curriculum_view._body_stack.currentWidget() is window._curriculum_view._map_scroll:
                    raise RuntimeError("course return hid the active lesson behind the course map")
                window._curriculum_view._map_btn.click()
                app.processEvents()
                if (
                    window._curriculum_view._body_stack.currentWidget()
                    is not window._curriculum_view._map_scroll
                ):
                    raise RuntimeError("lesson return action did not open the course map")
                if window._curriculum_view._active_lesson_id is not None:
                    raise RuntimeError("course map kept a stale active lesson")
                if not window._curriculum_view._map_btn.isHidden():
                    raise RuntimeError("course map kept its own return action visible")
                window._curriculum_view._open_lesson(first_lesson_id, play_story=False)
                app.processEvents()
                if window._curriculum_view._active_lesson_id != first_lesson_id:
                    raise RuntimeError("course map did not reopen the selected quest")
                if window._curriculum_view._map_btn.isHidden():
                    raise RuntimeError("reopened quest lost its route back to the course map")

                config.set("api_key", "")
                if window._router.config.api_key:
                    raise RuntimeError("cleared smoke credentials remained active in the model router")

                pending_key = f"{first_lesson_id}#0"
                window._curriculum_ctrl.on_exercise_submitted(pending_key, "trace")
                pending_run = database.get_learning_quest_run(project_id, first_lesson_id) or {}
                if pending_run.get("beat") != "waiting_model_grade":
                    raise RuntimeError("model-waiting answer was not persisted before restart")

                restarted_controller = CurriculumController(window)
                restarted_controller.on_lesson_open_requested(first_lesson_id)
                if restarted_controller._pending_model_submission != (pending_key, "trace"):
                    raise RuntimeError("controller restart did not restore the saved answer")
                resumed_answers: list[tuple[str, str]] = []
                restarted_controller.on_exercise_submitted = (
                    lambda lesson_key, answer: resumed_answers.append((lesson_key, answer))
                )
                config.set("api_key", "sk-restored-smoke")
                restarted_controller.resume_after_model_setup()
                if resumed_answers != [(pending_key, "trace")]:
                    raise RuntimeError("model setup did not resume the saved answer after restart")

                skeleton_controller = CurriculumController(window)
                skeleton_controller.on_skeleton_err("401 smoke model failure")
                if not window._curriculum_view.needs_model_setup():
                    raise RuntimeError("course generation failure did not expose model recovery")
                if not window._curriculum_view._regen_btn.isEnabled():
                    raise RuntimeError("course generation failure removed the direct retry action")
                resumed_skeleton: list[bool] = []
                skeleton_controller.kick_off_skeleton_worker = lambda: resumed_skeleton.append(True)
                skeleton_controller.resume_after_model_setup()
                if resumed_skeleton != [True]:
                    raise RuntimeError("model setup did not resume failed course generation")

                config.set("api_key", "")
                window._app_nav._buttons["split"].click()
                app.processEvents()
                model_setup_requests: list[str] = []
                window._open_model_picker = (
                    lambda *, return_context=None: model_setup_requests.append(
                        str(return_context or "")
                    )
                )
                window._chat_ctrl.on_line_focused(
                    "app.py",
                    1,
                    "async def build_route(agent, project):",
                )
                window._chat_panel._quick_btn.click()
                app.processEvents()
                if model_setup_requests != ["code_replay"]:
                    raise RuntimeError("code replay did not open the model picker when unconfigured")

                session_id = database.create_session(project_id, "app.py", 1)
                database.add_message(session_id, "user", "旧模型复盘线索")
                window._current_session_id = session_id
                window._chat_ctrl._active_session_id = session_id
                window._chat_ctrl._active_project_epoch = window._project_epoch
                window._chat_ctrl._active_project_id = project_id
                window._chat_ctrl._active_model_epoch = window._model_epoch
                window._chat_panel.append_assistant_start()
                delayed_chat_worker = _DelayedChatWorker()
                delayed_chat_thread = _DelayedChatThread()
                window._chat_panel._worker = delayed_chat_worker
                window._chat_panel._thread = delayed_chat_thread
                completed_replies: list[str] = []
                window._chat_panel.assistant_finished.connect(completed_replies.append)
                old_model_epoch = window._model_epoch
                previous_route = window._model_route_tuple()

                config.update({
                    "model": "openai/replacement-smoke-model",
                    "api_key": "sk-replacement-smoke",
                })
                window._apply_saved_model_configuration(
                    previous_route,
                    resume_course=False,
                )
                app.processEvents()
                if window._model_epoch != old_model_epoch + 1:
                    raise RuntimeError("model switch did not advance the model ownership epoch")
                if not delayed_chat_worker.stop_requested:
                    raise RuntimeError("model switch did not stop the old code replay worker")
                if not delayed_chat_thread.interrupted:
                    raise RuntimeError("model switch did not interrupt the old code replay thread")
                if any((
                    window._chat_ctrl._active_session_id is not None,
                    window._chat_ctrl._active_project_epoch is not None,
                    window._chat_ctrl._active_project_id is not None,
                    window._chat_ctrl._active_model_epoch is not None,
                )):
                    raise RuntimeError("model switch retained the old code replay ownership")
                if window._current_ctx is None or window._current_ctx.line != 1:
                    raise RuntimeError("model switch discarded the selected code evidence")

                window._chat_panel.append_assistant_chunk("旧模型迟到回复")
                window._chat_panel._on_stream_done("旧模型迟到回复")
                app.processEvents()
                if completed_replies:
                    raise RuntimeError("old model completion reached the current replay session")
                if "旧模型迟到回复" in window._chat_panel._view.toPlainText():
                    raise RuntimeError("old model text reached the visible replay surface")
                messages = database.list_messages(session_id)
                if any(
                    row.get("role") == "assistant"
                    and "旧模型迟到回复" in str(row.get("content") or "")
                    for row in messages
                ):
                    raise RuntimeError("old model reply was persisted after model switch")
                if window._chat_panel._thread is not None:
                    raise RuntimeError("retired code replay thread was not cleaned up")
                if "复盘模型已切换" not in window._chat_panel._view.toPlainText():
                    raise RuntimeError("model switch did not explain the interrupted replay")
            finally:
                main_window_module.ModelPickerDialog = original_model_picker
                if window is not None:
                    if not window.shutdown_startup_workers(wait_ms=30000):
                        raise RuntimeError("product workers did not stop within 30 seconds")
                    window.close()
                    app.processEvents()
                database.close()
            if window is not None and window.isVisible():
                raise RuntimeError("product window did not close cleanly")
    finally:
        qInstallMessageHandler(previous_qt_handler)
        if previous_data_dir is None:
            os.environ.pop("DEBRIEF_DATA_DIR", None)
        else:
            os.environ["DEBRIEF_DATA_DIR"] = previous_data_dir
        if previous_reduce_motion is None:
            os.environ.pop("DEBRIEF_REDUCE_MOTION", None)
        else:
            os.environ["DEBRIEF_REDUCE_MOTION"] = previous_reduce_motion

    font_alias_warnings = [
        message for message in qt_messages
        if "font family aliases" in message or 'missing font family "Monospace"' in message
    ]
    if font_alias_warnings:
        raise RuntimeError(
            "product flow resolved a missing Monospace font alias: "
            + font_alias_warnings[0]
        )

    print("product flow smoke passed")
    return 0

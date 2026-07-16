"""Frozen-App smoke for the complete project-learning navigation path."""
from __future__ import annotations


def run_packaged_product_flow_smoke() -> int:
    import os
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QDialog, QToolButton

    from ..data.config_store import ConfigManager
    from ..data.db import DB
    from ..engine.agent_discovery import AgentInfo, AgentProject
    from . import main_window as main_window_module
    from .agent_discovery_view import AgentDiscoveryView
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
            }

        def deleteLater(self):
            pass

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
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
            data_dir = root / "data"
            os.environ["DEBRIEF_DATA_DIR"] = str(data_dir)
            os.environ["DEBRIEF_REDUCE_MOTION"] = "1"

            selected_projects: list[str] = []
            project_record = AgentProject(
                path=str(project),
                name="async-lab",
                last_active="2026-07-16T12:00:00",
            )
            agent_view = AgentDiscoveryView()
            agent_view.project_selected.connect(selected_projects.append)
            agent_view.set_agents([
                AgentInfo(id="codex", name="Codex", icon_path=None, projects=[project_record])
            ])
            agent_view._project_indexes[str(project)] = {
                "title": "async-lab",
                "tagline": "异步项目复盘课程",
                "detail": "从真实代码证据生成课程闯关路线。",
                "cues": ["异步入口", "等待链路", "返回值"],
                "tech": ["Python", "asyncio"],
            }
            agent_view.open_agent("codex")
            app.processEvents()
            if agent_view.is_showing_overview():
                raise RuntimeError("agent source did not open its project-memory detail")
            start_course = next(
                (
                    button
                    for button in agent_view.findChildren(QToolButton)
                    if button.accessibleName() == "开始当前项目课程"
                ),
                None,
            )
            if start_course is None or not start_course.isEnabled():
                raise RuntimeError("agent project is missing its course entry action")
            start_course.click()
            app.processEvents()
            if selected_projects != [str(project)]:
                raise RuntimeError("agent course entry did not emit the selected project")
            agent_view.close()

            database = DB(data_dir / "debrief.db")
            config = ConfigManager(data_dir / "config.json", secret_store=None)
            project_id = database.upsert_project(str(project), project.name)
            database.add_concepts(project_id, [
                {
                    "name": "异步等待",
                    "file": "app.py",
                    "line": 2,
                    "kind": "syntax",
                }
            ])

            original_refresh = MainWindow._refresh_agents
            original_model_picker = main_window_module.ModelPickerDialog
            MainWindow._refresh_agents = lambda self: None
            main_window_module.ModelPickerDialog = _SmokeModelPicker
            window = None
            try:
                window = MainWindow(config, database)
            except BaseException:
                database.close()
                raise
            finally:
                MainWindow._refresh_agents = original_refresh
            try:
                window._project_root = project
                window._project_id = project_id
                window._concepts = database.list_concepts(project_id)
                window._curriculum = None
                window._curriculum_ctrl.show_curriculum()
                window._sync_navigation_for_widget(window._agent_page)
                window.resize(1280, 820)
                window.show()
                app.processEvents()

                if window._curriculum is None or window._curriculum.outline_source != "local":
                    raise RuntimeError("unconfigured project did not expose its local course map")
                if len(window._curriculum.skeleton) < 4:
                    raise RuntimeError("local course map did not expose a complete multi-part route")
                original_lesson_ids = tuple(window._curriculum_view._lesson_rows)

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

                if window._code_panel.project_root() != project:
                    raise RuntimeError("code evidence page did not bind the selected project")
                if "异步等待" not in window._knowledge_tree_view.accessibleDescription():
                    raise RuntimeError("concept ledger did not load project knowledge")
                if window._calendar_panel._project_name != project.name:
                    raise RuntimeError("review trail did not retain the selected project")

                window._app_nav._buttons["curriculum"].click()
                app.processEvents()
                first_lesson_id = window._curriculum.skeleton[0].id
                resumed_lessons: list[tuple[str, bool]] = []
                window._curriculum_ctrl.kick_lesson_detail = (
                    lambda lesson_id, *, prefetch: resumed_lessons.append((lesson_id, prefetch))
                )
                window._curriculum_ctrl.prefetch_ahead = lambda *args, **kwargs: None
                window._curriculum_view._lesson_rows[first_lesson_id].clicked.emit(first_lesson_id)
                app.processEvents()
                if window._curriculum_ctrl._pending_model_lesson_id != first_lesson_id:
                    raise RuntimeError("first quest did not preserve its pending model resume target")
                if tuple(window._curriculum_view._lesson_rows) != original_lesson_ids:
                    raise RuntimeError("model recovery replaced the visible course map")
                action = window._curriculum_view._lesson_page._state_action_button
                if action is None or action.text() != "选择复盘模型":
                    raise RuntimeError("first quest did not expose the direct model selection action")
                action.click()
                app.processEvents()
                if _SmokeModelPicker.opened != 1:
                    raise RuntimeError("course quest did not open the unified model picker")
                if resumed_lessons != [(first_lesson_id, False)]:
                    raise RuntimeError("model setup did not resume the exact pending quest")
                if window._curriculum_view.needs_model_setup():
                    raise RuntimeError("course quest remained stuck on the model-required panel")
                if config.get("model") != "openai/smoke-teaching-model":
                    raise RuntimeError("selected teaching model was not persisted")
                if window._router.config.api_key != "sk-smoke-only":
                    raise RuntimeError("selected teaching credentials did not reach the model router")

                config.set("api_key", "")
                if window._router.config.api_key:
                    raise RuntimeError("cleared smoke credentials remained active in the model router")
                window._app_nav._buttons["split"].click()
                app.processEvents()
                model_setup_requests: list[str] = []
                window._open_model_picker = lambda: model_setup_requests.append("code-replay")
                window._chat_ctrl.on_line_focused(
                    "app.py",
                    1,
                    "async def build_route(agent, project):",
                )
                window._chat_panel._quick_btn.click()
                app.processEvents()
                if model_setup_requests != ["code-replay"]:
                    raise RuntimeError("code replay did not open the model picker when unconfigured")
            finally:
                main_window_module.ModelPickerDialog = original_model_picker
                if window is not None:
                    window.close()
                    app.processEvents()
                database.close()
            if window is not None and window.isVisible():
                raise RuntimeError("product window did not close cleanly")
    finally:
        if previous_data_dir is None:
            os.environ.pop("DEBRIEF_DATA_DIR", None)
        else:
            os.environ["DEBRIEF_DATA_DIR"] = previous_data_dir
        if previous_reduce_motion is None:
            os.environ.pop("DEBRIEF_REDUCE_MOTION", None)
        else:
            os.environ["DEBRIEF_REDUCE_MOTION"] = previous_reduce_motion

    print("product flow smoke passed")
    return 0

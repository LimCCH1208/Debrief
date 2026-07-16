"""Frozen-App smoke for the complete project-learning navigation path."""
from __future__ import annotations


def run_packaged_product_flow_smoke() -> int:
    import os
    from datetime import datetime
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QToolButton

    from ..data.config_store import ConfigManager
    from ..data.db import DB
    from ..engine.agent_discovery import AgentInfo, AgentProject
    from ..engine.curriculum_planner import Curriculum, LessonSpec
    from .agent_discovery_view import AgentDiscoveryView
    from .main_window import MainWindow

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
            MainWindow._refresh_agents = lambda self: None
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
                window._curriculum = Curriculum(
                    project_id=project_id,
                    project_path=str(project),
                    generated_at=datetime.now().isoformat(),
                    skeleton=[
                        LessonSpec(
                            id="lesson-1",
                            title="读懂异步等待",
                            status="current",
                            concept_refs=["异步等待"],
                        )
                    ],
                )
                window._sync_navigation_for_widget(window._agent_page)
                window.resize(1280, 820)
                window.show()
                app.processEvents()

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

"""Frozen-App smoke for the course quest interaction contract."""
from __future__ import annotations


def run_packaged_quest_flow_smoke() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QWidget

    from ..engine.curriculum_planner import Exercise, retry_exercise_quality_issues
    from ..engine.gameful_learning import QuestBeat
    from .app_navigation_rail import AppNavigationRail
    from .curriculum_view import _QuestBeatOverlay
    from .lesson_page import _LessonAssistField
    from .shell_command_rail import ShellCommandRail

    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("PingFang SC", 10))
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()

    overlay.play(QuestBeat(
        "story_intro", "MISSION 01 / 03", "找到异步入口",
        "先读证据，再完成最小实验。", "focus", 1800,
    ))
    overlay._animation.stop()
    overlay._set_progress(1.0)
    overlay._show_continue()
    app.processEvents()
    if not overlay.isVisible() or not overlay.is_blocking_beat():
        raise RuntimeError("quest story beat did not enter its blocking state")
    if not overlay._continue_button.isVisible():
        raise RuntimeError("quest story beat is missing its explicit action")
    overlay.dismiss()

    overlay.play(QuestBeat(
        "checkpoint_clear", "EVIDENCE LOCKED", "这一点，你证实了",
        "项目证据和判断已经对齐。", "success", 1050,
    ))
    overlay._animation.stop()
    overlay._set_progress(1.0)
    overlay._show_continue()
    app.processEvents()
    if not overlay.uses_transient_feedback():
        raise RuntimeError("checkpoint beat did not enter transient mode")
    if overlay._continue_button.isVisible():
        raise RuntimeError("checkpoint beat exposed a duplicate continue action")
    if not overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents):
        raise RuntimeError("checkpoint beat blocks the lesson underneath")
    if not overlay._auto_dismiss_timer.isActive():
        raise RuntimeError("checkpoint beat did not schedule automatic dismissal")
    overlay.dismiss()

    issues = retry_exercise_quality_issues(
        {
            "type": "predict_output",
            "intro": "再做一次",
            "code": "print(2)",
            "expected_output": "2",
            "hint": "2",
            "explanation": "答案是 2",
            "options": [],
        },
        Exercise(type="predict_output", intro="再做一次", code="print(2)"),
        expected_type="predict_output",
        retry_level=3,
    )
    required_issues = {
        "修复题重复了原题代码，没有更换证据",
        "提示直接泄露了标准答案",
        "修复题解释没有给出可复现的推理步骤",
        "连续卡住后的题面没有给出单一观察锚点",
    }
    if not required_issues.issubset(set(issues)):
        raise RuntimeError("packaged repair-question teaching gate is incomplete")

    assist = _LessonAssistField("先拆开执行顺序和结果去向。", host)
    assist.show()
    app.processEvents()
    if assist.accessibleName() != "卡点证据拆解":
        raise RuntimeError("packaged repair handoff still uses assistant persona language")
    if assist._ask_btn.text() != "梳理证据":
        raise RuntimeError("packaged repair handoff is missing its evidence action")
    assist.close()

    navigation = AppNavigationRail(host)
    commands = ShellCommandRail(host)
    project_routes = ("curriculum", "split", "knowledge", "calendar")
    if any(navigation._buttons[key].isEnabled() for key in project_routes):
        raise RuntimeError("project-dependent routes are enabled before project selection")
    if commands._reimport_btn.isEnabled():
        raise RuntimeError("project rescan is enabled before project selection")
    navigation.set_project_context("smoke-project")
    commands.set_project_available(True)
    if not all(navigation._buttons[key].isEnabled() for key in project_routes):
        raise RuntimeError("project-dependent routes did not unlock with project context")
    if not commands._reimport_btn.isEnabled():
        raise RuntimeError("project rescan did not unlock with project context")
    navigation.close()
    commands.close()
    host.close()
    print("quest flow smoke passed")
    return 0
